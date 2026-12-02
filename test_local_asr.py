"""
test_local_asr.py -- M8 fix (2026-11-16): the stronger LOCAL speech engine (local_asr.py) and the mic.py hook.
Run: python test_local_asr.py
Safe: no microphone, no model, no network. The real sherpa_onnx and sounddevice are never imported (fakes only; a
missing package is simulated by patching __import__, so no real import is attempted). Temp folders only.
"""

import array
import builtins
import hashlib
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import local_asr

passed = failed = 0
_real_import = builtins.__import__


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def refuse_import(*names):
    def fake(name, *a, **k):
        if name.split(".", 1)[0] in names:
            raise ImportError(f"simulated: {name} is not installed")
        return _real_import(name, *a, **k)
    return mock.patch("builtins.__import__", side_effect=fake)


def pcm(value, seconds=1.0):
    return array.array("h", [value] * int(16000 * seconds)).tobytes()


def reset():
    local_asr._recognizer = None
    local_asr._load_error = None


print("\n== A. import is light; output style")
check("importing local_asr loaded no engine", "sherpa_onnx" not in sys.modules and local_asr._recognizer is None)
check("normalize: lower case, no punctuation (Vosk style)", local_asr.normalize("Slash drafts.") == "slash drafts"
      and local_asr.normalize("What's the volume?") == "what's the volume"
      and local_asr.normalize("Hey, Sammy!  Open Chrome.") == "hey sammy open chrome")
check("normalize keeps digits and handles curly apostrophes", local_asr.normalize("Slash forget 2.") == "slash forget 2"
      and local_asr.normalize("It’s fine") == "it's fine")
check("normalize of empty/None is ''", local_asr.normalize("") == "" and local_asr.normalize(None) == "")
check("model lives in Downloads\\SAMMI_ASR (Parakeet 110M); model + tokens hash-pinned",
      local_asr.DEFAULT_MODEL_PATH.parent.name == "SAMMI_ASR" and "parakeet" in local_asr.MODEL_NAME
      and set(local_asr.MODEL_FILES) == {"model", "tokens"} and all(len(h) == 64 for _n, h in local_asr.MODEL_FILES.values()))
check("wake phrase: the forms seen on Umer's voice are accepted", all(local_asr.is_wake_phrase(t) for t in
      ("hey sammy", "He Sammy", "Hey, Sammy, open chrome.", "hey samy", "hey sammi what's the volume", "hi sammy")))
# 2026-12-02 (Umer: "SAMMI <command>" without "Hey"): the bare name "sammy" / "here sammy" now wakes on purpose
# (test_last_job.py B); SAMMI's own "I am Sammy" and every other near-miss stay rejected.
check("wake phrase: near-misses are rejected", not any(local_asr.is_wake_phrase(t) for t in
      ("hey sam", "okay", "i am sammy", "i'm sammy", "hey tammy", "he's a mean", "hey salmon", "a semi truck",
       "say me something", "")))
check("wake phrase: the bare name wakes (2026-12-02; + the forms measured in Umer's own voice)",
      all(local_asr.is_wake_phrase(t) for t in ("sammy", "sammy open chrome", "here sammy", "ok sammy", "sami open chrome",
                                                "saming what's the time", "semi open youtube", "sem me stop")))
# HANDOFF 49 (2026-11-28): the forms Parakeet writes for Umer's own "Hey SAMMI" (measured on every 2 s window of his
# recordings, _testing\h49_fix_20261128) wake too; the measured non-wake texts still do not.
check("wake phrase: Umer's measured forms 'hey smy', 'he say me', 'hey se me', 'hey eammy', 'hey semmy' are accepted",
      all(local_asr.is_wake_phrase(t) for t in ("hey smy", "he say me", "hey se me", "hey eammy", "he smy open c",
                                                "hey semmy", "ay sammy")))
check("wake phrase: measured non-wake texts stay rejected ('a semi truck', 'he said', 'he is a', 'he me', 'hey me')",
      not any(local_asr.is_wake_phrase(t) for t in ("a semi truck", "he said", "he is a", "he me", "hey me", "he i mean",
                                                    "say me something", "he amy", "seem easy", "hey summer")))
src = Path(local_asr.__file__).read_text(encoding="utf-8")
check("local_asr has no network, brain, Gemini, logging or audio-writing code",
      not any(w in src for w in ("import socket", "requests", "urllib", "http.client", "urlopen", "import brain", "genai", "action_log",
                                 "wave.open", "logging", "sounddevice")))

