"""
gemini_speed_check.py -- Milestone 2, Gemini part. Changes nothing in SAMMI.

Question: is Gemini slow (3.6 - 9 s) because the model "thinks" before it answers?
Gemini itself tells us how many "thinking tokens" it used (thoughts_token_count).

It asks the SAME question with the SAME instructions as SAMMI, and compares:
  default  = how SAMMI works today (no thinking setting)
  minimal  = thinking_level "minimal"   (docs: smallest setting; does not guarantee "off")
  low      = thinking_level "low"       (only with --with-low)

It USES YOUR FREE DAILY GEMINI LIMIT (20 requests per day). Default = 2 rounds x 2 settings = 4 requests.
If Gemini answers 429 (limit reached) the script stops at once.

Run:   python gemini_speed_check.py
       python gemini_speed_check.py --rounds 1              (only 2 requests)
       python gemini_speed_check.py --with-low              (adds "low": 6 requests with 2 rounds)
       python gemini_speed_check.py --ask "your question"
If it says the thinking setting is not known: run  pip install -U google-genai  and try again.
"""

import argparse
import os
import statistics
import time

PROMPT = "Explain what a firewall is in four sentences."


# ---------------------------------------------------------------------------
# Helper functions (tested without internet by test_gemini_speed_check.py)
# ---------------------------------------------------------------------------

def make_config(types, system_prompt, level):
    """GenerateContentConfig with SAMMI's instructions. level=None means: no thinking setting."""
    kwargs = {"system_instruction": system_prompt}
    if level is not None:
        kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=level)
    return types.GenerateContentConfig(**kwargs)


def thinking_tokens(response):
    """How many thinking tokens Gemini says it used. 0 if it reports none."""
    meta = getattr(response, "usage_metadata", None)
    value = getattr(meta, "thoughts_token_count", None) if meta else None
    return value if isinstance(value, int) else 0


def output_tokens(response):
    meta = getattr(response, "usage_metadata", None)
    value = getattr(meta, "candidates_token_count", None) if meta else None
    return value if isinstance(value, int) else None


def is_quota_error(message: str) -> bool:
    return "429" in message or "RESOURCE_EXHAUSTED" in message


def plan(rounds, with_low):
    """The order of the requests: round 1: default, minimal, (low); round 2: ..."""
    levels = [None, "minimal"] + (["low"] if with_low else [])
    return [lvl for _ in range(rounds) for lvl in levels]


def label(level):
    return "default" if level is None else level


def summarize(results):
    """results: list of dicts {level, seconds, thoughts, error}. Returns {label: {...medians}}."""
    out = {}
    for lvl in ("default", "minimal", "low"):
        rows = [r for r in results if label(r["level"]) == lvl and not r.get("error")]
        if rows:
            out[lvl] = {
                "n": len(rows),
                "seconds": statistics.median(r["seconds"] for r in rows),
                "thoughts": statistics.median(r["thoughts"] for r in rows),
            }
    return out


def verdict(summary):
    """Plain-words conclusion from the medians. Returns a list of lines."""
    d = summary.get("default")
    m = summary.get("minimal")
    if not d:
        return ["No successful 'default' request, so no conclusion."]
    lines = []
    if d["thoughts"] <= 0:
        lines.append("The default setting used 0 thinking tokens: the model is NOT thinking here.")
        lines.append("So 'thinking' is NOT the reason for the delay. Changing the setting will not help.")
        return lines
    lines.append(f"The default setting used about {d['thoughts']:.0f} thinking tokens: the model DOES think before answering.")
    if m:
        gain = d["seconds"] - m["seconds"]
        pct = 100 * gain / d["seconds"] if d["seconds"] else 0
        lines.append(f"Median time: default {d['seconds']:.2f} s, minimal {m['seconds']:.2f} s "
                     f"(minimal used about {m['thoughts']:.0f} thinking tokens).")
        if pct >= 20:
            lines.append(f"minimal is {gain:.2f} s faster ({pct:.0f}%). Worth trying in brain.py, if the answers are still good (read them above).")
        else:
            lines.append(f"minimal is only {gain:.2f} s faster ({pct:.0f}%). Too small to be worth a change (few requests = noisy numbers).")
    else:
        lines.append("No successful 'minimal' request to compare with.")
    return lines


# ---------------------------------------------------------------------------
# Main (needs the laptop: .env with the key, internet)
# ---------------------------------------------------------------------------

def run(client, model, types, system_prompt, question, levels, out=print):
    """Send the requests one by one. Stops at the first 429. Returns the list of results."""
    results = []
    for i, level in enumerate(levels, start=1):
        out(f"[{i}/{len(levels)}] thinking setting: {label(level)} ...")
        t0 = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=model, contents=question,
                config=make_config(types, system_prompt, level),
            )
            seconds = time.perf_counter() - t0
            text = (response.text or "").strip()
            r = {"level": level, "seconds": seconds, "thoughts": thinking_tokens(response),
                 "out_tokens": output_tokens(response), "text": text, "error": None}
            out(f"      {seconds:5.2f} s   thinking tokens: {r['thoughts']}   answer tokens: {r['out_tokens']}")
            out(f"      answer: {text[:220]}{'...' if len(text) > 220 else ''}")
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            r = {"level": level, "seconds": time.perf_counter() - t0, "thoughts": 0,
                 "out_tokens": None, "text": "", "error": msg}
            out(f"      ! error: {msg[:300]}")
            if is_quota_error(msg):
                out("      Daily limit reached (429). Stopping now so no more requests are wasted.")
                results.append(r)
                break
        results.append(r)
    return results


def main():
    parser = argparse.ArgumentParser(description="Does Gemini think before answering? (uses a few requests)")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--with-low", action="store_true")
    parser.add_argument("--ask", default=PROMPT)
    args = parser.parse_args()

    from dotenv import load_dotenv
    from google import genai
    from google.genai import types

    from brain import DEFAULT_MODEL
    from personality import SYSTEM_PROMPT

    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("[setup error] GEMINI_API_KEY not found in .env")
        return
    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    levels = plan(args.rounds, args.with_low)
    print(f"Model: {model}   Question: {args.ask}")
    print(f"This will use {len(levels)} Gemini requests of your 20 per day.\n")
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=60000))
    results = run(client, model, types, SYSTEM_PROMPT, args.ask, levels)

    print("\n=== RESULT (medians) ===")
    summary = summarize(results)
    for name, s in summary.items():
        print(f"  {name:<8} {s['seconds']:5.2f} s   thinking tokens: {s['thoughts']:.0f}   (requests: {s['n']})")
    print()
    for line in verdict(summary):
        print(line)
    print("\nFew requests = noisy numbers. Gemini's time jumps around (we saw 3.6 s and 9 s for similar questions).")
    errors = [r["error"] for r in results if r["error"] and "thinking" in r["error"].lower()]
    if errors:
        print("\nNote: an error mentioned 'thinking'. Try:  pip install -U google-genai")


if __name__ == "__main__":
    main()
