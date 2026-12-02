"""
local_asr.py -- M8 fix (2026-11-16): a stronger LOCAL speech-to-text engine for /mic and the command after
"Hey SAMMI". Runs only on this laptop (sherpa-onnx + an offline model); no audio is ever sent anywhere and there is
no cloud fallback.

Why: on Umer's real voice and laptop microphone the small Vosk model turned "Hey Sammy ..." into "usa me a", and
the keyword spotter in wake.py found "Hey Sammy" in only 1 of 9 of his clips. The model below transcribed his clips
far better and is fast enough to double as a second wake detector (wake_phrase_in).

How it is used:
  best_transcript(pcm)  -> text. Tries this engine first; if the engine or its model is missing or fails, it falls
                           back to the existing local Vosk (vosk_confirmation.transcribe_pcm). Both are offline.
Sensitive yes/no confirmations do NOT use this module (they keep the unchanged vosk_confirmation path).

The output is normalised to the same style as Vosk (lower case, no punctuation), so mic.voice_to_command and every
existing command matcher keep working ("Slash drafts." -> "slash drafts").
Nothing heavy happens on import; the model is loaded on first use and its files are SHA-256 checked.

Ears update (2026-11-25, approved by Umer after the live far-voice test, _testing/ears_research_20261125): the COMMAND
(after "Hey SAMMI", and /mic) is heard by NVIDIA Canary 180M flash, which understood Umer's real voice from 1-2 m far
better (~9/10 usable vs ~4-5/10). The small Parakeet 110M stays for DETECTING the wake phrase (it runs all the time on a
rolling window, so it must stay light). If Canary is missing or fails, the command falls back to Parakeet 110M, then
to local Vosk. Still offline only.
"""

import array
import hashlib
import os
import re
import sys
from pathlib import Path

# NVIDIA Parakeet TDT-CTC 110M (English), int8, sherpa-onnx export from the official k2-fsa release "asr-models"
# (archive SHA-256 17f94500...0b = the release's checksum.txt). License CC-BY-4.0 (attribution: NVIDIA NeMo / Suno.ai,
# https://huggingface.co/nvidia/parakeet-tdt_ctc-110m). Chosen on Umer's own voice clips (PROGRESS.md "M8 fix"):
# Moonshine returned empty text for short phrases, Whisper base heard "Here Sammy", Vosk "he a mean".
MODEL_NAME = "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8"
MODEL_PATH_ENV = "SAMMI_ASR_MODEL_PATH"
DEFAULT_MODEL_PATH = Path.home() / "Downloads" / "SAMMI_ASR" / MODEL_NAME
MODEL_FILES = {
    "model": ("model.int8.onnx", "9177A9146CF32EE0CC8152276EF95116F312018D316BE37CCF57F7EFEA81FC1A"),
    "tokens": ("tokens.txt", "450E56BD2F036FE5B6AA821865838CC5AA9D8B0106134CE9A9BA0664ABE6CD10"),
}
# The wake phrase as this engine writes it for Umer's voice ("hey sammy", "he sammy", "hey samy", ...). Used only to
# DETECT the wake phrase; the matched audio is never used as the command.
WAKE_PHRASE_RE = re.compile(r"\b(hey|he|hay|hi)\s+(sammy|sammi|sami|samy|sammie|semmy)\b")
# HANDOFF 49 (2026-11-28, Umer: "I have to say Hey SAMMI again and again"): the keyword spotter hears 0 of Umer's own
# recorded "Hey SAMMI"s (it hears synthetic voices only), so this 2 s Parakeet window is the real wake path -- and in his
# voice it often writes the name as "smy", "say me", "se me", "eammy". Measured on every 2 s window of his 10 real
# wake recordings and 234 non-wake clips (_testing\h49_fix_20261128, wake_window_eval.py / wake_window_analyse.py):
# with these forms + the 0.3 s hop in wake.py, 27 of 27 (clip, start-phase) tries on his near recordings wake (was 31 of
# 45 = 69% with the old rule and 0.5 s hop), and still 0 of 234 non-wake clips do. "a semi ..." stays rejected ("a" is
# not a greeting here: it woke on "a semi truck" in the evaluation).
WAKE_NEAR_RE = re.compile(r"\b(?:hey|he|hay|hi|ay)\s+(?:s[ae]m+[iy]e?|smy|smi|eammy|say me|sa me|se me)\b")
# 2026-12-02 (Umer: "no 'Hey SAMMI' again and again, I just say 'SAMMI <command>'"): the name alone also wakes. Measured
# on the HANDOFF 49 window transcripts (every 2 s window, 0.3 s hop): 0 false wakes on every non-wake clip that does not
# contain the name (salmon, semi, say me, same time, hey sam, hey tammy, Umer's own commands ...). It does wake on
# "ok sammy" / "sammy help" (wanted) and on SAMMI's own "I am Sammy" -- that form is excluded here (and SAMMI never
# listens while it speaks).
# Measured again 2026-12-02 on Umer's OWN "SAMMI <command>" recordings (_testing\lastjob_20261202, eval_run1.json):
# Parakeet writes his bare "SAMMI" also as "sami", "saming", "samich", "sam me", "sem me" and "semi" -- each of them 0
# false wakes on the non-wake clips; "semi" only when it is not "a/i semi" and not "semi truck/final" (those 10 clips
# woke), and "s me" stays out ("say me something" woke).
BARE_NAME_RE = re.compile(r"(?<!i'm )(?<!i am )(?<!im )\b(?:sammy|sammi|sammie|samy|sami|saming|samich|sam me|sem me"
                          r"|(?<!\ba )(?<!\bi )semi(?! (?:truck|trauck|trap|tr|final|finals|conductor|colon)\b))\b")
