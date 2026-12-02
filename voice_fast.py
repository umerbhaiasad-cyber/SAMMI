"""
voice_fast.py -- SAMMI Milestone 2: speak in sentence chunks. (NEW file. voice.py is NOT changed.)

Problem measured on Umer's laptop (2026-11-03): edge-tts makes the WHOLE mp3 before anything
is played. A long answer (about 32 s of speech) took about 17 s to prepare. Gemini was not the
slow part.

Idea: cut the answer into sentences. Start making ALL pieces at once (3 at a time).
Play piece 1 as soon as it is ready, then piece 2, and so on, in order.
Making a piece takes about half as long as playing it, so the next piece is usually
ready before the current one ends.

This file reuses voice.py's own tested functions (_synthesize, _play_mp3, clean_for_speech).
If something fails, it raises voice.VoiceError, exactly like voice.speak().

Use:   import voice_fast
       stats = voice_fast.speak_chunked("Hello. This is a test.")
stats = {"chunks": n, "first_sound": seconds until sound started, "waits": [pauses before pieces 2..n], "total": seconds}
"""

import concurrent.futures
import hashlib
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import voice
from voice import VoiceError

# ---- 2026-11-26 phrase cache (Umer: "not smooth"). Measured on Umer's laptop: Edge TTS needs 1.1-3.2 s even for
# "Opening YouTube." (a new internet connection every time). SAMMI's FIXED short replies ("Opening Chrome.",
# "Screenshot saved." ...) are made once in the background at start and then played at once. Only texts SAMMI itself
# lists (prewarm) are ever cached -- never a chat answer, a name or anything Umer said -- so no conversation is stored.
CACHE_DIR = Path(tempfile.gettempdir()) / "sammi_tts_cache"
MAX_CACHED_TEXT = 80
_cache_keys = set()  # (voice name, spoken text) pairs that prewarm() made or found this run


def _cache_file(voice_name: str, text: str) -> Path:
    digest = hashlib.sha256(f"{voice_name}\n{text}".encode("utf-8")).hexdigest()[:40]
    return CACHE_DIR / f"{digest}.mp3"


def _spoken_form(text: str) -> str:
    """The exact text speak_chunked() would send for this reply (same steps as sammi_core.say + speak_chunked)."""
    return voice.clean_for_speech(voice.fix_pronunciation(text)) or ""


def cached_audio(voice_name: str, spoken: str):
    """The cached mp3 for this exact spoken text and voice, or None. Only phrases listed by prewarm() can hit."""
    if (voice_name, spoken) not in _cache_keys:
        return None
    path = _cache_file(voice_name, spoken)
    try:
        return path if path.is_file() and path.stat().st_size > 0 else None
    except OSError:
        return None


def prewarm(phrases, voice_name=None, synth=None) -> int:
    """Make (or find) the cached audio for SAMMI's fixed phrases. Runs in a background thread; never raises.
    Returns how many phrases are ready."""
    synth = synth or voice._synthesize
    voice_name = voice_name or voice.get_voice()
    ready = 0
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return 0
    for phrase in phrases:
        spoken = _spoken_form(phrase)
        if not spoken or len(spoken) > MAX_CACHED_TEXT:
            continue
        path = _cache_file(voice_name, spoken)
        try:
            if not (path.is_file() and path.stat().st_size > 0):
                fd, tmp = tempfile.mkstemp(suffix=".mp3", prefix="sammi_cache_", dir=CACHE_DIR)
                os.close(fd)
                try:
                    synth(spoken, voice_name, tmp)
                    os.replace(tmp, path)
                finally:
                    if os.path.exists(tmp):
                        os.remove(tmp)
            _cache_keys.add((voice_name, spoken))
            ready += 1
        except Exception:  # noqa: BLE001  offline / any problem: that phrase is simply spoken the normal way
            continue
    return ready

FIRST_MIN = 20        # if the first sentence is shorter than this, the next one joins it
REST_MAX = 150        # later pieces: sentences are joined up to about this many characters
LONG_SENTENCE = 250   # one sentence longer than this is cut at a comma/space
WORKERS = 3           # how many pieces are made at the same time

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")  # "3.5" is not a split: there is no space after the dot


def _cut_long(sentence: str, limit: int = LONG_SENTENCE):
    """Cut one very long sentence into parts of at most `limit` characters (comma first, then space)."""
    parts = []
    s = sentence
    while len(s) > limit:
        comma = s.rfind(", ", 0, limit)
        if comma >= limit // 2:
            cut = comma + 1  # the comma stays with the first part
        else:
            cut = s.rfind(" ", 0, limit)
            if cut <= 0:
                cut = limit
        parts.append(s[:cut].strip())
        s = s[cut:].strip()
    if s:
        parts.append(s)
    return parts


def split_into_chunks(text: str):
    """Cut the text into pieces to speak. The first piece is short (fast start).
    Returns [] for empty text. Joining the pieces with a space gives back the same words."""
    sentences = []
    for s in _SENT_SPLIT.split(text.strip()):
        s = s.strip()
        if s:
            sentences.extend(_cut_long(s))
    if not sentences:
        return []
    chunks = []
    first = sentences[0]
    i = 1
    while len(first) < FIRST_MIN and i < len(sentences):
        first += " " + sentences[i]
        i += 1
    chunks.append(first)
    cur = ""
    for s in sentences[i:]:
        if cur and len(cur) + 1 + len(s) > REST_MAX:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        chunks.append(cur)
    return chunks


def speak_chunked(text: str, synth=None, play=None) -> dict:
    """Speak the text in pieces. Same job as voice.speak(), but sound starts earlier.
    `synth` and `play` are only for tests (fake functions). Normally leave them empty."""
    if play is None:
        if sys.platform != "win32":
            raise VoiceError("Speaking only works on Windows for now.")
        play = voice._play_mp3
    synth = synth or voice._synthesize

    spoken = voice.clean_for_speech(text)
    chunks = split_into_chunks(spoken) if spoken else []
    stats = {"chunks": len(chunks), "first_sound": None, "waits": [], "total": None}
    if not chunks:
        return stats

    voice_name = voice.get_voice()
    t0 = time.perf_counter()
    hit = cached_audio(voice_name, spoken) if len(chunks) == 1 else None
    if hit is not None:  # a fixed SAMMI phrase made earlier: play it at once (no internet round trip)
        stats["first_sound"] = time.perf_counter() - t0
        stats["cached"] = True
        play(str(hit))
        stats["total"] = time.perf_counter() - t0
        return stats
    paths = []
    for _ in chunks:
        fd, p = tempfile.mkstemp(suffix=".mp3", prefix="sammi_")
        os.close(fd)
        paths.append(p)

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(WORKERS, len(chunks)))
    try:
        futures = [pool.submit(synth, c, voice_name, p) for c, p in zip(chunks, paths)]
        for i, (fut, p) in enumerate(zip(futures, paths)):
            barge = sys.modules.get("barge_in")  # 2026-11-26: after "SAMMI stop" no further piece is played
            if barge is not None and barge.requested():
                stats["stopped"] = True
                break
            t_wait = time.perf_counter()
            fut.result()  # raises VoiceError if this piece failed
            if i == 0:
                stats["first_sound"] = time.perf_counter() - t0
            else:
                stats["waits"].append(time.perf_counter() - t_wait)
            play(p)
        stats["total"] = time.perf_counter() - t0
        return stats
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
        for p in paths:
            try:
                os.remove(p)
            except OSError:
                pass
