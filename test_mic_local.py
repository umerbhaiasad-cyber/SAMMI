"""
test_mic_local.py -- final security remediation 2026-11-15 (D-11): /mic is transcribed LOCALLY (Vosk); no audio is
ever sent to Gemini and there is no cloud fallback.
Run: python test_mic_local.py
Safe: no microphone (record_pcm is replaced), no Vosk model is loaded (load_model / transcribe_pcm are replaced),
no network, no Gemini. Synthetic audio bytes only.
"""

import ast
import sys
from pathlib import Path
from unittest import mock

import brain
import mic
import vosk_confirmation

HERE = Path(__file__).resolve().parent
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


class NoCloudBrain:
    """Any use of the cloud transcription path is a test failure."""
    calls = 0

    def transcribe(self, _wav):
        NoCloudBrain.calls += 1
        raise AssertionError("cloud transcription must never be used")


ONE_SECOND = b"\x01\x00" * mic.SAMPLE_RATE  # synthetic 16-bit samples, 1 s
EVENTS = []


def run_listen(transcript="slash memories", pcm=ONE_SECOND, load_error=None, transcribe_error=None, allowed=True):
    EVENTS.clear()
    NoCloudBrain.calls = 0

    def fake_load():
        EVENTS.append("load")
        if load_error:
            raise load_error
        return object()

    def fake_record(max_seconds=mic.MAX_SECONDS):
        EVENTS.append("record")
        return pcm

    def fake_transcribe(data, model=None):
        EVENTS.append(("transcribe", len(data)))
        if transcribe_error:
            raise transcribe_error
        return transcript

    def gate():
        EVENTS.append("gate")
        if not allowed:
            raise mic.MicError(mic.MSG_LIVE_OFF)

    with mock.patch.object(mic, "_check_live_allowed", gate), mock.patch.object(mic, "record_pcm", fake_record), \
            mock.patch.object(vosk_confirmation, "load_model", fake_load), \
            mock.patch.object(vosk_confirmation, "transcribe_pcm", fake_transcribe):
        try:
            return mic.listen(NoCloudBrain()), None
        except mic.MicError as e:
            return None, str(e)
        except Exception as e:  # noqa: BLE001  e.g. a cloud fallback reaching NoCloudBrain: reported as a FAIL, not a crash
            return None, f"UNEXPECTED {type(e).__name__}: {e}"


print("\n== A. voice_to_command (Vosk writes words, never symbols)")
cases = [
    ("slash forget two", "/forget 2"), ("slash forget all", "/forget all"), ("forward slash memories", "/memories"),
    ("slash untrust one", "/untrust 1"), ("slash voice three", "/voice 3"), ("Slash Memories", "/memories"),
    ("slash remember i have two exams", "/remember i have two exams"),  # note text: numbers are NOT rewritten
    ("slash privacy history six", "/privacy history six"), ("open chrome", "open chrome"),
    ("what is two plus two", "what is two plus two"), ("slash", "slash"), ("", ""),
    ("slash forget twenty one", "/forget twenty one"),
    # measured with the real model on synthetic speech: "slash forget two" came out as "slash forget to"
    ("slash forget to", "/forget 2"), ("slash untrust won", "/untrust 1"), ("slash voice for", "/voice 4"),
    ("i want to go for a walk", "i want to go for a walk"),  # ordinary chat: homophones untouched
]
for spoken, want in cases:
    got = mic.voice_to_command(spoken)
    check(f"{spoken!r} -> {want!r}", got == want, got)

print("\n== B. mic.listen is local: Vosk only, never brain.transcribe")
out, err = run_listen("slash memories")
check("a spoken 'slash memories' comes back as '/memories'", out == "/memories" and err is None, (out, err))
check("order: app gate, model check BEFORE recording, then record, then local transcription",
      EVENTS == ["gate", "load", "record", ("transcribe", len(ONE_SECOND))], EVENTS)
check("brain.transcribe (Gemini) was NEVER called", NoCloudBrain.calls == 0)
out, err = run_listen("hello sammi how are you")
check("ordinary speech comes back unchanged (main then sends only this TEXT to the chat)", out == "hello sammi how are you")
with mock.patch.object(mic, "_check_live_allowed", lambda: None), mock.patch.object(mic, "record_pcm", lambda max_seconds=30: ONE_SECOND), \
        mock.patch.object(vosk_confirmation, "load_model", lambda: object()), \
        mock.patch.object(vosk_confirmation, "transcribe_pcm", lambda d, model=None: "hi"):
    check("listen() works with no brain at all (the brain is never needed)", mic.listen() == "hi")

print("\n== C. failure paths fail closed (never a cloud fallback)")
out, err = run_listen(load_error=vosk_confirmation.VoskConfirmationError("model missing"))
check("Vosk/model unavailable -> fixed MicError, NOTHING recorded, nothing sent",
      err == mic.MSG_LOCAL_UNAVAILABLE and "record" not in EVENTS and NoCloudBrain.calls == 0, (err, EVENTS))
out, err = run_listen(transcribe_error=vosk_confirmation.VoskConfirmationError("recognizer failed"))
check("local transcription failure -> fixed MicError, no cloud call",
      err == mic.MSG_LOCAL_FAILED and NoCloudBrain.calls == 0, (err, EVENTS))
out, err = run_listen(pcm=b"\x01\x00" * 100)
check("very short recording -> '' and the recognizer is not even run",
      out == "" and not any(isinstance(e, tuple) for e in EVENTS), (out, EVENTS))
out, err = run_listen(transcript="")
check("silence / unclear speech (empty transcript) -> ''", out == "" and err is None, (out, err))
out, err = run_listen(allowed=False)
check("live audio not allowed -> refused BEFORE the model is loaded or anything is recorded",
      err == mic.MSG_LIVE_OFF and EVENTS == ["gate"], (err, EVENTS))

print("\n== D. the cloud audio path is gone")
b = brain.Brain.__new__(brain.Brain)
b._client = None
try:
    b.transcribe(b"RIFF....")
    check("Brain.transcribe refuses", False)
except brain.BrainError as e:
    check("Brain.transcribe refuses with the fixed text and never creates a client",
          str(e) == brain.TRANSCRIBE_DISABLED and b._client is None, str(e))


def transcribe_calls(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [n.lineno for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "transcribe"]


for name in ("mic.py", "main.py", "vosk_confirmation.py"):
    found = transcribe_calls(HERE / name)
    check(f"{name} contains no call to any .transcribe(...) (no route to cloud transcription)", found == [], found)
src = (HERE / "mic.py").read_text(encoding="utf-8")
check("mic.py no longer builds a WAV for upload inside listen()", "pcm_to_wav(pcm)" not in src)

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} local mic tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
