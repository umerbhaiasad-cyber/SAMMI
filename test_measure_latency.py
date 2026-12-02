"""
test_measure_latency.py -- tests for the LOGIC of measure_latency.py.
No internet, no Gemini, no sound. Run:  python test_measure_latency.py
(The real timing needs the laptop: run measure_latency.py for that.)
"""

import measure_latency as ml

passed = 0
failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}")


# --- first_sentence ---
check("first_sentence: simple", ml.first_sentence("Hello there. How are you?") == "Hello there.")
check("first_sentence: no end yet", ml.first_sentence("Hello there and") is None)
check("first_sentence: question mark", ml.first_sentence("Really? Yes.") == "Really?")
check("first_sentence: end of text counts", ml.first_sentence("All done.") == "All done.")
check("first_sentence: dot inside number is not an end", ml.first_sentence("It is 3.5 times faster") is None)
check("first_sentence: empty", ml.first_sentence("") is None)
check("first_sentence: leading space trimmed", ml.first_sentence("  Hi. Next") == "Hi.")

# --- median / fmt / biggest_part ---
check("median ignores None", ml.median([1.0, None, 3.0]) == 2.0)
check("median all None", ml.median([None, None]) is None)
check("median empty", ml.median([]) is None)
check("fmt None", ml.fmt(None).strip() == "--")
check("fmt number", ml.fmt(1.234).strip() == "1.23")
check("biggest_part picks max", ml.biggest_part({"a": 1.0, "b": 2.5, "c": None}) == ("b", 2.5))
check("biggest_part all None", ml.biggest_part({"a": None}) is None)

# --- run_one with fake measuring steps ---
ml.measure_gemini_now = lambda f, q: (2.0, "Hello Umer. This is SAMMI. Bye.")
ml.measure_gemini_stream = lambda f, q: (0.5, 0.8, 2.1, "Hello Umer.")


def fake_tts(text, voice_name):
    # longer text takes longer: 0.1 s per character / 10
    return 0.2, 0.1 * len(text) / 10, b"x" * 10


ml.measure_tts = fake_tts
ml.measure_player = lambda mp3, play: (0.05, 4.0)

r = ml.run_one("hi", lambda: None, "v", lambda t: t, lambda t: t.replace("Umer", "Omer"), play=False)
check("run_one: no errors", r["errors"] == [])
check("run_one: gemini_full", r["gemini_full"] == 2.0)
check("run_one: first token", r["gemini_first_token"] == 0.5)
check("run_one: now = gemini + tts all + player open",
      abs(r["now_first_sound"] - (2.0 + 0.1 * len("Hello Omer. This is SAMMI. Bye.") / 10 + 0.05)) < 1e-9)
check("run_one: chunked = first sentence + tts(sentence) + player open",
      abs(r["chunked_first_sound"] - (0.8 + 0.1 * len("Hello Omer.") / 10 + 0.05)) < 1e-9)
check("run_one: chunked is faster than now", r["chunked_first_sound"] < r["now_first_sound"])
check("run_one: audio length kept", r["audio_length"] == 4.0)

# --- a failing step does not stop the others ---
def boom(*a, **k):
    raise RuntimeError("503 busy")


ml.measure_gemini_stream = boom
r2 = ml.run_one("hi", lambda: None, "v", lambda t: t, lambda t: t, play=False)
check("failure: error is recorded", any("stream" in e and "503" in e for e in r2["errors"]))
check("failure: other steps still measured", r2["gemini_full"] == 2.0 and r2["tts_all"] is not None)
check("failure: chunked stays None", r2["chunked_first_sound"] is None)

ml.measure_gemini_now = boom
r3 = ml.run_one("hi", lambda: None, "v", lambda t: t, lambda t: t, play=False)
check("failure (gemini now): no tts, no crash", r3["tts_all"] is None and r3["now_first_sound"] is None)

# --- table + verdict print without crashing, even with missing numbers ---
lines = []
meds = ml.print_table([r, r2, r3], out=lines.append)
ml.print_verdict(meds, out=lines.append)
check("table prints", len(lines) > 5)
check("table has '--' for failed steps", any("--" in ln for ln in lines))

print(f"\n{passed} passed, {failed} failed")
if failed:
    raise SystemExit(1)
print("All measure_latency logic tests passed.")