print("\n== A2. command clean-up (measured on Umer's clips)")
C = local_asr.clean_command
check("a repeated leading 'hey sammy' is removed", C("Hey Sammy, what's the volume") == "what's the volume"
      and C("he sammy hey sammy tell me a joke") == "tell me a joke")
check("his real near-misses are snapped to the fixed command", C("Take a streens shirt") == "take a screenshot"
      and C("take a stream shirt") == "take a screenshot" and C("Slage drafts.") == "slash drafts" and C("gone to sleep") == "go to sleep")
check("'open' verb mishearings are fixed; the app name is left to tools.py typo matching", C("hey sammy openpen chrom") == "open chrom"
      and C("Openen Chrome") == "open chrome")
check("look-alikes are NOT snapped (no wrong app or action)", all(C(t) == t for t in
      ("take a shower", "open drive", "open notes", "go to school", "volume up", "open google maps", "tell me a joke",
       "what is the capital of france", "slash forget two")))
check("only the wake phrase -> '' (nothing to do)", C("he sammy") == "" and C("") == "")
check("snapping is limited to fixed, non-'open' phrases", all(not p.startswith("open ") for p in local_asr.KNOWN_COMMANDS)
      and local_asr.SNAP_MAX_RATIO <= 0.34)

print("\n== A3. M11 voice fix (2026-11-25): a different real word is never swapped in")
check("'what's the time' (Umer's question) stays as he said it (was: 'what's the volume')",
      C("what's the time") == "what's the time" and C("Hey Sammy, what's the time?") == "what's the time"
      and C("what is the time") == "what is the time" and C("whats the time") == "whats the time")
check("other 'what's the ...' questions stay as said (date, name, problem, score, plan)", all(C(t) == t for t in
      ("what's the date", "what's the name", "what's the problem", "what's the score", "what's the plan", "what's the use")))
check("opposite meanings are never snapped ('start'/'keep listening', 'wake on', 'go to slack', 'slash voice')",
      all(C(t) == t for t in ("start listening", "keep listening", "slash wake on", "go to slack", "slash voice", "slash wake")))
check("a whole word is never added or swapped by similarity ('this time', 'goat sleeping')",
      C("what's this time") == "what's this time" and C("goat sleeping") == "goat sleeping")
check("same-meaning near-misses are still fixed (one misheard word, a split word, a filler word)",
      C("what is the volume") == "what's the volume" and C("whats the volume") == "what's the volume"
      and C("slash draft") == "slash drafts" and C("take screenshot") == "take a screenshot"
      and C("go to sleep now") == "go to sleep" and C("screenshots status") == "screenshot status")
check("the word rule is pure and bounded", local_asr.WORD_SNAP_MAX_RATIO == 0.4 and local_asr.SPLIT_SNAP_MAX_RATIO == 0.5
      and local_asr._words_match("take a stream shirt", "take a screenshot") and not local_asr._words_match("what's the time", "what's the volume"))

print("\n== B. engine loading (fake engine, temp model folder)")
tmp = Path(tempfile.mkdtemp(prefix="sammi_asr_t_"))
files = {}
for key, (name, _h) in local_asr.MODEL_FILES.items():
    (tmp / name).write_bytes(f"fake {key}".encode())
    files[key] = (name, hashlib.sha256(f"fake {key}".encode()).hexdigest().upper())


class FakeStream:
    def __init__(self, text):
        self.text, self.accepted = text, None
        self.result = types.SimpleNamespace(text=text)

    def accept_waveform(self, rate, samples):
        self.accepted = (rate, len(samples))


class FakeRec:
    made = []

    def __init__(self, text="Hey Sammy, open Chrome."):
        self.text = text
        self.streams = []

    @classmethod
    def from_nemo_ctc(cls, **kw):
        cls.made.append(kw)
        return cls()

    def create_stream(self):
        s = FakeStream(self.text)
        self.streams.append(s)
        return s

    def decode_stream(self, s):
        pass


