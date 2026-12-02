"""
test_wake.py -- Milestone 8: wake.py unit tests (engine adapter, speech gate, audio lifecycle, listen() flows).
Run: python test_wake.py
Safe: no microphone, no speaker, no model, no network. The real sherpa_onnx and sounddevice are BLOCKED inside this
process (an import guard below); engine, audio stream, keyboard, clock and Vosk are fakes. Temp folders only.
"""

import array
import builtins
import contextlib
import hashlib
import os
import socket
import sys
import tempfile
import time
import types
from pathlib import Path
from unittest import mock


class _Blocker:
    """Refuses the real wake engine and audio libraries in this test process."""
    BLOCKED = {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice", "msvcrt_real_never"}

    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in self.BLOCKED:
            raise ImportError(f"blocked in tests: {name}")
        return None


sys.meta_path.insert(0, _Blocker())
_before = set(sys.modules)
import wake  # noqa: E402

passed = failed = 0
_real_import = builtins.__import__


def refuse_import(*names):
    """Simulate a module that is not installed WITHOUT attempting a real import (the offline runner counts any real
    attempt to import sherpa_onnx/sounddevice as a blocked action)."""
    def fake(name, *a, **k):
        if name.split(".", 1)[0] in names:
            raise ImportError(f"simulated: {name} is not installed")
        return _real_import(name, *a, **k)
    return mock.patch("builtins.__import__", side_effect=fake)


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


QUIET = pcm(20)  # room noise (not digital zero)
SPEECH = pcm(3000)
WAKE = pcm(1234)  # the fake detector "hears" Hey SAMMI only in this chunk
LEFTOVER = pcm(2222)  # audio that arrives after the wake phrase in the SAME wake stream
ZERO = bytes(2 * wake.CHUNK_SAMPLES)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeDetector:
    def __init__(self, load_error=None, feed_error=None):
        self.load_error, self.feed_error = load_error, feed_error
        self.loads, self.streams, self.fed = 0, 0, []

    def load(self):
        self.loads += 1
        if self.load_error:
            raise self.load_error

    def new_stream(self):
        self.streams += 1
        return object()

    def feed(self, stream, chunk):
        if self.feed_error:
            raise self.feed_error
        self.fed.append(chunk)
        return chunk == WAKE


class Audio:
    """Fake microphone streams. scripts[i] is the chunk list of the i-th opened stream (None = no more chunks).
    Each fake sleep() moves the clock 0.1 s and delivers the next chunk of the OPEN stream."""

    def __init__(self, clock, scripts, gate=None, hooks=None, open_error=None):
        self.clock, self.scripts, self.gate, self.hooks = clock, [list(s) for s in scripts], gate, hooks or {}
        self.open_error = open_error
        self.opened = self.closed = 0
        self.events = []
        self.queue = None
        self.delivered = 0

    @contextlib.contextmanager
    def factory(self, queue):
        if self.open_error:
            raise self.open_error
        if self.opened >= 200:  # a listener that reopens the device in a tight loop: fail instead of hanging
            raise RuntimeError("runaway: the microphone was reopened 200 times")
        idx = self.opened
        self.opened += 1
        self.events.append(("open", idx, self.clock()))
        self.queue, self.script = queue, (self.scripts[idx] if idx < len(self.scripts) else [])
        try:
            yield object()
        finally:
            self.closed += 1
            self.events.append(("close", idx, self.clock()))
            self.queue = None
            queue.clear()

    def sleep(self, dt):
        self.clock.t += 0.1
        self.ticks = getattr(self, "ticks", 0) + 1
        hook = self.hooks.get(self.ticks)  # hooks run on clock ticks (also while no stream is open)
        if hook:
            hook()
        if self.queue is not None and self.script:
            chunk = self.script.pop(0)
            self.delivered += 1
            if chunk is not None:
                self.queue.push(chunk)


class Keys:
    def __init__(self, at=None):
        self.at, self.calls, self.clock = at, 0, None

    def __call__(self):
        self.calls += 1
        return self.at is not None and self.calls >= self.at


def run(scripts, detector=None, keys=None, gate=None, transcribe=None, hooks=None, open_error=None, check_ready=None):
    clock = Clock()
    gate = gate or wake.SpeechGate(clock=clock)
    audio = Audio(clock, scripts, gate, hooks, open_error)
    det = detector or FakeDetector()
    seen = {"pcm": []}

    def tr(p):
        seen["pcm"].append(p)
        return "open chrome"
    printed = []
    # quiet_no_command=False: these tests check the recording itself, so "no command" is returned as in M8; the app's
    # default (quiet: listening simply goes on, nothing is said) is tested in section L.
    out = wake.listen(det, stream_factory=audio.factory, keypressed=keys or Keys(), clock=clock, sleep=audio.sleep,
                      gate=gate, transcribe=transcribe or tr, out=printed.append,
                      check_ready=check_ready or (lambda: None), quiet_no_command=False)
    return types.SimpleNamespace(out=out, audio=audio, det=det, seen=seen, printed=printed, clock=clock, gate=gate)


fake_mic = types.ModuleType("mic")
fake_mic.voice_to_command = lambda t: t.replace("slash ", "/")
fake_mic.live_audio_allowed = lambda: True
sys.modules["mic"] = fake_mic

print("\n== A. import is light and safe")
check("importing wake loaded no engine, audio, mic or Vosk module",
      not ({"sherpa_onnx", "sounddevice", "msvcrt", "vosk", "vosk_confirmation", "mic"} & (set(sys.modules) - _before) - {"mic"}),
      sorted(set(sys.modules) - _before))
check("no detector is created or loaded at import", wake._default_detector is None)
check("only the two wake phrases are configured", len(wake.KEYWORDS) == 2 and wake.WAKE_LABELS == {"HEY_SAMMY", "HEY_SAMMI"}
      and all(k.endswith(("@HEY_SAMMY", "@HEY_SAMMI")) for k in wake.KEYWORDS))
check("30-minute session limit and 0.4 s speech pause (2026-11-26, was 1 s)", wake.SESSION_SECONDS == 1800 and wake.SPEECH_PAUSE_SECONDS == 0.4)
check("in-memory queue is bounded to 2 s", wake.QUEUE_MAX_CHUNKS * wake.CHUNK_SAMPLES / wake.SAMPLE_RATE == 2.0)
check("model path defaults to Downloads\\SAMMI_KWS", wake.DEFAULT_MODEL_PATH.parent.name == "SAMMI_KWS")
src = Path(wake.__file__).read_text(encoding="utf-8")
check("wake.py has no network, brain, Gemini or file-logging code",
      not any(w in src for w in ("import socket", "import requests", "urllib", "http", "import brain", "genai",
                                 "action_log", "wave.open", ".wav", "logging")))

print("\n== B. engine adapter (fake engine module, temp model folder)")
tmp = Path(tempfile.mkdtemp(prefix="sammi_wake_t_"))
model = tmp / "model"
model.mkdir()
files = {}
for key, (name, _h) in wake.MODEL_FILES.items():
    (model / name).write_bytes(f"fake {key}".encode())
    files[key] = (name, hashlib.sha256(f"fake {key}".encode()).hexdigest().upper())


class FakeStream:
    def __init__(self):
        self.accepted = []

    def accept_waveform(self, rate, samples):
        self.accepted.append((rate, list(samples)))


class FakeSpotter:
    instances = []

    def __init__(self, **kw):
        self.kw = kw
        self.keywords = Path(kw["keywords_file"]).read_text(encoding="utf-8")
        self.results, self.resets, self.ready = [], 0, 0
        FakeSpotter.instances.append(self)

    def create_stream(self):
        return FakeStream()

    def is_ready(self, s):
        if self.ready:
            self.ready -= 1
            return True
        return False

    def decode_stream(self, s):
        pass

    def get_result(self, s):
        return self.results.pop(0) if self.results else ""

    def reset_stream(self, s):
        self.resets += 1


engine = types.SimpleNamespace(KeywordSpotter=FakeSpotter)
with mock.patch.object(wake, "MODEL_FILES", files):
    d = wake.WakeDetector(model_path=model, engine_module=engine)
    check("nothing is loaded before first use", not d.loaded() and FakeSpotter.instances == [])
    d.load()
    sp = FakeSpotter.instances[-1]
    check("loaded once with the configured threshold, score, 1 thread, 16 kHz, CPU",
          sp.kw["keywords_threshold"] == wake.KEYWORDS_THRESHOLD and sp.kw["keywords_score"] == wake.KEYWORDS_SCORE
          and sp.kw["num_threads"] == 1 and sp.kw["sample_rate"] == 16000 and sp.kw["provider"] == "cpu", sp.kw)
    check("the keyword file held exactly the two wake phrases", sp.keywords.strip().split("\n") == list(wake.KEYWORDS))
    check("the temporary keyword file was removed after loading", not os.path.exists(sp.kw["keywords_file"])
          and not os.path.exists(os.path.dirname(sp.kw["keywords_file"])))
    d.load()
    check("load() is cached (one engine instance)", len([i for i in FakeSpotter.instances if i is sp]) == 1
          and FakeSpotter.instances[-1] is sp)
    s = d.new_stream()
    sp.ready, sp.results = 1, ["HEY_SAMMY"]
    check("'HEY_SAMMY' result -> wake detected, stream reset", d.feed(s, SPEECH) is True and sp.resets == 1)
    sp.ready, sp.results = 1, ["HEY_SAMMI"]
    check("'HEY_SAMMI' result -> wake detected", d.feed(s, SPEECH) is True)
    sp.ready, sp.results = 1, [""]
    check("no result -> not detected", d.feed(s, SPEECH) is False)
    sp.ready, sp.results = 1, ["HELLO_WORLD"]
    resets = sp.resets
    check("an unknown keyword label is rejected (and the stream reset)", d.feed(s, SPEECH) is False and sp.resets == resets + 1)
    check("chunks are given as 16 kHz floats in [-1, 1)", s.accepted[-1][0] == 16000 and len(s.accepted[-1][1]) == 1600
          and abs(s.accepted[-1][1][0] - 3000 / 32768) < 1e-9)

    class BadStream(FakeStream):
        def accept_waveform(self, rate, samples):
            raise RuntimeError("native")
    try:
        d.feed(BadStream(), SPEECH)
        check("an engine error while feeding -> WakeError", False)
    except wake.WakeError as e:
        check("an engine error while feeding -> WakeError with the fixed engine message", str(e) == wake.MSG_ENGINE_FAILED)

    def expect_error(name, msg, **kw):
        try:
            wake.WakeDetector(**kw).load()
            check(name, False, "no error")
        except wake.WakeError as e:
            check(name, str(e) == msg, str(e))
    expect_error("model folder missing -> fixed 'model missing' message", wake.MSG_MODEL_MISSING,
                 model_path=tmp / "nope", engine_module=engine)

    class Boom:
        def KeywordSpotter(self, **kw):
            raise RuntimeError("bad model")
    expect_error("engine constructor fails -> fixed 'could not start' message", wake.MSG_ENGINE_FAILED,
                 model_path=model, engine_module=Boom())
    with refuse_import("sherpa_onnx"):
        expect_error("sherpa_onnx not importable -> fixed 'not installed' message (no other engine is tried)",
                     wake.MSG_ENGINE_UNAVAILABLE, model_path=model)
    (model / files["encoder"][0]).write_bytes(b"tampered")
    expect_error("a model file with a different SHA-256 is refused", wake.MSG_MODEL_INVALID, model_path=model,
                 engine_module=engine)
check("the real model hash list covers tokens, encoder, decoder, joiner (fp32, chosen in the evaluation)",
      set(wake.MODEL_FILES) == {"tokens", "encoder", "decoder", "joiner"}
      and all(len(h) == 64 for _n, h in wake.MODEL_FILES.values())
      and all(n.endswith("-chunk-16-left-64.onnx") for k, (n, _h) in wake.MODEL_FILES.items() if k != "tokens"))
check("pcm_to_floats / rms are pure helpers", wake.pcm_to_floats(pcm(-32768, 2)) == [-1.0, -1.0] and wake.rms(pcm(3, 4)) == 3.0
      and wake.rms(b"") == 0.0)

print("\n== C. speech gate (self-wake prevention)")
c = Clock()
g = wake.SpeechGate(clock=c)
check("quiet at start", g.quiet() and not g.busy())
e0 = g.epoch
with g.speaking():
    check("busy while speaking", g.busy() and not g.quiet() and g.epoch != e0)
check("not quiet during the pause after speaking", not g.quiet())
c.t += wake.SPEECH_PAUSE_SECONDS - 0.01  # 2026-11-26: the pause is 0.4 s (was 1 s)
check("still not quiet just before the pause ends", not g.quiet())
c.t += 0.02
check("quiet after the pause", g.quiet())
try:
    with g.speaking():
        raise KeyboardInterrupt
except KeyboardInterrupt:
    pass
check("speech interrupted (Ctrl+C) still closes the gate and starts the pause", not g.busy() and not g.quiet())
try:
    with g.speaking():
        raise RuntimeError("tts failed")
except RuntimeError:
    pass
c.t += 1.1
check("a failed speech also closes the gate", g.quiet())

print("\n== D. listen(): wake -> fresh command recording")
r = run([[QUIET, QUIET, WAKE, LEFTOVER, LEFTOVER], [SPEECH, SPEECH, SPEECH] + [QUIET] * 12])
check("result is COMMAND with the text through voice_to_command", r.out.kind == wake.COMMAND and r.out.text == "open chrome", r.out)
check("two separate streams: the wake stream was CLOSED before the command stream opened",
      [e[0] for e in r.audio.events] == ["open", "close", "open", "close"], r.audio.events)
check("every stream was released", r.audio.opened == r.audio.closed == 2)
cmd = r.seen["pcm"][0]
check("the command audio is ONLY fresh command-stream audio (no wake phrase, no leftover wake-stream audio)",
      WAKE not in [cmd[i:i + 3200] for i in range(0, len(cmd), 3200)] and LEFTOVER not in [cmd[i:i + 3200] for i in range(0, len(cmd), 3200)]
      and cmd.startswith(SPEECH * 3), len(cmd))
check("the detector never saw command audio", SPEECH not in r.det.fed)
check("the command text is never printed by wake.py", not any("open chrome" in p for p in r.printed), r.printed)
check("the listening and 'heard' cues are printed", any(wake.MSG_LISTENING in p for p in r.printed) and any(wake.MSG_HEARD in p for p in r.printed))
r = run([[WAKE], [QUIET] * 110])  # M11 2026-11-25: the start limit is 10 s (was 4 s; Umer pauses 5-6 s)
check("wake but no speech within 10 s -> NO_COMMAND, Vosk not called, keep listening",
      r.out.kind == wake.NO_COMMAND and r.seen["pcm"] == [] and r.out.kind in wake.KEEP_LISTENING, r.out)
r = run([[WAKE], [SPEECH] * 330])  # 2026-11-26: the limit is 30 s (was 8 s)
check("continuous speech -> recording stops at 30 s and is transcribed",
      r.out.kind == wake.COMMAND and 295 <= len(r.seen["pcm"][0]) // 3200 <= 302, len(r.seen["pcm"][0]) // 3200 if r.seen["pcm"] else 0)
r = run([[WAKE], [SPEECH] * 5 + [QUIET] * 40])
check("speech then 1 s of quiet -> recording ends early (~1.5 s)", r.out.kind == wake.COMMAND and len(r.seen["pcm"][0]) // 3200 <= 17)


soft = pcm(1200)  # a quiet talker: above the 250 floor, below the 1500 cap
r = run([[WAKE], [soft] * 3 + [QUIET] * 15])
check("'Hey SAMMI' said in the first 100 ms (no room-noise estimate yet) -> a quietly spoken command is still recorded",
      r.out.kind == wake.COMMAND and bool(r.seen["pcm"]) and len(r.seen["pcm"][0]) // 3200 >= 3, r.out)
loud = pcm(2000)
r = run([[loud] * 30 + [WAKE], [pcm(3000)] * 5 + [loud] * 80])
check("a loud room cannot raise the speech threshold above the cap (speech is still seen)",
      r.out.kind == wake.COMMAND and r.seen["pcm"], r.out)
check("...and in such a loud room (quiet can never be heard) the old 8 s limit stays, never 30 s",
      r.out.kind == wake.COMMAND and r.seen["pcm"] and 75 <= len(r.seen["pcm"][0]) // 3200 <= 90,
      len(r.seen["pcm"][0]) // 3200 if r.seen["pcm"] else 0)


def boom(_p):
    raise RuntimeError("vosk")


r = run([[WAKE], [SPEECH] * 3 + [QUIET] * 15], transcribe=boom)
check("Vosk transcription error -> FAILED (fixed text), keep listening, streams released",
      r.out.kind == wake.FAILED and r.out.message == wake.MSG_COMMAND_FAILED and r.audio.opened == r.audio.closed == 2)
r = run([[WAKE], [SPEECH] * 3 + [QUIET] * 15], transcribe=lambda p: "")
check("empty transcript -> NO_COMMAND", r.out.kind == wake.NO_COMMAND)
r = run([[WAKE], [SPEECH] * 30], keys=Keys(at=6))
check("a key during the command -> STOPPED, nothing transcribed, released",
      r.out.kind == wake.STOPPED and r.seen["pcm"] == [] and r.audio.opened == r.audio.closed)

print("\n== E. stop, timeout, errors, cleanup")
r = run([[QUIET] * 50], keys=Keys(at=10))
check("any key -> STOPPED with the fixed text; the stream is released; no command stream",
      r.out.kind == wake.STOPPED and r.out.message == wake.MSG_STOPPED and r.audio.opened == r.audio.closed == 1)
clockjump = {}


def jump():
    clockjump["r"].clock.t += wake.SESSION_SECONDS - 0.5


cl = Clock()
gt = wake.SpeechGate(clock=cl)
au = Audio(cl, [[QUIET] * 40], gt, {3: lambda: setattr(cl, "t", cl.t + wake.SESSION_SECONDS - 0.5)})
out = wake.listen(FakeDetector(), stream_factory=au.factory, keypressed=Keys(), clock=cl, sleep=au.sleep, gate=gt,
                  transcribe=lambda p: "x", out=lambda *_: None, check_ready=lambda: None)
check("30 minutes without a wake phrase -> TIMEOUT (fixed text), stream released",
      out.kind == wake.TIMEOUT and out.message == wake.MSG_TIMEOUT and au.opened == au.closed == 1, out)
r = run([[QUIET, QUIET]])
check("no audio for 2 s -> ERROR 'microphone stopped', released", r.out.kind == wake.ERROR and r.out.message == wake.MSG_MIC_LOST
      and r.audio.opened == r.audio.closed == 1, r.out)
r = run([[ZERO] * 40])
check("only digital silence for 3 s -> ERROR 'muted or blocked', released", r.out.kind == wake.ERROR
      and r.out.message == wake.MSG_MIC_SILENT and r.audio.opened == r.audio.closed, r.out)
r = run([[QUIET]], open_error=wake.WakeError(wake.MSG_MIC_UNAVAILABLE))
check("microphone cannot be opened -> ERROR with the fixed text", r.out.kind == wake.ERROR and r.out.message == wake.MSG_MIC_UNAVAILABLE)
r = run([[QUIET]], detector=FakeDetector(load_error=wake.WakeError(wake.MSG_MODEL_MISSING)))
check("model missing -> ERROR before the microphone is opened", r.out.kind == wake.ERROR and r.audio.opened == 0
      and r.out.message == wake.MSG_MODEL_MISSING)
r = run([[QUIET]], check_ready=lambda: (_ for _ in ()).throw(wake.WakeError(wake.MSG_LIVE_OFF)))
check("live audio not allowed -> ERROR, no engine load, no microphone", r.out.kind == wake.ERROR and r.det.loads == 0
      and r.audio.opened == 0)
r = run([[QUIET, WAKE]], detector=FakeDetector(feed_error=RuntimeError("bug")))
check("an unexpected exception -> ERROR (no crash), stream released", r.out.kind == wake.ERROR
      and r.out.message == wake.MSG_UNEXPECTED and r.audio.opened == r.audio.closed == 1, r.out)


def ki():
    raise KeyboardInterrupt


r = run([[QUIET] * 10], hooks={4: ki})
check("Ctrl+C while listening -> STOPPED, stream released", r.out.kind == wake.STOPPED and r.audio.opened == r.audio.closed == 1)
r = run([[WAKE], [SPEECH] * 10], hooks={3: ki})
check("Ctrl+C while recording the command -> STOPPED, released, nothing transcribed",
      r.out.kind == wake.STOPPED and r.audio.opened == r.audio.closed == 2 and r.seen["pcm"] == [])
fv = types.ModuleType("vosk_confirmation")
fv.load_model = lambda: (_ for _ in ()).throw(RuntimeError("no model"))
with mock.patch.dict(sys.modules, {"vosk_confirmation": fv}):
    cl = Clock()
    au = Audio(cl, [[QUIET]])
    out = wake.listen(FakeDetector(), stream_factory=au.factory, keypressed=Keys(), clock=cl, sleep=au.sleep,
                      gate=wake.SpeechGate(clock=cl), out=lambda *_: None, check_ready=lambda: None)
check("Vosk unavailable -> ERROR before recording; no cloud fallback", out.kind == wake.ERROR
      and out.message == wake.MSG_VOSK_UNAVAILABLE and au.opened == 0)
fv2 = types.ModuleType("vosk_confirmation")
fv2.load_model = lambda: None
fv2.transcribe_pcm = lambda p: "slash drafts"
with mock.patch.dict(sys.modules, {"vosk_confirmation": fv2}):
    cl = Clock()
    au = Audio(cl, [[WAKE], [SPEECH] * 3 + [QUIET] * 15])
    out = wake.listen(FakeDetector(), stream_factory=au.factory, keypressed=Keys(), clock=cl, sleep=au.sleep,
                      gate=wake.SpeechGate(clock=cl), out=lambda *_: None, check_ready=lambda: None)
check("default transcriber is the existing vosk_confirmation.transcribe_pcm (+ mic.voice_to_command)",
      out.kind == wake.COMMAND and out.text == "/drafts", out)

print("\n== F. self-wake: SAMMI's own speech is never processed")
cl = Clock()
gt = wake.SpeechGate(clock=cl)
gt.started()
au = Audio(cl, [[QUIET, QUIET, WAKE], [SPEECH] * 3 + [QUIET] * 15])
finished_at = {}


def keys_finish():
    # SAMMI stops speaking after 0.5 s of waiting
    if cl.t >= 1000.5 and gt.busy():
        gt.finished()
        finished_at["t"] = cl.t
    return False


out = wake.listen(FakeDetector(), stream_factory=au.factory, keypressed=keys_finish, clock=cl, sleep=au.sleep, gate=gt,
                  transcribe=lambda p: "hi", out=lambda *_: None, check_ready=lambda: None)
check("no stream is opened while SAMMI speaks or within the pause after it", bool(au.events) and au.events[0][0] == "open"
      and "t" in finished_at and au.events[0][2] >= finished_at["t"] + wake.SPEECH_PAUSE_SECONDS - 1e-9, (au.events[:4], finished_at))
cl = Clock()
gt = wake.SpeechGate(clock=cl)
det = FakeDetector()
# stream 1: SAMMI starts speaking at chunk 2 and "says" the wake phrase (chunk 3) -> must be discarded
au = Audio(cl, [[QUIET, QUIET, WAKE, WAKE], [QUIET, QUIET, WAKE], [SPEECH] * 3 + [QUIET] * 15], gt,
           {2: gt.started, 8: gt.finished})
out = wake.listen(det, stream_factory=au.factory, keypressed=Keys(), clock=cl, sleep=au.sleep, gate=gt,
                  transcribe=lambda p: "hi", out=lambda *_: None, check_ready=lambda: None)
opens = [e for e in au.events if e[0] == "open"]
check("speech starting during listening closes the stream and discards its audio (the 'wake' said by SAMMI is ignored)",
      au.events[1][0] == "close" and det.fed.count(WAKE) == 1, (au.events[:6], det.fed.count(WAKE)))
check("listening resumes on a NEW stream only >= 1 s after speech ended, and a real wake then works",
      len(opens) == 3 and out.kind == wake.COMMAND, (au.events[:6], len(opens), out))
check("a fresh detector stream was created after the restart (old state discarded)", det.streams == 2)

print("\n== G. real audio helpers with fakes (no device)")


class FakeSD:
    def __init__(self, ctor_error=None, start_error=None):
        self.ctor_error, self.start_error, self.kw, self.calls = ctor_error, start_error, None, []
        sd = self

        class RawInputStream:
            def __init__(self, **kw):
                if sd.ctor_error:
                    raise sd.ctor_error
                sd.kw = kw
                sd.calls.append("init")

            def start(self):
                sd.calls.append("start")
                if sd.start_error:
                    raise sd.start_error

            def stop(self):
                sd.calls.append("stop")

            def close(self):
                sd.calls.append("close")
        self.RawInputStream = RawInputStream


sd = FakeSD()
q = wake.ChunkQueue()
with mock.patch.dict(sys.modules, {"sounddevice": sd}):
    with wake.microphone_stream(q):
        sd.kw["callback"](SPEECH, 1600, None, None)
        check("stream: 16 kHz, mono, int16, 100 ms blocks; callback fills the in-memory queue",
              sd.kw["samplerate"] == 16000 and sd.kw["channels"] == 1 and sd.kw["dtype"] == "int16"
              and sd.kw["blocksize"] == 1600 and len(q) == 1)
    check("normal exit -> stop + close, queue cleared", sd.calls == ["init", "start", "stop", "close"] and len(q) == 0, sd.calls)
    sd.calls.clear()
    try:
        with wake.microphone_stream(q):
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        pass
    check("Ctrl+C inside -> still stop + close", sd.calls == ["init", "start", "stop", "close"], sd.calls)
sd2 = FakeSD(ctor_error=OSError("no device"))
with mock.patch.dict(sys.modules, {"sounddevice": sd2}):
    try:
        with wake.microphone_stream(q):
            pass
        check("no device -> WakeError", False)
    except wake.WakeError as e:
        check("no device -> WakeError 'could not use the microphone'", str(e) == wake.MSG_MIC_UNAVAILABLE)
sd3 = FakeSD(start_error=OSError("busy"))
with mock.patch.dict(sys.modules, {"sounddevice": sd3}):
    try:
        with wake.microphone_stream(q):
            pass
    except wake.WakeError:
        pass
    check("start fails -> WakeError and the stream is still closed", sd3.calls[-1] == "close", sd3.calls)
try:
    with refuse_import("sounddevice"), wake.microphone_stream(q):
        pass
    check("sounddevice not importable -> WakeError", False)
except wake.WakeError as e:
    check("sounddevice not importable -> WakeError (fixed text)", str(e) == wake.MSG_MIC_UNAVAILABLE)
q2 = wake.ChunkQueue(max_chunks=3)
for i in range(5):
    q2.push(pcm(i))
check("the queue keeps only the newest chunks (bounded)", len(q2) == 3 and q2.pop() == pcm(2) and q2.received == 5)
K, MOUSE, FOCUS = wake.KEY_EVENT, 0x0002, 0x0010
st = {"win_down": False}
check("a typed letter / Space / Enter / Esc stops", all(wake.is_stop_key(K, True, vk, ch, 0, st) for vk, ch in
                                                       ((0x41, "a"), (0x20, " "), (0x0D, "\r"), (0x1B, "\x1b"))))
check("key-UP events never stop", not wake.is_stop_key(K, False, 0x41, "a", 0, st))
check("Shift / Ctrl / Alt / CapsLock pressed alone never stop", not any(wake.is_stop_key(K, True, vk, "\x00", 0, st)
                                                                       for vk in (0x10, 0x11, 0x12, 0xA0, 0xA2, 0xA4, 0x14)))
check("Alt+key and Ctrl+key shortcuts never stop", not wake.is_stop_key(K, True, 0x52, "r", 0x0002, st)
      and not wake.is_stop_key(K, True, 0x52, "\x12", 0x0008, st))
check("Win key down -> a following 'R' (e.g. Win+Shift+R recorder hotkey) does NOT stop",
      not wake.is_stop_key(K, True, 0x5B, "\x00", 0, st) and not wake.is_stop_key(K, True, 0x52, "R", 0x0010, st))
check("...after the Win key is released, a normal key stops again", not wake.is_stop_key(K, False, 0x5B, "\x00", 0, st)
      and wake.is_stop_key(K, True, 0x41, "a", 0, st))
check("mouse and focus events never stop", not wake.is_stop_key(MOUSE, True, 0, "", 0, st) and not wake.is_stop_key(FOCUS, True, 0, "", 0, st))
check("...even when their raw fields happen to look like a key-down 'a' (union bytes of a non-key record)",
      not wake.is_stop_key(MOUSE, True, 0x41, "a", 0, st) and not wake.is_stop_key(FOCUS, True, 0x20, " ", 0, st))
check("a key without a character (arrow / function key) does not stop", not wake.is_stop_key(K, True, 0x25, "\x00", 0, st))
batches = [[(MOUSE, False, 0, "", 0), (K, True, 0xA4, "\x00", 0x0002)], [(K, True, 0x20, " ", 0)], []]
calls = iter(batches)
check("key_pressed reads all waiting events: shortcut/mouse batch -> False, Space -> True, nothing -> False",
      [wake.key_pressed(lambda: next(calls)) for _ in range(3)] == [False, True, False])
check("an unreadable console never stops listening by mistake",
      wake.key_pressed(lambda: (_ for _ in ()).throw(OSError("no console"))) is False)
flushed = []
with mock.patch.object(wake, "flush_console_input", lambda: flushed.append(1)), \
        mock.patch.object(wake, "key_pressed", lambda: False):
    cl = Clock()
    au = Audio(cl, [[QUIET] * 3])
    wake.listen(FakeDetector(), stream_factory=au.factory, clock=cl, sleep=au.sleep, gate=wake.SpeechGate(clock=cl),
                transcribe=lambda p: "x", out=lambda *_: None, check_ready=lambda: None)
check("with the real keyboard, keys typed BEFORE listening are flushed once at the start", flushed == [1])
r = run([[QUIET] * 10], hooks={4: ki})
check("Ctrl+C gives its own fixed text", r.out.message == wake.MSG_STOPPED_CTRL_C)
r = run([[QUIET] * 50], keys=Keys(at=3))
check("a key stop says clearly that a key was pressed (not an error)", "key was pressed" in r.out.message)
with mock.patch.object(sys, "platform", "linux"):
    try:
        wake._check_ready()
        check("non-Windows refused", False)
    except wake.WakeError as e:
        check("non-Windows refused before anything else", str(e) == wake.MSG_NOT_WINDOWS)
with mock.patch.object(sys, "platform", "win32"):
    fake_mic.live_audio_allowed = lambda: False
    try:
        wake._check_ready()
        check("live audio off refused", False)
    except wake.WakeError as e:
        check("live audio not enabled by the app -> refused (the same gate as /mic)", str(e) == wake.MSG_LIVE_OFF)
    fake_mic.live_audio_allowed = lambda: True
    with mock.patch.object(sys, "stdin", types.SimpleNamespace(isatty=lambda: False)):
        try:
            wake._check_ready()
            check("no console refused", False)
        except wake.WakeError as e:
            check("no interactive console -> refused (a key could never stop it)", str(e) == wake.MSG_NO_CONSOLE)

print("\n== I. second wake path (local ASR on a rolling window, M8 fix)")
LOUD = pcm(2000)
SAY = pcm(2500)  # the ASR fake "hears" the wake phrase only when this chunk is in its window


def asr_fake(calls):
    def check_(window):
        calls.append(len(window))
        return SAY in [window[i:i + 3200] for i in range(0, len(window), 3200)]
    return check_


def run_asr(scripts, asr, keys=None):
    clock = Clock()
    gate = wake.SpeechGate(clock=clock)
    audio = Audio(clock, scripts, gate)
    seen = {"pcm": []}
    out = wake.listen(FakeDetector(), stream_factory=audio.factory, keypressed=keys or Keys(), clock=clock,
                      sleep=audio.sleep, gate=gate, transcribe=lambda p: seen["pcm"].append(p) or "open chrome",
                      out=lambda *_: None, check_ready=lambda: None, asr_check=asr)
    return types.SimpleNamespace(out=out, audio=audio, seen=seen)


calls = []
r = run_asr([[QUIET] * 3 + [SAY] * 3 + [LEFTOVER] * 4, [SPEECH] * 3 + [QUIET] * 15], asr_fake(calls))
check("the ASR path detects the wake phrase the keyword spotter missed -> fresh command stream -> COMMAND",
      r.out.kind == wake.COMMAND and r.audio.opened == r.audio.closed == 2, r.out)
cmd = r.seen["pcm"][0] if r.seen["pcm"] else b""
check("the detection window is NEVER the command audio (no wake-phrase or wake-stream chunk in it)",
      SAY not in [cmd[i:i + 3200] for i in range(0, len(cmd), 3200)] and LEFTOVER not in [cmd[i:i + 3200] for i in range(0, len(cmd), 3200)]
      and cmd.startswith(SPEECH * 3))
# HANDOFF 49 (2026-11-28): every 0.3 s (was 0.5 s, 5 chunks): Umer's own "Hey SAMMI" wakes far more often (see wake.py).
# (the first hop, 3 quiet chunks, is skipped by the energy gate; the second one, with the wake phrase, is checked)
check("the window is checked every 0.3 s (3 chunks) and holds at most 2 s", calls and max(calls) <= 20 * 3200
      and calls[0] == 6 * 3200 and wake.ASR_HOP_CHUNKS == 3 and wake.ASR_GATE_CHUNKS == 5, calls)
calls = []
r = run_asr([[QUIET] * 60], asr_fake(calls), keys=Keys(at=40))
check("quiet room -> the ASR engine is never called (energy gate: no CPU when nobody speaks)", calls == [] and r.out.kind == wake.STOPPED)
calls = []
r = run_asr([[LOUD] * 30], asr_fake(calls), keys=Keys(at=55))
check("talking without the wake phrase -> checked, no detection", len(calls) >= 3 and r.out.kind == wake.STOPPED)


def asr_broken(window):
    calls.append("x")
    raise RuntimeError("engine gone")


calls = []
r = run_asr([[LOUD] * 10 + [WAKE] + [QUIET] * 5, [SPEECH] * 3 + [QUIET] * 15], asr_broken)
check("an ASR engine error switches the ASR path off; the keyword spotter still works", calls == ["x"] and r.out.kind == wake.COMMAND, (calls, r.out))
pre = []
with mock.patch.object(wake, "asr_wake_detector", asr_fake([])), mock.patch.object(wake, "asr_preload", lambda: pre.append(1)):
    r = run([[QUIET] * 3 + [SAY] * 3, [SPEECH] * 3 + [QUIET] * 15])
check("the app-installed ASR path is used by default and its model is loaded BEFORE the microphone opens",
      pre == [1] and r.out.kind == wake.COMMAND)


def bad_preload():
    raise RuntimeError("model missing")


with mock.patch.object(wake, "asr_wake_detector", asr_fake(calls := [])), mock.patch.object(wake, "asr_preload", bad_preload):
    r = run([[QUIET] * 3 + [SAY] * 3 + [WAKE], [SPEECH] * 3 + [QUIET] * 15])
check("ASR model missing at start -> keyword spotter only (no crash, no ASR call)", calls == [] and r.out.kind == wake.COMMAND)
cl = Clock()
gt = wake.SpeechGate(clock=cl)
calls = []
au = Audio(cl, [[LOUD, LOUD, SAY, SAY, SAY, SAY], [LOUD] * 30], gt, {2: gt.started, 8: gt.finished})
out = wake.listen(FakeDetector(), stream_factory=au.factory, keypressed=Keys(at=60), clock=cl, sleep=au.sleep, gate=gt,
                  transcribe=lambda p: "x", out=lambda *_: None, check_ready=lambda: None, asr_check=asr_fake(calls))
check("self-wake: SAMMI's own 'Hey Sammy' during speech is discarded with the window (no ASR detection)",
      out.kind == wake.STOPPED and au.opened == 2, (out, au.events[:4]))

print("\n== H. privacy: no audio or text written, no network")
writes, nets = [], []
real_open = builtins.open


def spy_open(file, mode="r", *a, **k):
    if any(ch in str(mode) for ch in "wax+"):
        writes.append(str(file))
    return real_open(file, mode, *a, **k)


with mock.patch("builtins.open", spy_open), mock.patch("io.open", spy_open), \
        mock.patch.object(socket.socket, "connect", lambda *a: nets.append(a)), \
        mock.patch.object(socket, "create_connection", lambda *a, **k: nets.append(a)):
    r = run([[QUIET, WAKE], [SPEECH] * 3 + [QUIET] * 15])
check("a full wake + command session writes no file at all", writes == [] and r.out.kind == wake.COMMAND, writes)
check("...and makes no network connection", nets == [])
check("the outcome carries the command text only for main.py (message empty)", r.out.message == "")

print("\n== J. M11 voice fix (2026-11-25): the end of 'Hey SAMMI' never ends the command recording")
TAIL = pcm(2600)  # the last ~0.1 s of "...mmy", recorded because the wake word was recognised just before it was over
r = run([[WAKE], [TAIL] + [QUIET] * 12 + [SPEECH] * 3 + [QUIET] * 15])
cmd = r.seen["pcm"][0] if r.seen["pcm"] else b""
blocks = [cmd[i:i + 3200] for i in range(0, len(cmd), 3200)]
check("leftover of 'Hey SAMMI' + Umer's 1.2 s pause + the command -> the COMMAND is recorded (was: 'no command')",
      r.out.kind == wake.COMMAND and blocks.count(SPEECH) == 3, (r.out, len(blocks)))
check("...the leftover itself is not part of the command audio", TAIL not in blocks)
r = run([[WAKE], [TAIL] * 2 + [QUIET] * 12 + [SPEECH] * 4 + [QUIET] * 15])
check("a 0.2 s leftover is also dropped and the command still recorded", r.out.kind == wake.COMMAND and r.seen["pcm"]
      and SPEECH in [r.seen["pcm"][0][i:i + 3200] for i in range(0, len(r.seen["pcm"][0]), 3200)], r.out)
r = run([[WAKE], [TAIL] + [QUIET] * 110])  # the start limit is 10 s since the M11 pause fix (was 4 s)
check("leftover and then nothing -> NO_COMMAND after the start limit, nothing transcribed, every stream released",
      r.out.kind == wake.NO_COMMAND and r.seen["pcm"] == [] and r.audio.opened == r.audio.closed == 2, r.out)
r = run([[WAKE], [TAIL] + [QUIET] * 105 + [SPEECH] * 5 + [QUIET] * 15])
check("the start limit still counts from the cue (speech after it is not recorded)",
      r.out.kind == wake.NO_COMMAND and r.seen["pcm"] == [], r.out)
r = run([[WAKE], [QUIET] * 5 + [SPEECH] * 2 + [QUIET] * 15])
check("a short command said AFTER the first 0.3 s is a command (only the start-of-recording leftover is ignored)",
      r.out.kind == wake.COMMAND and r.seen["pcm"], r.out)
r = run([[WAKE], [SPEECH] * 3 + [QUIET] * 15])
check("speech of 0.3 s or more at the very start is the command (unchanged)", r.out.kind == wake.COMMAND and r.seen["pcm"], r.out)
check("the leftover rule is small and fixed (0.3 s / 2 chunks)", wake.WAKE_TAIL_SECONDS == 0.3 and wake.WAKE_TAIL_CHUNKS == 2)

print("\n== K. M11 smooth conversation (2026-11-25): one-breath commands and the follow-up window")


def run_k(scripts, after_wake=None, follow_up=False, text="open chrome", keys=None, hooks=None, gate=None, clock=None,
          quiet=False):
    clock = clock or Clock()
    gate = gate or wake.SpeechGate(clock=clock)
    audio = Audio(clock, scripts, gate, hooks)
    det = FakeDetector()
    seen = {"pcm": [], "after": []}

    def tr(p):
        seen["pcm"].append(p)
        if isinstance(text, Exception):
            raise text
        return text

    def aw(p, fresh_start):
        seen["after"].append((p, fresh_start))
        return after_wake(p, fresh_start)
    printed = []
    out = wake.listen(det, stream_factory=audio.factory, keypressed=keys or Keys(), clock=clock, sleep=audio.sleep,
                      gate=gate, transcribe=tr, out=printed.append, check_ready=lambda: None, follow_up=follow_up,
                      transcribe_after_wake=aw if after_wake else None, quiet_no_command=quiet)
    return types.SimpleNamespace(out=out, audio=audio, det=det, seen=seen, printed=printed, clock=clock)


def chunks(b):
    return [b[i:i + 3200] for i in range(0, len(b), 3200)]


# one breath: the wake phrase and the command in ONE stream, the 2 s before the detection handed over as a prefix
r = run_k([[QUIET] * 3 + [WAKE] + [SPEECH] * 3 + [QUIET] * 15], after_wake=lambda p, s: "open chrome")
pcm_, start_ = r.seen["after"][0] if r.seen["after"] else (b"", -1)
check("one breath: 'Hey SAMMI <command>' -> COMMAND from ONE stream (no reopen gap), released",
      r.out == wake.Outcome(wake.COMMAND, "open chrome", "") and r.audio.opened == r.audio.closed == 1, (r.out, r.audio.events))
check("...the after-wake transcriber gets prefix + fresh audio and where the fresh part starts",
      start_ == 4 * 3200 and chunks(pcm_[:start_]) == [QUIET] * 3 + [WAKE] and chunks(pcm_[start_:])[:3] == [SPEECH] * 3)
check("...the plain transcriber is not used for it", r.seen["pcm"] == [])
check("the heard cue is still printed before the command is recorded", any(wake.MSG_HEARD in p for p in r.printed))
r = run_k([[QUIET] * 35 + [WAKE] + [SPEECH] * 3 + [QUIET] * 15], after_wake=lambda p, s: "x y")
check("the prefix is bounded to the last 2 s (20 chunks), in memory only", r.seen["after"] and r.seen["after"][0][1] == 20 * 3200)
r = run_k([[QUIET, WAKE] + [SPEECH] * 3 + [QUIET] * 15], after_wake=lambda p, s: "slash drafts")
check("the after-wake text still goes through mic.voice_to_command (voice rules unchanged)",
      r.out.kind == wake.COMMAND and r.out.text == "/drafts", r.out)
r = run_k([[QUIET, WAKE] + [SPEECH] * 3 + [QUIET] * 15], after_wake=lambda p, s: (_ for _ in ()).throw(RuntimeError("x")))
check("an after-wake engine failure -> FAILED (fixed text), nothing sent, stream released",
      r.out.kind == wake.FAILED and r.out.message == wake.MSG_COMMAND_FAILED and r.audio.opened == r.audio.closed == 1)
r = run_k([[QUIET, WAKE] + [QUIET] * 110], after_wake=lambda p, s: "")
check("one breath with no speech after the wake -> the prefix alone is checked; nothing usable -> NO_COMMAND",
      r.out.kind == wake.NO_COMMAND and r.seen["after"] and r.seen["after"][0][1] == len(r.seen["after"][0][0]), r.out)
r = run_k([[QUIET, WAKE] + [SPEECH] * 30], after_wake=lambda p, s: "x", keys=Keys(at=8))
check("a key during the one-breath command -> STOPPED, nothing transcribed, released",
      r.out.kind == wake.STOPPED and r.seen["after"] == [] and r.audio.opened == r.audio.closed == 1, r.out)
r = run_k([[WAKE], [TAIL] + [QUIET] * 12 + [SPEECH] * 3 + [QUIET] * 15])
check("without an after-wake transcriber (tests, the Vosk fallback) the M8 way is kept: a NEW stream, fresh audio only",
      r.out.kind == wake.COMMAND and r.audio.opened == r.audio.closed == 2 and WAKE not in chunks(r.seen["pcm"][0]))

# follow-up window: the next command without the wake phrase
r = run_k([[QUIET] * 5 + [SPEECH] * 3 + [QUIET] * 15], follow_up=True, text="open youtube")
check("follow-up: a next command WITHOUT 'Hey SAMMI' -> COMMAND, the wake detector is not even started",
      r.out == wake.Outcome(wake.COMMAND, "open youtube", "") and r.det.streams == 0 and r.audio.opened == r.audio.closed == 1,
      (r.out, r.det.streams))
check("...the window shows the follow-up cue (not 'say Hey SAMMI')",
      any(wake.MSG_FOLLOW_UP in p for p in r.printed) and not any(wake.MSG_LISTENING in p for p in r.printed))
r = run_k([[QUIET] * 70, [QUIET] * 3 + [WAKE], [SPEECH] * 3 + [QUIET] * 15], follow_up=True)
opens = [e for e in r.audio.events if e[0] in ("open", "close")]
check("follow-up silence -> after 6 s quietly back to waiting for 'Hey SAMMI' (no 'no command' message), wake still works",
      r.out.kind == wake.COMMAND and r.audio.opened == 3 and any(wake.MSG_LISTENING in p for p in r.printed)
      and abs((opens[1][2] - opens[0][2]) - wake.FOLLOW_UP_SECONDS) <= 0.31
      and not any(wake.MSG_NO_COMMAND in p for p in r.printed), (r.out, opens))
for said in ("thanks", "thank you", "never mind", "uh", "hmm", "ok", ""):
    r = run_k([[QUIET] * 2 + [SPEECH] * 3 + [QUIET] * 15, [QUIET] * 40], follow_up=True, text=said, keys=Keys(at=60))
    if not (r.out.kind == wake.STOPPED and r.seen["pcm"] and any(wake.MSG_LISTENING in p for p in r.printed)):
        break
check("a closing word or filler sound in the follow-up is NOT a command (back to the wake word)",
      r.out.kind == wake.STOPPED and r.seen["pcm"] and any(wake.MSG_LISTENING in p for p in r.printed), (said, r.out))
r = run_k([[QUIET] * 2 + [SPEECH] * 3 + [QUIET] * 15, [QUIET] * 40], follow_up=True, text=RuntimeError("engine"),
          keys=Keys(at=60))
check("a follow-up engine failure is quiet (no FAILED message) and falls back to the wake word",
      r.out.kind == wake.STOPPED and not any(wake.MSG_COMMAND_FAILED in p for p in r.printed)
      and any(wake.MSG_LISTENING in p for p in r.printed) and r.audio.opened == 2, (r.out, r.audio.opened))
r = run_k([[QUIET] * 40], follow_up=True, keys=Keys(at=10))
check("a key / Mute during the follow-up -> STOPPED (wake mode off as before), released",
      r.out.kind == wake.STOPPED and r.out.message == wake.MSG_STOPPED and r.audio.opened == r.audio.closed == 1)
r = run_k([[QUIET] * 50 + [SPEECH] * 30 + [QUIET] * 15], follow_up=True)
check("a follow-up command that starts late (5 s) still gets its full length (>= 4 s of speaking)",
      r.out.kind == wake.COMMAND and chunks(r.seen["pcm"][0]).count(SPEECH) == 30, r.out)


# HANDOFF 49 (2026-11-28): "Hey SAMMI" said again inside the follow-up window, then a pause, then the command
def run_fw(scripts, texts, asr_answer, keys=None):
    clock = Clock()
    gate = wake.SpeechGate(clock=clock)
    audio = Audio(clock, scripts, gate, None)
    det = FakeDetector()
    seen = {"pcm": [], "asr": []}
    queue = list(texts)

    def tr(p):
        seen["pcm"].append(p)
        return queue.pop(0) if queue else ""

    def asr(p):
        seen["asr"].append(len(p))
        if isinstance(asr_answer, Exception):
            raise asr_answer
        return asr_answer
    printed = []
    out = wake.listen(det, stream_factory=audio.factory, keypressed=keys or Keys(), clock=clock, sleep=audio.sleep,
                      gate=gate, transcribe=tr, out=printed.append, check_ready=lambda: None, follow_up=True,
                      asr_check=asr)
    return types.SimpleNamespace(out=out, audio=audio, det=det, seen=seen, printed=printed)


r = run_fw([[QUIET] * 2 + [SPEECH] * 3 + [QUIET] * 15, [QUIET] * 3 + [SPEECH] * 3 + [QUIET] * 15], ["", "open chrome"], True)
check("follow-up holds only 'Hey SAMMI' -> the command is recorded next (not lost), without waiting for the wake word",
      r.out == wake.Outcome(wake.COMMAND, "open chrome", "") and r.det.streams == 0 and r.audio.opened == r.audio.closed == 2
      and any(wake.MSG_HEARD in p for p in r.printed) and not any(wake.MSG_LISTENING in p for p in r.printed),
      (r.out, r.det.streams, r.audio.opened, r.printed))
check("...the wake check got only that short recording (memory only)", len(r.seen["asr"]) == 1
      and r.seen["asr"][0] <= wake.FOLLOW_UP_WAKE_MAX_SECONDS * 32000, r.seen["asr"])
r = run_fw([[QUIET] * 2 + [SPEECH] * 3 + [QUIET] * 15, [QUIET] * 40], ["uh"], False, keys=Keys(at=60))
check("a follow-up sound that is NOT the wake phrase -> back to waiting for 'Hey SAMMI' (as before)",
      r.out.kind == wake.STOPPED and any(wake.MSG_LISTENING in p for p in r.printed), (r.out, r.printed))
r = run_fw([[QUIET] * 2 + [SPEECH] * 3 + [QUIET] * 15, [QUIET] * 40], [""], RuntimeError("engine"), keys=Keys(at=60))
check("a wake-check engine failure in the follow-up -> back to waiting for 'Hey SAMMI', quietly",
      r.out.kind == wake.STOPPED and any(wake.MSG_LISTENING in p for p in r.printed)
      and not any(wake.MSG_COMMAND_FAILED in p for p in r.printed), (r.out, r.printed))
r = run_fw([[QUIET] * 2 + [SPEECH] * 3 + [QUIET] * 15], ["open youtube"], True)
check("a usable follow-up command never runs the wake check", r.out == wake.Outcome(wake.COMMAND, "open youtube", "")
      and r.seen["asr"] == [], (r.out, r.seen["asr"]))
r = run_fw([[QUIET] * 2 + [SPEECH] * 45 + [QUIET] * 15, [QUIET] * 40], [""], True, keys=Keys(at=200))
check("a long (> 4 s) unusable follow-up recording is never taken as the wake phrase",
      r.out.kind == wake.STOPPED and len(r.seen["pcm"]) == 1 and len(r.seen["pcm"][0]) > 4 * 32000
      and r.seen["asr"] == [] and any(wake.MSG_LISTENING in p for p in r.printed), (r.out, r.seen["asr"]))
cl = Clock()
t0 = cl.t
gt = wake.SpeechGate(clock=cl)
gt.started()
r = run_k([[SPEECH] * 3 + [QUIET] * 15], follow_up=True, hooks={5: gt.finished}, gate=gt, clock=cl)
check("the follow-up microphone opens only after SAMMI finished speaking + 1 s (never hears its own reply)",
      r.out.kind == wake.COMMAND and r.audio.events[0][0] == "open"
      and r.audio.events[0][2] - t0 >= 0.5 + wake.SPEECH_PAUSE_SECONDS - 0.01, (t0, r.audio.events[:2]))
check("follow-up text filter: real requests pass, fillers and closers do not",
      wake.follow_up_text_usable("open chrome") and wake.follow_up_text_usable("what's the time")
      and not any(wake.follow_up_text_usable(t) for t in ("", "uh", "Thanks.", "thank you", "no", "a", "stop", "OK")))
# automatic follow-up: only in the real app (real clock), only right after a COMMAND, only within 180 s
wake._follow_up["at"] = None
# 2026-12-02 (Umer: phantom sentences; "SAMMI <command>" every time): a COMMAND no longer arms the follow-up by default
# (wake.FOLLOW_UP_AFTER_COMMAND = False; test_last_job.py A). With the switch on, the M11 behaviour is unchanged.
r = run_k([[QUIET, WAKE], [SPEECH] * 3 + [QUIET] * 15])
check("2026-12-02: by default a COMMAND does NOT arm the follow-up (next command needs the name again)",
      r.out.kind == wake.COMMAND and wake._follow_up["at"] is None and wake.FOLLOW_UP_AFTER_COMMAND is False)
wake.FOLLOW_UP_AFTER_COMMAND = True
r = run_k([[QUIET, WAKE], [SPEECH] * 3 + [QUIET] * 15])
check("a COMMAND arms the follow-up (time only, no audio or text kept)",
      r.out.kind == wake.COMMAND and wake._follow_up["at"] is not None and set(wake._follow_up) == {"at", "noise"}
      and all(isinstance(x, (int, float)) for x in wake._follow_up["noise"]))
r2 = run_k([[QUIET, WAKE], [SPEECH] * 3 + [QUIET] * 15], follow_up=None)
check("...but a test clock never gets an automatic follow-up (tests stay independent)",
      any(wake.MSG_LISTENING in p for p in r2.printed) and not any(wake.MSG_FOLLOW_UP in p for p in r2.printed))
wake._follow_up["at"] = time.monotonic()
check("real clock right after a COMMAND -> follow-up, used once only",
      wake._follow_up_due(None, time.monotonic) is True and wake._follow_up_due(None, time.monotonic) is False)
wake._follow_up["at"] = time.monotonic() - wake.FOLLOW_UP_MAX_GAP_SECONDS - 1
check("more than 180 s after the command (e.g. a long approval) -> no follow-up", wake._follow_up_due(None, time.monotonic) is False)
r = run_k([[QUIET] * 5], keys=Keys(at=3))
check("any outcome other than COMMAND (key, error, no command) disarms it", r.out.kind == wake.STOPPED and wake._follow_up["at"] is None)
wake.FOLLOW_UP_AFTER_COMMAND = False  # back to the 2026-12-02 default for the rest of this file
fake_asr = types.ModuleType("fake_local_asr_k")


def _fake_best(p):
    return "fresh only"


_fake_best.__module__ = "fake_local_asr_k"
fake_asr.best_transcript = _fake_best
fake_asr.transcript_after_wake = lambda p, s: "after wake"
fake_vosk = types.SimpleNamespace(load_model=lambda: None, transcribe_pcm=lambda p: "vosk text")


def run_real(transcriber):
    cl = Clock()
    au = Audio(cl, [[QUIET, WAKE] + [SPEECH] * 3 + [QUIET] * 15, [SPEECH] * 3 + [QUIET] * 15])
    with mock.patch.dict(sys.modules, {"fake_local_asr_k": fake_asr}), mock.patch.object(wake, "command_transcriber", transcriber), \
            mock.patch.object(wake, "_vosk", lambda: fake_vosk):
        o = wake.listen(FakeDetector(), stream_factory=au.factory, keypressed=Keys(), clock=cl, sleep=au.sleep,
                        gate=wake.SpeechGate(clock=cl), out=lambda *_: None, check_ready=lambda: None, follow_up=False)
    return o, au


o, au = run_real(_fake_best)
check("the app's local transcriber brings its own after-wake function: one-breath mode is on by itself (one stream)",
      o.text == "after wake" and au.opened == au.closed == 1, (o, au.opened))
o, au = run_real(None)
check("no local transcriber installed (plain Vosk) -> the M8 way: a NEW stream, fresh audio only",
      o.text == "vosk text" and au.opened == au.closed == 2, (o, au.opened))
check("the settings are fixed (6 s window, 180 s limit, 2 s prefix)",
      wake.FOLLOW_UP_SECONDS == 6.0 and wake.FOLLOW_UP_MAX_GAP_SECONDS == 180.0 and wake.WAKE_PREFIX_CHUNKS == 20)

print("\n== L. M11 pause fix (2026-11-25): a long pause after 'Hey SAMMI' and never 'no command'")


def run_l(scripts, keys=None, hooks=None, text="open chrome"):
    return run_k(scripts, keys=keys, hooks=hooks, text=text, quiet=True)


def pre_speech_quiet(pcm_):
    blocks = chunks(pcm_)
    return blocks.index(SPEECH) if SPEECH in blocks else len(blocks)


r = run_l([[WAKE], [QUIET] * 60 + [SPEECH] * 5 + [QUIET] * 15])
check("Umer's case: 'Hey SAMMI', a 6 s pause, then the command -> COMMAND (was 'no command' after 4 s)",
      r.out == wake.Outcome(wake.COMMAND, "open chrome", "") and chunks(r.seen["pcm"][0]).count(SPEECH) == 5, r.out)
check("...the silence before it is not sent to the engine (only the last 1 s of quiet is kept)",
      pre_speech_quiet(r.seen["pcm"][0]) <= wake.COMMAND_PREROLL_CHUNKS, pre_speech_quiet(r.seen["pcm"][0]))
r = run_l([[WAKE], [QUIET] * 105, [QUIET] * 3 + [WAKE], [SPEECH] * 3 + [QUIET] * 15])
check("'Hey SAMMI' and then nothing for 10 s -> NOTHING is said; SAMMI simply listens for 'Hey SAMMI' again",
      not any(wake.MSG_NO_COMMAND in p for p in r.printed) and sum(wake.MSG_LISTENING in p for p in r.printed) == 2
      and r.seen["pcm"] == [r.seen["pcm"][0]] if r.seen["pcm"] else False, r.printed)
check("...and the next 'Hey SAMMI' + command in the same session works (COMMAND, every stream released)",
      r.out == wake.Outcome(wake.COMMAND, "open chrome", "") and r.audio.opened == r.audio.closed == 4, (r.out, r.audio.opened))
r = run_l([[WAKE], [SPEECH] * 3 + [QUIET] * 15, [QUIET] * 40], text="", keys=Keys(at=60))
check("speech that gives no text -> also nothing said, listening goes on (a key still stops it)",
      r.out.kind == wake.STOPPED and r.seen["pcm"] and not any(wake.MSG_NO_COMMAND in p for p in r.printed)
      and sum(wake.MSG_LISTENING in p for p in r.printed) == 2, r.out)
cl = Clock()
t_start = cl.t
r = run_k([[WAKE], [QUIET] * 105, [QUIET] * 40], quiet=True, clock=cl, keys=lambda: cl.t - t_start >= 12.0)
check("a key / Mute while it quietly listens again -> STOPPED with the fixed text, released",
      r.out.kind == wake.STOPPED and r.out.message == wake.MSG_STOPPED and r.audio.opened == r.audio.closed == 3
      and sum(wake.MSG_LISTENING in p for p in r.printed) == 2, (r.out, r.audio.opened))
cl = Clock()
t_start = cl.t
# the clock jumps to ~1801.5 s after the start during the second round: past the ORIGINAL 30-minute deadline, but
# before a renewed one (~1810 s); the second round's audio ends before that (a renewed session would end in ERROR)
r = run_k([[WAKE], [QUIET] * 105, [QUIET] * 30], quiet=True, clock=cl, hooks={115: lambda: setattr(cl, "t", cl.t + 1790)})
check("quiet rounds do not renew the 30-minute session (it still ends 30 min after the start)",
      r.out.kind == wake.TIMEOUT and r.out.message == wake.MSG_TIMEOUT, (r.out, cl.t - t_start))
r = run_l([[WAKE], [QUIET] * 90 + [SPEECH] * 55 + [QUIET] * 15])
check("a command that starts late (9 s) still gets its full length",
      r.out.kind == wake.COMMAND and chunks(r.seen["pcm"][0]).count(SPEECH) == 55, r.out)
# 2026-11-26 (Umer: a spoken email was cut off): a command may last up to 30 s (was 8 s)
r = run_l([[WAKE], [QUIET] * 90 + [SPEECH] * 275 + [QUIET] * 15])
check("a long command that starts late (9 s) still gets up to 28 s of speaking (27.5 s kept whole)",
      r.out.kind == wake.COMMAND and chunks(r.seen["pcm"][0]).count(SPEECH) == 275, r.out)
r = run_l([[WAKE], [SPEECH] * 120 + [QUIET] * 15])
check("a 12 s command is no longer cut at 8 s (kept whole)",
      r.out.kind == wake.COMMAND and chunks(r.seen["pcm"][0]).count(SPEECH) == 120, r.out)
r = run_l([[WAKE], [SPEECH] * 330])
check("a command that starts at once is limited to 30 s",
      r.out.kind == wake.COMMAND and 295 <= len(r.seen["pcm"][0]) // 3200 <= 302, len(r.seen["pcm"][0]) // 3200)
check("the settings are fixed (10 s to start, 30 s at most, >= 28 s to speak, 1 s of quiet kept, quiet by default)",
      wake.COMMAND_START_SECONDS == 10.0 and wake.COMMAND_MAX_SECONDS == 30.0 and wake.COMMAND_SPEAK_SECONDS == 28.0
      and wake.COMMAND_PREROLL_CHUNKS == 10 and wake.listen.__kwdefaults__["quiet_no_command"] is True)

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} wake tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
