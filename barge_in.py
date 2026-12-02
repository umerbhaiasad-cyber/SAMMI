"""
barge_in.py -- 2026-11-26 "SAMMI stop" (Umer chose it as the next speed step, together with smart end-of-turn).

What it does: while SAMMI is SPEAKING and wake mode is on, Umer can say "SAMMI stop" (or "Sammy stop") and SAMMI stops
talking at once. The rest of the answer is still on the screen; only the voice stops.

How (everything ON THIS LAPTOP, memory only, nothing written or sent):
  - sammi_core.say() wraps speaking in guard(). Only when armed (the real app with wake mode on) guard() opens the
    microphone for exactly as long as SAMMI speaks, and feeds 100 ms chunks to the SAME local keyword spotter model the
    wake word uses (sherpa-onnx, SHA-256-checked files), configured with ONLY the two stop phrases.
  - Echo: SAMMI's own voice comes back into the microphone. The spotter reacts only to the exact phrase "SAMMI stop" /
    "Sammy stop" and with a stricter threshold (STOP_THRESHOLD) than the wake word; SAMMI's answers almost never
    contain that phrase. A false stop only ends the speech early (the text stays on screen); it never runs anything.
  - A detection sets one flag (requested()); the players (local_tts Jenny, voice/voice_fast Edge) check it every 20 ms
    and stop the sound, and no further sentence pieces are played.
  - The stop phrase is NOT a command and NOT an approval; it is never transcribed or shown, and no audio is kept.
  - Any problem (no microphone, no model, engine error) silently leaves speaking as it was before.
Turn it off with SAMMI_BARGE_IN=off in .env.
"""

import contextlib
import os
import re
import sys
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

import wake

STOP_KEYWORDS = ("▁SA M M Y ▁ST O P @SAMMY_STOP", "▁SA M M I ▁ST O P @SAMMI_STOP")
STOP_LABELS = frozenset({"SAMMY_STOP", "SAMMI_STOP"})
STOP_THRESHOLD = 0.30  # stricter than the wake word's 0.25 (SAMMI's own voice is in the microphone)
STOP_SCORE = 1.0
JOIN_SECONDS = 1.0

# Second local path (like the wake word's, M8 fix): the keyword model misses the phrase in some voices (measured with
# Jenny: it also misses "Hey Sammy" 2 of 3 times). sammi_core installs local_asr.transcribe_pcm (Parakeet 110M, on this
# laptop) here; a rolling ASR_WINDOW_CHUNKS window (memory only) is transcribed every ASR_HOP_CHUNKS while there is
# sound, and ONLY the stop phrase is looked for in the text, which is then dropped (never shown, logged or sent).
ASR_WINDOW_CHUNKS = 15  # 1.5 s
ASR_HOP_CHUNKS = 5      # every 0.5 s
ASR_GATE_RMS = 300
_STOP_TEXT_RE = re.compile(r"\b(?:sammy|sammi|sami|samy|sammie|semmy|summy|sam me)\s+(?:stop|stopp|stap|stopped)\b")
# 2026-12-02 (Umer's "last job" list: "stop SAMMI stop" did not stop unwanted replies; stop must work in English AND
# Urdu): Urdu stop words anywhere in the window (SAMMI's own English answers never contain them), as the English
# speech model writes them too ("bus karo", "rook jao"), and a plain "stop" when the window holds only a few words.
# + the forms the English model wrote for Umer's own recordings (2026-12-02, eval_run1.json): "look job" / "look j"
# (ruk jao), "bascardo" / "baskarto" / "basco" (bas karo), "chip garo" / "chub garo" / "chup garo" (chup karo),
# "semi chuk" / "samich chook" (SAMMI chup), "sem me stop" / "s me stop" (SAMMI stop).
_URDU_STOP_RE = re.compile(
    r"\b(?:(?:ruk|rook|ruck|rok|look|luk) (?:jao|ja|jaao|jaa|jayo|job|jaw|j)|ruko|rooko"
    r"|(?:bas|bus|buss) (?:karo|kar do|kardo|caro|kro|cardo|garo|karto)|bascardo|baskarto|baskardo|baskaro|basco"
    r"|(?:chup|chupp|chop|chip|chub) (?:karo|kar jao|ho jao|kro|caro|garo|gado|gardo|kardo)|khamosh|khamoosh"
    r"|band karo|band kar do|bund karo"
    r"|(?:sammy|sammi|sami|samy|semi|samich|saming|sem me|s me|sam me) (?:bas|bus|chup|chuk|chook|chk|ruko|ruk jao"
    r"|band karo|stop|stopp|stap))\b")
