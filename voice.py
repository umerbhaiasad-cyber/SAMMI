"""
voice.py -- SAMMI's voice (speaking out loud).

Three jobs:
1. clean_for_speech(text)   -- removes emoji, markdown and links so the voice sounds clean.
2. fix_pronunciation(text)  -- spells names the way the voice says them correctly
                               (Umer -> Omer, SAMMI -> Sammy).
   Both only change text. They speak nothing, so they can be tested anywhere.
3. speak(text)              -- actually speaks. Windows only.

How it works:
- edge-tts (free, needs internet) turns the text into an mp3 (Microsoft neural voice).
- The mp3 is played with Windows' own player (winmm / MCI), so no extra package is needed.
- The mp3 is a temp file and is deleted after speaking.

To change the voice, write this in .env:   SAMMI_VOICE=en-GB-SoniaNeural
(run test_voice.py, listen to a few voices, and pick the one you like.)
To use an Urdu voice instead, write in .env:   SAMMI_SPEECH=ur

If anything goes wrong with the voice (internet, player, package), the chat does not stop.
You only get a short message.
"""

import asyncio
import contextlib
import ctypes
import os
import re
import sys
import tempfile
import time

DEFAULT_VOICE_EN = "en-GB-SoniaNeural"  # English, female, British (default, Umer's pick)
DEFAULT_VOICE_UR = "ur-PK-UzmaNeural"  # Urdu, female. Reads Urdu script, not Roman Urdu.
MAX_CHARS = 600  # a long answer is not spoken fully, otherwise the wait is too long


class VoiceError(Exception):
    """Raised when speaking fails. It carries a clear message."""


# --- 1) Cleaning the text (speaks nothing) -------------------------------------

_URL = re.compile(r"https?://\S+")
_EMOJI = re.compile(
    "["
    "\U00010000-\U0010ffff"  # most emoji
    "☀-➿"  # small symbols (heart, star, check mark, etc.)
    "︀-️"  # emoji selector
    "‍"  # emoji joiner
    "]+"
)
_MARKDOWN = re.compile(r"[*_`#>~|]+")
_SPACES = re.compile(r"\s+")


def clean_for_speech(text: str) -> str:
    """Clean the text for speaking. Returns '' if nothing is left to say."""
    t = _URL.sub(" ", text)
    t = _EMOJI.sub(" ", t)
    t = _MARKDOWN.sub(" ", t)
    t = _SPACES.sub(" ", t).strip()
    if len(t) > MAX_CHARS:
        cut = t[:MAX_CHARS]
        # cut at the end of a sentence, otherwise at the last word
        stops = [cut.rfind(c) for c in ".!?"]
        end = max(stops)
        if end < MAX_CHARS // 2:
            end = cut.rfind(" ")
        t = cut[: end + 1] if end > 0 else cut
        t = t.strip()
    return t


_UMER = re.compile(r"\bUmer\b", re.IGNORECASE)
_SAMMI = re.compile(r"\bSAMMI\b", re.IGNORECASE)


def fix_pronunciation(text: str) -> str:
    """The English voice says 'Umer' wrongly, so write it as 'Omer'. SAMMI -> Sammy.
    Only the spoken text changes. The text on screen stays as it is."""
    t = _UMER.sub("Omer", text)
    t = _SAMMI.sub("Sammy", t)
    return t


# The 3 voices you can switch between while chatting: type "/voice 1", "/voice 2", "/voice 3".
# Edit this list to change them (voice name, short label). Sonia is #1 (Umer's pick).
VOICE_CHOICES = [
    ("en-GB-SoniaNeural", "Sonia (British)"),
    ("en-US-AriaNeural", "Aria (American)"),
    ("en-US-JennyNeural", "Jenny (American)"),
]

_selected = ""  # the voice picked with "/voice 1|2|3" (lasts until you close SAMMI)


def set_voice(number: int) -> str:
    """Select voice number 1..len(VOICE_CHOICES). Returns its label."""
    global _selected
    name, label = VOICE_CHOICES[number - 1]
    _selected = name
    return label


def get_voice() -> str:
    """Priority: voice picked in chat > SAMMI_VOICE in .env > default."""
    if _selected:
        return _selected
    urdu = os.getenv("SAMMI_SPEECH", "en").strip().lower() == "ur"
    default = DEFAULT_VOICE_UR if urdu else DEFAULT_VOICE_EN
    return os.getenv("SAMMI_VOICE", "").strip() or default


# --- 2) Speaking (Windows only) --------------------------------------------------


def _synthesize(text: str, voice: str, path: str) -> None:
    try:
        import edge_tts
    except ImportError as e:
        raise VoiceError(
            "edge-tts is not installed. Run: pip install -r requirements.txt"
        ) from e

    async def _run():
        await edge_tts.Communicate(text, voice).save(path)

    try:
        asyncio.run(_run())
    except Exception as e:
        raise VoiceError(
            f"Could not make the audio (check internet or the voice name, voice={voice}): {e}"
        ) from e
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        raise VoiceError(f"The audio file came out empty (voice={voice}). Check the voice name.")


def _play_mp3(path: str) -> None:
    """Play the mp3 with Windows MCI and wait until it finishes."""
    winmm = ctypes.windll.winmm
    alias = "sammi_voice"

    def mci(command: str) -> None:
        buf = ctypes.create_unicode_buffer(256)
        err = winmm.mciSendStringW(command, buf, 255, 0)
        if err:
            msg = ctypes.create_unicode_buffer(256)
            winmm.mciGetErrorStringW(err, msg, 255)
            raise VoiceError(f"Player error: {msg.value or err}")

    mci(f'open "{path}" type mpegvideo alias {alias}')
    try:
        barge = sys.modules.get("barge_in")  # 2026-11-26 "SAMMI stop" (only when the app loaded it)
        if barge is None:
            mci(f"play {alias} wait")
        else:  # play without blocking and check every 20 ms whether Umer said "SAMMI stop"
            info = ctypes.create_unicode_buffer(64)
            winmm.mciSendStringW(f"set {alias} time format milliseconds", None, 0, 0)
            length = 0.0
            if not winmm.mciSendStringW(f"status {alias} length", info, 63, 0):
                with contextlib.suppress(ValueError):
                    length = int(info.value) / 1000.0
            mci(f"play {alias}")
            start, seen = time.monotonic(), False
            while time.monotonic() - start < (length + 1.0 if length > 0 else 120.0):
                if barge.requested():
                    winmm.mciSendStringW(f"stop {alias}", None, 0, 0)
                    break
                playing = not winmm.mciSendStringW(f"status {alias} mode", info, 63, 0) and info.value == "playing"
                if seen and not playing:
                    break  # the sound has finished
                seen = seen or playing
                time.sleep(0.02)
    finally:
        winmm.mciSendStringW(f"close {alias}", None, 0, 0)


def speak(text: str) -> None:
    """Speak the text. On a problem it raises VoiceError (the caller shows a short message)."""
    if sys.platform != "win32":
        raise VoiceError("Speaking only works on Windows for now.")
    spoken = clean_for_speech(text)
    if not spoken:
        return
    fd, path = tempfile.mkstemp(suffix=".mp3", prefix="sammi_")
    os.close(fd)
    try:
        _synthesize(spoken, get_voice(), path)
        _play_mp3(path)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
