"""
turn_end.py -- 2026-11-26 "smart end-of-turn" (Umer chose it as the next speed step, together with "SAMMI stop").

Problem: after Umer stops talking, SAMMI always waits a fixed COMMAND_END_SILENCE (1.0 s) of quiet before it starts
working on the command. A short, finished command such as "open YouTube" does not need that whole second.

How (everything ON THIS LAPTOP, memory only, nothing written or sent):
  1. Silero VAD (silero_vad.onnx, 629 KB, run by the sherpa-onnx SAMMI already has) tells speech from noise for every
     100 ms chunk -- better than the plain loudness level, which a fan or a keyboard can fool.
  2. When the VAD has heard no speech for EARLY_END_SILENCE (0.45 s), SAMMI turns the audio so far into text with the
     SAME local transcriber it uses for the command anyway (Canary), and looks at the words (looks_finished):
       - finished ("open youtube", "what time is it")  -> the command ends now, and that text is used directly
         (no second transcription, so the saving is the rest of the second PLUS the usual transcription time);
       - unfinished (last word "and", "the", "to", "my", ...; or a dictation such as "write an email ...")
         -> SAMMI keeps listening, and waits up to UNFINISHED_END_SILENCE (1.8 s) instead of 1.0 s, so a thinking
            pause in the middle of a sentence is no longer cut off;
       - no text / any problem -> exactly the old 1.0 s rule.
  If speech starts again while the text is being made, the early end is cancelled and recording simply goes on.

Why not the ~8 MB "turn model" (Pipecat Smart Turn) that was planned: it needs onnxruntime + numpy (about 60 MB more
packages) and a Whisper feature extractor; the words from Canary give the same "is the sentence over?" answer for
SAMMI's short commands, with nothing new installed. Turn it off with SAMMI_SMART_TURN=off in .env (old behaviour).
"""

import array
import hashlib
import os
import re
import sys
from pathlib import Path

VAD_DIR = Path(os.environ.get("USERPROFILE", "")) / "Downloads" / "SAMMI_VAD"
VAD_FILE = "silero_vad.onnx"
# Downloaded 2026-11-26 from github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx (643,854 bytes).
VAD_SHA256 = "9E2449E1087496D8D4CABA907F23E0BD3F78D91FA552479BB9C23AC09CBB1FD6"
SAMPLE_RATE = 16000
VAD_THRESHOLD = 0.5
VAD_MIN_SILENCE = 0.1   # the VAD's own "speech is over" delay; SAMMI adds EARLY_END_SILENCE on top
VAD_MIN_SPEECH = 0.1
VAD_WINDOW = 512

EARLY_END_SILENCE = 0.45       # VAD quiet this long -> look at the words (with the VAD's own delay: ~0.55 s)
UNFINISHED_END_SILENCE = 1.8   # the words are not finished -> wait up to this long (old rule: 1.0 s)
MIN_EARLY_WORDS = 1
# Measured on Umer's far clips: Canary's words change when the audio ends after only ~0.5 s of quiet (4 of 10 clips),
# so the early text is made from the recording + this many copies of the newest (quiet) chunk = the old ~1 s of quiet.
QUIET_PAD_CHUNKS = 5

FINISHED, UNFINISHED, UNKNOWN = "finished", "unfinished", "unknown"

# A command ending with one of these words is not over yet ("open the", "send it to", "set volume to").
CONTINUATION_WORDS = frozenset({
    "and", "or", "but", "so", "because", "then", "if", "when", "while", "that", "which", "who", "where",
    "the", "a", "an", "this", "these", "those", "my", "your", "his", "her", "our", "their", "its",
    "to", "of", "for", "with", "about", "in", "on", "at", "from", "by", "into", "onto", "than", "as", "like",
    "is", "are", "was", "were", "be", "am", "will", "would", "can", "could", "should",
    "um", "uh", "umm", "er", "hmm", "also", "plus", "very",
    "open", "close", "write", "send", "set", "turn", "make", "tell", "show", "search", "find", "play", "take",
})
# Dictation: Umer speaks several sentences with pauses between them, so these never end early.
DICTATION_STARTS = ("write", "email", "e-mail", "mail", "send", "draft", "compose", "note", "remember", "message",
                    "reply", "tell him", "tell her", "remind")

MSG_UNAVAILABLE = "smart end-of-turn is not available"


class TurnEndError(Exception):
    pass


def enabled():
    return os.getenv("SAMMI_SMART_TURN", "on").strip().lower() not in {"off", "0", "no", "false"}


def _words(text):
    return re.sub(r"[^a-z0-9' -]+", " ", str(text or "").lower()).split()


def looks_finished(text):
    """FINISHED / UNFINISHED / UNKNOWN for the words heard so far (pure function)."""
    raw = str(text or "").strip()
    words = _words(raw)
    if len(words) < MIN_EARLY_WORDS:
        return UNKNOWN
    joined = " ".join(words)
    if any(joined == d or joined.startswith(d + " ") for d in DICTATION_STARTS):
        return UNFINISHED
    if raw.endswith((",", "-", "...", ":")):
        return UNFINISHED
    if words[-1] in CONTINUATION_WORDS:
        return UNFINISHED
    return FINISHED


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest().upper()


def _floats(pcm):
    samples = array.array("h")
    samples.frombytes(bytes(pcm[: len(pcm) - (len(pcm) % 2)]))
    if sys.byteorder != "little":
        samples.byteswap()
    return [s / 32768.0 for s in samples]


def _rms(pcm):
    samples = array.array("h")
    samples.frombytes(bytes(pcm[: len(pcm) - (len(pcm) % 2)]))
    return (sum(s * s for s in samples) / len(samples)) ** 0.5 if samples else 0.0


