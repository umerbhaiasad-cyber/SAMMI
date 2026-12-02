"""
test_urdu_ears.py -- 2026-12-01 the second LOCAL ear for Urdu (urdu_ears.py + its hooks in wake.py and sammi_core.py).
Run: python test_urdu_ears.py
Safe: no microphone, no model, no network. The real sherpa_onnx and sounddevice are BLOCKED in this process; the speech
engine, the audio stream and the clock are fakes. Temp folders only.
"""

import array
import contextlib
import hashlib
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import dexter_testkit as kit  # blocks sherpa_onnx / sounddevice first
import local_asr
import urdu_ears
import wake

check, section = kit.check, kit.section

# Devanagari is built from code points here so that an editor can never silently change the test's own letters.
KAR = "कर"                                  # kar
KARTE = "करते"                    # karte
SAMAJH = "समझ"                         # samajh
MEIN = "में"                           # mein
EK = "एक"                                   # ek
MINIMIZE_LINE = "ये Windows minimize " + KAR + " दो."
PAKISTAN = "पाकिस्तान"
QALAM_TWO = "क़लम"                # ka + dot (two characters)
QALAM_ONE = "क़लम"                      # the single dotted letter
URDU_WEATHER = "آج کا موسم کیسا ہے"
URDU_WAKE = "ہے سیمی، "  # "hey sammi," in Urdu script


def pcm(value, seconds=1.0):
    return array.array("h", [value] * int(local_asr.SAMPLE_RATE * seconds)).tobytes()


section("A. settings and import")
ENGINE_AT_IMPORT = "sherpa_onnx" in sys.modules
check("importing urdu_ears loaded no engine", not ENGINE_AT_IMPORT and urdu_ears._recognizer is None)
check("the model lives next to SAMMI's other speech models",
      urdu_ears.DEFAULT_MODEL_PATH.parent == local_asr.DEFAULT_MODEL_PATH.parent
      and urdu_ears.MODEL_NAME == "sherpa-onnx-whisper-turbo")
check("all three model files are pinned by SHA-256", set(urdu_ears.MODEL_FILES) == {"encoder", "decoder", "tokens"}
      and all(len(h) == 64 for _n, h in urdu_ears.MODEL_FILES.values()))
check("only Urdu and Hindi count as Urdu", urdu_ears.URDU_LANGUAGES == {"ur", "hi"})
with mock.patch.dict(os.environ, {urdu_ears.SWITCH_ENV: "off"}):
    check("SAMMI_URDU_EARS=off switches it off", not urdu_ears.enabled())
with mock.patch.dict(os.environ, {urdu_ears.SWITCH_ENV: "on"}):
    check("on by default / when set to on", urdu_ears.enabled())
check("wake.second_ear is None at import (tests and tools never use it)", wake.second_ear is None)
source = Path(urdu_ears.__file__).read_text(encoding="utf-8")
check("urdu_ears.py has no network, logging or file-writing code",
      not any(w in source for w in ("import socket", "urllib", "import requests", "google", "http.client", "logging",
                                    "write_bytes", "write_text", "\"wb\"", "'wb'")))

section("B. load (fake engine, temp files)")
made = []


class _Recognizer:
    @classmethod
    def from_whisper(cls, **kw):
        made.append(kw)
        return cls()


engine = types.SimpleNamespace(OfflineRecognizer=_Recognizer)


def reset():
    urdu_ears._recognizer, urdu_ears._load_error = None, None


with tempfile.TemporaryDirectory() as d:
    files = {}
    for key, (name, _h) in urdu_ears.MODEL_FILES.items():
        data = f"fake {key}".encode()
        Path(d, name).write_bytes(data)
        files[key] = (name, hashlib.sha256(data).hexdigest().upper())
    with mock.patch.dict(os.environ, {urdu_ears.MODEL_PATH_ENV: d}):
        reset()
        try:
            urdu_ears.load(engine_module=engine)  # the real pinned hashes do not match these fake files
            check("changed model files are refused even with a working engine", False)
        except local_asr.LocalAsrError:
            check("changed model files are refused even with a working engine", not made)
        with mock.patch.object(urdu_ears, "MODEL_FILES", files):
            reset()
            rec = urdu_ears.load(engine_module=engine)
            check("loaded once with language auto, transcribe (not translate), 4 threads",
                  len(made) == 1 and made[0]["language"] == "" and made[0]["task"] == "transcribe"
                  and made[0]["num_threads"] == 4 and made[0]["encoder"].endswith("turbo-encoder.int8.onnx"), made)
            check("a second load reuses it", urdu_ears.load() is rec and len(made) == 1)
    # "sherpa_onnx" is replaced by the fake engine for the no-engine-argument path: nothing native is ever imported.
    with mock.patch.dict(os.environ, {urdu_ears.MODEL_PATH_ENV: str(Path(d) / "missing")}), \
            mock.patch.dict(sys.modules, {"sherpa_onnx": engine}):
        reset()
        for _ in range(2):
            try:
                urdu_ears.load()
            except local_asr.LocalAsrError:
                pass
        check("a missing model / engine is remembered (no slow retry for every command)",
              urdu_ears._load_error is not None and urdu_ears._recognizer is None)
        reset()
        thread = urdu_ears.start_in_background()
        thread.join(20)
        check("the background load never raises", not thread.is_alive() and urdu_ears._recognizer is None)
