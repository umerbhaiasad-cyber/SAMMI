"""
urdu_ears.py -- 2026-12-01: a SECOND ear for Urdu (approved by Umer: "Haan, laga ke test karo"). Runs only on this
laptop (sherpa-onnx + Whisper large-v3-turbo, int8); no audio is ever sent anywhere.

Why: the command engine (Canary, local_asr.py) does not know Urdu ("pakistan ka capital kya hai" -> "Baghdish Sangha
Capital Jaheh"). Measured on Umer's own recordings (_testing\\whisper_20261201): local Whisper is no better than Canary
in English and only gets about half of the Urdu sentences, so it never replaces Canary. The rule:
  1. Canary hears the command first. A clear local command ("open chrome", "what's the volume") is used at once.
  2. Otherwise Whisper hears the same audio (language auto, about 2 s). Its text is used ONLY when Whisper itself
     recognised Urdu or Hindi; on 27 of Umer's English clips it never did, so English keeps Canary's text.
  3. Any problem (model missing or changed, engine error, empty text) keeps Canary's text.
Whisper writes Hindi in Devanagari, which Umer never wants to see: it is turned into Roman Urdu here. Urdu script is
left as it is. The wake phrase and the sensitive yes/no confirmations never use this module.
Switch it off with SAMMI_URDU_EARS=off in .env. Nothing heavy happens on import.
"""

import os
import re
import threading
from pathlib import Path

import local_asr

# Official k2-fsa release "asr-models", archive sherpa-onnx-whisper-turbo.tar.bz2 (SHA-256 b11acbbc...4f22 = the
# release's checksum.txt, downloaded 2026-12-01 with Umer's approval). Whisper is MIT licensed (OpenAI).
MODEL_NAME = "sherpa-onnx-whisper-turbo"
MODEL_PATH_ENV = "SAMMI_URDU_ASR_MODEL_PATH"
SWITCH_ENV = "SAMMI_URDU_EARS"
DEFAULT_MODEL_PATH = Path.home() / "Downloads" / "SAMMI_ASR" / MODEL_NAME
MODEL_FILES = {
    "encoder": ("turbo-encoder.int8.onnx", "B02DCDF54F348741E93FE732B67D933C8DCB6735655F710640143081DB38878B"),
    "decoder": ("turbo-decoder.int8.onnx", "20ACCD02388482EB3A46BD615631ADFDC85E1EB2C7DB9EA3F02A40FFE6B81547"),
    "tokens": ("turbo-tokens.txt", "B34B360DBB493E781E479794586D661700670D65564001F23024971D1F2FA126"),
}
THREADS = 4  # measured: 2.0-2.6 s per command with 4 threads, about 3 s or more with 2
URDU_LANGUAGES = frozenset({"ur", "hi"})
MAX_SECONDS = 30.0  # Whisper hears at most 30 s; a longer recording keeps its newest 30 s

# 2026-12-02 (Umer chose "Gemini 3 sec had"): sammi_core installs gemini_ears.hear here in the real app. It is asked
# FIRST for a command the local rules do not understand (at most 3 s); None / no text -> Whisper as before.
# None = off (tests, tools, SAMMI_GEMINI_EARS=off). This module itself never uses the network.
cloud_ear = None
_recognizer = None
_load_error = None
_lock = threading.Lock()  # the background load and the first command may ask at the same time


def enabled():
    return os.getenv(SWITCH_ENV, "on").strip().lower() not in {"off", "0", "no", "false"}


def configured_model_path():
    configured = os.environ.get(MODEL_PATH_ENV, "").strip()
    return Path(configured).expanduser() if configured else DEFAULT_MODEL_PATH


def load(engine_module=None):
    """Load and cache Whisper. Raises local_asr.LocalAsrError (fixed text); a failed load is remembered."""
    global _recognizer, _load_error
    with _lock:
        if _recognizer is not None:
            return _recognizer
        if _load_error is not None and engine_module is None:
            raise local_asr.LocalAsrError(_load_error)
        try:
            engine = engine_module
            if engine is None:
                try:
                    import sherpa_onnx as engine
                except Exception as e:  # noqa: BLE001
                    raise local_asr.LocalAsrError("The local speech engine is not installed.") from e
            files = local_asr._checked_files(configured_model_path(), MODEL_FILES, "Urdu speech model")
            try:
                rec = engine.OfflineRecognizer.from_whisper(
                    encoder=files["encoder"], decoder=files["decoder"], tokens=files["tokens"],
                    language="", task="transcribe", num_threads=THREADS)  # "" = Whisper finds the language itself
            except Exception as e:  # noqa: BLE001
                raise local_asr.LocalAsrError("The local Urdu speech engine could not start.") from e
        except local_asr.LocalAsrError as e:
            if engine_module is None:
                _load_error = str(e)
            raise
        _recognizer = rec
        return rec


