"""
compare_voice.py -- Milestone 2, A/B test. It does NOT use Gemini (so the daily Gemini limit
does not matter). It uses only edge-tts + the Windows player, like SAMMI does.

The same text is spoken two ways, one after the other:
  OLD = voice.speak() way : make the whole mp3 first, then play it
  NEW = voice_fast        : speak in sentence chunks, play piece 1 as soon as it is ready

Shown for each: seconds until you HEAR the first sound, and (NEW) how long it waited for the
next piece. LISTEN while it runs: in NEW, are there pauses between sentences?

Run:  python compare_voice.py            (medium text + long text, about 2 minutes, with sound)
      python compare_voice.py --quick    (only the medium text, about 40 seconds)
      python compare_voice.py --rounds 2 (repeat, because edge-tts timing jumps around)
Windows only (it plays sound). Needs internet.
"""

import argparse
import os
import tempfile
import time

TEXTS = {
    "medium (3 sentences)": (
        "A firewall is a security system that watches the traffic going in and out of a network. "
        "It blocks anything that breaks the rules you set. "
        "Think of it as a guard at the gate who checks every visitor before letting them in."
    ),
    "long (about 500 characters)": (
        "Here are four tips to stay focused while editing a video. "
        "First, plan your edit before you open the timeline, so you know the story you want to tell. "
        "Second, work in short blocks of twenty five minutes, then take a real break away from the screen. "
        "Third, close every tab and notification that is not part of the project, because small interruptions add up quickly. "
        "Fourth, name your clips and bins clearly, so you never waste time hunting for a shot."
    ),
}


def format_summary(rows):
    """rows: list of (text_name, old_first, new_first, new_waits). Returns lines to print."""
    lines = []
    for name, old_first, new_first, waits in rows:
        saved = old_first - new_first
        pct = 100 * saved / old_first if old_first else 0
        lines.append(f"{name}")
        lines.append(f"   OLD first sound after {old_first:5.2f} s")
        lines.append(f"   NEW first sound after {new_first:5.2f} s   (saved {saved:.2f} s, {pct:.0f}%)")
        total_wait = sum(waits)
        verdict = "no audible pause expected" if total_wait < 0.3 else "you may hear pauses between sentences"
        lines.append(f"   NEW waited between pieces: {total_wait:.2f} s in total -> {verdict}")
    return lines


def run_old(text):
    """What voice.speak() does, written out here only so we can read the clock before playing."""
    import voice

    spoken = voice.clean_for_speech(text)
    fd, path = tempfile.mkstemp(suffix=".mp3", prefix="sammi_cmp_")
    os.close(fd)
    try:
        t0 = time.perf_counter()
        voice._synthesize(spoken, voice.get_voice(), path)
        first = time.perf_counter() - t0
        voice._play_mp3(path)
        return first
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def main():
    parser = argparse.ArgumentParser(description="OLD vs NEW speaking (no Gemini).")
    parser.add_argument("--quick", action="store_true", help="only the medium text")
    parser.add_argument("--rounds", type=int, default=1, help="repeat everything (default 1)")
    args = parser.parse_args()

    import voice
    import voice_fast

    items = list(TEXTS.items())[:1] if args.quick else list(TEXTS.items())
    print(f"Voice: {voice.get_voice()}   Listen for pauses between sentences in NEW.\n")
    rows = []
    for _ in range(args.rounds):
        for name, text in items:
            print(f"--- {name}: OLD (whole mp3 first) ...")
            try:
                old_first = run_old(text)
            except Exception as e:  # noqa: BLE001
                print(f"    ! OLD failed: {e}")
                continue
            time.sleep(1.0)
            print(f"--- {name}: NEW (sentence chunks) ...")
            try:
                st = voice_fast.speak_chunked(text)
            except Exception as e:  # noqa: BLE001
                print(f"    ! NEW failed: {e}")
                continue
            print(f"    pieces: {st['chunks']}")
            rows.append((name, old_first, st["first_sound"], st["waits"]))
            time.sleep(1.0)
    print("\n=== RESULT (seconds until the first sound) ===")
    for line in format_summary(rows):
        print(line)
    print("\nNow tell me honestly: in NEW, did you hear pauses or glitches between sentences?")


if __name__ == "__main__":
    main()
