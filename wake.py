"""
wake.py -- SAMMI Milestone 8: local wake word "Hey SAMMI" / "Hey Sammy" (FOREGROUND mode only).

How it is used (main.py):  type  /wake on.  SAMMI listens ON THIS LAPTOP for "Hey SAMMI" or "Hey Sammy".
  After the wake phrase it records a FRESH, short command and turns it into text with the same offline Vosk
  function /mic uses (vosk_confirmation.transcribe_pcm). The text then goes through main.py's normal voice path,
  with exactly the /mic restrictions (from_voice=True). Press any key (or Ctrl+C) to stop; listening also stops by
  itself after SESSION_SECONDS without a wake phrase.

Two separate audio stages (never mixed):
  1. WAKE stage: a microphone stream feeds 100 ms chunks to the local keyword spotter (sherpa-onnx). The chunks live
     only in a small bounded in-memory queue (QUEUE_MAX_CHUNKS) and are dropped as soon as they are processed.
  2. COMMAND stage: after a detection the wake stream is CLOSED, its queue is cleared and the detector state is
     discarded. A NEW stream is opened for the command, so the wake phrase can never become the command audio.

Privacy: no audio and no transcript is ever written to disk, logged, or sent anywhere. There is no cloud engine and
no cloud fallback: if the engine, the model, Vosk or the microphone is unavailable, wake mode just stops with a
fixed message. The wake phrase is NOT an approval: it only starts a command recording.

Self-wake: main.say() wraps every spoken answer in speech_gate.speaking(). Listening never starts while SAMMI speaks
or within SPEECH_PAUSE_SECONDS after it finished; if speech starts while a stream is open, buffered audio and the
detector state are thrown away.

Nothing heavy happens on import: sherpa_onnx, sounddevice, msvcrt, mic and vosk_confirmation are imported lazily.
Everything that touches hardware can be replaced by a fake (see listen()'s keyword arguments), so tests never need
a microphone.
"""

import array
import contextlib
import ctypes
import hashlib
import os
import sys
import tempfile
import time
from collections import deque, namedtuple
from pathlib import Path

# ---------------------------------------------------------------------------------------------------- settings
MODEL_NAME = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
MODEL_PATH_ENV = "SAMMI_KWS_MODEL_PATH"
DEFAULT_MODEL_PATH = Path.home() / "Downloads" / "SAMMI_KWS" / MODEL_NAME
# The fp32 model files and their SHA-256 (official k2-fsa release "kws-models", archive SHA-256
# f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a). A changed file is refused. fp32 was chosen over
# the int8 files in the M8 evaluation: more wake phrases found (40/40 vs 38/40 clean) at about the same false rate and
# CPU (2.2 % vs 2.1 % of one core).
MODEL_FILES = {
    "tokens": ("tokens.txt", "FD2DED4050A55D2B1578870BA8697D02371980217806B7558BD0A5CC60F3BA53"),
    "encoder": ("encoder-epoch-12-avg-2-chunk-16-left-64.onnx",
                "063FBC1AEAE8A9B574607A331A00E60371846EF9EAA3C1D9EA48176665DFC693"),
    "decoder": ("decoder-epoch-12-avg-2-chunk-16-left-64.onnx",
                "F61EBD3EED3773A44D088D53DFAE92DBB6AEC4839F4DCAEE2D402414741663A3"),
    "joiner": ("joiner-epoch-12-avg-2-chunk-16-left-64.onnx",
               "0D7A37E749D8055223029318D6FFAE82DB1DAE2D315D0892A68BA5DAD17C1D2D"),
}
# Only these two phrases (BPE tokens of this model; "HEY" = HE+Y, "SAMMY" = SA+M+M+Y, "SAMMI" = SA+M+M+I).
KEYWORDS = ("▁HE Y ▁SA M M Y @HEY_SAMMY", "▁HE Y ▁SA M M I @HEY_SAMMI")
WAKE_LABELS = frozenset({"HEY_SAMMY", "HEY_SAMMI"})
KEYWORDS_THRESHOLD = 0.25  # measured in the M8 evaluation (see PROGRESS.md); not lowered without a new measurement
KEYWORDS_SCORE = 1.0
ENGINE_THREADS = 1