ENGINE_THREADS = 2
SAMPLE_RATE = 16000
MIN_SECONDS = 0.4

# Command engine: NVIDIA Canary 180M flash (English), int8, sherpa-onnx export from the official k2-fsa release
# "asr-models" (archive SHA-256 7a38ed8b...b9ab9 = GitHub's published digest). License CC-BY-4.0 (NVIDIA NeMo,
# https://huggingface.co/nvidia/canary-180m-flash). Measured 2026-11-25: 0.23 s per command, about 300 MB.
COMMAND_MODEL_NAME = "sherpa-onnx-nemo-canary-180m-flash-en-es-de-fr-int8"
COMMAND_MODEL_PATH_ENV = "SAMMI_COMMAND_ASR_MODEL_PATH"
DEFAULT_COMMAND_MODEL_PATH = Path.home() / "Downloads" / "SAMMI_ASR" / COMMAND_MODEL_NAME
COMMAND_MODEL_FILES = {
    "encoder": ("encoder.int8.onnx", "7A75B4E2A5857A6DCC0819503BBE3FAD66943DB4A3CCF21D3F27C633667D303F"),
    "decoder": ("decoder.int8.onnx", "E41A2AB9C0C2FE81A1E8ADE5A45FB02A74BC4DB7D1F91B89A54A25E2CF79CBA2"),
    "tokens": ("tokens.txt", "2DAE6FC7815F9640645E0C765522B278EE0CEF49B482D91F6913E334628D3E77"),
}


class LocalAsrError(Exception):
    """The stronger engine is unavailable or failed (callers fall back to local Vosk)."""


_recognizer = None
_load_error = None
_command_recognizer = None
_command_load_error = None


def configured_model_path():
    configured = os.environ.get(MODEL_PATH_ENV, "").strip()
    return Path(configured).expanduser() if configured else DEFAULT_MODEL_PATH


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest().upper()


def _checked_files(path, spec, what):
    """{key: path} for a model folder whose files all exist and match their pinned SHA-256 (one check for every
    model), else LocalAsrError with a fixed text."""
    files = {}
    for key, (name, expected) in spec.items():
        f = path / name
        if not f.is_file():
            raise LocalAsrError(f"The local {what} is missing.")
        try:
            if _sha256(f) != expected:
                raise LocalAsrError(f"The local {what} files do not match the expected ones.")
        except OSError as e:  # the file vanished or cannot be read between the two checks
            raise LocalAsrError(f"The local {what} is missing.") from e
        files[key] = str(f)
    return files