reset()

section("C. hear (fake recognizer)")


class FakeRec:
    def __init__(self, lang, text, error=None):
        self.lang, self.text, self.error, self.sizes = lang, text, error, []

    def create_stream(self):
        rec = self

        class _S:
            result = types.SimpleNamespace(lang=rec.lang, text=rec.text)

            def accept_waveform(self, rate, samples):
                rec.sizes.append((rate, len(samples)))

        return _S()

    def decode_stream(self, stream):
        if self.error:
            raise self.error


r = FakeRec("hi", "  " + KAR + "  ")
check("language and text come back", urdu_ears.hear(pcm(5), recognizer=r) == ("hi", KAR))
check("16 kHz audio is handed over", r.sizes[-1] == (16000, 16000))
r = FakeRec("<|ur|>", "x")
check("a '<|ur|>' style language code is read as 'ur'", urdu_ears.hear(pcm(5), recognizer=r)[0] == "ur")
r = FakeRec("en", "x")
urdu_ears.hear(pcm(1, 10) + pcm(2, 30), recognizer=r)
check("more than 30 s: only the newest 30 s are heard", r.sizes[-1][1] == 30 * 16000, r.sizes)
try:
    urdu_ears.hear(pcm(5), recognizer=FakeRec("ur", "x", RuntimeError("native")))
    check("an engine error becomes LocalAsrError", False)
except local_asr.LocalAsrError:
    check("an engine error becomes LocalAsrError", True)

section("D. Devanagari -> Roman Urdu")
R = urdu_ears.roman
check("'kar' stays kar (the dotted-letter table must not turn k into q)", R(KAR) == "kar", ascii(R(KAR)))
check("the unwritten a is dropped in the middle: karte", R(KARTE) == "karte", R(KARTE))
check("samajh", R(SAMAJH) == "samajh", R(SAMAJH))
check("the usual spelling 'mein'", R(MEIN) == "mein", R(MEIN))
check("pakistan", R(PAKISTAN) == "pakistan", R(PAKISTAN))
check("a dotted letter works typed as one or two characters",
      R(QALAM_ONE) == "qalam" and R(QALAM_TWO) == "qalam", (R(QALAM_ONE), R(QALAM_TWO)))
check("mixed with English words", R(MINIMIZE_LINE) == "ye Windows minimize kar do.", R(MINIMIZE_LINE))
check("digits and the Hindi full stop", R("१२।") == "12.", ascii(R("१२।")))
check("Urdu script and English are not touched", R(URDU_WEATHER + " ok") == URDU_WEATHER + " ok")
every = "".join(chr(c) for c in range(0x0900, 0x0980))
check("no Devanagari letter survives, whatever Whisper writes",
      not any("ऀ" <= ch <= "ॣ" for ch in R(every)), ascii(R(every)))

section("E. command text")
T = urdu_ears.command_text
check("Roman text is written like Canary's (lower case, no punctuation)",
      T(MINIMIZE_LINE) == "ye windows minimize kar do", T(MINIMIZE_LINE))
check("only the words after the wake phrase (English letters)", T("so yes. Hey Sammy, " + EK + " " + KAR) == "ek kar",
      T("so yes. Hey Sammy, " + EK + " " + KAR))
check("Urdu script is kept, without the end punctuation", T(URDU_WEATHER + "؟") == URDU_WEATHER)
check("the Urdu-script wake phrase is removed", T(URDU_WAKE + URDU_WEATHER) == URDU_WEATHER, ascii(T(URDU_WAKE + URDU_WEATHER)))
check("only the wake phrase -> empty", T("Hey Sammy.") == "")
check("a normal 'hai' sentence is not cut", T("ye ہے سب") == "ye ہے سب")