SAMPLE_RATE = 16000  # the same format as mic.py: 16 kHz, mono, signed 16-bit
CHUNK_SAMPLES = 1600  # 100 ms
QUEUE_MAX_CHUNKS = 20  # at most 2 s of audio in memory; older chunks are dropped
SESSION_SECONDS = 30 * 60  # one foreground listening session ends by itself after 30 minutes
# after SAMMI stops speaking, wait this long before listening again. 2026-11-26 (Umer: "not smooth"): 0.4 s (was 1.0 s).
# The player returns only after the sound has finished; 0.4 s still covers the sound card's buffer and the room echo.
SPEECH_PAUSE_SECONDS = 0.4
NO_AUDIO_SECONDS = 2.0  # no chunk at all for this long -> the microphone is treated as lost
SILENT_CHECK_SECONDS = 3.0  # only digital zeros for this long at the start -> muted or blocked microphone
# 2026-11-26 (Umer: a spoken email such as "it is about my leaves on the vacation ..." was cut off): a command may last
# up to 30 s (was 8 s). It still ends after COMMAND_END_SILENCE of quiet, so short commands are not slower. In a room
# so loud that quiet can never be detected (3 x room noise above the threshold cap) the old 8 s limit stays, so SAMMI
# never waits 30 s there.
COMMAND_MAX_SECONDS = 30.0
LOUD_ROOM_MAX_SECONDS = 8.0
# M11 (2026-11-25, Umer: after "Hey SAMMI" he pauses 5-6 s before the command, and SAMMI already said "no command"):
# wait 10 s for the command (was 4 s). When nothing comes, SAMMI says NOTHING and quietly goes back to waiting for
# "Hey SAMMI" (listen(quiet_no_command=True), the default); MSG_NO_COMMAND is no longer spoken by the app.
COMMAND_START_SECONDS = 10.0  # no speech within this time after the cue -> back to waiting for the wake phrase
COMMAND_SPEAK_SECONDS = 28.0  # a command that starts late still gets at least this long (the 2 s lead is unchanged)
COMMAND_PREROLL_CHUNKS = 10  # before speech starts only the last 1 s of quiet is kept (not up to 10 s of silence)
COMMAND_END_SILENCE = 1.0  # this much quiet after speech ends the command
COMMAND_MIN_RMS = 250  # speech level floor (16-bit RMS); the real floor is max(this, 3 x measured room noise)
COMMAND_MAX_RMS_THRESHOLD = 1500  # ...but never above this
# M11 voice fix (2026-11-25), measured on Umer's own M8 clips: the wake word is often recognised just before "Hey SAMMI"
# is over, so the command recording began with ~0.1 s of "...mmy"; his natural pause then ended the recording and the
# real command was lost ("I heard 'Hey SAMMI' but no command", 3 of 3 with wake_01). Speech that starts within the first
# 0.3 s and lasts at most 0.2 s before 1 s of quiet is that leftover, not a command (a real command is longer).
WAKE_TAIL_SECONDS = 0.3
WAKE_TAIL_CHUNKS = 2
# M11 smooth conversation (2026-11-25, Umer: "I want smooth conversation"; his screen recording showed him repeating
# "open YouTube / open Chrome" while SAMMI waited for "Hey SAMMI" again after every answer).
# 1. Follow-up: after a spoken command was handled (and SAMMI has finished speaking + SPEECH_PAUSE_SECONDS), SAMMI
#    listens FOLLOW_UP_SECONDS for the next command without the wake phrase, like other assistants' follow-up mode.
#    Silence, a filler sound or a closing word ("thanks") quietly returns to waiting for "Hey SAMMI". Only after a
#    COMMAND, only in the real app (tests opt in), never after a key / Mute / error, and not when the next session
#    starts more than FOLLOW_UP_MAX_GAP_SECONDS after the command (for example after a long pause on an approval card).
# 2. One breath: the last WAKE_PREFIX_CHUNKS of wake-stage audio (in memory only) are kept at the detection, so
#    "Hey SAMMI, what's the time" said without a pause is not cut. The prefix is used ONLY through local_asr's
#    transcript_after_wake: everything up to and including the LAST wake phrase in its text is thrown away, and when no
#    wake phrase is found in the text, only the fresh command recording is used (the M8 behaviour). The wake phrase
#    therefore still never becomes command text, and the result keeps every voice restriction (from_voice=True).
FOLLOW_UP_SECONDS = 6.0
FOLLOW_UP_MAX_GAP_SECONDS = 180.0
# 2026-12-02 (Umer's "last job" list: SAMMI "heard" sentences he never said, e.g. "it was a great experience"; he wants
# to say "SAMMI <command>" every time): after an answer SAMMI no longer takes the next sentence WITHOUT its name. The
# follow-up window now opens only after the window's "Tap to talk" (a deliberate click), never after a command.
FOLLOW_UP_AFTER_COMMAND = False
WAKE_PREFIX_CHUNKS = 20  # 2 s
FOLLOW_UP_IGNORED = frozenset({"uh", "um", "umm", "hmm", "hm", "mm", "mhm", "ah", "oh", "huh", "er", "eh", "the", "a"})
FOLLOW_UP_CLOSERS = frozenset({
    "thanks", "thank you", "thanks sammy", "thank you sammy", "thanks sammi", "thank you sammi", "ok thanks",
    "okay thanks", "ok thank you", "okay thank you", "no thanks", "no thank you", "that's all", "that's it",
    "never mind", "nevermind", "nothing", "no", "cancel", "stop", "ok", "okay", "bye", "goodbye"})
POLL_SECONDS = 0.02

# ---------------------------------------------------------------------------------------------------- texts
MSG_LISTENING = "Listening for 'Hey SAMMI' on this laptop... (press any key to stop)"
MSG_HEARD = "Yes? Listening for your command..."
MSG_FOLLOW_UP = "Still listening for your next command (no need to say 'Hey SAMMI')..."
MSG_STOPPED = "Wake mode stopped because a key was pressed. Type /wake on to listen again."
MSG_STOPPED_CTRL_C = "Wake mode stopped (Ctrl+C). Type /wake on to listen again."
MSG_TIMEOUT = "Wake mode stopped after 30 minutes without 'Hey SAMMI'."
MSG_NO_COMMAND = "I heard 'Hey SAMMI' but no command. Still listening."
MSG_COMMAND_FAILED = "I could not turn the command into text on this laptop. Nothing was sent. Still listening."
MSG_ENGINE_UNAVAILABLE = "The local wake-word engine is not installed, so wake mode is off. Use /mic or type instead."
MSG_MODEL_MISSING = "The local wake-word model is missing, so wake mode is off. Use /mic or type instead."
MSG_MODEL_INVALID = "The local wake-word model files do not match the expected ones, so wake mode is off."
MSG_ENGINE_FAILED = "The local wake-word engine could not start, so wake mode is off. Use /mic or type instead."
MSG_VOSK_UNAVAILABLE = "Local speech recognition (Vosk) is not available, so wake mode is off. Please type instead."
MSG_MIC_UNAVAILABLE = ("I could not use the microphone, so wake mode is off. Check Windows Settings > Privacy & "
                       "security > Microphone, and that a mic is selected.")
MSG_MIC_LOST = "The microphone stopped sending sound, so wake mode is off."
MSG_MIC_SILENT = ("The microphone is sending only silence (it may be muted or blocked in Windows privacy settings), "
                  "so wake mode is off.")
MSG_LIVE_OFF = "The live microphone is off here. Only the SAMMI app itself can use it (tests never do)."
MSG_NO_CONSOLE = "Wake mode needs an interactive console (to stop it with a key), so it was not started."
MSG_NOT_WINDOWS = "Wake mode only works on Windows for now."
MSG_UNEXPECTED = "Wake mode stopped because of an unexpected problem. Nothing was recorded or sent."