def load(engine_module=None):
    """Load and cache the recognizer. Raises LocalAsrError (fixed text). A failed load is remembered (no retry storm)."""
    global _recognizer, _load_error
    if _recognizer is not None:
        return _recognizer
    if _load_error is not None and engine_module is None:
        raise LocalAsrError(_load_error)
    try:
        engine = engine_module
        if engine is None:
            try:
                import sherpa_onnx as engine
            except Exception as e:  # noqa: BLE001
                raise LocalAsrError("The local speech engine is not installed.") from e
        files = _checked_files(configured_model_path(), MODEL_FILES, "speech model")
        try:
            rec = engine.OfflineRecognizer.from_nemo_ctc(model=files["model"], tokens=files["tokens"],
                                                         num_threads=ENGINE_THREADS)
        except Exception as e:  # noqa: BLE001
            raise LocalAsrError("The local speech engine could not start.") from e
    except LocalAsrError as e:
        if engine_module is None:
            _load_error = str(e)
        raise
    _recognizer = rec
    if engine_module is None:  # the app preloads through load(): get the command engine ready too (never fatal)
        try:
            load_command()
        except LocalAsrError:
            pass
    return rec


def configured_command_model_path():
    configured = os.environ.get(COMMAND_MODEL_PATH_ENV, "").strip()
    return Path(configured).expanduser() if configured else DEFAULT_COMMAND_MODEL_PATH


def load_command(engine_module=None):
    """Load and cache the Canary command recognizer. Raises LocalAsrError (fixed text); a failed load is remembered."""
    global _command_recognizer, _command_load_error
    if _command_recognizer is not None:
        return _command_recognizer
    if _command_load_error is not None and engine_module is None:
        raise LocalAsrError(_command_load_error)
    try:
        engine = engine_module
        if engine is None:
            try:
                import sherpa_onnx as engine
            except Exception as e:  # noqa: BLE001
                raise LocalAsrError("The local speech engine is not installed.") from e
        files = _checked_files(configured_command_model_path(), COMMAND_MODEL_FILES, "command speech model")
        try:
            rec = engine.OfflineRecognizer.from_nemo_canary(
                encoder=files["encoder"], decoder=files["decoder"], tokens=files["tokens"],
                src_lang="en", tgt_lang="en", num_threads=ENGINE_THREADS)
        except Exception as e:  # noqa: BLE001
            raise LocalAsrError("The local command speech engine could not start.") from e
    except LocalAsrError as e:
        if engine_module is None:
            _command_load_error = str(e)
        raise
    _command_recognizer = rec
    return rec


def normalize(text):
    """Vosk style: lower case, letters/digits/apostrophes only, single spaces."""
    t = str(text or "").lower().replace("’", "'")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return " ".join(w.strip("'") for w in t.split() if w.strip("'"))


def _floats(pcm):
    samples = array.array("h")
    samples.frombytes(bytes(pcm[: len(pcm) - (len(pcm) % 2)]))
    if sys.byteorder != "little":
        samples.byteswap()
    return [s / 32768.0 for s in samples]


def transcribe_pcm(pcm, recognizer=None):
    """16 kHz mono int16 PCM -> normalised text ('' for silence/too short). Raises LocalAsrError."""
    if not isinstance(pcm, (bytes, bytearray)):
        raise LocalAsrError("Unsupported audio format.")
    if len(pcm) / (SAMPLE_RATE * 2) < MIN_SECONDS:
        return ""
    rec = recognizer or load()
    try:
        stream = rec.create_stream()
        stream.accept_waveform(SAMPLE_RATE, _floats(pcm))
        rec.decode_stream(stream)
        return normalize(stream.result.text)
    except Exception as e:  # noqa: BLE001
        raise LocalAsrError("Local speech recognition failed.") from e


def transcribe_command(pcm):
    """A spoken COMMAND -> normalised text: Canary first; if it is unavailable or fails, Parakeet 110M
    (transcribe_pcm). Raises LocalAsrError only when both fail (callers then use local Vosk)."""
    if isinstance(pcm, (bytes, bytearray)) and len(pcm) / (SAMPLE_RATE * 2) < MIN_SECONDS:
        return ""
    if _command_recognizer is None and "sherpa_onnx" not in sys.modules:
        # The engine was never started in this process (tests, or a first command before the app's preload): the
        # command engine is not loaded on this path, so nothing heavy happens here.
        return transcribe_pcm(pcm)
    try:
        rec = load_command()
        try:
            stream = rec.create_stream()
            stream.accept_waveform(SAMPLE_RATE, _floats(pcm))
            rec.decode_stream(stream)
            return normalize(stream.result.text)
        except Exception as e:  # noqa: BLE001
            raise LocalAsrError("Local command recognition failed.") from e
    except LocalAsrError:
        return transcribe_pcm(pcm)