engine = types.SimpleNamespace(OfflineRecognizer=FakeRec)
with mock.patch.dict("os.environ", {local_asr.MODEL_PATH_ENV: str(tmp)}), mock.patch.object(local_asr, "MODEL_FILES", files):
    reset()
    rec = local_asr.load(engine_module=engine)
    check("loads the model with the hash-checked files, 2 threads", FakeRec.made[-1]["num_threads"] == 2
          and FakeRec.made[-1]["model"].endswith(files["model"][0]))
    with mock.patch.object(local_asr, "_recognizer", rec):
        check("wake_phrase_in: transcript 'Hey Sammy, open Chrome.' -> True", local_asr.wake_phrase_in(pcm(1000)) is True)
        rec.text = "hey sam"
        check("wake_phrase_in: 'hey sam' -> False", local_asr.wake_phrase_in(pcm(1000)) is False)
        rec.text = "Hey Sammy, open Chrome."
    check("transcribe: 16 kHz floats in, normalised text out", local_asr.transcribe_pcm(pcm(1000), recognizer=rec) == "hey sammy open chrome"
          and rec.streams[-1].accepted == (16000, 16000))
    check("audio shorter than 0.4 s -> '' without decoding", local_asr.transcribe_pcm(pcm(1000, 0.2), recognizer=rec) == "")
    try:
        local_asr.transcribe_pcm("not bytes", recognizer=rec)
        check("non-bytes refused", False)
    except local_asr.LocalAsrError:
        check("non-bytes audio is refused (LocalAsrError)", True)

    class BadRec(FakeRec):
        def decode_stream(self, s):
            raise RuntimeError("native")
    try:
        local_asr.transcribe_pcm(pcm(1000), recognizer=BadRec())
        check("engine failure -> LocalAsrError", False)
    except local_asr.LocalAsrError:
        check("an engine failure while decoding -> LocalAsrError (fixed text)", True)
    reset()
    (tmp / files["model"][0]).write_bytes(b"tampered")
    try:
        local_asr.load(engine_module=engine)
        check("tampered model refused", False)
    except local_asr.LocalAsrError as e:
        check("a model file with a different SHA-256 is refused", "do not match" in str(e))
    reset()
with mock.patch.dict("os.environ", {local_asr.MODEL_PATH_ENV: str(tmp / "missing")}):
    try:
        local_asr.load(engine_module=engine)
        check("missing model refused", False)
    except local_asr.LocalAsrError as e:
        check("missing model folder -> LocalAsrError 'missing'", "missing" in str(e))
reset()
with refuse_import("sherpa_onnx"):
    try:
        local_asr.load()
        check("engine not installed", False)
    except local_asr.LocalAsrError as e:
        check("sherpa_onnx not installed -> LocalAsrError 'not installed'", "not installed" in str(e))
    try:
        local_asr.load()
    except local_asr.LocalAsrError:
        pass
check("a failed load is remembered (no repeated slow retries)", local_asr._load_error is not None)
reset()

print("\n== C. best_transcript: stronger engine first, local Vosk fallback, never the cloud")
fv = types.SimpleNamespace(calls=[], transcribe_pcm=lambda p: fv.calls.append(len(p)) or "vosk text")
with mock.patch.object(local_asr, "transcribe_pcm", lambda p: "strong text"):
    check("engine available -> its text; Vosk not called", local_asr.best_transcript(pcm(1)) == "strong text" and fv.calls == [])


def broken(p):
    raise local_asr.LocalAsrError("missing")


with mock.patch.object(local_asr, "transcribe_pcm", broken):
    check("engine unavailable -> the local Vosk transcript", local_asr.best_transcript(pcm(1), vosk_module=fv) == "vosk text"
          and fv.calls == [32000])


class VoskErr(Exception):
    pass


fv2 = types.SimpleNamespace(transcribe_pcm=lambda p: (_ for _ in ()).throw(VoskErr("vosk failed")))
with mock.patch.object(local_asr, "transcribe_pcm", broken):
    try:
        local_asr.best_transcript(pcm(1), vosk_module=fv2)
        check("both fail -> the Vosk error", False)
    except VoskErr:
        check("both engines fail -> the Vosk error propagates (mic.py maps it to its fixed text); no cloud", True)