# Outcome kinds returned by listen()
COMMAND = "command"  # text holds the command (already through mic.voice_to_command)
NO_COMMAND = "no_command"  # wake heard, but no usable command: keep listening
FAILED = "failed"  # command transcription failed: keep listening
STOPPED = "stopped"  # key or Ctrl+C: wake mode off
TIMEOUT = "timeout"  # SESSION_SECONDS without a wake phrase: wake mode off
ERROR = "error"  # engine / model / Vosk / microphone problem: wake mode off
KEEP_LISTENING = frozenset({COMMAND, NO_COMMAND, FAILED})

Outcome = namedtuple("Outcome", "kind text message")


class WakeError(Exception):
    """A wake-mode problem with a fixed, user-facing message (never a path or audio detail)."""


# ---------------------------------------------------------------------------------------------------- self-wake gate
class SpeechGate:
    """Tells the listener when SAMMI is speaking. main.say() wraps speaking in speaking(); it is always closed again,
    also when speaking fails or is interrupted."""

    def __init__(self, clock=time.monotonic, pause=SPEECH_PAUSE_SECONDS):
        self._clock, self._pause = clock, pause
        self._busy = 0
        self._quiet_at = 0.0
        self.epoch = 0  # changes whenever speech starts or ends

    def started(self):
        self._busy += 1
        self.epoch += 1

    def finished(self):
        self._busy = max(0, self._busy - 1)
        self._quiet_at = self._clock() + self._pause
        self.epoch += 1

    @contextlib.contextmanager
    def speaking(self):
        self.started()
        try:
            yield
        finally:
            self.finished()

    def busy(self):
        return self._busy > 0

    def quiet(self):
        return self._busy == 0 and self._clock() >= self._quiet_at


speech_gate = SpeechGate()
# M8 fix (2026-11-16): main.main() installs local_asr.best_transcript here (a stronger LOCAL engine that falls back to
# Vosk). None = the plain local Vosk transcribe_pcm (tests, tools).
command_transcriber = None
# 2026-12-01 (approved by Umer): sammi_core installs urdu_ears.second_opinion here. It may hear a finished command a
# second time on this laptop (Whisper, for Urdu). None = off (tests, tools, SAMMI_URDU_EARS=off).
second_ear = None
# M8 fix (2026-11-16): a SECOND, local wake path for accents the small keyword model misses (Umer's voice: 1 of 9).
# main.main() installs local_asr.wake_phrase_in / local_asr.load. A rolling 2 s window (in memory only) is
# transcribed every 0.3 s, but only while there is sound (energy gate); a match counts exactly like a keyword hit.
# The window is used ONLY for detection and is discarded; the command is always recorded fresh afterwards.
asr_wake_detector = None
asr_preload = None
# 2026-11-26 smart end-of-turn (turn_end.py): sammi_core installs turn_end.default_detector() here (Silero VAD, local).
# None = off = the old fixed COMMAND_END_SILENCE rule (tests, tools, SAMMI_SMART_TURN=off, model missing or changed).
turn_detector = None
_turn = {}  # the TurnWatcher prepared for the very next _command_stage call (one listening thread only)
ASR_WINDOW_CHUNKS = 20  # 2 s
# HANDOFF 49 (2026-11-28, Umer: "Hey SAMMI must be said again and again"): every 0.3 s (was 0.5 s). The keyword spotter
# hears none of Umer's own recorded "Hey SAMMI"s, so this window decides, and whether it writes "hey sammy" depends on
# where the phrase falls inside the 2 s window; more windows = more chances. Measured with local_asr.WAKE_NEAR_RE:
# 27/27 of his near tries wake (was 69%), 0 of 234 non-wake clips; ~30 ms per check, only while someone speaks.
ASR_HOP_CHUNKS = 3  # check every 0.3 s
ASR_GATE_CHUNKS = 5  # ...when one of the last 0.5 s of chunks is loud enough (as measured)
ASR_GATE_RMS = 300  # skip quiet windows (no CPU when nobody speaks)


# ---------------------------------------------------------------------------------------------------- engine adapter
def configured_model_path():
    configured = os.environ.get(MODEL_PATH_ENV, "").strip()
    return Path(configured).expanduser() if configured else DEFAULT_MODEL_PATH


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest().upper()


def pcm_to_floats(pcm):
    """16-bit little-endian PCM bytes -> floats in [-1, 1) (what sherpa-onnx expects). Pure Python."""
    samples = array.array("h")
    samples.frombytes(bytes(pcm[: len(pcm) - (len(pcm) % 2)]))
    if sys.byteorder != "little":
        samples.byteswap()
    return [s / 32768.0 for s in samples]


def rms(pcm):
    samples = array.array("h")
    samples.frombytes(bytes(pcm[: len(pcm) - (len(pcm) % 2)]))
    if not samples:
        return 0.0
    return (sum(s * s for s in samples) / len(samples)) ** 0.5