# Command clean-up (M8 fix, measured on Umer's clips): people often repeat "hey sammy" before the command, and the
# engine sometimes writes a near-miss of a SAMMI command ("take a stream shirt", "openpen chrom", "slage drafts").
# Only a transcript that is clearly close to one of these FIXED phrases is snapped to it; ordinary chat is never
# changed. Snapping never approves anything: sensitive actions still ask their own fresh question.
# "open <app>" phrases are deliberately NOT snapped as whole phrases ("open drive" is closer to "open brave" than a real
# mishearing is to "open chrome"); only a misheard verb is fixed ("openpen chrom" -> "open chrom") and the existing,
# tested app-name typo matching in tools.py decides the app.
KNOWN_COMMANDS = (
    "take a screenshot", "screenshot status", "what's the volume", "volume status", "slash drafts", "slash memories",
    "slash volume", "slash screenshot", "slash wake off", "slash wake status", "go to sleep", "stop listening",
)
SNAP_MAX_RATIO = 0.34  # character edit distance / phrase length (spaces ignored); measured: real mishearings <= 0.33,
#                        harmless look-alikes ("take a shower", "go to school", "volume up") >= 0.42
_LEADING_WAKE_RE = re.compile(r"^(?:(?:(?:hey|he|hay|hi|okay|ok)\s+)?(?:sammy|sammi|sami|samy|sammie|semmy)\s*)+")
_OPEN_VERB_RE = re.compile(r"^(?:openen|openpen|opened|opun|oben|opan|oen|opn)\b")


def _edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# M11 voice fix (2026-11-25): the character ratio alone also snapped DIFFERENT real words, measured on everyday speech:
# "what's the time" / "what's the date" -> "what's the volume", "start listening" / "keep listening" -> "stop listening",
# "slash wake on" -> "slash wake off", "go to slack" -> "go to sleep". A snap now also needs a word-by-word match: each
# word is the same, a near-miss of the same word ("slage" -> "slash", "gone" -> "go"), or a split/merged word ("stream
# shirt" -> "screenshot"); only filler words may be missing or extra. Otherwise the transcript is left as Umer said it.
WORD_SNAP_MAX_RATIO = 0.4  # one misheard word ("slage"/"slash" = 0.4); a different word ("time"/"volume" = 0.67) is kept
SPLIT_SNAP_MAX_RATIO = 0.5  # a word heard as two ("stream shirt"/"screenshot" = 0.5, "what is"/"what's" = 0.17)
SNAP_FILLER_WORDS = frozenset({"a", "an", "the", "please", "now"})


def _same_word(heard, word):
    if heard == word:
        return True
    shorter = min(heard, word, key=len)
    if len(shorter) >= 2 and (heard.startswith(word) or word.startswith(heard)):
        return True  # "gone" / "go", "drafts" / "draft"
    return _edit_distance(heard, word) / len(word) <= WORD_SNAP_MAX_RATIO


def _split_word(heard, word):
    """A word heard as two (or two heard as one): close AND of similar length, so a missing word is never guessed
    ("wake" is not "wake off")."""
    if min(len(heard), len(word)) < 0.75 * max(len(heard), len(word)):
        return False
    return _edit_distance(heard, word) / len(word) <= SPLIT_SNAP_MAX_RATIO


def _words_match(heard, phrase):
    """True when the heard words line up with the phrase's words (see the M11 note above). Pure, no engine."""
    a, b = heard.split(), phrase.split()
    ok = [[False] * (len(b) + 1) for _ in range(len(a) + 1)]
    ok[0][0] = True
    for i in range(len(a) + 1):
        for j in range(len(b) + 1):
            if ok[i][j]:
                continue
            ok[i][j] = (
                (i >= 1 and j >= 1 and ok[i - 1][j - 1] and _same_word(a[i - 1], b[j - 1]))
                or (i >= 2 and j >= 1 and ok[i - 2][j - 1] and _split_word(a[i - 2] + a[i - 1], b[j - 1]))
                or (i >= 1 and j >= 2 and ok[i - 1][j - 2] and _split_word(a[i - 1], b[j - 2] + b[j - 1]))
                or (i >= 1 and ok[i - 1][j] and a[i - 1] in SNAP_FILLER_WORDS)
                or (j >= 1 and ok[i][j - 1] and b[j - 1] in SNAP_FILLER_WORDS))
    return ok[len(a)][len(b)]


