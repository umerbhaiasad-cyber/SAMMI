"""
test_barge_in.py -- 2026-11-26 "SAMMI stop" (barge_in.py + its hooks in sammi_core.say, local_tts, voice_fast, voice).
Run: python test_barge_in.py
Safe: no microphone, no speaker, no model, no network. The real sherpa_onnx and sounddevice are BLOCKED; the spotter,
the stream and the players are fakes.
"""

import contextlib
import os
import queue
import sys
import tempfile
import threading
import time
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
import barge_in  # noqa: E402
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


STOP = b"\x01\x02" * wake.CHUNK_SAMPLES
OTHER = b"\x00\x05" * wake.CHUNK_SAMPLES


class FakeStop:
    def __init__(self, error=None):
        self.error, self.fed = error, 0

    def new_stream(self):
        if self.error:
            raise self.error
        return object()

    def feed(self, stream, chunk):
        self.fed += 1
        return chunk == STOP


def fake_stream(chunks, opened):
    @contextlib.contextmanager
    def factory(q):
        opened.append(1)
        for c in chunks:
            q.push(c)
        try:
            yield None
        finally:
            opened.append(-1)
    return factory


def wait_for(cond, seconds=2.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


print("\n== A. settings and import")
check("only the two stop phrases, stricter than the wake word",
      barge_in.STOP_LABELS == {"SAMMY_STOP", "SAMMI_STOP"} and len(barge_in.STOP_KEYWORDS) == 2
      and barge_in.STOP_THRESHOLD > wake.KEYWORDS_THRESHOLD)
check("stop phrases use only tokens of the wake model ('▁ST O P', not a made-up '▁STOP')",
      all("▁ST O P" in k and "▁STOP" not in k for k in barge_in.STOP_KEYWORDS))
check("not armed at import; no flag set", not barge_in.armed() and not barge_in.requested())
with mock.patch.dict(os.environ, {"SAMMI_BARGE_IN": "off"}):
    barge_in.arm(True)
    check("SAMMI_BARGE_IN=off -> arm() keeps it off", not barge_in.armed())
barge_in.arm(False)

print("\n== B. guard(): listens only while speaking, only when active")
opened = []
det = FakeStop()
with barge_in.guard(active=True, detector=det, stream_factory=fake_stream([OTHER, OTHER, STOP], opened)):
    heard = wait_for(barge_in.requested)
check("'SAMMI stop' during speech -> requested()", heard)
check("the microphone stream was opened once and closed when speaking ended", opened == [1, -1], opened)
opened = []
with barge_in.guard(active=True, detector=FakeStop(), stream_factory=fake_stream([OTHER] * 5, opened)):
    time.sleep(0.15)
check("other speech (SAMMI's own voice) -> no stop", not barge_in.requested() and opened == [1, -1], opened)
opened = []
with barge_in.guard(active=False, detector=FakeStop(), stream_factory=fake_stream([STOP], opened)):
    time.sleep(0.1)
check("not active (wake mode off / tests) -> microphone never opened, no stop", opened == [] and not barge_in.requested())
barge_in.request()
with barge_in.guard(active=False):
    check("each new answer starts with the flag cleared", not barge_in.requested())
opened = []
with barge_in.guard(active=True, detector=FakeStop(error=RuntimeError("no model")), stream_factory=fake_stream([STOP], opened)):
    time.sleep(0.1)
check("engine/model problem -> speaking goes on, no stop, no crash", not barge_in.requested())


@contextlib.contextmanager
def broken_mic(q):
    raise wake.WakeError(wake.MSG_MIC_UNAVAILABLE)
    yield  # pragma: no cover


with barge_in.guard(active=True, detector=FakeStop(), stream_factory=broken_mic):
    time.sleep(0.1)
check("microphone problem -> speaking goes on, no stop", not barge_in.requested())
try:
    with barge_in.guard(active=True, detector=FakeStop(), stream_factory=fake_stream([OTHER], [])):
        raise KeyboardInterrupt
except KeyboardInterrupt:
    check("an interrupt while speaking still closes the listener (propagates unchanged)", True)
fake_mic = types.ModuleType("mic")
fake_mic.live_audio_allowed = lambda: False
with mock.patch.dict(sys.modules, {"mic": fake_mic}):
    check("the REAL microphone needs mic.live_audio_allowed() (False in tests)", not barge_in._live_ok(None))
    fake_mic.live_audio_allowed = lambda: True
    check("...and is allowed in the app", barge_in._live_ok(None))
with mock.patch.dict(sys.modules, {"mic": None}):
    check("no mic module -> never the real microphone", not barge_in._live_ok(None))

print("\n== C. wait_or_stop")
barge_in._stop.clear()
t0 = time.monotonic()
check("no stop -> waits the full time", barge_in.wait_or_stop(0.1) is False and time.monotonic() - t0 >= 0.09)
threading.Timer(0.05, barge_in.request).start()
t0 = time.monotonic()
r = barge_in.wait_or_stop(2.0)
check("stop -> returns True early", r is True and time.monotonic() - t0 < 1.0)
barge_in._stop.clear()

print("\n== D. players stop after 'SAMMI stop'")
import local_tts  # noqa: E402
import voice_fast  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    made = []

    class FakeWorker:
        def generate(self, text):
            p = os.path.join(d, f"w{len(made)}.wav")
            Path(p).write_bytes(b"RIFF")
            made.append(p)
            return p

    played = []

    def play(p):
        played.append(p)
        barge_in.request()  # Umer says "SAMMI stop" during the first piece

    long_text = " ".join(f"Sentence number {i} is long enough to be its own piece of speech for the test." for i in range(6))
    pieces = len(voice_fast.split_into_chunks(local_tts.voice.clean_for_speech(long_text)))
    with mock.patch.dict(local_tts._state, {"status": local_tts.READY, "worker": FakeWorker()}):
        barge_in._stop.clear()
        local_tts.speak(long_text, play=play)
    check("Jenny: the test answer has several pieces", pieces >= 3, pieces)
    check("Jenny: only the first piece is played after 'SAMMI stop'", len(played) == 1, played)
    check("Jenny: every made WAV file is deleted (also the ones never played)",
          wait_for(lambda: len(made) == pieces and not any(os.path.exists(p) for p in made)),
          (pieces, [p for p in made if os.path.exists(p)]))
    barge_in._stop.clear()
    played.clear()
    with mock.patch.dict(local_tts._state, {"status": local_tts.READY, "worker": FakeWorker()}):
        local_tts.speak("First sentence is here. Second sentence follows now.", play=played.append)
    check("Jenny without a stop: all pieces are played (unchanged)", len(played) == 2, played)

synth_calls, plays = [], []


def synth(text, voice_name, path):
    synth_calls.append(text)
    Path(path).write_bytes(b"ID3")


def play2(p):
    plays.append(p)
    barge_in.request()


barge_in._stop.clear()
stats = voice_fast.speak_chunked("First sentence is long enough. Second sentence is long enough too. " * 4,
                                 synth=synth, play=play2)
check("Edge (chunked): no further piece after 'SAMMI stop'", len(plays) == 1 and stats.get("stopped"), (plays, stats))
barge_in._stop.clear()

print("\n== E. sammi_core wiring")
src = Path(Path(barge_in.__file__).parent, "sammi_core.py").read_text(encoding="utf-8")
check("say() wraps speaking in barge_in.guard(active=_barge_active())",
      "with barge_in.guard(active=_barge_active()):" in src)
check("the session's wake switch is handed over through _barge_switch()",
      '_barge["wake_mode"] = _barge_switch(self.wake_mode)' in src)
import gmail_send  # noqa: E402
import sammi_core  # noqa: E402

switch = {"on": True}
with mock.patch.object(gmail_send, "live_allowed", lambda: False):
    check("tests / tools: no wake switch -> SAMMI never listens while speaking", sammi_core._barge_switch(switch) is None)
with mock.patch.object(gmail_send, "live_allowed", lambda: True):
    check("the real app: the session's own wake switch", sammi_core._barge_switch(switch) is switch)

with mock.patch.dict(sammi_core._barge, {"wake_mode": {"on": True}}):
    check("_barge_active(): wake mode on -> True", sammi_core._barge_active())
with mock.patch.dict(sammi_core._barge, {"wake_mode": {"on": False}}):
    check("_barge_active(): wake mode off -> False", not sammi_core._barge_active())
check("_barge_active(): not the real app (tests) -> False", sammi_core._barge["wake_mode"] is None
      and not sammi_core._barge_active())
outs = []
with mock.patch.object(sammi_core, "voice_on", True), mock.patch.object(sammi_core, "_speaker",
                                                                         lambda s, u: barge_in.request()), \
        mock.patch.object(sammi_core, "_out", lambda m, **k: outs.append(m)):
    sammi_core.say("Here is a long answer.", brain=None)
check("say(): after a stop a short note is shown (the answer text itself was shown first)",
      any("Here is a long answer." in o for o in outs) and any("SAMMI stop" in o for o in outs), outs)
gate = wake.speech_gate
check("say(): the speech gate is closed again after a stop", not gate.busy())
bsrc = Path(barge_in.__file__).read_text(encoding="utf-8")
check("barge_in.py never transcribes, logs, writes audio or uses the network",
      not any(w in bsrc for w in ("socket", "urllib", "requests", "logging", "print(", "write_bytes", ".wav",
                                  "import local_asr", "vosk")))
check("sammi_core hands over the LOCAL 110M transcriber for the second path",
      "barge_in.set_asr(local_asr.transcribe_pcm)" in src)

print("\n== F. second local path (transcript of a rolling window, memory only)")
for t in ("sammy stop", "Sammi, stop!", "ok sammy stop now", "SAMMY STOP"):
    check(f"stop phrase found: {t!r}", barge_in.stop_phrase_in(t))
# 2026-12-02 (Umer: "stop SAMMI stop" must work, in English and Urdu): a short window of only stop words ("stop",
# "stop sammy") and the Urdu stop words now stop too (test_last_job.py C); ordinary sentences still never do.
for t in ("stop", "stop sammy", "please stop", "ruk jao", "bas karo", "chup karo", "sammy chup"):
    check(f"stop phrase found (2026-12-02): {t!r}", barge_in.stop_phrase_in(t))
for t in ("sammy", "please stop the music sammy said", "the bus stop", "sammy is listening", "", None,
          "i stopped by the shop", "bus station"):
    check(f"no stop phrase: {t!r}", not barge_in.stop_phrase_in(t))
LOUD = (b"\x00\x10" * wake.CHUNK_SAMPLES)  # rms 4096: above the gate
asr_calls = []


def asr(pcm):
    asr_calls.append(len(pcm))
    return "sammy stop" if len(asr_calls) >= 2 else "opening youtube"


opened = []
with barge_in.guard(active=True, detector=FakeStop(), stream_factory=fake_stream([LOUD] * 12, opened), asr=asr):
    heard = wait_for(barge_in.requested)
check("keyword spotter misses, the local transcript has 'sammy stop' -> stop", heard and len(asr_calls) == 2, asr_calls)
check("the window is at most 1.5 s and transcribed every 0.5 s",
      max(asr_calls) <= barge_in.ASR_WINDOW_CHUNKS * 2 * wake.CHUNK_SAMPLES and barge_in.ASR_HOP_CHUNKS == 5, asr_calls)
asr_calls.clear()
QUIETC = b"\x00\x00" * wake.CHUNK_SAMPLES
with barge_in.guard(active=True, detector=FakeStop(), stream_factory=fake_stream([QUIETC] * 12, []), asr=asr):
    time.sleep(0.2)
check("silence -> the transcriber is never called (energy gate)", not asr_calls and not barge_in.requested())


def bad_asr(pcm):
    asr_calls.append(1)
    raise RuntimeError("engine")


asr_calls.clear()
with barge_in.guard(active=True, detector=FakeStop(), stream_factory=fake_stream([LOUD] * 12 + [STOP], []), asr=bad_asr):
    heard = wait_for(barge_in.requested)
check("transcriber error -> switched off for this answer, the keyword spotter still stops",
      heard and len(asr_calls) == 1, asr_calls)
barge_in._stop.clear()

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
