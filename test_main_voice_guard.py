"""
test_main_voice_guard.py -- final security remediation 2026-11-15 inside the REAL main() loop:
R-23 (a spoken /forget needs a typed YES; note text is never spoken) and D-11 routing (a /mic transcript is handled
like typed text: local commands stay local, only ordinary chat TEXT reaches the brain).
Run: python test_main_voice_guard.py
Safe: brain, mic, Vosk and tools are fakes; data files live in a temp folder; speaking is recorded only.
Synthetic notes only. No network, no Gemini, no microphone.
"""

import contextlib
import io
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import action_log
import memory
import permissions
import privacy_context
import settings

BRAINS = []
STATE = {"voice_text": "", "mic_error": None}
SECRET_A = "SYNTHETIC-NOTE-ALPHA zeta locker code"
SECRET_B = "SYNTHETIC-NOTE-BRAVO garden plan"


class FakeBrain:
    def __init__(self, memory_text=""):
        BRAINS.append(self)
        self.reply_calls, self.speech_calls, self.transcribe_calls = [], [], 0
        self.thinking_warning, self.history, self.last_request = "", [], None

    def reply(self, text):
        self.reply_calls.append(text)
        return "Brain answer."

    def transcribe(self, _wav):
        self.transcribe_calls += 1
        raise AssertionError("cloud transcription must never be used")

    def speech_text(self, text):
        self.speech_calls.append(text)
        return text


def fake_listen(brain):
    if STATE["mic_error"]:
        raise fm.MicError(STATE["mic_error"])
    return STATE["voice_text"]


fb = types.ModuleType("brain")
fb.Brain, fb.BrainError = FakeBrain, type("BrainError", (Exception,), {})
fm = types.ModuleType("mic")
fm.MicError = type("MicError", (Exception,), {})
fm.listen = fake_listen
fm.allow_live_audio = lambda: None
fv = types.ModuleType("vosk_confirmation")
fv.listen_for_confirmation = lambda: "yes"
ft = types.ModuleType("tools")
ft.APPS, ft.match_action, ft.run_action, ft.extract_app_name = {}, (lambda t: None), (lambda a: (True, "ran")), (lambda t: None)
ft.validate_installed_target = lambda *a, **k: (False, "no", None)
ft.find_installed_app = lambda q: types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None, target=None, reason="no", candidates=())
ft.open_installed_app = lambda *a, **k: (False, "no")
sys.modules.update({"brain": fb, "mic": fm, "vosk_confirmation": fv, "tools": ft})

import main  # noqa: E402
import voice  # noqa: E402
import voice_fast  # noqa: E402

