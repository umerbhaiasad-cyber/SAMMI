"""
measure_latency.py -- SAMMI Milestone 2, step 1: MEASURE the delay. It changes nothing.

It does not edit brain.py, voice.py or main.py. It only uses them and starts a stopwatch.

Run:   python measure_latency.py
More:  python measure_latency.py --rounds 3          (3 rounds of 3 questions = 9 runs)
       python measure_latency.py --no-play           (do not play the audio, no sound)
       python measure_latency.py --ask "your own question"   (use your own question)

What is measured, per question (all times in seconds):
  A) network   : how long a connection to Google and to Microsoft's voice server takes
  B) gemini    : the way SAMMI works NOW (wait for the full answer)         -> "full answer"
  C) gemini    : streaming (the first piece arrives)                        -> "first token"
  D) edge-tts  : voice file for the full answer: first audio bytes, and all bytes
  E) player    : how long Windows takes to open the mp3 (and how long the audio is)
  F) NOW       : time until you hear the first sound = B + D(all) + E(open)
  G) CHUNKED   : ESTIMATE of the same if SAMMI spoke the first sentence as soon as it
                 arrived = C(first sentence ready) + voice of that sentence + E(open)

If one step fails (internet, 503, ...), the error is shown and the rest continues.
Needs internet. Playing sound works only on Windows.
"""

import argparse
import asyncio
import io
import os
import re
import socket
import statistics
import sys
import time

# ---------------------------------------------------------------------------
# Pure helper functions (no internet needed, tested by test_measure_latency.py)
# ---------------------------------------------------------------------------

DEFAULT_QUESTIONS = [
    "Hello SAMMI, how are you today?",
    "Explain in three sentences what a firewall is.",
    "Give me four tips to stay focused while editing a video.",
]

_SENTENCE_END = re.compile(r"[.!?](?:\s|$)")


def first_sentence(buffer: str):
    """Return the first complete sentence in the text, or None if there is none yet.
    A sentence ends with . ! or ? followed by a space (or the end of the text)."""
    m = _SENTENCE_END.search(buffer)
    if not m:
        return None
    return buffer[: m.start() + 1].strip() or None


def median(values):
    """Median of the numbers that exist (None values are ignored). None if no numbers."""
    nums = [v for v in values if isinstance(v, (int, float))]
    if not nums:
        return None
    return statistics.median(nums)


def fmt(seconds) -> str:
    """Show seconds with 2 decimals, or '--' when the step did not give a number."""
    return "--" if seconds is None else f"{seconds:5.2f}"


def biggest_part(medians: dict):
    """Which step of the current path costs the most? Returns (name, seconds) or None.
    Only the steps that happen one after another in the current SAMMI are compared."""
    steps = {k: v for k, v in medians.items() if isinstance(v, (int, float))}
    if not steps:
        return None
    name = max(steps, key=steps.get)
    return name, steps[name]


# ---------------------------------------------------------------------------
# Measuring steps. Each one returns a number (seconds) or raises an error.
# ---------------------------------------------------------------------------

def measure_network():
    """Time of a plain connection (TCP + nothing else) to the two servers SAMMI uses."""
    out = {}
    for label, host in (("google", "generativelanguage.googleapis.com"),
                        ("microsoft_voice", "speech.platform.bing.com")):
        try:
            t0 = time.perf_counter()
            with socket.create_connection((host, 443), timeout=10):
                pass
            out[label] = time.perf_counter() - t0
        except Exception as e:  # noqa: BLE001
            out[label] = None
            out[label + "_error"] = str(e)
    return out


def measure_gemini_now(brain_factory, question):
    """The way SAMMI works now: one call, wait for the full answer. Returns (seconds, text)."""
    brain = brain_factory()  # a fresh Brain, so earlier chat history does not change the timing
    t0 = time.perf_counter()
    text = brain.reply(question)
    return time.perf_counter() - t0, text


def measure_gemini_stream(brain_factory, question):
    """Streaming: returns (first_token_s, first_sentence_s, total_s, first_sentence_text).
    Uses the same model and the same instructions as the normal Brain. It does not touch
    any chat history."""
    from google.genai import types

    from personality import SYSTEM_PROMPT

    brain = brain_factory()
    config = types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT + brain.memory_text)
    t0 = time.perf_counter()
    first_token = None
    first_sent_time = None
    first_sent = None
    buffer = ""
    for chunk in brain.client.models.generate_content_stream(
        model=brain.model, contents=question, config=config
    ):
        piece = chunk.text or ""
        if piece and first_token is None:
            first_token = time.perf_counter() - t0
        buffer += piece
        if first_sent is None:
            s = first_sentence(buffer)
            if s:
                first_sent = s
                first_sent_time = time.perf_counter() - t0
    total = time.perf_counter() - t0
    if first_sent is None:  # the answer had no sentence end (very short): the whole text is "the sentence"
        first_sent = buffer.strip() or None
        first_sent_time = total
    return first_token, first_sent_time, total, first_sent