def start_in_background():
    """Load Whisper while SAMMI starts (about 3 s, about 1.4 GB), so the first Urdu command does not wait for it."""
    def quietly():
        try:
            load()
        except local_asr.LocalAsrError:
            pass  # SAMMI keeps Canary only

    thread = threading.Thread(target=quietly, daemon=True, name="sammi-urdu-ears")
    thread.start()
    return thread


def hear(pcm, recognizer=None):
    """16 kHz mono int16 PCM -> (language code, text as Whisper wrote it). Raises LocalAsrError."""
    rec = recognizer or load()
    newest = bytes(pcm)[-int(MAX_SECONDS * local_asr.SAMPLE_RATE) * 2:]
    try:
        stream = rec.create_stream()
        stream.accept_waveform(local_asr.SAMPLE_RATE, local_asr._floats(newest))
        rec.decode_stream(stream)
        result = stream.result
        language = str(getattr(result, "lang", "") or "").strip().lower().strip("<|>")
        return language, str(result.text or "").strip()
    except Exception as e:  # noqa: BLE001
        raise local_asr.LocalAsrError("Local Urdu recognition failed.") from e


# ---------------------------------------------------------------------------------- Devanagari -> Roman Urdu
_CONSONANTS = dict(zip(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ",
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l w sh sh s h l".split()))
# The eight dotted letters (U+0958..U+095F) are built from their numbers on purpose: typed literally they can be
# saved as TWO characters (letter + dot), which silently turned every "ka" into "qa".
_CONSONANTS.update(zip(map(chr, range(0x0958, 0x0960)), "q kh gh z r rh f y".split()))
_WITH_NUKTA = {"k": "q", "g": "gh", "j": "z", "d": "r", "dh": "rh", "ph": "f"}
_VOWELS = dict(zip("अआइईउऊऋएऐओऔऑऍ", "a a i i u u ri e ai o au o e".split()))
_MATRAS = dict(zip("ािीुूृेैोौॉॅ", "a i i u u ri e ai o au o e".split()))
_VIRAMA, _NUKTA, _VISARGA = "्", "़", "ः"
_NASALS = ("ँ", "ं")
_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}
_DANDAS = ("।", "॥")
_DEVANAGARI_WORD_RE = re.compile("[ऀ-ॣ]+")
_USUAL_SPELLING = {"men": "mein", "main": "main", "nahin": "nahin", "yah": "yeh"}


def _roman_word(word):
    sounds = []  # [consonant, vowel, the vowel is the unwritten "a", ending]
    for ch in word:
        if ch in _CONSONANTS:
            sounds.append([_CONSONANTS[ch], "a", True, ""])
        elif ch in _VOWELS:
            sounds.append(["", _VOWELS[ch], False, ""])
        elif ch in _MATRAS and sounds:
            sounds[-1][1], sounds[-1][2] = _MATRAS[ch], False
        elif ch == _VIRAMA and sounds:
            sounds[-1][1], sounds[-1][2] = "", False
        elif ch == _NUKTA and sounds:
            sounds[-1][0] = _WITH_NUKTA.get(sounds[-1][0], sounds[-1][0])
        elif ch in _NASALS and sounds:
            sounds[-1][3] += "n"
        elif ch == _VISARGA and sounds:
            sounds[-1][3] += "h"
    if len(sounds) > 1 and sounds[-1][2] and not sounds[-1][3]:
        sounds[-1][1] = ""  # the last unwritten "a" is not spoken: "कर" = kar
    for i in range(len(sounds) - 2, 0, -1):  # nor one between two spoken syllables: "करते" = karte
        if (sounds[i][2] and not sounds[i][3] and sounds[i - 1][1]
                and sounds[i + 1][0] and sounds[i + 1][1]):
            sounds[i][1] = ""
    out = "".join(c + v + tail for c, v, _unwritten, tail in sounds)
    return _USUAL_SPELLING.get(out, out)


def roman(text):
    """The text with every Devanagari word written in Roman letters; all other characters stay."""
    t = str(text or "")
    for danda in _DANDAS:
        t = t.replace(danda, ".")
    t = "".join(_DIGITS.get(ch, ch) for ch in t)
    return _DEVANAGARI_WORD_RE.sub(lambda m: _roman_word(m.group(0)), t)


# --------------------------------------------------------------------------------------------- the command text
_WAKE_RE = re.compile(
    r"(?:\b(?:hey|he|hay|hi|okay|ok|ay)[\s,]+(?:sammy|sammi|sami|samy|sammie|semmy|saimi|semi)\b"
    r"|(?:ہے|ہی|ہائے|اے)\s*(?:سیمی|سامی|سمی|سیمّی))"
    r"[\s,.!?۔،؟]*", re.IGNORECASE)
# 2026-12-02: "SAMMI <command>" without "hey" (the name alone, as Whisper writes it in Roman / Hindi / Urdu script)
_BARE_WAKE_RE = re.compile(r"(?:\b(?:sammy|sammi|sammie|samy|saimi|saami|sami|saming)\b|سیمی|سامی|سیمّی)[\s,.!?۔،؟]*",
                           re.IGNORECASE)
# 2026-12-02, measured on Umer's own recordings (urdu_ear_on_lastjob_voice.py): Whisper writes his "SAMMI" at the start
# as "prami", "wyami", "samin", "semih", "semi" ... ("prami yeh band kar do"). When no name form above is found, a FIRST
# word that sounds like the name is taken as the name.
_NAMEISH_FIRST_RE = re.compile(r"^\s*[a-z]*(?:sam|sem|sim|ami|emi|amy|ammi|emmi)[a-z]*[\s,.!?۔،؟-]+", re.IGNORECASE)
_EDGE_PUNCTUATION = " \t\r\n.,!?;:\"'۔،؟؛-"


def command_text(heard, after_wake=False):
    """Whisper's Urdu / Hindi text -> the command: Roman letters for Hindi, only what follows the wake phrase, lower
    case, no punctuation at the ends. after_wake (2026-12-02): the audio began BEFORE the wake phrase, so a text in
    which Whisper did not hear the wake phrase gives "" (its words may have been said before "SAMMI")."""
    t = roman(heard)
    last = None
    for last in _WAKE_RE.finditer(t):
        pass
    if last is None:
        last = _BARE_WAKE_RE.search(t)
    if last is None and after_wake:
        last = _NAMEISH_FIRST_RE.match(t)
    if last is not None:
        t = t[last.end():]
    elif after_wake:
        return ""
    t = " ".join(t.split()).strip(_EDGE_PUNCTUATION)
    if not re.search(r"[؀-ۿ]", t):
        t = local_asr.normalize(t)  # all Roman: the same style as Canary's text
    return t


_PLAIN_WORDS = frozenset({"yes", "no", "okay", "ok", "exit", "quit", "stop listening", "go to sleep"})


def is_local_command(text):
    """True when SAMMI's own local rules understand the first ear's text, so Whisper is not needed. Pure: parsers
    only, nothing runs. A wrong False only costs the 2 s of Whisper; a wrong True keeps today's behaviour."""
    t = " ".join(str(text or "").split())
    import urdu_commands
    if urdu_commands.is_stop(t):  # 2026-12-02: "stop" / "ruk jao" never waits 2 s for Whisper
        return True
    t = urdu_commands.normalize(t)  # 2026-12-02: a Roman Urdu command SAMMI now understands locally
    low = t.lower()
    if low.startswith(("/", "slash ", "open ")) or low in _PLAIN_WORDS or low in local_asr.KNOWN_COMMANDS:
        return True
    import desktop_control
    import greeting
    import laptop_control
    import quick_actions
    import reminders
    import screen_capture
    import site_search
    import tools
    import weather
    import whatsapp
    if laptop_control.is_volume_query(t) or laptop_control.is_volume_command_with_args(t):
        return True
    if screen_capture.screenshot_command(t) is not None or greeting.is_greeting(t) or weather.is_weather_question(t):
        return True
    if desktop_control.parse(t) is not None or whatsapp.parse(t) is not None:
        return True
    found = site_search.parse(t)
    if found is not None and site_search.search_url(*found) is not None:
        return True
    folder = quick_actions.parse_open_folder(t)
    if folder is not None and quick_actions.standard_folder_key(folder[0]) is not None:
        return True
    if quick_actions.loose_folder_key(t) is not None or quick_actions.parse_youtube_request(t) is not None:
        return True
    import datetime
    if reminders.parse(t, datetime.datetime.now()) is not None:
        return True
    import tool_executor
    action = tools.match_action(t)  # like handle_turn: only a plain "open <name>" runs at once, the rest goes to Gemini
    return action is not None and tool_executor.is_simple_open(t, action)


def second_opinion(pcm, first_text, is_local=None, listener=None, after_wake=False):
    """wake.second_ear. pcm: the command's audio (memory only); first_text: Canary's text. Returns Whisper's text
    only when Canary's text is no local command AND Whisper recognised Urdu / Hindi; else first_text. after_wake: the
    audio starts before the wake phrase (see command_text). Never raises."""
    try:
        if not enabled() or not str(first_text or "").strip():
            return first_text
        if len(pcm) / (local_asr.SAMPLE_RATE * 2) < local_asr.MIN_SECONDS:
            return first_text
        if (is_local or is_local_command)(first_text):
            return first_text
        if cloud_ear is not None:  # 2026-12-02 (Umer: "Gemini 3 sec had"): Gemini first, at most 3 s, then the laptop
            try:
                heard_online = cloud_ear(pcm)
            except Exception:  # noqa: BLE001
                heard_online = None
            if heard_online:
                text = command_text(heard_online, after_wake=after_wake)
                if text:
                    return text
        language, heard = (listener or hear)(pcm)
        if language not in URDU_LANGUAGES:
            return first_text
        return command_text(heard, after_wake=after_wake) or first_text
    except Exception:  # noqa: BLE001  the second ear must never break a command
        return first_text