passed = failed = 0
DATA = Path(tempfile.mkdtemp(prefix="sammi_vguard_"))
F = voice.fix_pronunciation


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def session(lines, voice_text=None, speech="en", mic_error=None):
    BRAINS.clear()
    STATE["voice_text"], STATE["mic_error"] = voice_text or "", mic_error
    s = types.SimpleNamespace(prompts=[], spoken=[])
    it = iter(list(lines) + ["exit"])

    def inp(prompt=""):
        s.prompts.append(prompt)
        try:
            return next(it)
        except StopIteration:
            raise EOFError
    out = io.StringIO()
    main.voice_on = True
    with contextlib.ExitStack() as st:
        for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                          (action_log, "sammi_action_log.json")):
            st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
        st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=lambda text, synth=None, play=None: s.spoken.append(text) or {}))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: s.spoken.append(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": speech, "SAMMI_FAST_VOICE": "1", "SAMMI_VOICE": ""}))
        st.enter_context(mock.patch("builtins.input", side_effect=inp))
        st.enter_context(contextlib.redirect_stdout(out))
        main.main()
    s.out, s.brain = out.getvalue(), BRAINS[-1]
    s.asked = [p for p in s.prompts if p != "Umer: "]
    return s


def notes():
    return [it["text"] for it in memory.MemoryStore(path=DATA / "sammi_memory.json").items]


def leaks(s):
    return [x for x in s.spoken + s.brain.speech_calls + s.brain.reply_calls + s.asked if "SYNTHETIC-NOTE" in x]


def reset_notes(*texts):
    store = memory.MemoryStore(path=DATA / "sammi_memory.json")
    store.items = []
    store._save()
    for t in texts:
        store.add(t)


print("\n== A. a spoken /forget needs a typed YES (R-23)")
reset_notes(SECRET_A, SECRET_B)
s = session(["/mic", "no"], voice_text="/forget 1")
check("spoken '/forget 1' + typed 'no' -> the note is KEPT", notes() == [SECRET_A, SECRET_B], notes())
check("...a typed YES was asked, naming the note NUMBER only", any("type YES" in p and "note 1" in p for p in s.asked)
      and not any("SYNTHETIC" in p for p in s.asked), s.asked)
check("...and the fixed 'nothing was changed' text is spoken", F(main.VOICE_CHANGE_CANCELLED) in s.spoken, s.spoken)
s = session(["/mic", "YES"], voice_text="/forget 1")
check("spoken '/forget 1' + typed YES -> exactly that note removed", notes() == [SECRET_B], notes())
check("...spoken reply is the fixed MSG_FORGOT; no note text spoken, asked or sent anywhere",
      F(memory.MSG_FORGOT) in s.spoken and leaks(s) == [], (s.spoken, leaks(s)))
check("...the brain was never asked (no chat, no cloud transcription)", s.brain.reply_calls == [] and s.brain.transcribe_calls == 0)
reset_notes(SECRET_A, SECRET_B)
s = session(["/mic", "yes please"], voice_text="/forget garden")
check("spoken '/forget garden' (words) + an answer that is not YES -> kept", notes() == [SECRET_A, SECRET_B], notes())
s = session(["/mic", "YES"], voice_text="/forget garden")
check("spoken '/forget garden' + YES -> only the matching note removed; the question showed its number (2)",
      notes() == [SECRET_A] and any("note 2" in p for p in s.asked) and leaks(s) == [], (notes(), s.asked))
reset_notes(SECRET_A, SECRET_B)
s = session(["/mic"], voice_text="/forget synthetic-note")
check("spoken /forget matching TWO notes -> nothing removed, no question, list PRINTED only (never spoken)",
      notes() == [SECRET_A, SECRET_B] and s.asked == [] and SECRET_A in s.out and leaks(s) == [], (s.asked, leaks(s)))
s = session(["/mic"], voice_text="/forget nothing-like-this")
check("spoken /forget with no match -> fixed text, no question, nothing removed",
      notes() == [SECRET_A, SECRET_B] and s.asked == [] and any("No saved note matches" in x for x in s.spoken), s.spoken)
s = session(["/mic"], voice_text="/forget 9")
check("spoken /forget 9 (no such number) -> fixed text, no question", s.asked == [] and notes() == [SECRET_A, SECRET_B])
s = session(["/mic"], voice_text="/forget 1")  # input ends (EOF) at the question
check("spoken /forget 1 and the typed answer never comes (EOF) -> kept", notes() == [SECRET_A, SECRET_B], notes())
s = session(["/mic", "no"], voice_text="/forget all")
check("spoken '/forget all' + 'no' -> everything kept", notes() == [SECRET_A, SECRET_B], notes())
s = session(["/mic", "YES"], voice_text="/forget all")
check("spoken '/forget all' + YES -> all notes removed, fixed reply", notes() == [] and leaks(s) == [], (notes(), s.spoken))
reset_notes(SECRET_A, SECRET_B)
s = session(["/mic", "YES"], voice_text="/forget 1", speech="ur")
check("Urdu mode: only fixed texts reach brain.speech_text (Gemini); no note text",
      notes() == [SECRET_B] and leaks(s) == [] and memory.MSG_FORGOT in s.brain.speech_calls, s.brain.speech_calls)

print("\n== B. typed commands keep their behaviour")
reset_notes(SECRET_A, SECRET_B)
s = session(["/forget 1"])
check("TYPED '/forget 1' still removes at once, without a question", notes() == [SECRET_B] and s.asked == [], (notes(), s.asked))
s = session(["/forget all", "yes"])
check("TYPED '/forget all' still uses its own yes/no question", notes() == [] and len(s.asked) == 1, s.asked)

print("\n== C. /mic transcripts are routed like typed text (D-11)")
reset_notes(SECRET_A)
s = session(["/mic"], voice_text="/memories")
check("spoken /memories -> list PRINTED, never spoken, never sent to the brain",
      SECRET_A in s.out and leaks(s) == [] and s.brain.reply_calls == [], (leaks(s), s.brain.reply_calls))
s = session(["/mic"], voice_text="/remember SYNTHETIC-NOTE-CHARLIE bus pass")
check("spoken /remember saves the note (not destructive), fixed reply, nothing sent to the brain",
      "SYNTHETIC-NOTE-CHARLIE bus pass" in notes() and s.brain.reply_calls == [] and leaks(s) == [], (notes(), leaks(s)))
s = session(["/mic"], voice_text="what is the capital of france")
check("spoken ordinary chat -> exactly that TEXT goes to the brain once; no audio, no cloud transcription",
      s.brain.reply_calls == ["what is the capital of france"] and s.brain.transcribe_calls == 0, s.brain.reply_calls)
check("...the screen says the speech was turned into text on this laptop", "turned into text on this laptop" in s.out)
s = session(["/mic"], voice_text="/mic")
check("a spoken '/mic' is not sent to the brain; the fixed hint is spoken", s.brain.reply_calls == [] and F(main.VOICE_MIC_AGAIN) in s.spoken)
s = session(["/mic"], voice_text="/privacy memory relevant")
check("spoken /privacy is still refused", F(main.PRIVACY_VOICE_REFUSAL) in s.spoken and s.brain.reply_calls == [])
s = session(["/mic"], voice_text="trash docs\\a.txt")
check("spoken file commands are still refused with the updated fixed text",
      F(main.MIC_FILE_REFUSAL) in s.spoken and "Gemini" not in main.MIC_FILE_REFUSAL, s.spoken)
s = session(["/mic"], mic_error="Local speech recognition (Vosk) is not available, so nothing was recorded or sent. Please type instead.")
check("local recognition unavailable -> printed [mic] message, nothing reaches the brain",
      "[mic] Local speech recognition" in s.out and s.brain.reply_calls == [] and s.brain.transcribe_calls == 0)
s = session(["/mic"], voice_text="")
check("nothing heard -> 'did not hear anything', nothing sent", "did not hear anything" in s.out and s.brain.reply_calls == [])
s = session(["/privacy"])
check("/privacy status says /mic recordings never leave the laptop and no longer lists them under Gemini",
      "never leave this laptop" in s.out and "/mic recordings (to turn speech into text)" not in s.out)
reset_notes()

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} main voice-guard tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
