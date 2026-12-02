"""Local, offline speech recognition for sensitive-action confirmation only.

This module records no files, imports no Gemini/brain code, and returns a transcript only.
The caller must still compare that transcript with the exact permitted phrase.
"""

import json
import os
from pathlib import Path

import mic

MODEL_NAME = "vosk-model-small-en-us-0.15"
MODEL_PATH_ENV = "SAMMI_VOSK_MODEL_PATH"
DEFAULT_MODEL_PATH = Path.home() / "Downloads" / "SAMMI_Vosk_POC" / MODEL_NAME
# Read the shared recorder's format when present; fallbacks keep main.py test doubles importable.
SAMPLE_RATE = getattr(mic, "SAMPLE_RATE", 16000)
MIN_SECONDS = getattr(mic, "MIN_SECONDS", 0.4)
MAX_SECONDS = 5


class VoskConfirmationError(Exception):
    """A local microphone or Vosk failure; callers must fail closed."""


_model = None
_model_path = None


def configured_model_path():
    """Return the local model directory, optionally overridden by an environment variable."""
    configured = os.environ.get(MODEL_PATH_ENV, "").strip()
    return Path(configured).expanduser() if configured else DEFAULT_MODEL_PATH


def load_model():
    """Load and cache the local Vosk model. No model download or network fallback is attempted."""
    global _model, _model_path
    path = configured_model_path()
    if _model is not None and _model_path == path:
        return _model
    if not path.is_dir():
        raise VoskConfirmationError(
            f"The local Vosk model folder is missing: {path}. Set {MODEL_PATH_ENV} to its folder."
        )
    try:
        from vosk import Model
    except ImportError as e:
        raise VoskConfirmationError("Vosk is not installed in SAMMI's Python environment.") from e
    try:
        loaded = Model(str(path))
    except Exception as e:  # noqa: BLE001 - malformed model or native runtime failure
        raise VoskConfirmationError("The local Vosk model could not be loaded.") from e
    _model, _model_path = loaded, path
    return _model


def transcribe_pcm(pcm, model=None):
    """Transcribe 16 kHz mono signed 16-bit PCM locally; return text or an empty string."""
    if not isinstance(pcm, (bytes, bytearray)):
        raise VoskConfirmationError("The microphone returned audio in an unsupported format.")
    if not pcm or len(pcm) % 2:
        if not pcm:
            return ""
        raise VoskConfirmationError("The microphone returned incomplete 16-bit audio samples.")
    if len(pcm) / (SAMPLE_RATE * 2) < MIN_SECONDS:
        return ""
    try:
        from vosk import KaldiRecognizer
        recognizer = KaldiRecognizer(model if model is not None else load_model(), SAMPLE_RATE)
        recognizer.AcceptWaveform(bytes(pcm))
        result = json.loads(recognizer.FinalResult())
    except VoskConfirmationError:
        raise
    except Exception as e:  # noqa: BLE001 - recognition errors cancel at the permission gate
        raise VoskConfirmationError("Local Vosk transcription failed.") from e
    if not isinstance(result, dict) or not isinstance(result.get("text", ""), str):
        raise VoskConfirmationError("Local Vosk returned an invalid transcription result.")
    return result.get("text", "").strip()


def listen_for_confirmation():
    """Record a short local confirmation sample and return its transcript.

    The existing mic recorder supplies 16 kHz mono int16 PCM and stops on a key or after
    MAX_SECONDS. Silence, very short input and an interrupt return empty text; other errors
    raise VoskConfirmationError so the permission gate cancels the pending action.
    """
    try:
        print(f"SAMMI: Local offline confirmation. Say only 'yes' or 'no'; max {MAX_SECONDS}s. Press a key to stop.")
        pcm = mic.record_pcm(max_seconds=MAX_SECONDS)
    except KeyboardInterrupt:
        return ""
    except Exception as e:  # noqa: BLE001 - microphone errors must fail closed
        raise VoskConfirmationError("The microphone could not record a confirmation.") from e
    if not isinstance(pcm, (bytes, bytearray)):
        raise VoskConfirmationError("The microphone returned audio in an unsupported format.")
    if len(pcm) / (SAMPLE_RATE * 2) < MIN_SECONDS:
        return ""
    return transcribe_pcm(pcm)