section("F. which first-ear texts are local commands (no Whisper, no delay)")
for t in ("open chrome", "open youtube", "open calculator", "what's the volume", "take a screenshot", "slash drafts",
          "slash wake off", "/drafts", "yes", "no", "okay", "go to sleep", "stop listening", "minimize this window",
          "minimize chrome", "open chrome and vs code side by side"):
    check(f"local: {t!r}", urdu_ears.is_local_command(t) is True)
# Canary's real texts for Umer's ten Urdu recordings (measured 2026-12-01): none of them may skip Whisper.
for t in ("crown gold dog", "youtube holo or ghana chalau", "awa sori gam guru", "mira screamshot low",
          "how is the most important case ahead", "new windows minimize curves", "mujahic jokes are now",
          "baghdish sangha capital jaheh", "ere lyc email letter", "don't marry bars or much or a hair hole"):
    check(f"not local: {t!r}", urdu_ears.is_local_command(t) is False)

section("G. second_opinion: the rule")
heard = []


def listener_for(lang, text, error=None):
    def listener(audio):
        heard.append(len(audio))
        if error:
            raise error
        return lang, text

    return listener


def ask(first, lang="ur", text=URDU_WEATHER, audio=None, **kw):
    heard.clear()
    try:
        return urdu_ears.second_opinion(audio if audio is not None else pcm(5), first,
                                        listener=listener_for(lang, text, **kw))
    except Exception as e:  # noqa: BLE001  it must never raise: the check that gets this value fails
        return f"RAISED {type(e).__name__}"


check("a local command: Whisper is not even asked", ask("open chrome") == "open chrome" and not heard)
check("Urdu recognised: Whisper's text is used", ask("how is the most important case ahead") == URDU_WEATHER and heard)
check("Hindi recognised: Roman Urdu, never Devanagari", ask("new windows minimize curves", "hi", MINIMIZE_LINE)
      == "ye windows minimize kar do")
for lang in ("en", "is", "es", "ar", "cy", ""):
    check(f"language {lang!r}: Canary's text is kept", ask("tell me joe", lang, "Tell me a joke.") == "tell me joe")
check("engine error: Canary's text", ask("tell me joe", error=local_asr.LocalAsrError("x")) == "tell me joe")
check("any other error: Canary's text", ask("tell me joe", error=ValueError("x")) == "tell me joe")
check("empty Whisper result: Canary's text", ask("tell me joe", "ur", " . ") == "tell me joe")
check("nothing from Canary (silence): Whisper is not asked", ask("") == "" and not heard)
check("audio shorter than 0.4 s: Whisper is not asked", ask("tell me joe", audio=pcm(5, 0.2)) == "tell me joe" and not heard)
with mock.patch.dict(os.environ, {urdu_ears.SWITCH_ENV: "off"}):
    check("switched off: Whisper is not asked", ask("tell me joe") == "tell me joe" and not heard)
heard.clear()
check("a broken local rule can never break a command",
      urdu_ears.second_opinion(pcm(5), "tell me joe", is_local=lambda _t: 1 / 0, listener=listener_for("ur", "x"))
      == "tell me joe")

section("H. wake.listen hands the finished command to the second ear")
CHUNK = wake.CHUNK_SAMPLES


def chunk(value):
    return array.array("h", [value] * CHUNK).tobytes()


QUIET, SPEECH, WAKE = chunk(20), chunk(3000), chunk(1234)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeDetector:
    def load(self):
        pass

    def new_stream(self):
        return object()

    def feed(self, stream, piece):
        return piece == WAKE