print("\n== D. mic.py hook: default path unchanged; the app's transcriber is used only after set_transcriber")
fake_vc = types.ModuleType("vosk_confirmation")
fake_vc.VoskConfirmationError = type("VoskConfirmationError", (Exception,), {})
fake_vc.load_model = lambda: None
fake_vc.transcribe_pcm = lambda p: "slash forget two"
with mock.patch.dict(sys.modules, {"vosk_confirmation": fake_vc}):
    import mic
    with mock.patch.object(mic, "record_pcm", lambda: pcm(500, 1.0)), mock.patch.object(mic, "_check_live_allowed", lambda: None):
        mic.set_transcriber(None)
        check("without a transcriber, mic.listen uses local Vosk exactly as before", mic.listen() == "/forget 2")
        seen = []
        mic.set_transcriber(lambda p: seen.append(len(p)) or "slash drafts")
        check("with the app's transcriber, mic.listen uses it (+ voice_to_command)", mic.listen() == "/drafts" and seen == [32000])

        def fails(p):
            raise fake_vc.VoskConfirmationError("x")
        mic.set_transcriber(fails)
        try:
            mic.listen()
            check("transcriber failure -> MicError", False)
        except mic.MicError as e:
            check("a failing transcriber -> the fixed 'could not turn into text, nothing was sent' MicError",
                  str(e) == mic.MSG_LOCAL_FAILED)
        mic.set_transcriber("not callable")
        check("anything not callable restores the plain Vosk path", mic._transcriber is None and mic.listen() == "/forget 2")
    mic.set_transcriber(None)
_mic_src = Path(mic.__file__).read_text(encoding="utf-8")
check("mic.py still never imports local_asr or sherpa_onnx itself",
      "import local_asr" not in _mic_src and "import sherpa" not in _mic_src and "from local_asr" not in _mic_src)

print("\n== E. M11 one-breath commands: only the words after the LAST wake phrase are the command")
A = local_asr.command_after_wake
check("the words after the wake phrase are the command",
      A("hey sammy what's the time") == "what's the time" and A("Hey SAMMI, open chrome.") == "open chrome")
check("anything said BEFORE the wake phrase is thrown away (other people, TV)",
      A("delete all my files okay hey sammy what's the time") == "what's the time")
check("a repeated wake phrase: only after the LAST one", A("hey sammy hey sammy openen chrome") == "openen chrome")
check("the engine's near-misses of the wake phrase in Umer's voice count too",
      A("hey ammy openpen chrom") == "openpen chrom" and A("hease emy open chrome") == "open chrome")
check("no wake phrase in the text -> None (the caller then uses only the fresh recording)",
      A("what's the time") is None and A("") is None and A("i am sammy what's up") is None)
check("2026-12-02: the bare name works like the wake phrase; the FIRST bare name counts ('email sami' kept)",
      A("sammy what's up") == "what's up" and A("sammy email sammy hello") == "email sammy hello")
check("only the wake phrase -> empty command", A("hey sammy") == "")
heard = {}


def fake_tx(p):
    return heard.get(len(p), "")


PRE, FRESH = pcm(800, 2.0), pcm(800, 1.5)
with mock.patch.object(local_asr, "transcribe_pcm", fake_tx):
    T = lambda: local_asr.transcript_after_wake(PRE + FRESH, len(PRE))  # noqa: E731
    heard = {len(PRE + FRESH): "hey sammy whats the time", len(FRESH): "the time"}
    check("prefix + fresh with the wake phrase -> the whole command after it (not cut)", T() == "whats the time")
    heard = {len(PRE + FRESH): "hey sammy hey sammy openpen chrom", len(FRESH): "chrom"}
    check("...and it is cleaned like any voice command ('open' verb fixed)", T() == "open chrom")
    heard = {len(PRE + FRESH): "a summer open chrome", len(FRESH): "open chrome"}
    check("no wake phrase found in the text -> ONLY the fresh recording is used (the M8 way)", T() == "open chrome")
    heard = {len(PRE + FRESH): "hey sammy", len(FRESH): "hease emy open chrome"}
    check("nothing after the wake phrase -> the fresh recording, without a leftover near-miss of the wake phrase",
          T() == "open chrome")
    heard = {len(PRE + FRESH): "hey sammy", len(FRESH): "hey ammy"}
    check("the fresh part is only a wake phrase -> empty (never sent as a command)", T() == "")
    heard = {len(PRE): "hey sammy"}
    check("no fresh audio at all and nothing after the wake phrase -> empty",
          local_asr.transcript_after_wake(PRE, len(PRE)) == "")
    heard = {len(PRE + FRESH): "hey sammy what's the time", len(FRESH): "the time"}
    check("an opposite meaning is still never snapped ('what's the time' stays)", T() == "what's the time")
with mock.patch.object(local_asr, "transcribe_pcm", broken):
    fv3 = types.SimpleNamespace(transcribe_pcm=lambda p: "hey sammy open notepad")
    check("local engine failure -> the Vosk fallback on the fresh recording only, wake phrase removed, no cloud",
          local_asr.transcript_after_wake(PRE + FRESH, len(PRE), vosk_module=fv3) == "open notepad")