def measure_tts(text, voice_name):
    """edge-tts for this text. Returns (first_audio_s, all_audio_s, mp3_bytes)."""
    import edge_tts

    async def _run():
        t0 = time.perf_counter()
        first = None
        data = io.BytesIO()
        async for chunk in edge_tts.Communicate(text, voice_name).stream():
            if chunk["type"] == "audio":
                if first is None:
                    first = time.perf_counter() - t0
                data.write(chunk["data"])
        return first, time.perf_counter() - t0, data.getvalue()

    return asyncio.run(_run())


def measure_player(mp3_bytes, play):
    """Windows MCI player. Returns (open_s, audio_length_s or None).
    If play is False, the file is opened and closed but not played (no sound)."""
    import ctypes
    import tempfile

    if sys.platform != "win32":
        raise RuntimeError("player timing works only on Windows")
    winmm = ctypes.windll.winmm
    alias = "sammi_measure"

    def mci(command, want_text=False):
        buf = ctypes.create_unicode_buffer(256)
        err = winmm.mciSendStringW(command, buf, 255, 0)
        if err:
            msg = ctypes.create_unicode_buffer(256)
            winmm.mciGetErrorStringW(err, msg, 255)
            raise RuntimeError(f"player error: {msg.value or err}")
        return buf.value

    fd, path = tempfile.mkstemp(suffix=".mp3", prefix="sammi_measure_")
    os.close(fd)
    try:
        with open(path, "wb") as f:
            f.write(mp3_bytes)
        t0 = time.perf_counter()
        mci(f'open "{path}" type mpegvideo alias {alias}')
        open_s = time.perf_counter() - t0
        length_s = None
        try:
            try:
                length_s = int(mci(f"status {alias} length")) / 1000.0
            except Exception:  # noqa: BLE001
                length_s = None
            if play:
                mci(f"play {alias} wait")
        finally:
            winmm.mciSendStringW(f"close {alias}", None, 0, 0)
        return open_s, length_s
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# One full run for one question
# ---------------------------------------------------------------------------

def run_one(question, brain_factory, voice_name, clean, fix, play, log=print):
    """Measure everything for one question. Returns a dict of numbers (None = step failed)."""
    r = {k: None for k in (
        "gemini_full", "gemini_first_token", "gemini_first_sentence", "gemini_stream_total",
        "tts_first_audio", "tts_all", "player_open", "audio_length",
        "now_first_sound", "chunked_first_sound")}
    r["question"] = question
    r["errors"] = []

    # B) the way it works now
    answer = None
    log("    1/5 Gemini full answer ...")
    try:
        r["gemini_full"], answer = measure_gemini_now(brain_factory, question)
        log(f"        done: {r['gemini_full']:.2f} s")
    except Exception as e:  # noqa: BLE001
        r["errors"].append(f"gemini (now): {e}")

    # C) streaming
    first_sent_text = None
    log("    2/5 Gemini streaming ...")
    try:
        (r["gemini_first_token"], r["gemini_first_sentence"],
         r["gemini_stream_total"], first_sent_text) = measure_gemini_stream(brain_factory, question)
    except Exception as e:  # noqa: BLE001
        r["errors"].append(f"gemini (stream): {e}")

    # D) voice for the full answer (exactly the text SAMMI would speak)
    mp3 = None
    log("    3/5 edge-tts voice file ...")
    if answer:
        spoken = fix(clean(answer))
        if spoken:
            try:
                r["tts_first_audio"], r["tts_all"], mp3 = measure_tts(spoken, voice_name)
            except Exception as e:  # noqa: BLE001
                r["errors"].append(f"edge-tts: {e}")

    # E) player
    log("    4/5 player ...")
    if mp3:
        try:
            r["player_open"], r["audio_length"] = measure_player(mp3, play)
        except Exception as e:  # noqa: BLE001
            r["errors"].append(f"player: {e}")

    # F) now = full answer + full voice file + player open
    if None not in (r["gemini_full"], r["tts_all"]):
        r["now_first_sound"] = r["gemini_full"] + r["tts_all"] + (r["player_open"] or 0.0)

    # G) chunked estimate: first sentence ready + voice of only that sentence + player open
    log("    5/5 edge-tts first sentence ...")
    if first_sent_text and r["gemini_first_sentence"] is not None:
        sent = fix(clean(first_sent_text))
        if sent:
            try:
                _first, sent_all, _mp3 = measure_tts(sent, voice_name)
                r["chunked_first_sound"] = r["gemini_first_sentence"] + sent_all + (r["player_open"] or 0.0)
            except Exception as e:  # noqa: BLE001
                r["errors"].append(f"edge-tts (first sentence): {e}")
    return r