def run(first_text="mujahic jokes are now", second=None, follow_up=False, after_wake=None, vad=None):
    clock = Clock()
    say = [SPEECH] * 6 + [QUIET] * 40
    if after_wake is not None:
        scripts = [[QUIET] * 12 + [WAKE] + say]
    else:
        scripts = ([] if follow_up else [[QUIET] * 12 + [WAKE]]) + [say]
    state = {"opened": 0, "queue": None, "script": []}

    @contextlib.contextmanager
    def factory(queue):
        state["script"] = list(scripts[state["opened"]]) if state["opened"] < len(scripts) else []
        state["opened"] += 1
        state["queue"] = queue
        try:
            yield object()
        finally:
            state["queue"] = None
            queue.clear()

    def sleep(_dt):
        clock.t += 0.1
        if state["queue"] is not None and state["script"]:
            state["queue"].push(state["script"].pop(0))

    asked = []

    def ear(audio, text):
        asked.append((len(audio), text))
        return second(audio, text) if callable(second) else second

    fake_mic = types.ModuleType("mic")
    fake_mic.voice_to_command = lambda t: t
    fake_mic.live_audio_allowed = lambda: True
    with mock.patch.dict(sys.modules, {"mic": fake_mic}), mock.patch.object(wake, "turn_detector", vad), \
            mock.patch.object(wake, "second_ear", ear if second is not None else None):
        out = wake.listen(FakeDetector(), stream_factory=factory, keypressed=lambda: False, clock=clock, sleep=sleep,
                          gate=wake.SpeechGate(clock=clock), transcribe=lambda _p: first_text, out=lambda *_: None,
                          check_ready=lambda: None, quiet_no_command=False, follow_up=follow_up,
                          transcribe_after_wake=after_wake)
    return out, asked


out, asked = run()
check("no second ear installed: the first text, as before", out.kind == wake.COMMAND and out.text == "mujahic jokes are now", out)
out, asked = run(second="mujhe ek joke sunao")
check("the command after 'Hey SAMMI' is heard again with its audio, and the new text is the command",
      out.kind == wake.COMMAND and out.text == "mujhe ek joke sunao" and len(asked) == 1
      and asked[0][1] == "mujahic jokes are now" and asked[0][0] >= 6 * CHUNK * 2, (out, asked))
out, asked = run(second=lambda a, t: (_ for _ in ()).throw(RuntimeError("boom")))
check("a second ear that raises keeps the first text", out.kind == wake.COMMAND and out.text == "mujahic jokes are now", out)
out, asked = run(second="")
check("an empty second answer keeps the first text", out.text == "mujahic jokes are now", out)
out, asked = run(first_text="", second="should not be used")
check("silence (no first text): the second ear is not asked", out.kind == wake.NO_COMMAND and not asked, (out, asked))
prefixes = []


def after_wake(audio, fresh_start):
    prefixes.append(fresh_start)
    return "mujahic jokes are now"


out, asked = run(second="mujhe ek joke sunao", after_wake=after_wake)
check("one-breath: the second ear gets the 2 s before the wake phrase too",
      out.text == "mujhe ek joke sunao" and prefixes and prefixes[0] > 0 and asked[0][0] > prefixes[0]
      and asked[0][0] >= prefixes[0] + 6 * CHUNK * 2, (out, asked, prefixes))
out, asked = run(second="mujhe ek joke sunao", follow_up=True)
check("follow-up window: the second ear is used too",
      out.kind == wake.COMMAND and out.text == "mujhe ek joke sunao" and len(asked) == 1, (out, asked))
out, asked = run(first_text="hmm", second="should not be used", follow_up=True)
check("follow-up noise / one word: the second ear is not asked", not asked, (out, asked))


class FakeVad:
    def reset(self):
        pass

    def speech(self, piece):
        return piece == SPEECH


out, asked = run(first_text="what time is it", second="waqt kya hua hai", vad=FakeVad())
check("smart end-of-turn: the early check uses only the first ear; the second ear is asked once, at the end",
      out.text == "waqt kya hua hai" and len(asked) == 1, (out, asked))

section("I. sammi_core installs it only in the real app")
import gmail_send  # noqa: E402

loads = []
with mock.patch.object(wake, "second_ear", None):
    with kit.core_session(extra_patches=[(urdu_ears, "start_in_background", lambda: loads.append(1)),
                                         (gmail_send, "live_allowed", lambda: False)]):
        check("tests / tools: no second ear, nothing loaded", wake.second_ear is None and not loads)
core_source = Path(wake.__file__).with_name("sammi_core.py").read_text(encoding="utf-8")
block = core_source[core_source.index("wake.second_ear = None"):][:400]
check("the real app: installed and loaded in the background, only when enabled",
      "if gmail_send.live_allowed() and urdu_ears.enabled():" in block
      and "wake.second_ear = urdu_ears.second_opinion" in block and "urdu_ears.start_in_background()" in block, block)
check("sensitive yes/no confirmations do not use it",
      "urdu_ears" not in Path(wake.__file__).with_name("vosk_confirmation.py").read_text(encoding="utf-8"))

kit.finish("Urdu second-ear")
