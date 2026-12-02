"""
mic.py -- SAMMI's ears (voice input). Push-to-talk.

How to use inside SAMMI:  type  /mic  and press Enter.
  SAMMI starts recording. Speak. Press any key (Space or Enter) to stop.
  The local Vosk model turns your voice into text ON THIS LAPTOP, and SAMMI treats it like something you typed.

Jobs:
1. pcm_to_wav(pcm, rate)  -- packs raw audio into a WAV file in memory. Pure Python,
                             so it can be tested anywhere.
2. listen(brain)          -- records from the microphone (Windows) and returns the text (local Vosk).
3. voice_to_command(text) -- turns spoken "slash forget two" into "/forget 2" (pure text, testable anywhere).

PRIVACY (final security remediation 2026-11-15): the recording NEVER leaves this laptop. It is turned into text by
the offline Vosk model (vosk_confirmation.transcribe_pcm); there is no cloud fallback. If Vosk or its model is
missing, nothing is recorded at all. Only the resulting TEXT of ordinary chat goes to Gemini, exactly like typed chat.
Nothing is saved on disk.
"""

import io
import sys
import time
import wave

SAMPLE_RATE = 16000  # 16 kHz mono is enough for speech
MAX_SECONDS = 30  # recording stops by itself after this
MIN_SECONDS = 0.4  # shorter than this counts as "heard nothing"

# AUDIO SAFETY (remediation 2026-11-14): the live microphone is OFF unless the interactive SAMMI app (main.py) calls
# allow_live_audio(), and it never starts without an interactive console (the stop key could never arrive, so a
# test would record for MAX_SECONDS). Both checks run BEFORE sounddevice is even imported.
_live_allowed = False
MSG_LIVE_OFF = "The live microphone is off here. Only the SAMMI app itself can use it (tests never do)."
MSG_NO_CONSOLE = "The microphone needs an interactive console (to stop it with a key), so it was not started."


class MicError(Exception):
    """Raised when recording fails. It carries a clear message."""


# M8 fix (2026-11-16, authorized by Umer): the interactive app may install a STRONGER LOCAL transcriber
# (local_asr.best_transcript, which falls back to this Vosk path by itself). Tests and tools never do, so they keep the
# plain Vosk path. Whatever is installed must be local: there is still no cloud engine and no cloud fallback.
_transcriber = None


def set_transcriber(fn):
    """Called once by main.main(). None (or anything not callable) restores the plain local Vosk path."""
    global _transcriber
    _transcriber = fn if callable(fn) else None


def allow_live_audio():
    """Called once by main.main() (the interactive app). Tests and tools never call it unless explicitly opted in."""
    global _live_allowed
    _live_allowed = True


def live_audio_allowed():
    return _live_allowed


def _check_live_allowed():
    if not _live_allowed:
        raise MicError(MSG_LIVE_OFF)
    stdin = getattr(sys, "stdin", None)
    try:
        interactive = bool(stdin) and stdin.isatty()
    except Exception:  # noqa: BLE001  closed or replaced stdin
        interactive = False
    if not interactive:
        raise MicError(MSG_NO_CONSOLE)


def pcm_to_wav(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    """Wrap raw 16-bit mono audio into WAV bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)  # 16-bit
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def record_pcm(max_seconds: int = MAX_SECONDS) -> bytes:
    """Record from the default microphone until a key is pressed (Windows).
    Returns raw 16-bit mono PCM bytes."""
    if sys.platform != "win32":
        raise MicError("Mic input only works on Windows for now.")
    _check_live_allowed()  # before sounddevice is imported or any device is opened
    max_seconds = max(1, min(int(max_seconds), MAX_SECONDS))  # hard upper bound
    try:
        import msvcrt

        import sounddevice as sd
    except ImportError as e:
        raise MicError("sounddevice is not installed. Run: pip install -r requirements.txt") from e

    chunks = []

    def on_audio(indata, frames, time_info, status):
        chunks.append(bytes(indata))

    try:
        with sd.RawInputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16", callback=on_audio
        ):
            print(f"SAMMI: Listening... speak now, then press Space/Enter to stop (max {max_seconds}s).")
            start = time.time()
            while time.time() - start < max_seconds:
                if msvcrt.kbhit():
                    msvcrt.getwch()  # eat the key press
                    break
                time.sleep(0.05)
    except Exception as e:
        raise MicError(
            f"Could not use the microphone: {e}\n"
            "Check Windows Settings > Privacy & security > Microphone, and that a mic is selected."
        ) from e
    return b"".join(chunks)


MSG_LOCAL_UNAVAILABLE = ("Local speech recognition (Vosk) is not available, so nothing was recorded or sent. "
                         "Please type instead.")
MSG_LOCAL_FAILED = "I could not turn the recording into text on this laptop. Nothing was sent. Please type it or try /mic again."

_NUMBER_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
# Vosk writes a spoken number as its sound-alike word (measured: "slash forget two" -> "slash forget to")
_NUMBER_WORDS.update({"to": 2, "too": 2, "for": 4, "won": 1})
_NUMBER_ARG_COMMANDS = {"/forget", "/untrust", "/voice"}


def voice_to_command(text: str) -> str:
    """Local Vosk writes words, never symbols: 'slash forget two' -> '/forget 2', 'forward slash memories' -> '/memories'.
    Only a leading 'slash' becomes '/', and only a single number word after /forget, /untrust or /voice becomes a
    digit. Anything else is returned unchanged (ordinary chat)."""
    words = str(text or "").split()
    if len(words) >= 2 and words[0].lower() == "forward" and words[1].lower() == "slash":
        words = words[1:]
    if len(words) >= 2 and words[0].lower() == "slash":
        words = ["/" + words[1].lower()] + words[2:]
        if words[0] in _NUMBER_ARG_COMMANDS and len(words) == 2 and words[1].lower() in _NUMBER_WORDS:
            words[1] = str(_NUMBER_WORDS[words[1].lower()])
    return " ".join(words)


def listen(brain=None) -> str:
    """Record, turn the speech into text LOCALLY (offline Vosk), return the text ('' if nothing was heard).
    The audio never leaves this laptop and there is NO cloud fallback: `brain` is accepted only so old callers keep
    working, and it is never used. Raises MicError (fixed texts) when Vosk is unavailable or recognition fails."""
    import vosk_confirmation  # lazy: vosk_confirmation imports this module

    _check_live_allowed()  # fail closed before the model is loaded or anything is recorded
    try:
        vosk_confirmation.load_model()  # checked BEFORE recording: no Vosk -> nothing is recorded at all
    except vosk_confirmation.VoskConfirmationError as e:
        raise MicError(MSG_LOCAL_UNAVAILABLE) from e
    pcm = record_pcm()
    seconds = len(pcm) / (SAMPLE_RATE * 2)
    if seconds < MIN_SECONDS:
        return ""
    print("SAMMI: Got it, turning it into text on this laptop...")
    try:
        text = (_transcriber or vosk_confirmation.transcribe_pcm)(pcm)
    except vosk_confirmation.VoskConfirmationError as e:
        raise MicError(MSG_LOCAL_FAILED) from e
    return voice_to_command(text)