print("\n== F. Ears update (2026-11-25): Canary hears the COMMAND, Parakeet 110M stays for the wake phrase")
check("command model lives in Downloads\\SAMMI_ASR (Canary 180M flash); encoder, decoder and tokens hash-pinned",
      local_asr.DEFAULT_COMMAND_MODEL_PATH.parent.name == "SAMMI_ASR" and "canary-180m-flash" in local_asr.COMMAND_MODEL_NAME
      and set(local_asr.COMMAND_MODEL_FILES) == {"encoder", "decoder", "tokens"}
      and all(len(h) == 64 for _n, h in local_asr.COMMAND_MODEL_FILES.values()))
ctmp = Path(tempfile.mkdtemp(prefix="sammi_cmd_asr_t_"))
cfiles = {}
for key, (name, _h) in local_asr.COMMAND_MODEL_FILES.items():
    (ctmp / name).write_bytes(f"fake cmd {key}".encode())
    cfiles[key] = (name, hashlib.sha256(f"fake cmd {key}".encode()).hexdigest().upper())


class FakeCanary(FakeRec):
    made = []

    @classmethod
    def from_nemo_canary(cls, **kw):
        cls.made.append(kw)
        return cls("Hey Sammy, open YouTube.")


cengine = types.SimpleNamespace(OfflineRecognizer=FakeCanary)


def reset_cmd():
    local_asr._command_recognizer = None
    local_asr._command_load_error = None


with mock.patch.dict("os.environ", {local_asr.COMMAND_MODEL_PATH_ENV: str(ctmp)}), \
        mock.patch.object(local_asr, "COMMAND_MODEL_FILES", cfiles):
    reset_cmd()
    crec = local_asr.load_command(engine_module=cengine)
    kw = FakeCanary.made[-1]
    check("loads Canary with the hash-checked files, English in and out, 2 threads",
          kw["num_threads"] == 2 and kw["src_lang"] == "en" and kw["tgt_lang"] == "en"
          and kw["encoder"].endswith(cfiles["encoder"][0]) and kw["decoder"].endswith(cfiles["decoder"][0]))
    with mock.patch.object(local_asr, "_command_recognizer", crec):
        check("a command is transcribed by Canary (normalised)", local_asr.transcribe_command(pcm(1000)) == "hey sammy open youtube")
        check("best_transcript uses Canary + the usual clean-up", local_asr.best_transcript(pcm(1000)) == "open youtube")
        with mock.patch.object(local_asr, "_recognizer", FakeRec("hey sam")):
            check("the WAKE check still uses Parakeet 110M, never Canary", local_asr.wake_phrase_in(pcm(1000)) is False)
        check("audio shorter than 0.4 s -> '' without decoding", local_asr.transcribe_command(pcm(1000, 0.2)) == "")
        bad = BadRec()
        with mock.patch.object(local_asr, "_command_recognizer", bad), \
                mock.patch.object(local_asr, "transcribe_pcm", lambda p: "parakeet text"):
            check("Canary failing while decoding -> Parakeet 110M takes over", local_asr.transcribe_command(pcm(1000)) == "parakeet text")
    reset_cmd()
    (ctmp / cfiles["decoder"][0]).write_bytes(b"tampered")
    try:
        local_asr.load_command(engine_module=cengine)
        check("tampered command model refused", False)
    except local_asr.LocalAsrError as e:
        check("a command model file with a different SHA-256 is refused", "do not match" in str(e))
reset_cmd()
with mock.patch.dict("os.environ", {local_asr.COMMAND_MODEL_PATH_ENV: str(ctmp / "missing")}):
    try:
        local_asr.load_command(engine_module=cengine)
        check("missing command model refused", False)
    except local_asr.LocalAsrError as e:
        check("missing command model folder -> LocalAsrError 'missing'", "missing" in str(e))
reset_cmd()
with mock.patch.object(local_asr, "_command_load_error", "The local command speech model is missing."), \
        mock.patch.dict(sys.modules, {"sherpa_onnx": types.ModuleType("sherpa_onnx")}), \
        mock.patch.object(local_asr, "transcribe_pcm", lambda p: "parakeet text"):
    check("Canary unavailable (remembered) -> Parakeet 110M, no retry storm", local_asr.transcribe_command(pcm(1000)) == "parakeet text")
check("with no engine ever started, a command never loads Canary (light path)",
      "sherpa_onnx" not in sys.modules and local_asr._command_recognizer is None)
reset_cmd()

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} local ASR tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
