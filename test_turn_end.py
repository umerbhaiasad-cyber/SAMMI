"""
test_turn_end.py -- 2026-11-26 smart end-of-turn (turn_end.py + its hooks in wake.py).
Run: python test_turn_end.py
Safe: no microphone, no model, no network. The real sherpa_onnx and sounddevice are BLOCKED in this process; the VAD,
the audio stream, the clock and the transcriber are fakes. Temp folders only.
"""

import array
import contextlib
import hashlib
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock


class _Blocker:
    BLOCKED = {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice"}

    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in self.BLOCKED:
            raise ImportError(f"blocked in tests: {name}")
        return None


sys.meta_path.insert(0, _Blocker())
import turn_end  # noqa: E402
import wake  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def pcm(value, n=wake.CHUNK_SAMPLES):
    return array.array("h", [value] * n).tobytes()


QUIET = pcm(20)
SPEECH = pcm(3000)
NOISE = pcm(900)      # loud enough for the RMS rule, but the VAD hears no voice in it (a fan)
WAKE = pcm(1234)

fake_mic = types.ModuleType("mic")
fake_mic.voice_to_command = lambda t: t
fake_mic.live_audio_allowed = lambda: True
sys.modules["mic"] = fake_mic


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeDetector:
    def load(self):
        pass

    def new_stream(self):
        return object()

    def feed(self, stream, chunk):
        return chunk == WAKE


class FakeVad:
    """Hears a voice only in SPEECH chunks."""

    def __init__(self, error=None):
        self.error, self.resets, self.fed = error, 0, 0

    def reset(self):
        self.resets += 1

    def speech(self, chunk):
        self.fed += 1
        if self.error:
            raise self.error
        return chunk == SPEECH


class Audio:
    def __init__(self, clock, scripts):
        self.clock, self.scripts = clock, [list(s) for s in scripts]
        self.opened = 0
        self.queue = None

    @contextlib.contextmanager
    def factory(self, queue):
        idx = self.opened
        self.opened += 1
        self.queue, self.script = queue, (self.scripts[idx] if idx < len(self.scripts) else [])
        try:
            yield object()
        finally:
            self.queue = None
            queue.clear()

    def sleep(self, dt):
        self.clock.t += 0.1
        if self.queue is not None and self.script:
            chunk = self.script.pop(0)
            if chunk is not None:
                self.queue.push(chunk)


def run(command, text="open youtube", vad="fake", words=None, follow_up=False, after_wake=None, tail=40,
        during=None):
    """One listen(): wake stream [QUIET x12, WAKE], then a command stream `command` + `tail` quiet chunks (one-breath:
    the command follows WAKE in the same stream). during(queue, n): runs inside the n-th transcription (audio that
    arrives while the text is being made)."""
    clock = Clock()
    if after_wake is not None:
        scripts = [[QUIET] * 12 + [WAKE] + command + [QUIET] * tail]
    else:
        scripts = ([] if follow_up else [[QUIET] * 12 + [WAKE]]) + [command + [QUIET] * tail]
    audio = Audio(clock, scripts)
    calls = []

    def tr(p):
        calls.append(len(p) // (2 * wake.CHUNK_SAMPLES))
        if during is not None:
            during(audio.queue, len(calls))
        if isinstance(words, Exception):
            raise words
        return words(len(calls)) if callable(words) else text

    detector = FakeVad() if vad == "fake" else vad
    with mock.patch.object(wake, "turn_detector", detector):
        out = wake.listen(FakeDetector(), stream_factory=audio.factory, keypressed=lambda: False, clock=clock,
                          sleep=audio.sleep, gate=wake.SpeechGate(clock=clock), transcribe=tr, out=lambda *_: None,
                          check_ready=lambda: None, quiet_no_command=False, follow_up=follow_up,
                          transcribe_after_wake=after_wake)
    return types.SimpleNamespace(out=out, calls=calls, clock=clock, vad=detector)


SAY = [SPEECH] * 6  # 0.6 s of a short command

print("\n== A. looks_finished (pure)")
for t in ("open youtube", "what time is it", "take a screenshot", "open chrome please", "tell me a joke",
          "What's the volume?"):
    check(f"finished: {t!r}", turn_end.looks_finished(t) == turn_end.FINISHED)
for t in ("open the", "set the volume to", "search for", "open chrome and", "my name is", "um", "open",
          "remind me to,", "write an email to my boss about my leave", "send it", "email Ali"):
    check(f"unfinished: {t!r}", turn_end.looks_finished(t) == turn_end.UNFINISHED)
for t in ("", "   ", None, "...", "?!"):
    check(f"unknown: {t!r}", turn_end.looks_finished(t) == turn_end.UNKNOWN)

print("\n== B. settings")
check("early end after 0.45 s of VAD quiet; unfinished sentences get 1.8 s; old rule 1.0 s unchanged",
      turn_end.EARLY_END_SILENCE == 0.45 and turn_end.UNFINISHED_END_SILENCE == 1.8 and wake.COMMAND_END_SILENCE == 1.0)
check("the VAD model is pinned by SHA-256 and lives in Downloads\\SAMMI_VAD",
      len(turn_end.VAD_SHA256) == 64 and turn_end.VAD_DIR.name == "SAMMI_VAD" and turn_end.VAD_FILE == "silero_vad.onnx")
with mock.patch.dict(os.environ, {"SAMMI_SMART_TURN": "off"}):
    check("SAMMI_SMART_TURN=off -> disabled, default_detector() is None",
          not turn_end.enabled() and turn_end.default_detector() is None)
with mock.patch.dict(os.environ, {"SAMMI_SMART_TURN": "on"}):
    check("enabled by default", turn_end.enabled())
check("wake.turn_detector is None at import (tests and tools keep the fixed rule)", wake.turn_detector is None)

print("\n== C. SpeechDetector (model check, fake engine)")
with tempfile.TemporaryDirectory() as d:
    det = turn_end.SpeechDetector(model_dir=d, engine_module=types.SimpleNamespace())
    try:
        det.load()
        check("missing model -> TurnEndError", False)
    except turn_end.TurnEndError:
        check("missing model -> TurnEndError", True)
    Path(d, turn_end.VAD_FILE).write_bytes(b"not the model")
    try:
        turn_end.SpeechDetector(model_dir=d, engine_module=types.SimpleNamespace()).load()
        check("changed model (hash mismatch) -> TurnEndError", False)
    except turn_end.TurnEndError:
        check("changed model (hash mismatch) -> TurnEndError", True)
    digest = hashlib.sha256(b"not the model").hexdigest().upper()

    class _Cfg:
        def __init__(self):
            self.silero_vad = types.SimpleNamespace()

    class _Vad:
        def __init__(self, cfg, buffer_size_in_seconds):
            self.cfg, self.got, self.queue = cfg, [], []

        def accept_waveform(self, samples):
            self.got.append(samples)
            self.queue.append(1)

        def is_speech_detected(self):
            return max(self.got[-1]) > 0.05

        def empty(self):
            return not self.queue

        def pop(self):
            self.queue.pop()

        def reset(self):
            self.got.clear()

    engine = types.SimpleNamespace(VadModelConfig=_Cfg, VoiceActivityDetector=_Vad)
    try:
        turn_end.SpeechDetector(model_dir=d, engine_module=engine).load()  # a WORKING engine: only the hash can refuse
        check("changed model with a working engine -> still refused by the SHA-256 check", False)
    except turn_end.TurnEndError:
        check("changed model with a working engine -> still refused by the SHA-256 check", True)
    det = turn_end.SpeechDetector(model_dir=d, engine_module=engine, expected=digest)
    vad = det.load()
    check("hash ok -> loaded with the pinned settings (16 kHz, window 512, 1 thread, cpu)",
          det.loaded() and vad.cfg.sample_rate == 16000 and vad.cfg.silero_vad.window_size == 512
          and vad.cfg.num_threads == 1 and vad.cfg.provider == "cpu")
    check("speech() is True for loud audio, False for quiet; segments are dropped at once",
          det.speech(SPEECH) and not det.speech(QUIET) and vad.empty())
    vad.accept_waveform = lambda s: (_ for _ in ()).throw(RuntimeError("native"))
    try:
        det.speech(SPEECH)
        check("engine error -> TurnEndError", False)
    except turn_end.TurnEndError:
        check("engine error -> TurnEndError", True)

print("\n== D. listen(): finished short command ends early and is transcribed once")
old = run(SAY, vad=None)
new = run(SAY)
check("old rule (no VAD) still works", old.out.kind == wake.COMMAND and old.out.text == "open youtube", old.out)
check("smart end: same command text", new.out.kind == wake.COMMAND and new.out.text == "open youtube", new.out)
check("smart end: the early text is made from the recording + 0.5 s of quiet padding (still less than the old audio)",
      new.calls and old.calls and new.calls[-1] <= old.calls[-1] and turn_end.QUIET_PAD_CHUNKS == 5,
      (new.calls, old.calls))
check("smart end: only ONE transcription (the early text is reused, no second pass)", len(new.calls) == 1, new.calls)
check("old rule: one transcription of the full audio", len(old.calls) == 1, old.calls)
check("smart end saves at least 0.5 s of waiting", old.clock.t - new.clock.t >= 0.5, (old.clock.t, new.clock.t))
check("the VAD state is reset for the recording", new.vad.resets >= 1)

print("\n== E. unfinished words -> keep listening, longer pause allowed")
r = run(SAY + [QUIET] * 14 + SAY, words=lambda n: "open the" if n == 1 else "open the downloads folder")
check("a 1.4 s thinking pause after 'open the' does NOT end the command (old rule would cut at 1.0 s)",
      r.out.kind == wake.COMMAND and r.out.text == "open the downloads folder", (r.out, r.calls))
check("...the final text comes from the FULL recording (both parts)", bool(r.calls) and r.calls[-1] >= 6 + 14 + 6, r.calls)
o = run(SAY + [QUIET] * 14 + SAY, vad=None, words=lambda n: "open the")
check("(control) the old rule cuts the same speech at the pause", bool(o.calls) and o.calls[-1] < 6 + 14 + 6, o.calls)
r = run(SAY, words=lambda n: "write an email to my boss about my leave")
check("dictation ('write an email ...') never ends early: waits the long pause, then one more full transcription",
      len(r.calls) == 2 and r.out.text.startswith("write an email"), r.calls)

print("\n== F. speech starts again during/after the check -> no early end")
def talk_on(queue, n):  # Umer goes on talking while the first check is being made
    if n == 1:
        for _ in range(4):
            queue.push(SPEECH)


r = run(SAY, words=lambda n: "open youtube" if n == 1 else "open youtube and chrome", during=talk_on)
check("speech that arrives while the 'finished' check runs cancels it; recording goes on; full text used",
      r.out.text == "open youtube and chrome" and len(r.calls) >= 2 and r.calls[-1] >= 6 + 4, (r.out, r.calls))
r = run(SAY + [QUIET] * 3 + SAY, words=lambda n: "open youtube and chrome")
check("a 0.3 s pause between two parts is not an end (the check waits for 0.45 s of VAD quiet)",
      r.calls and min(r.calls) >= 6 + 3 + 6, r.calls)

print("\n== G. failures fall back to the old rule")
r = run(SAY, vad=FakeVad(error=RuntimeError("vad broke")))
check("VAD error -> old rule, command still works", r.out.kind == wake.COMMAND and len(r.calls) == 1
      and bool(old.calls) and r.calls[-1] == old.calls[-1], (r.calls, old.calls))
seq = iter([RuntimeError("asr broke"), "open youtube"])


def flaky(n):
    v = next(seq)
    if isinstance(v, Exception):
        raise v
    return v


r = run(SAY, words=flaky)
check("transcriber error during the check -> old rule, the final transcription runs normally",
      r.out.kind == wake.COMMAND and r.out.text == "open youtube" and len(r.calls) == 2, (r.out, r.calls))
r = run(SAY, words=RuntimeError("always"))
check("transcriber always failing -> FAILED with the fixed message (unchanged)",
      r.out.kind == wake.FAILED and r.out.message == wake.MSG_COMMAND_FAILED, r.out)
r = run(SAY, words=lambda n: "")
check("empty early text -> no early end (old rule), empty result -> NO_COMMAND as before",
      r.out.kind == wake.NO_COMMAND and len(r.calls) == 2, (r.out, r.calls))

print("\n== H. noisy room: only one check, never one per chunk")
r = run(SAY + [NOISE] * 30, words=lambda n: "open youtube")
check("fan noise (loud, no voice): at most 2 transcriptions in total", len(r.calls) <= 2, r.calls)

print("\n== I. follow-up and one-breath paths use the same smart end")
fu = run(SAY, follow_up=True)
fu_old = run(SAY, follow_up=True, vad=None)
check("follow-up: ends early, one transcription, same text",
      fu.out.kind == wake.COMMAND and len(fu.calls) == 1 and fu.clock.t < fu_old.clock.t, (fu.calls, fu_old.calls))
seen = []


def after_wake(p, fresh_start):
    seen.append((len(p), fresh_start))
    return "open youtube"


r = run(SAY, after_wake=after_wake)
check("one-breath: the check uses transcript_after_wake with the 2 s prefix, and its text is reused (one call)",
      r.out.text == "open youtube" and len(seen) == 1 and seen[0][1] > 0 and not r.calls, (seen, r.calls))

print("\n== J. wake-tail rule still wins")
r = run([SPEECH] + [QUIET] * 12 + SAY, words=lambda n: "open youtube")
check("the 0.1 s leftover of 'Hey SAMMI' is never checked on its own; the real command is (and ends early)",
      r.out.text == "open youtube" and len(r.calls) == 1 and r.calls[0] >= 6, (r.out, r.calls))

print("\n== K. privacy / wiring")
src = Path(turn_end.__file__).read_text(encoding="utf-8")
check("turn_end.py has no network, logging or file-writing code",
      not any(w in src for w in ("socket", "urllib", "requests", "http", "logging", "write_bytes", "write_text",
                                 "open(path, \"w", "'w'", "\"w\"", "\"wb\"", "'wb'")))
core = Path(Path(wake.__file__).parent, "sammi_core.py").read_text(encoding="utf-8")
check("sammi_core installs the detector through _smart_turn_detector()",
      "wake.turn_detector = _smart_turn_detector()" in core)
import gmail_send  # noqa: E402
import sammi_core  # noqa: E402

marker = object()
with mock.patch.object(turn_end, "default_detector", lambda: marker):
    with mock.patch.object(gmail_send, "live_allowed", lambda: False):
        check("tests / tools (not the real app): no VAD, the fixed rule", sammi_core._smart_turn_detector() is None)
    with mock.patch.object(gmail_send, "live_allowed", lambda: True):
        check("the real app: the local VAD", sammi_core._smart_turn_detector() is marker)
check("no watcher is left behind after a recording", "next" not in wake._turn)

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
