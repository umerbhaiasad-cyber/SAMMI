"""
test_voice.py -- tests voice.py. Three parts:

Part 1 (runs anywhere): tests of clean_for_speech and fix_pronunciation. Speaks nothing.
Part 2 (Windows only, needs internet): 4 female English voices say the same sentence, one by one.
  Listen, pick the one you like, then write in .env:  SAMMI_VOICE=<name>
Part 3 (Windows only, needs the key in .env): the real path. Gemini answers a message in
  English, and the default voice speaks it.

How to run (part 1 only, safe default): python test_voice.py
Parts 2 and 3 (plays sound, uses the online voice and Gemini; explicit opt-in): python test_voice.py --live-audio
(--no-audio is still accepted and changes nothing.)
"""

import sys

import voice

# (input, expected) -- expected "" means: nothing should be left to speak
CLEAN_CASES = [
    ("Hello bro, how are you?", "Hello bro, how are you?"),
    ("Okay **bro** that is fine", "Okay bro that is fine"),
    ("So good 😂🔥 man", "So good man"),
    ("Look at https://example.com/abc here", "Look at here"),
    ("# Heading\n- one\n- two", "Heading - one - two"),
    ("   ", ""),
    ("😂😂", ""),
]

# (input, expected) -- names fixed for pronunciation
PRONOUNCE_CASES = [
    ("Hey Umer, I am SAMMI.", "Hey Omer, I am Sammy."),
    ("umer, sammi here", "Omer, Sammy here"),
    ("Cucumber is not a name", "Cucumber is not a name"),  # only whole words change
]

# The same sentence in each voice ("Umer" is written "Omer" so the voice says it right)
SAMPLE = "Hey Omer, I'm Sammy. What's the plan for today?"

# Female English voices to listen to
VOICES = [
    "en-GB-SoniaNeural",  # default
    "en-US-AriaNeural",
    "en-US-JennyNeural",
    "en-IN-NeerjaNeural",
]


def _run_cases(cases, func, width) -> int:
    failed = 0
    for text, expected in cases:
        got = func(text)
        ok = got == expected
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {text!r:{width}} -> {got!r}  (expected: {expected!r})")
    return failed


def test_text() -> int:
    failed = _run_cases(CLEAN_CASES, voice.clean_for_speech, 40)
    failed += _run_cases(PRONOUNCE_CASES, voice.fix_pronunciation, 40)

    # long text: must be shorter than MAX_CHARS and end at a sentence
    long_text = "This is one sentence. " * 100
    got = voice.clean_for_speech(long_text)
    ok = 0 < len(got) <= voice.MAX_CHARS and got.endswith(".")
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  long text was cut ({len(got)} chars, max {voice.MAX_CHARS})")
    return failed


def test_audio() -> None:
    import os

    if sys.platform != "win32":
        print("\nThe audio test only runs on Windows. Skipping parts 2 and 3.")
        return
    print("\nNow listen. The voice name is printed before each voice.\n")
    for name in VOICES:
        print(f"--> {name}")
        os.environ["SAMMI_VOICE"] = name
        try:
            voice.speak(SAMPLE)
            print("    (spoken)")
        except voice.VoiceError as e:
            print(f"    [error] {e}")

    # The real path: Gemini answers in English -> voice speaks it (needs the key in .env)
    print("\n--> Real path: Gemini answers, then your default voice speaks the answer")
    os.environ.pop("SAMMI_VOICE", None)
    from dotenv import load_dotenv

    load_dotenv(override=True)  # take the voice/language from .env again
    print(f"    voice: {voice.get_voice()}")
    try:
        from brain import Brain

        answer = Brain().reply("Say hi to me in one short sentence and use my name.")
        print(f"    Gemini said: {answer}")
        voice.speak(voice.fix_pronunciation(answer))
        print("    (spoken)")
    except Exception as e:
        print(f"    [error] {e}")
    print("\nTo change the voice, write in .env:  SAMMI_VOICE=<name>")


def main():
    failed = test_text()
    print()
    print("All text tests passed." if failed == 0 else f"{failed} tests failed.")
    # AUDIO SAFETY (remediation 2026-11-14): parts 2-3 play sound and call Gemini + the online voice; opt-in only.
    if "--live-audio" in sys.argv:
        test_audio()
    else:
        print("Live audio test not run (safe default). Use --live-audio to play voices and ask Gemini.")
    return 1 if failed else 0  # final review 2026-11-14: a failure must give a non-zero exit code


if __name__ == "__main__":
    raise SystemExit(main())