def clean_command(text):
    """Normalised transcript -> without a leading wake phrase, snapped to a known command when clearly close."""
    t = _LEADING_WAKE_RE.sub("", normalize(text)).strip()
    if not t:
        return ""
    t = _OPEN_VERB_RE.sub("open", t)
    if t.startswith("open "):
        return t
    squeezed = t.replace(" ", "")
    best, best_ratio = None, 1.0
    for phrase in KNOWN_COMMANDS:
        target = phrase.replace(" ", "")
        if abs(len(target) - len(squeezed)) > max(3, len(target) // 3):
            continue
        ratio = _edit_distance(squeezed, target) / len(target)
        if ratio < best_ratio:
            best, best_ratio = phrase, ratio
    if best is None or best_ratio > SNAP_MAX_RATIO or not _words_match(t, best):
        return t
    return best


def is_wake_phrase(text):
    """True if a (normalised) transcript contains "hey sammy" / "hey sammi" (as this engine writes it)."""
    t = normalize(text)
    return bool(WAKE_PHRASE_RE.search(t) or WAKE_NEAR_RE.search(t) or BARE_NAME_RE.search(t))


def wake_phrase_in(pcm):
    """Second wake path for wake.py: transcribe a short rolling window (in memory) and look for the wake phrase.
    Raises LocalAsrError when the engine is unavailable (wake.py then uses its keyword spotter only)."""
    return is_wake_phrase(transcribe_pcm(pcm))


# M11 one-breath commands (2026-11-25): wake.py may hand over the last 2 s of wake-stage audio + the fresh command
# recording. Only the words AFTER the last wake phrase in that text are the command; everything before it and the wake
# phrase itself are thrown away. When the text holds no wake phrase, only the fresh recording is used (the M8 way).
# (also the engine's near-misses of the wake phrase in Umer's voice, measured: "hey ammy", "hease emy")
_WAKE_ANYWHERE_RE = re.compile(r"\b(?:hey|he|hay|hi|okay|ok|hease)\s+"
                               r"(?:sammy|sammi|sami|samy|sammie|semmy|ammy|amy|emmy|emy|summy|semi)\b")


def command_after_wake(text):
    """Normalised words after the LAST wake phrase, or None when the text holds no wake phrase. Pure, no engine."""
    t = normalize(text)
    last = None
    for last in _WAKE_ANYWHERE_RE.finditer(t):
        pass
    if last is None:  # 2026-12-02: "sammy open chrome" -- the FIRST bare name ("sammy, email sami" keeps "sami")
        last = BARE_NAME_RE.search(t)
    return None if last is None else t[last.end():].strip()


def transcript_after_wake(pcm, fresh_start, vosk_module=None):
    """pcm = 2 s around the wake phrase + the fresh command recording (memory only; fresh audio from byte fresh_start).
    Returns the command (cleaned like best_transcript) or "". Never a cloud service."""
    fresh = pcm[fresh_start:]
    try:
        rest = command_after_wake(transcribe_command(pcm))
    except LocalAsrError:
        rest = None
    if rest:
        cleaned = clean_command(rest)
        if cleaned:
            return cleaned
    if len(fresh) / (SAMPLE_RATE * 2) < MIN_SECONDS:
        return ""
    text = best_transcript(fresh, vosk_module)
    rest = command_after_wake(text)  # the fresh part itself may still start with (a near-miss of) the wake phrase
    return text if rest is None else clean_command(rest)


def best_transcript(pcm, vosk_module=None):
    """The stronger local engine first; on any problem the existing local Vosk. Never a cloud service.
    Raises whatever the Vosk fallback raises when both fail (callers already handle that)."""
    try:
        return clean_command(transcribe_command(pcm))
    except LocalAsrError:
        vosk = vosk_module or sys.modules.get("vosk_confirmation") or __import__("vosk_confirmation")
        return clean_command(vosk.transcribe_pcm(pcm))
