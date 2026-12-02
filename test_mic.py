"""
test_mic.py -- tests mic.py. Two parts:

Part 1 (runs anywhere): checks that raw audio is packed into a correct WAV file.
Part 2 (Windows only, needs a microphone and the local Vosk model): you speak, SAMMI records,
  the LOCAL Vosk model turns it into text, and the text is printed. Nothing is opened, executed or sent.

How to run (part 1 only, safe default): python test_mic.py
Live microphone (part 2, explicit opt-in, needs an interactive console): python test_mic.py --live-audio
(--no-audio is still accepted and changes nothing: the microphone is never used without --live-audio.)
AUDIO SAFETY (remediation 2026-11-14): part 2 uses the microphone; it runs only when you ask for it.
Final security remediation 2026-11-15: the recording is transcribed locally and never sent to Gemini.
"""

import io
import sys
import wave

import mic


def test_wav() -> int:
    failed = 0
    pcm = b"\x01\x00\x02\x00\x03\x00" * 8000  # 24000 samples = 1.5 seconds at 16 kHz
    data = mic.pcm_to_wav(pcm)
    with wave.open(io.BytesIO(data), "rb") as w:
        checks = [
            ("channels = 1", w.getnchannels() == 1),
            ("16-bit samples", w.getsampwidth() == 2),
            ("16000 Hz", w.getframerate() == 16000),
            ("same audio comes back", w.readframes(w.getnframes()) == pcm),
        ]
    for name, ok in checks:
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  WAV: {name}")
    ok = data[:4] == b"RIFF"
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  WAV: starts with RIFF header")
    return failed


def test_audio() -> None:
    if sys.platform != "win32":
        print("\nThe microphone test only runs on Windows. Skipping part 2.")
        return
    print("\nNow speak English (local recognition), for example: 'open chrome' or 'slash memories'.")
    try:
        text = mic.listen()  # local Vosk only: no brain, no network
        print(f"\nSAMMI heard: {text!r}" if text else "\nSAMMI heard nothing (too short or silent).")
    except Exception as e:
        print(f"\n[error] {e}")


def live_audio_requested(argv=None, stdin=None):
    """True only with --live-audio AND an interactive console."""
    argv = sys.argv if argv is None else argv
    stdin = sys.stdin if stdin is None else stdin
    try:
        interactive = bool(stdin) and stdin.isatty()
    except Exception:  # noqa: BLE001
        interactive = False
    return "--live-audio" in argv and interactive


def main():
    failed = test_wav()
    print()
    print("All WAV tests passed." if failed == 0 else f"{failed} tests failed.")
    if live_audio_requested():
        mic.allow_live_audio()  # explicit opt-in for this run only
        test_audio()
    else:
        print("Live microphone test not run (safe default). Use --live-audio in an interactive console to run it.")
    return 1 if failed else 0  # final review 2026-11-14: a failure must give a non-zero exit code


if __name__ == "__main__":
    raise SystemExit(main())