class WakeDetector:
    """The local keyword spotter. load() is lazy and cached; feed() returns True only for the two wake phrases."""

    def __init__(self, model_path=None, threshold=KEYWORDS_THRESHOLD, score=KEYWORDS_SCORE, engine_module=None):
        self._model_path = model_path
        self._threshold, self._score = threshold, score
        self._engine_module = engine_module  # tests pass a fake; None = import sherpa_onnx lazily
        self._spotter = None
        self.load_seconds = None

    def loaded(self):
        return self._spotter is not None

    def load(self):
        if self._spotter is not None:
            return self._spotter
        engine = self._engine_module
        if engine is None:
            try:
                import sherpa_onnx as engine  # lazy: never imported at SAMMI startup
            except Exception as e:  # noqa: BLE001  missing package or broken native library
                raise WakeError(MSG_ENGINE_UNAVAILABLE) from e
        path = Path(self._model_path) if self._model_path else configured_model_path()
        files = {}
        for key, (name, expected) in MODEL_FILES.items():
            f = path / name
            if not f.is_file():
                raise WakeError(MSG_MODEL_MISSING)
            try:
                if _sha256(f) != expected:
                    raise WakeError(MSG_MODEL_INVALID)
            except OSError as e:
                raise WakeError(MSG_MODEL_MISSING) from e
            files[key] = str(f)
        t0 = time.perf_counter()
        kw_dir = tempfile.mkdtemp(prefix="sammi_wake_")  # holds ONLY the two keyword lines (no audio), removed below
        kw_file = os.path.join(kw_dir, "keywords.txt")
        try:
            with open(kw_file, "x", encoding="utf-8") as f:
                f.write("\n".join(KEYWORDS) + "\n")
            spotter = engine.KeywordSpotter(
                tokens=files["tokens"], encoder=files["encoder"], decoder=files["decoder"], joiner=files["joiner"],
                keywords_file=kw_file, num_threads=ENGINE_THREADS, sample_rate=SAMPLE_RATE,
                keywords_score=self._score, keywords_threshold=self._threshold, num_trailing_blanks=1, provider="cpu")
        except Exception as e:  # noqa: BLE001  native engine failure
            raise WakeError(MSG_ENGINE_FAILED) from e
        finally:
            with contextlib.suppress(OSError):
                os.remove(kw_file)
            with contextlib.suppress(OSError):
                os.rmdir(kw_dir)
        self._spotter = spotter
        self.load_seconds = time.perf_counter() - t0
        return spotter

    def new_stream(self):
        return self.load().create_stream()

    def feed(self, stream, pcm):
        """Give one chunk to the spotter. True when "Hey SAMMI"/"Hey Sammy" was detected (the stream is reset)."""
        spotter = self.load()
        try:
            stream.accept_waveform(SAMPLE_RATE, pcm_to_floats(pcm))
            while spotter.is_ready(stream):
                spotter.decode_stream(stream)
                label = str(spotter.get_result(stream) or "").strip()
                if label:
                    spotter.reset_stream(stream)
                    if label in WAKE_LABELS:
                        return True
        except WakeError:
            raise
        except Exception as e:  # noqa: BLE001
            raise WakeError(MSG_ENGINE_FAILED) from e
        return False


_default_detector = None


def default_detector():
    global _default_detector
    if _default_detector is None:
        _default_detector = WakeDetector()
    return _default_detector


# ---------------------------------------------------------------------------------------------------- audio
class ChunkQueue:
    """A bounded in-memory queue of raw chunks (never written anywhere). The audio callback only appends."""

    def __init__(self, max_chunks=QUEUE_MAX_CHUNKS):
        self._q = deque(maxlen=max_chunks)
        self.received = 0  # how many chunks ever arrived (numbers only)

    def push(self, chunk):
        self._q.append(bytes(chunk))
        self.received += 1

    def pop(self):
        try:
            return self._q.popleft()
        except IndexError:
            return None

    def clear(self):
        self._q.clear()

    def __len__(self):
        return len(self._q)


@contextlib.contextmanager
def microphone_stream(queue):
    """Open the default microphone (16 kHz mono int16, 100 ms blocks) and push every block into `queue`.
    The stream is stopped and closed on every exit path. Raises WakeError when it cannot be opened."""
    try:
        import sounddevice as sd  # lazy, like mic.py
    except Exception as e:  # noqa: BLE001
        raise WakeError(MSG_MIC_UNAVAILABLE) from e

    def on_audio(indata, frames, time_info, status):
        queue.push(indata)

    try:
        stream = sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=CHUNK_SAMPLES,
                                   callback=on_audio)
    except Exception as e:  # noqa: BLE001  no device, device busy, permission
        raise WakeError(MSG_MIC_UNAVAILABLE) from e
    try:
        try:
            stream.start()
        except Exception as e:  # noqa: BLE001
            raise WakeError(MSG_MIC_UNAVAILABLE) from e
        yield stream
    finally:
        with contextlib.suppress(Exception):
            stream.stop()
        with contextlib.suppress(Exception):
            stream.close()
        queue.clear()


# Stop-key handling (M8 fix 2026-11-16). The first version used msvcrt.kbhit(), which also counts key events that are
# not a deliberate "stop" (for example a Windows/Alt shortcut such as a screen-recorder hotkey, which made the live
# session stop by itself). Now only a key-DOWN event that types a character (letters, digits, Space, Enter, Esc, ...)
# with no Ctrl/Alt/Win held counts; modifier keys alone, shortcuts, key-UP, mouse, focus and window events are read and
# ignored. Events already waiting when listening starts are discarded (flush), so typing done earlier never stops it.
KEY_EVENT = 0x0001
_VK_WIN = (0x5B, 0x5C)
_VK_MODIFIERS = (0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x14, 0x90, 0x91)
_CTRL_ALT_STATE = 0x0001 | 0x0002 | 0x0004 | 0x0008  # RIGHT_ALT, LEFT_ALT, RIGHT_CTRL, LEFT_CTRL
_key_state = {"win_down": False}


def is_stop_key(event_type, key_down, vk, char, control_state, state=None):
    """Pure decision for one console input event. `state` remembers whether a Windows key is held."""
    state = _key_state if state is None else state
    if event_type != KEY_EVENT:
        return False
    if vk in _VK_WIN:
        state["win_down"] = bool(key_down)
        return False
    if not key_down or vk in _VK_MODIFIERS or state["win_down"]:
        return False
    if control_state & _CTRL_ALT_STATE:
        return False
    return bool(char) and char != "\x00"