_PLAIN_STOP_RE = re.compile(r"\b(?:stop|stopp|stap|chup|chupp|chook|chuk|bas|buss|enough)\b")
PLAIN_STOP_MAX_WORDS = 4  # "stop", "stop stop", "okay stop", "please stop it"; never a long sentence of SAMMI's own
# ...and every word of such a short window must be one of these ("the bus stop" is NOT a stop request)
_PLAIN_STOP_WORDS = frozenset({"stop", "stopp", "stap", "chup", "chupp", "bas", "buss", "enough", "please", "ok",
                               "okay", "it", "now", "just", "talking", "sammy", "sammi", "sami", "samy", "karo",
                               "ho", "jao", "na", "yaar", "hey", "chook", "chuk", "sich", "samich", "semi"})

_stop = threading.Event()
_state = {"armed": False, "detector": None, "listening": False, "stops": 0, "asr": None}
_lock = threading.Lock()
_turn = {"depth": 0}  # 2026-12-02: >0 while one command (thinking + speaking) is being handled


def set_asr(transcribe):
    """sammi_core: the local transcriber for the second path (None = keyword spotter only)."""
    _state["asr"] = transcribe


def stop_phrase_in(text):
    """True when the (local) transcript holds a stop request: "Sammy stop", an Urdu stop word ("ruk jao", "bas
    karo", "chup karo", "band karo"), or a plain "stop" in a short window. Pure."""
    t = " ".join(re.sub(r"[^a-z ]+", " ", str(text or "").lower()).split())
    if _STOP_TEXT_RE.search(t) or _URDU_STOP_RE.search(t):
        return True
    words = t.split()
    return (bool(_PLAIN_STOP_RE.search(t)) and len(words) <= PLAIN_STOP_MAX_WORDS
            and all(w in _PLAIN_STOP_WORDS for w in words))


def wanted():
    return os.getenv("SAMMI_BARGE_IN", "on").strip().lower() not in {"off", "0", "no", "false"}


def arm(on):
    """sammi_core: True only in the real app while wake mode is on."""
    _state["armed"] = bool(on) and wanted()


def armed():
    return _state["armed"]


def requested():
    """True after "SAMMI stop" was heard during the current speech (players check this)."""
    return _stop.is_set()


def request():
    _stop.set()


class StopDetector:
    """The wake word's keyword-spotter model, loaded with ONLY the two stop phrases."""

    def __init__(self, model_path=None, engine_module=None):
        self._model_path, self._engine_module = model_path, engine_module
        self._spotter = None

    def load(self):
        if self._spotter is not None:
            return self._spotter
        engine = self._engine_module
        if engine is None:
            import sherpa_onnx as engine  # lazy
        path = Path(self._model_path) if self._model_path else wake.configured_model_path()
        files = {}
        for key, (name, expected) in wake.MODEL_FILES.items():
            f = path / name
            if not f.is_file() or wake._sha256(f) != expected:
                raise wake.WakeError(wake.MSG_MODEL_INVALID)
            files[key] = str(f)
        kw_dir = tempfile.mkdtemp(prefix="sammi_stop_")  # holds ONLY the two stop phrases (no audio), removed below
        kw_file = os.path.join(kw_dir, "keywords.txt")
        try:
            with open(kw_file, "x", encoding="utf-8") as f:
                f.write("\n".join(STOP_KEYWORDS) + "\n")
            self._spotter = engine.KeywordSpotter(
                tokens=files["tokens"], encoder=files["encoder"], decoder=files["decoder"], joiner=files["joiner"],
                keywords_file=kw_file, num_threads=1, sample_rate=wake.SAMPLE_RATE, keywords_score=STOP_SCORE,
                keywords_threshold=STOP_THRESHOLD, num_trailing_blanks=1, provider="cpu")
        finally:
            with contextlib.suppress(OSError):
                os.remove(kw_file)
            with contextlib.suppress(OSError):
                os.rmdir(kw_dir)
        return self._spotter

    def new_stream(self):
        return self.load().create_stream()

    def feed(self, stream, pcm):
        spotter = self.load()
        stream.accept_waveform(wake.SAMPLE_RATE, wake.pcm_to_floats(pcm))
        while spotter.is_ready(stream):
            spotter.decode_stream(stream)
            label = str(spotter.get_result(stream) or "").strip()
            if label:
                spotter.reset_stream(stream)
                if label in STOP_LABELS:
                    return True
        return False