class SpeechDetector:
    """Silero VAD for 100 ms chunks of 16 kHz int16 PCM. load() is lazy and checks the model hash first."""

    def __init__(self, model_dir=None, engine_module=None, expected=VAD_SHA256):
        self._model_dir = Path(model_dir) if model_dir else VAD_DIR
        self._engine_module = engine_module
        self._expected = expected
        self._vad = None

    def loaded(self):
        return self._vad is not None

    def load(self):
        if self._vad is not None:
            return self._vad
        path = self._model_dir / VAD_FILE
        try:
            if not path.is_file() or _sha256(path) != self._expected:
                raise TurnEndError(MSG_UNAVAILABLE)
        except OSError as e:
            raise TurnEndError(MSG_UNAVAILABLE) from e
        engine = self._engine_module
        try:
            if engine is None:
                import sherpa_onnx as engine  # lazy
            cfg = engine.VadModelConfig()
            cfg.silero_vad.model = str(path)
            cfg.silero_vad.threshold = VAD_THRESHOLD
            cfg.silero_vad.min_silence_duration = VAD_MIN_SILENCE
            cfg.silero_vad.min_speech_duration = VAD_MIN_SPEECH
            cfg.silero_vad.window_size = VAD_WINDOW
            cfg.sample_rate = SAMPLE_RATE
            cfg.num_threads = 1
            cfg.provider = "cpu"
            self._vad = engine.VoiceActivityDetector(cfg, buffer_size_in_seconds=35)
        except TurnEndError:
            raise
        except Exception as e:  # noqa: BLE001
            raise TurnEndError(MSG_UNAVAILABLE) from e
        return self._vad

    def reset(self):
        if self._vad is not None:
            self._vad.reset()

    def speech(self, pcm):
        """True while the VAD hears speech. Finished segments are dropped at once (memory only)."""
        vad = self.load()
        try:
            vad.accept_waveform(_floats(pcm))
            voiced = bool(vad.is_speech_detected())
            while not vad.empty():
                vad.pop()
        except Exception as e:  # noqa: BLE001
            raise TurnEndError(MSG_UNAVAILABLE) from e
        return voiced


class TurnWatcher:
    """One command recording's end-of-turn state. wake._command_stage calls step() for every chunk; it answers
    "end" (stop now, memo["text"] holds the finished text), or None (go on). end_silence() is the RMS quiet needed
    by the old rule (1.0 s, or UNFINISHED_END_SILENCE after an unfinished check). Any failure switches it off for
    this recording (old behaviour)."""

    def __init__(self, detector, make_text, clock, base_end_silence):
        self._detector, self._make_text, self._clock = detector, make_text, clock
        self._base = base_end_silence
        self.memo = {}
        self.active = True
        self._voiced_seen = False
        self._vad_quiet_since = None
        self._checked = False       # already looked at the words since the last speech
        self._unfinished = False
        self._pending = None        # finished text, valid while no new speech arrives
        self._quietest, self._quietest_level = None, 0.0  # the quietest chunk of this recording (memory only)
        self.voiced_chunks = 0  # 2026-12-02: how many 100 ms chunks the VAD heard as speech (numbers only)
        try:
            detector.reset()
        except Exception:  # noqa: BLE001
            self.active = False

    def end_silence(self):
        return UNFINISHED_END_SILENCE if (self.active and self._unfinished) else self._base

    def heard(self):
        """A loud chunk arrived: a waiting early end is void (the words are only checked again after the VAD hears
        speech again, so a noisy room never causes a transcription per chunk)."""
        self._pending = None
        self.memo.pop("text", None)

    def _speech_again(self):
        self.heard()
        self._checked = False
        self._unfinished = False

    def step(self, chunk, parts, eligible):
        """chunk: the newest 100 ms; parts: all chunks so far; eligible: speech seen and not the wake-tail case."""
        if not self.active:
            return None
        try:
            voiced = self._detector.speech(chunk)
        except Exception:  # noqa: BLE001
            self.active = False
            return None
        level = _rms(chunk)
        if self._quietest is None or level < self._quietest_level:
            self._quietest, self._quietest_level = chunk, level
        now = self._clock()
        if voiced:
            self.voiced_chunks += 1
            self._voiced_seen = True
            self._vad_quiet_since = None
            self._speech_again()
            return None
        if not (eligible and self._voiced_seen):
            return None
        if self._vad_quiet_since is None:
            self._vad_quiet_since = now
        if self._checked or now - self._vad_quiet_since < EARLY_END_SILENCE:
            return None
        self._checked = True
        try:  # padded with the quietest chunk heard, so the transcriber hears the ~1 s of quiet it always had
            text = self._make_text(b"".join(parts) + self._quietest * QUIET_PAD_CHUNKS)
        except Exception:  # noqa: BLE001  transcriber problem: the normal path tries again with the full audio
            self.active = False
            return None
        verdict = looks_finished(text)
        if verdict == FINISHED:
            self._pending = text
            self.memo["text"] = text
            self.memo["chunks"] = len(parts)
            return "pending"
        if verdict == UNFINISHED:
            self._unfinished = True
        return None

    def ready_to_end(self):
        """True when a finished text is waiting and no new speech came (called when the queue is empty)."""
        return self.active and self._pending is not None


_default = {"detector": None}


def default_detector():
    """The shared SpeechDetector, or None when switched off / not installed / changed."""
    if not enabled():
        return None
    det = _default["detector"]
    if det is None:
        det = SpeechDetector()
        try:
            det.load()
        except TurnEndError:
            return None
        _default["detector"] = det
    return det