def _console_events(max_events=64):
    """Read (and consume) waiting console input events: [(type, key_down, vk, char, control_state)]."""
    from ctypes import wintypes

    class KEY_EVENT_RECORD(ctypes.Structure):
        _fields_ = [("bKeyDown", wintypes.BOOL), ("wRepeatCount", wintypes.WORD), ("wVirtualKeyCode", wintypes.WORD),
                    ("wVirtualScanCode", wintypes.WORD), ("uChar", wintypes.WCHAR), ("dwControlKeyState", wintypes.DWORD)]

    class _EVENT(ctypes.Union):
        _fields_ = [("KeyEvent", KEY_EVENT_RECORD), ("_pad", ctypes.c_byte * 16)]

    class INPUT_RECORD(ctypes.Structure):
        _fields_ = [("EventType", wintypes.WORD), ("Event", _EVENT)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetStdHandle.restype = wintypes.HANDLE
    k32.GetNumberOfConsoleInputEvents.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.ReadConsoleInputW.argtypes = [wintypes.HANDLE, ctypes.POINTER(INPUT_RECORD), wintypes.DWORD,
                                      ctypes.POINTER(wintypes.DWORD)]
    handle = k32.GetStdHandle(-10)  # STD_INPUT_HANDLE
    waiting = wintypes.DWORD(0)
    if not k32.GetNumberOfConsoleInputEvents(handle, ctypes.byref(waiting)) or waiting.value == 0:
        return []
    count = min(int(waiting.value), max_events)
    records = (INPUT_RECORD * count)()
    read = wintypes.DWORD(0)
    if not k32.ReadConsoleInputW(handle, records, count, ctypes.byref(read)):
        return []
    out = []
    for r in records[: read.value]:
        k = r.Event.KeyEvent
        out.append((int(r.EventType), bool(k.bKeyDown), int(k.wVirtualKeyCode), k.uChar, int(k.dwControlKeyState)))
    return out


def flush_console_input():
    """Discard console input that was waiting before listening started (never raises)."""
    try:
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetStdHandle.restype = wintypes.HANDLE
        k32.FlushConsoleInputBuffer.argtypes = [wintypes.HANDLE]
        k32.FlushConsoleInputBuffer(k32.GetStdHandle(-10))
    except Exception:  # noqa: BLE001
        pass
    _key_state["win_down"] = False


def key_pressed(read_events=None):
    """True only for a deliberate stop key (see is_stop_key); every waiting event is consumed, so nothing typed here
    reaches the next input()."""
    try:
        events = (read_events or _console_events)()
    except Exception:  # noqa: BLE001  console not readable: never stop by mistake
        return False
    hit = False
    for ev in events:
        if is_stop_key(*ev):
            hit = True
    return hit


def _console_ok():
    stdin = getattr(sys, "stdin", None)
    try:
        return bool(stdin) and stdin.isatty()
    except Exception:  # noqa: BLE001
        return False


def _check_ready():
    """The same safety gates as mic.py, checked BEFORE any engine, model or device is touched."""
    if sys.platform != "win32":
        raise WakeError(MSG_NOT_WINDOWS)
    mic = sys.modules.get("mic") or __import__("mic")
    allowed = getattr(mic, "live_audio_allowed", None)
    if not callable(allowed) or not allowed():
        raise WakeError(MSG_LIVE_OFF)
    if not _console_ok():
        raise WakeError(MSG_NO_CONSOLE)


def _vosk():
    return sys.modules.get("vosk_confirmation") or __import__("vosk_confirmation")


def _to_command(text):
    mic = sys.modules.get("mic") or __import__("mic")
    convert = getattr(mic, "voice_to_command", None)
    return convert(text) if callable(convert) else str(text or "")


def _second_opinion(audio, text, after_wake=False):
    """The command's text after the optional second ear (see second_ear). Any problem keeps the first text.
    after_wake (2026-12-02): the audio starts with the 2 s before the wake phrase, so the second ear may use only the
    words after a wake phrase it heard itself (never words said before "SAMMI")."""
    if second_ear is None or not str(text or "").strip():
        return text
    try:
        try:
            return second_ear(audio, text, after_wake=after_wake) or text
        except TypeError:  # an ear without the after_wake option (tests' fakes)
            return second_ear(audio, text) or text
    except Exception:  # noqa: BLE001
        return text


# 2026-12-02 (phantom words): the command engine writes words even for pure noise (measured: 10 of 24 noise clips,
# e.g. "i don't know", "it's amazing", "the the the ..."; its engine forces a word when the model would say nothing).
# 1. The local VAD (turn_end, Silero) already hears every chunk of the command recording: when it heard NO speech at
#    all, the noise after the wake phrase is dropped -- only words said together with "SAMMI" can count.
# 2. A text that is one word repeated ("the the the ...") is never a command.
JUNK_MIN_WORDS = 3
JUNK_SAME_SHARE = 0.6


def _no_speech(watcher):
    """True only when the VAD watched the whole recording and heard no speech in it (no VAD = the old behaviour)."""
    return watcher is not None and getattr(watcher, "active", False) and getattr(watcher, "voiced_chunks", 1) == 0


def junk_text(text):
    """True for a transcript that is one word repeated or only single letters (engine noise, never a request)."""
    words = str(text or "").lower().split()
    if not words:
        return False
    if all(len(w) == 1 for w in words):
        return True
    if len(words) >= JUNK_MIN_WORDS:
        most = max(words.count(w) for w in set(words))
        return most / len(words) >= JUNK_SAME_SHARE
    return False


# ---------------------------------------------------------------------------------------------------- one session
def _wait_for_quiet(gate, keypressed, clock, sleep, deadline):
    """Wait while SAMMI speaks and for SPEECH_PAUSE_SECONDS afterwards. Returns STOPPED/TIMEOUT or None."""
    while not gate.quiet():
        if keypressed():
            return STOPPED
        if clock() >= deadline:
            return TIMEOUT
        sleep(POLL_SECONDS)
    return None


def _same_stream(wake_queue):
    """M11 one breath: a stream factory for the command stage that keeps reading the STILL-OPEN wake stream, so no audio
    is lost between the wake phrase and the command (reopening the microphone loses ~0.14 s here, measured)."""
    @contextlib.contextmanager
    def factory(queue):
        queue._q = wake_queue._q  # the command queue reads the same in-memory chunks the wake stream keeps pushing
        try:
            yield None
        finally:
            queue.clear()
    return factory


def _detected(on_wake, queue, recent, held):
    """A wake phrase was found. In the one-breath mode (on_wake given) the command is recorded right here, from the same
    open stream, with the last WAKE_PREFIX_CHUNKS of audio (memory only); the result goes into `held`."""
    if on_wake is not None:
        held.append(on_wake(queue, b"".join(recent)))
    return None


def _wake_stage(detector, stream_factory, keypressed, clock, sleep, gate, deadline, noise, asr_check=None,
                on_wake=None, held=None):
    """Listen until a wake phrase (returns None), or STOPPED / TIMEOUT. Raises WakeError on device problems.
    The wake stream is closed and its queue (and the ASR window) cleared before this returns, on every path.
    on_wake(queue, prefix) (M11 one breath, see the settings) records the command before the stream is closed."""
    asr = {"check": asr_check}
    while True:
        waited = _wait_for_quiet(gate, keypressed, clock, sleep, deadline)
        if waited:
            return waited
        queue = ChunkQueue()
        window = deque(maxlen=ASR_WINDOW_CHUNKS)  # second wake path: last 2 s, in memory only
        recent = deque(maxlen=WAKE_PREFIX_CHUNKS)  # M11: the audio around the wake phrase, in memory only
        levels = deque(maxlen=ASR_GATE_CHUNKS)
        since = 0
        restart = False
        with stream_factory(queue):
            ds = detector.new_stream()
            epoch = gate.epoch
            opened = last_chunk = clock()
            only_zeros = True
            try:
                while True:
                    if keypressed():
                        return STOPPED
                    now = clock()
                    if now >= deadline:
                        return TIMEOUT
                    if gate.epoch != epoch or not gate.quiet():
                        restart = True  # SAMMI started speaking: drop the stream, its audio and the detector state
                        break
                    chunk = queue.pop()
                    if chunk is None:
                        if now - last_chunk >= NO_AUDIO_SECONDS:
                            raise WakeError(MSG_MIC_LOST)
                        sleep(POLL_SECONDS)
                        continue
                    last_chunk = now
                    if only_zeros:
                        if any(chunk):
                            only_zeros = False
                        elif now - opened >= SILENT_CHECK_SECONDS:
                            raise WakeError(MSG_MIC_SILENT)
                    level = rms(chunk)
                    noise.append(level)
                    recent.append(chunk)
                    if detector.feed(ds, chunk):
                        return _detected(on_wake, queue, recent, held)
                    if asr["check"] is not None:
                        window.append(chunk)
                        levels.append(level)
                        since += 1
                        if since >= ASR_HOP_CHUNKS:
                            since = 0
                            if max(levels) >= ASR_GATE_RMS:  # only when someone is speaking
                                try:
                                    if asr["check"](b"".join(window)):
                                        return _detected(on_wake, queue, recent, held)
                                except Exception:  # noqa: BLE001  engine problem: keyword spotter only from now on
                                    asr["check"] = None
            finally:
                queue.clear()
                window.clear()  # the detection window (which may contain the wake phrase) is discarded
                recent.clear()
                ds = None  # the detector state (which contains the wake phrase) is discarded
        if not restart:
            return None


def _command_stage(stream_factory, keypressed, clock, sleep, noise, start_limit=COMMAND_START_SECONDS):
    """Record the command from a NEW stream. Returns (STOPPED|None, pcm_bytes). Raises WakeError on device problems.
    start_limit: how long to wait for the first speech (FOLLOW_UP_SECONDS in a follow-up)."""
    # Room level (numbers only, never audio): the 10th percentile of the last 50 wake-stage chunks, used only when at
    # least 10 exist (otherwise the wake phrase itself would dominate). The threshold is capped so a loud room cannot
    # make normal speech "silent".
    levels = sorted(noise[-50:])
    floor = levels[len(levels) // 10] if len(levels) >= 10 else 0.0
    threshold = min(COMMAND_MAX_RMS_THRESHOLD, max(COMMAND_MIN_RMS, 3.0 * floor))
    max_seconds = COMMAND_MAX_SECONDS if 3.0 * floor <= COMMAND_MAX_RMS_THRESHOLD else LOUD_ROOM_MAX_SECONDS
    queue = ChunkQueue(max_chunks=int(COMMAND_MAX_SECONDS * SAMPLE_RATE / CHUNK_SAMPLES) + 5)
    watcher = _turn.pop("next", None)  # smart end-of-turn for this recording (None = the old fixed rule only)
    parts = []
    with stream_factory(queue):
        start = last_chunk = clock()
        cue = start  # M11 pause fix: the start limit and the leftover rule count from the cue; `start` (for the 30 s
        #              limit) trails the clock by 2 s until speech begins, so a late command still gets >= 28 s
        late = COMMAND_MAX_SECONDS - COMMAND_SPEAK_SECONDS  # the 2 s lead (also for the loud-room limit)
        speech_seen, quiet_since = False, None
        speech_at, speech_chunks = None, 0  # M11 voice fix: when the first speech came (s after the cue), how long
        try:
            while True:
                if keypressed():
                    return STOPPED, b""
                now = clock()
                if not speech_seen:
                    start = max(start, now - late)
                if now - start >= max_seconds:
                    break
                if not speech_seen and now - cue >= start_limit:
                    break
                chunk = queue.pop()
                if chunk is None:
                    if watcher is not None and watcher.ready_to_end():
                        break  # smart end-of-turn: the words are finished and every chunk so far was quiet
                    if now - last_chunk >= NO_AUDIO_SECONDS:
                        raise WakeError(MSG_MIC_LOST)
                    sleep(POLL_SECONDS)
                    continue
                last_chunk = now
                parts.append(chunk)
                if not speech_seen and len(parts) > COMMAND_PREROLL_CHUNKS:
                    del parts[0]  # quiet before the command: keep only the last 1 s (memory only)
                if watcher is not None:  # the VAD sees every chunk; the words are checked only after real speech
                    watcher.step(chunk, parts, speech_seen and (speech_at > WAKE_TAIL_SECONDS
                                                                or speech_chunks > WAKE_TAIL_CHUNKS))
                if rms(chunk) >= threshold:
                    if not speech_seen:
                        speech_at = now - cue
                    speech_seen, quiet_since = True, None
                    speech_chunks += 1
                    if watcher is not None:
                        watcher.heard()
                elif speech_seen:
                    quiet_since = quiet_since if quiet_since is not None else now
                    if now - quiet_since >= (watcher.end_silence() if watcher is not None else COMMAND_END_SILENCE):
                        if speech_at <= WAKE_TAIL_SECONDS and speech_chunks <= WAKE_TAIL_CHUNKS:
                            # only the end of "Hey SAMMI" itself (heard before the phrase was over), then Umer's pause:
                            # not the command. Drop it and keep waiting (the start limit still counts from the cue).
                            parts.clear()
                            speech_seen, quiet_since, speech_at, speech_chunks = False, None, None, 0
                            continue
                        break
        finally:
            queue.clear()
    pcm = b"".join(parts) if speech_seen else b""
    parts.clear()
    return None, pcm


def _prepare_turn(make_text, clock):
    """Smart end-of-turn for the next _command_stage call. make_text(pcm) must be the SAME function that would make the
    final command text, so a finished early text can be used as it is. Returns the watcher (or None when off)."""
    _turn.pop("next", None)
    if turn_detector is None or make_text is None:
        return None
    try:
        import turn_end  # local module, no heavy import
        watcher = turn_end.TurnWatcher(turn_detector, make_text, clock, COMMAND_END_SILENCE)
    except Exception:  # noqa: BLE001  never break listening because of the smart end
        return None
    _turn["next"] = watcher
    return watcher


def _known_text(watcher):
    """The finished text the watcher already made for exactly this recording, or None."""
    if watcher is None:
        return None
    text = watcher.memo.pop("text", None)
    return text if isinstance(text, str) and text.strip() else None


# M11 follow-up state (numbers only: when the last COMMAND was returned, and the room-level numbers of that session).
_follow_up = {"at": None, "noise": []}


def follow_up_text_usable(text):
    """A follow-up transcript is used only when it is a real request: not empty, not a filler sound, not a closing word."""
    words = " ".join(str(text or "").lower().replace(",", " ").replace(".", " ").replace("!", " ").replace("?", " ").split())
    return len(words) >= 2 and words not in FOLLOW_UP_IGNORED and words not in FOLLOW_UP_CLOSERS


def _follow_up_due(follow_up, clock):
    """Consume the follow-up state. follow_up=True/False forces it (tests); None = automatic, which happens only with the
    real clock (the app), only right after a COMMAND and only within FOLLOW_UP_MAX_GAP_SECONDS."""
    at, _follow_up["at"] = _follow_up["at"], None
    if follow_up is not None:
        return bool(follow_up)
    if clock is not time.monotonic or at is None:
        return False
    return clock() - at <= FOLLOW_UP_MAX_GAP_SECONDS


# HANDOFF 49 (2026-11-28): Umer often says "Hey SAMMI" again inside the follow-up window and then pauses before the
# command. The follow-up recording then held only the wake phrase (no usable text) and the command that followed was
# lost while SAMMI went back to waiting for the wake phrase. Now such a recording counts as "Hey SAMMI" heard: the
# command is recorded next, exactly as after a normal wake (same rules, from_voice=True).
_WOKE = object()
FOLLOW_UP_WAKE_MAX_SECONDS = 4.0  # only a short recording can be "just the wake phrase"


def _only_wake_phrase(asr_check, audio):
    """True when a short follow-up recording without a usable command contains the wake phrase (local check only)."""
    if asr_check is None or not audio or len(audio) > FOLLOW_UP_WAKE_MAX_SECONDS * SAMPLE_RATE * 2:
        return False
    try:
        return bool(asr_check(audio))
    except Exception:  # noqa: BLE001  engine problem: simply wait for the wake phrase as before
        return False


def _follow_up_stage(stream_factory, keypressed, clock, sleep, gate, deadline, transcribe, asr_check=None):
    """Listen FOLLOW_UP_SECONDS for a next command without the wake phrase. Returns STOPPED, a usable command text,
    _WOKE (the recording was only "Hey SAMMI": record the command next) or "" (nothing usable: back to waiting for
    "Hey SAMMI", quietly). The audio is a NEW stream, memory only."""
    waited = _wait_for_quiet(gate, keypressed, clock, sleep, deadline)
    if waited == STOPPED:
        return STOPPED
    if waited:
        return ""
    watcher = _prepare_turn(transcribe, clock)
    stopped, pcm = _command_stage(stream_factory, keypressed, clock, sleep, list(_follow_up["noise"]),
                                  start_limit=FOLLOW_UP_SECONDS)
    if stopped:
        return STOPPED
    if not pcm or _no_speech(watcher):  # 2026-12-02: noise without any speech is never a command
        return ""
    known = _known_text(watcher)
    audio = pcm
    try:
        text = known if known is not None else transcribe(pcm)
        if follow_up_text_usable(text):
            text = _second_opinion(pcm, text)
    except Exception:  # noqa: BLE001  engine failure in a follow-up: nothing was sent, wait for the wake phrase
        return ""
    finally:
        pcm = None
    text = _to_command(text).strip()
    if not follow_up_text_usable(text) and _only_wake_phrase(asr_check, audio):
        return _WOKE
    audio = None
    return text if follow_up_text_usable(text) and not junk_text(text) else ""


def listen(detector=None, *, stream_factory=None, keypressed=None, clock=time.monotonic, sleep=time.sleep,
           gate=None, transcribe=None, out=print, check_ready=None, asr_check=None, follow_up=None,
           transcribe_after_wake=None, quiet_no_command=True):
    """One foreground listening session. Returns an Outcome; never raises (Ctrl+C included).

    Defaults are the real ones; tests replace stream_factory / keypressed / clock / sleep / detector / transcribe /
    check_ready with fakes. The command text is NEVER printed or logged here (main.py shows it like /mic does).
    M11: follow_up (None = automatic, see FOLLOW_UP_SECONDS) and transcribe_after_wake(pcm, fresh_start) (one-breath
    commands; None = local_asr's when the real local transcriber is installed, else the fresh recording only).
    quiet_no_command (default True): "Hey SAMMI" without a command is never answered with MSG_NO_COMMAND; listening
    simply goes on (same 30-minute session). False returns NO_COMMAND as in M8 (tests of the recording itself)."""
    try:
        due = _follow_up_due(follow_up, clock)
    except Exception:  # noqa: BLE001
        due = False
    session = {}  # the 30-minute session deadline, kept across quiet "no command" rounds
    while True:
        outcome = _listen(detector, stream_factory, keypressed, clock, sleep, gate, transcribe, out, check_ready,
                          asr_check, due, transcribe_after_wake, session)
        if not (quiet_no_command and outcome.kind == NO_COMMAND):
            break
        due = False  # nothing was said: wait for "Hey SAMMI" again, silently
    if outcome.kind == COMMAND and FOLLOW_UP_AFTER_COMMAND:
        try:
            _follow_up["at"] = clock()
        except Exception:  # noqa: BLE001
            _follow_up["at"] = None
    return outcome


def _listen(detector, stream_factory, keypressed, clock, sleep, gate, transcribe, out, check_ready, asr_check,
            follow_up_due, transcribe_after_wake, session=None):
    detector = detector or default_detector()
    stream_factory = stream_factory or microphone_stream
    real_keyboard = keypressed is None
    keypressed = keypressed or key_pressed
    gate = gate or speech_gate
    try:
        try:
            (check_ready or _check_ready)()
            if real_keyboard:
                flush_console_input()  # keys typed before listening started never stop it
            detector.load()  # engine + model checked BEFORE the microphone is opened
            if transcribe is None:
                vosk = _vosk()
                try:
                    vosk.load_model()  # Vosk checked BEFORE recording, like mic.listen()
                except Exception as e:  # noqa: BLE001
                    raise WakeError(MSG_VOSK_UNAVAILABLE) from e
                transcribe = command_transcriber or vosk.transcribe_pcm
                if transcribe_after_wake is None and command_transcriber is not None:
                    owner = sys.modules.get(getattr(command_transcriber, "__module__", "") or "")
                    transcribe_after_wake = getattr(owner, "transcript_after_wake", None)
            if asr_check is None and asr_wake_detector is not None:
                asr_check = asr_wake_detector
                try:
                    if asr_preload is not None:
                        asr_preload()  # load BEFORE the microphone opens (no delay at the first spoken window)
                except Exception:  # noqa: BLE001  engine/model missing: keyword spotter only
                    asr_check = None
            session = {} if session is None else session
            if "deadline" not in session:
                session["deadline"] = clock() + SESSION_SECONDS
            deadline = session["deadline"]
            woke = False  # HANDOFF 49: "Hey SAMMI" alone was said inside the follow-up window
            if follow_up_due:
                out(f"SAMMI: {MSG_FOLLOW_UP}\n")
                follow = _follow_up_stage(stream_factory, keypressed, clock, sleep, gate, deadline, transcribe,
                                          asr_check)
                if follow is _WOKE:
                    woke = True
                    follow = ""
                if follow == STOPPED:
                    return Outcome(STOPPED, "", MSG_STOPPED)
                if follow:
                    return Outcome(kind=COMMAND, text=follow, message="")
            if not woke:
                out(f"SAMMI: {MSG_LISTENING}\n")
            noise = list(_follow_up["noise"]) if woke else []
            held = []
            turn = {}  # smart end-of-turn: the watcher of this session's command recording

            def one_breath(wake_queue, prefix):  # M11: the command from the same open stream + the 2 s prefix
                out(f"SAMMI: {MSG_HEARD}\n")
                turn["w"] = _prepare_turn(lambda audio, p=prefix: transcribe_after_wake(p + audio, len(p)), clock)
                stopped_, pcm_ = _command_stage(_same_stream(wake_queue), keypressed, clock, sleep, noise)
                return stopped_, pcm_, prefix

            result = None if woke else _wake_stage(
                detector, stream_factory, keypressed, clock, sleep, gate, deadline, noise, asr_check,
                on_wake=one_breath if transcribe_after_wake is not None else None, held=held)
            if result == STOPPED:
                return Outcome(STOPPED, "", MSG_STOPPED)
            if result == TIMEOUT:
                return Outcome(TIMEOUT, "", MSG_TIMEOUT)
            if held:
                stopped, pcm, head = held.pop()
            else:  # the M8 way: a NEW stream for the command, no prefix
                out(f"SAMMI: {MSG_HEARD}\n")
                turn["w"] = _prepare_turn(transcribe, clock)
                stopped, pcm = _command_stage(stream_factory, keypressed, clock, sleep, noise)
                head = b""
            _follow_up["noise"] = noise[-50:]  # numbers only, for the next follow-up's speech level
            noise.clear()
            if stopped:
                return Outcome(STOPPED, "", MSG_STOPPED)
            if not pcm and not head:
                return Outcome(NO_COMMAND, "", MSG_NO_COMMAND)
            if _no_speech(turn.get("w")):  # 2026-12-02: no speech after the wake phrase (only noise)
                if not head:
                    return Outcome(NO_COMMAND, "", MSG_NO_COMMAND)
                pcm = b""  # only words said together with the wake phrase ("SAMMI stop") can still count
            known = _known_text(turn.get("w"))
            if known is not None:  # smart end-of-turn already made this exact text with the same transcriber
                transcribe = transcribe_after_wake = (lambda *_audio, _text=known: _text)
            try:
                text = transcribe_after_wake(head + pcm, len(head)) if head else transcribe(pcm)
                text = _second_opinion((head or b"") + pcm, text, after_wake=bool(head))
            except Exception:  # noqa: BLE001  Vosk failure: nothing was sent, keep listening
                return Outcome(FAILED, "", MSG_COMMAND_FAILED)
            finally:
                pcm = head = None
            text = _to_command(text).strip()
            if not text or junk_text(text):
                return Outcome(NO_COMMAND, "", MSG_NO_COMMAND)
            return Outcome(COMMAND, text, "")
        except WakeError as e:
            return Outcome(ERROR, "", str(e))
        except KeyboardInterrupt:
            return Outcome(STOPPED, "", MSG_STOPPED_CTRL_C)
    except KeyboardInterrupt:  # a second Ctrl+C while the first one was being handled
        return Outcome(STOPPED, "", MSG_STOPPED_CTRL_C)
    except Exception:  # noqa: BLE001  never crash SAMMI from wake mode
        return Outcome(ERROR, "", MSG_UNEXPECTED)