def _detector():
    with _lock:
        if _state["detector"] is None:
            _state["detector"] = StopDetector()
        return _state["detector"]


def _asr_heard(asr, window):
    try:
        return stop_phrase_in(asr(b"".join(window)))
    except Exception:  # noqa: BLE001  engine problem: keyword spotter only
        return None


def _listen(done, detector, stream_factory, sleep, asr=None):
    """Runs in a thread while SAMMI speaks. Any problem ends it quietly."""
    queue = wake.ChunkQueue()
    window = deque(maxlen=ASR_WINDOW_CHUNKS)  # memory only
    since = 0
    try:
        ds = detector.new_stream()
        with stream_factory(queue):
            _state["listening"] = True
            while not done.is_set():
                chunk = queue.pop()
                if chunk is None:
                    sleep(wake.POLL_SECONDS)
                    continue
                hit = detector.feed(ds, chunk)
                if not hit and asr is not None:
                    window.append(chunk)
                    since += 1
                    if since >= ASR_HOP_CHUNKS and len(window) >= ASR_HOP_CHUNKS:
                        since = 0
                        if max(wake.rms(c) for c in list(window)[-ASR_HOP_CHUNKS:]) >= ASR_GATE_RMS:
                            heard = _asr_heard(asr, window)
                            if heard is None:
                                asr = None
                            hit = bool(heard)
                if hit:
                    _state["stops"] += 1
                    request()
                    return
    except Exception:  # noqa: BLE001  no microphone / model / engine: speaking simply goes on
        return
    finally:
        _state["listening"] = False
        window.clear()
        queue.clear()


_DEFAULT = object()


def _live_ok(stream_factory):
    """The real microphone only where /mic and wake mode may use it (mic.live_audio_allowed: the app, never tests)."""
    if stream_factory is not None:
        return True  # a test's fake stream
    mic = sys.modules.get("mic")
    allowed = getattr(mic, "live_audio_allowed", None)
    try:
        return bool(callable(allowed) and allowed())
    except Exception:  # noqa: BLE001
        return False


def in_turn():
    return _turn["depth"] > 0


def cancelled():
    """True when "stop" was heard (or the window's Stop button / Esc was used) during the command being handled now:
    SAMMI then says nothing more and runs no further action for that command."""
    return in_turn() and _stop.is_set()


@contextlib.contextmanager
def turn(active=None, detector=None, stream_factory=None, sleep=time.sleep, asr=_DEFAULT):
    """2026-12-02: wrap ONE whole command (thinking AND speaking). The stop flag is cleared once at the start and stays
    set for the rest of the command; while armed, the stop listener runs for the whole command, so "stop" also works
    while SAMMI is still thinking ("Checking ..."). Never raises."""
    if in_turn():  # nested: the outer turn already listens
        yield
        return
    _turn["depth"] += 1
    try:
        with guard(active=active, detector=detector, stream_factory=stream_factory, sleep=sleep, asr=asr,
                   _whole_turn=True):
            yield
    finally:
        _turn["depth"] -= 1
        _stop.clear()


@contextlib.contextmanager
def guard(active=None, detector=None, stream_factory=None, sleep=time.sleep, asr=_DEFAULT, _whole_turn=False):
    """Wrap ONE spoken answer. Clears the stop flag; listens for "SAMMI stop" only when active (None = armed()) and
    SAMMI_BARGE_IN is not off. Inside turn() the turn's own listener and flag are used (nothing is cleared or opened
    twice). Never raises."""
    if in_turn() and not _whole_turn:
        yield
        return
    _stop.clear()
    thread = done = None
    if (_state["armed"] if active is None else bool(active)) and wanted() and _live_ok(stream_factory):
        done = threading.Event()
        thread = threading.Thread(target=_listen, name="sammi-stop-listener", daemon=True,
                                  args=(done, detector or _detector(), stream_factory or wake.microphone_stream, sleep,
                                        _state["asr"] if asr is _DEFAULT else asr))
        thread.start()
    try:
        yield
    finally:
        if thread is not None:
            done.set()
            thread.join(JOIN_SECONDS)


def wait_or_stop(seconds, sleep=time.sleep, clock=time.monotonic):
    """Wait up to `seconds` (a sound is playing); returns True early when "SAMMI stop" was heard."""
    end = clock() + seconds
    while clock() < end:
        if _stop.is_set():
            return True
        sleep(0.02)
    return _stop.is_set()