COLUMNS = [
    ("gemini_full", "gem full"),
    ("gemini_first_token", "gem 1st tok"),
    ("gemini_first_sentence", "gem 1st sent"),
    ("tts_first_audio", "tts 1st"),
    ("tts_all", "tts all"),
    ("player_open", "play open"),
    ("audio_length", "audio len"),
    ("now_first_sound", "NOW"),
    ("chunked_first_sound", "CHUNKED~"),
]


def print_table(results, out=print):
    head = f"{'#':>2} " + " ".join(f"{label:>12}" for _k, label in COLUMNS)
    out(head)
    out("-" * len(head))
    for i, r in enumerate(results, start=1):
        out(f"{i:>2} " + " ".join(f"{fmt(r.get(k)):>12}" for k, _l in COLUMNS))
    out("-" * len(head))
    meds = {k: median([r.get(k) for r in results]) for k, _l in COLUMNS}
    out(f"{'med':>2} " + " ".join(f"{fmt(meds[k]):>12}" for k, _l in COLUMNS))
    return meds


def print_verdict(meds, out=print):
    out("")
    now, chunked = meds.get("now_first_sound"), meds.get("chunked_first_sound")
    if now is not None:
        out(f"Median wait before the first sound (NOW): {now:.2f} s")
    if chunked is not None:
        out(f"Median wait if the first sentence is spoken early (ESTIMATE): {chunked:.2f} s")
    if now is not None and chunked is not None:
        gain = now - chunked
        out(f"Possible saving: {gain:.2f} s  ({100 * gain / now:.0f}% of the wait)")
        out("(CHUNKED is an estimate. It is NOT built yet. Decide after looking at these numbers.)")
    parts = {
        "Gemini full answer": meds.get("gemini_full"),
        "edge-tts voice file": meds.get("tts_all"),
        "player open": meds.get("player_open"),
    }
    big = biggest_part(parts)
    if big:
        out(f"Biggest part of the current wait: {big[0]} ({big[1]:.2f} s)")


def main():
    parser = argparse.ArgumentParser(description="Measure SAMMI's voice delay (changes nothing).")
    parser.add_argument("--rounds", type=int, default=2, help="how many times to go through the questions (default 2)")
    parser.add_argument("--no-play", action="store_true", help="do not play the audio")
    parser.add_argument("--ask", action="append", help="your own question (can be used more than once)")
    args = parser.parse_args()

    import voice
    from brain import Brain, BrainError

    questions = args.ask or DEFAULT_QUESTIONS
    voice_name = voice.get_voice()
    print(f"Model: {os.getenv('GEMINI_MODEL', 'gemini-3.5-flash')}   Voice: {voice_name}   "
          f"Questions: {len(questions)}   Rounds: {args.rounds}   Play sound: {not args.no_play}\n")

    def brain_factory():
        return Brain()  # no saved notes: the test must not depend on /remember

    try:
        brain_factory()
    except BrainError as e:
        print(f"[setup error] {e}")
        return

    net = measure_network()
    print("Network (plain connection time):")
    for label in ("google", "microsoft_voice"):
        val = net.get(label)
        print(f"  {label:<16} {'FAILED: ' + net[label + '_error'] if val is None else f'{val * 1000:.0f} ms'}")
    print()

    results = []
    total = len(questions) * args.rounds
    n = 0
    for _round in range(args.rounds):
        for q in questions:
            n += 1
            print(f"[{n}/{total}] {q}")
            t_run = time.perf_counter()
            r = run_one(q, brain_factory, voice_name, voice.clean_for_speech,
                        voice.fix_pronunciation, play=not args.no_play)
            print(f"    this question took {time.perf_counter() - t_run:.1f} s in total")
            for err in r["errors"]:
                print(f"    ! {err}")
            results.append(r)
    print()
    meds = print_table(results)
    print_verdict(meds)
    print("\nColumns: gem = Gemini, tts = edge-tts, 1st = first piece, NOW = how SAMMI works today,")
    print("CHUNKED~ = estimate for speaking the first sentence early. All times are seconds.")


if __name__ == "__main__":
    main()
