"""
gemini_ears.py -- 2026-12-02 (Umer, after the live test "kuch bhi catch nahi kar rahi": he chose "Gemini 3 sec had").

Why: the laptop's own speech models do not understand Umer's Urdu (measured 2026-12-02 on his recordings: "chrome
kholo" -> "crown purnam" / "Croncoldo" / "kronpaldaldal"), while Gemini heard 10 of 10 of his Urdu test sentences
(2026-12-01, about 1.6 s). He had rejected Gemini earlier only because it is sometimes busy and SAMMI then did nothing.

Rule (urdu_ears.second_opinion calls this):
  - ONLY for a spoken command that SAMMI's own local rules do not understand from the laptop's text (a clear local
    command such as "open chrome" never leaves the laptop), and only the audio of that one command (memory only; the
    wake phrase and up to 2 s before it may be in it). Never a confirmation yes/no, never the wake listening.
  - HARD limit: MAX_SECONDS (3 s). No answer in time, busy, offline, any error -> None, and SAMMI uses the laptop's own
    text (Whisper / Canary) at once. A late answer is thrown away.
  - Gemini writes Urdu in Roman Urdu; the text is used like any other spoken command (every voice rule applies).
  - Nothing is saved; the audio is sent inline in one request (no file upload).
Switch off: SAMMI_GEMINI_EARS=off in .env. Real app only (tests never send anything).
"""

import io
import os
import threading
import time
import wave

MAX_SECONDS = 3.0
# Gemini refuses a request deadline under 10 s ("Minimum allowed deadline is 10s", measured 2026-12-02). The request
# therefore carries 10 s, and SAMMI's own wait (hear) stops after MAX_SECONDS; a later answer is thrown away.
SERVER_DEADLINE_MS = 10000
SWITCH_ENV = "SAMMI_GEMINI_EARS"
NO_SPEECH = "NO_SPEECH"
PROMPT = """Transcribe this audio exactly as spoken. It is a short voice command to an assistant called SAMMI.
The speaker may mix Urdu and English. Write Urdu words in Roman Urdu (English letters) and English words in English,
for example: "mera naam Ali hai". Never use Urdu or Devanagari script. Never translate.
Output ONLY the transcript. No explanation, no quotes.
If there is no clear speech, output exactly: NO_SPEECH"""

_state = {"client": None, "last_seconds": None, "last_result": None}
_lock = threading.Lock()


def enabled():
    return os.getenv(SWITCH_ENV, "on").strip().lower() not in {"off", "0", "no", "false"}


def wav_bytes(pcm, rate=16000):
    """16 kHz mono int16 PCM -> WAV bytes (memory only)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(pcm))
    return buf.getvalue()


def _client():
    with _lock:
        if _state["client"] is None:
            from google import genai
            from google.genai import types
            key = os.getenv("GEMINI_API_KEY")
            if not key:
                raise RuntimeError("no key")
            _state["client"] = genai.Client(api_key=key,
                                            http_options=types.HttpOptions(timeout=SERVER_DEADLINE_MS))
        return _state["client"]


def warm_up_in_background():
    """Make the client and open the connection now (measured 2026-12-02: the FIRST request took over 3 s, the next ones
    about 1.4 s). Sends no audio and no text of Umer's: only the model's public info is asked for once."""
    def quietly():
        try:
            client = _client()
            import brain
            client.models.get(model=os.getenv("GEMINI_MODEL", brain.DEFAULT_MODEL))
        except Exception:  # noqa: BLE001  offline / no key: the first command simply connects itself
            pass

    thread = threading.Thread(target=quietly, daemon=True, name="sammi-gemini-ears-warmup")
    thread.start()
    return thread


def _ask_gemini(pcm):
    from google.genai import types
    import brain
    model = os.getenv("GEMINI_MODEL", brain.DEFAULT_MODEL)
    thinking = brain.read_thinking_level(os.getenv("SAMMI_THINKING"))
    config = types.GenerateContentConfig(
        temperature=0.0, max_output_tokens=200,
        thinking_config=types.ThinkingConfig(thinking_level=thinking) if thinking else None)
    reply = _client().models.generate_content(
        model=model, config=config,
        contents=[types.Part.from_bytes(data=wav_bytes(pcm), mime_type="audio/wav"), PROMPT])
    return str(reply.text or "").strip()


def clean(text):
    """Gemini's reply -> the transcript, or "" for no speech / an empty or overlong reply."""
    t = " ".join(str(text or "").split()).strip().strip('"').strip("'").strip()
    if not t or t.upper().rstrip(".") == NO_SPEECH or len(t) > 400:
        return ""
    return t


def hear(pcm, ask=None, max_seconds=MAX_SECONDS, clock=time.monotonic):
    """The command's transcript from Gemini, or None when it did not come within max_seconds (or any problem).
    Never raises and never waits longer than max_seconds."""
    if not enabled() or not pcm:
        return None
    box = {}

    def work():
        try:
            box["text"] = (ask or _ask_gemini)(pcm)
        except Exception as e:  # noqa: BLE001  busy, offline, quota, key ... -> the laptop's own text
            box["error"] = type(e).__name__

    start = clock()
    worker = threading.Thread(target=work, daemon=True, name="sammi-gemini-ears")
    worker.start()
    worker.join(max_seconds)
    _state["last_seconds"] = round(clock() - start, 2)
    if worker.is_alive() or "text" not in box:  # too late (the answer is thrown away) or failed
        _state["last_result"] = "late" if worker.is_alive() else box.get("error", "failed")
        return None
    _state["last_result"] = "ok"
    return clean(box["text"])
