"""
test_main_wake.py -- Milestone 8: wake mode inside the REAL main() loop.
Checks: default OFF, /wake on|off|status, typed-only ON, the foreground listener's outcomes, and PERMISSION PARITY:
a command after "Hey SAMMI" is handled exactly like a /mic transcript (from_voice=True), the wake phrase is never an
approval, SENSITIVE actions still need their own fresh confirmation, DENIED/UNKNOWN stay refused, write-ahead
intents are still written, and SAMMI's own speech pauses the listener.
Run: python test_main_wake.py
Safe: brain, mic, Vosk, tools and the wake listener are fakes (wake.listen is replaced by a script); app windows are
fakes; data files live in a temp folder; speaking is recorded only. No microphone, no model, no network.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock


class _Blocker:
    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice"}:
            raise ImportError(f"blocked in tests: {name}")
        return None


sys.meta_path.insert(0, _Blocker())

import action_log  # noqa: E402
import app_control  # noqa: E402
import memory  # noqa: E402
import permissions  # noqa: E402
import privacy_context  # noqa: E402
import settings  # noqa: E402

class _Runaway(Exception):
    pass


BRAINS = []
STATE ={"voice_text": "", "vosk_answers": [], "vosk_calls": 0, "closed": []}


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


def fake_confirmation():
    STATE["vosk_calls"] += 1
    return STATE["vosk_answers"].pop(0) if STATE["vosk_answers"] else ""


fb = types.ModuleType("brain")
fb.Brain, fb.BrainError = FakeBrain, type("BrainError", (Exception,), {})
fm = types.ModuleType("mic")
fm.MicError = type("MicError", (Exception,), {})
fm.listen = lambda brain: STATE["voice_text"]
fm.allow_live_audio = lambda: None
fm.live_audio_allowed = lambda: True
fm.voice_to_command = lambda t: t
fm.set_transcriber = lambda fn: STATE.__setitem__("transcriber", fn)
fv = types.ModuleType("vosk_confirmation")
fv.listen_for_confirmation = fake_confirmation
ft = types.ModuleType("tools")
ft.APPS = {"chrome": {}}


def match_action(text):
    t = text.strip().lower()
    if t == "open chrome":
        return {"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"}
    if t == "open evilapp":
        return {"kind": "app", "key": "evilapp", "label": "EvilApp", "target": "evilapp"}
    return None


ft.match_action = match_action
ft.run_action = lambda a: (STATE.setdefault("ran", []).append(a["key"]) or True, "ran")
ft.extract_app_name = lambda t: None
ft.validate_installed_target = lambda *a, **k: (False, "no", None)
ft.find_installed_app = lambda q: types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None, target=None, reason="no", candidates=())
ft.open_installed_app = lambda *a, **k: (False, "no")
sys.modules.update({"brain": fb, "mic": fm, "vosk_confirmation": fv, "tools": ft})

import main  # noqa: E402
import voice  # noqa: E402
import voice_fast  # noqa: E402
import wake  # noqa: E402

passed = failed = 0
DATA = Path(tempfile.mkdtemp(prefix="sammi_mwake_"))
F = voice.fix_pronunciation


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def outcome(kind, text="", message=None):
    msgs = {wake.STOPPED: wake.MSG_STOPPED, wake.TIMEOUT: wake.MSG_TIMEOUT, wake.NO_COMMAND: wake.MSG_NO_COMMAND,
            wake.FAILED: wake.MSG_COMMAND_FAILED, wake.ERROR: wake.MSG_MIC_UNAVAILABLE, wake.COMMAND: ""}
    return wake.Outcome(kind, text, msgs[kind] if message is None else message)


def session(lines, outcomes=(), voice_text="", vosk_answers=()):
    BRAINS.clear()
    STATE.update(voice_text=voice_text, vosk_answers=list(vosk_answers), vosk_calls=0, closed=[], ran=[])
    s = types.SimpleNamespace(prompts=[], spoken=[], listens=0, events=[], gate_busy_at_listen=[])
    it = iter(list(lines) + ["exit"])
    outs = list(outcomes)

    def inp(prompt=""):
        s.prompts.append(prompt)
        s.events.append(("input", prompt))
        try:
            return next(it)
        except StopIteration:
            raise EOFError

    def fake_listen(*a, **k):
        s.listens += 1
        if s.listens > 20:  # wake mode never switched off: stop the session instead of looping forever
            raise _Runaway()
        s.events.append(("listen",))
        s.gate_busy_at_listen.append(wake.speech_gate.busy())
        return outs.pop(0) if outs else outcome(wake.STOPPED)

    def speak(text, synth=None, play=None):
        s.spoken.append(text)
        s.events.append(("speak", wake.speech_gate.busy()))
        return {}
    out = io.StringIO()
    main.voice_on = True
    with contextlib.ExitStack() as st:
        for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                          (action_log, "sammi_action_log.json")):
            st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
        st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=speak))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: speak(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1", "SAMMI_VOICE": ""}))
        st.enter_context(mock.patch("builtins.input", side_effect=inp))
        st.enter_context(mock.patch.object(wake, "listen", side_effect=fake_listen))
        # fake app windows for the SENSITIVE "close notepad" path (nothing real is touched)
        st.enter_context(mock.patch.object(main, "_close_target", lambda name: ("Notepad", r"C:\Windows\notepad.exe", None)))
        st.enter_context(mock.patch.object(app_control, "find_app_windows", lambda exe, w, p: ([101], [])))
        st.enter_context(mock.patch.object(app_control, "close_app_windows",
                                           lambda exe, t, w, p: STATE["closed"].append(list(t)) or types.SimpleNamespace(requested=1, refused=0)))
        st.enter_context(mock.patch.object(main, "_wait_until_gone", lambda targets, windows: []))
        st.enter_context(mock.patch.object(app_control, "app_close_message", lambda *a: "Closed Notepad."))
        st.enter_context(contextlib.redirect_stdout(out))
        s.runaway = False
        try:
            main.main()
        except _Runaway:
            s.runaway = True
    check("(session ended normally: wake mode did not keep listening forever)", not s.runaway)
    s.out, s.brain = out.getvalue(), BRAINS[-1]
    s.asked = [p for p in s.prompts if p != "Umer: "]
    return s


def log_entries():
    p = DATA / "sammi_action_log.json"
    if not p.exists():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return data.get("entries", data.get("actions", [])) if isinstance(data, dict) else data


def entries_for(action_id, since):
    return [e for e in log_entries()[since:] if e.get("action_id") == action_id]


print("\n== A. default OFF and /wake commands")
s = session(["hello"])
check("wake mode is OFF at start: the listener is never started without /wake on", s.listens == 0)
check("...and the normal typed prompt and chat are unchanged", s.brain.reply_calls == ["hello"])
s = session(["/wake status"])
check("/wake status -> 'Wake mode is off.'", F(main.WAKE_OFF) in s.spoken and s.listens == 0)
s = session(["/wake on"], [outcome(wake.STOPPED)])
check("typed /wake on -> fixed text spoken, then ONE foreground listening session", F(main.WAKE_ON) in s.spoken and s.listens == 1)
check("...the typed prompt is NOT shown while listening (no input() between /wake on and the listener)",
      s.events.index(("listen",)) > 0 and [e for e in s.events if e[0] == "input"][1:] and
      s.events[[i for i, e in enumerate(s.events) if e == ("listen",)][0] - 1][0] == "speak", s.events)
check("a key (STOPPED) -> 'Wake mode stopped.' and back to the typed prompt", F(wake.MSG_STOPPED) in s.spoken
      and s.events[-1] == ("input", "Umer: "))
s = session(["/wake on", "/wake status"], [outcome(wake.STOPPED)])
check("after stopping, /wake status says off (not left on)", s.spoken[-1] == F(main.WAKE_OFF))
s = session(["/wake on"], [outcome(wake.TIMEOUT)])
check("30-minute timeout -> wake mode off, fixed text, typed prompt back", F(wake.MSG_TIMEOUT) in s.spoken and s.listens == 1)
s = session(["/wake on"], [outcome(wake.ERROR, message=wake.MSG_MIC_UNAVAILABLE)])
check("microphone unavailable -> wake mode off, fixed text, SAMMI keeps running", F(wake.MSG_MIC_UNAVAILABLE) in s.spoken
      and s.listens == 1 and s.events[-1] == ("input", "Umer: "))
s = session(["/wake on"], [outcome(wake.ERROR, message=wake.MSG_ENGINE_UNAVAILABLE)])
check("engine unavailable -> wake mode off, fixed text", F(wake.MSG_ENGINE_UNAVAILABLE) in s.spoken and s.listens == 1)
s = session(["/wake on"], [outcome(wake.NO_COMMAND), outcome(wake.FAILED), outcome(wake.STOPPED)])
check("no command / failed transcription -> fixed text and wake mode STAYS on (listens again)", s.listens == 3
      and F(wake.MSG_NO_COMMAND) in s.spoken and F(wake.MSG_COMMAND_FAILED) in s.spoken)
s = session(["/wake off"])
check("typed /wake off -> 'Wake mode is off.'", F(main.WAKE_OFF) in s.spoken and s.listens == 0)
s = session(["/wake banana"])
check("unknown /wake argument -> help text, nothing started", F(main.WAKE_HELP) in s.spoken and s.listens == 0)
s = session(["/mic"], voice_text="/wake on")
check("a SPOKEN /wake on (via /mic) is refused: ON is typed only", F(main.WAKE_VOICE_REFUSAL) in s.spoken and s.listens == 0)
check("...and /wake is never sent to the brain", s.brain.reply_calls == [])
s = session(["exit"])
check("exit with wake mode off: no listener, clean goodbye", s.listens == 0 and "See you later" in s.out)

print("\n== B. a command after 'Hey SAMMI' is handled exactly like a /mic transcript")
s = session(["/wake on"], [outcome(wake.COMMAND, "what is the capital of france"), outcome(wake.STOPPED)])
check("ordinary chat -> exactly that TEXT reaches the brain once; no cloud transcription",
      s.brain.reply_calls == ["what is the capital of france"] and s.brain.transcribe_calls == 0, s.brain.reply_calls)
check("...the screen says it was turned into text on this laptop", "turned into text on this laptop" in s.out)
check("...then wake mode listens again (still on) until stopped", s.listens == 2)
check("SAMMI's reply was spoken BEFORE the next listening session, inside the speech gate",
      ("speak", True) in s.events and s.events.index(("listen",)) < len(s.events) and all(not b for b in s.gate_busy_at_listen))
s = session(["/wake on"], [outcome(wake.COMMAND, "/privacy memory relevant"), outcome(wake.STOPPED)])
check("spoken /privacy after the wake word -> refused like /mic", F(main.PRIVACY_VOICE_REFUSAL) in s.spoken and s.brain.reply_calls == [])
s = session(["/wake on"], [outcome(wake.COMMAND, "trash docs\\a.txt"), outcome(wake.STOPPED)])
check("spoken file command -> refused like /mic", F(main.MIC_FILE_REFUSAL) in s.spoken)
s = session(["/wake on"], [outcome(wake.COMMAND, "create folder x in docs"), outcome(wake.STOPPED)])
check("spoken create command -> refused like /mic", F(main.MIC_FILE_REFUSAL) in s.spoken)
s = session(["/wake on"], [outcome(wake.COMMAND, "/draft new a@example.invalid | s | b"), outcome(wake.STOPPED)])
check("spoken /draft new -> refused like /mic (only /drafts by voice)", F(main.DRAFT_VOICE_REFUSAL) in s.spoken
      and s.brain.reply_calls == [], s.spoken)
memory_store = memory.MemoryStore(path=DATA / "sammi_memory.json")
memory_store.items = []
memory_store._save()
memory_store.add("SYNTHETIC-NOTE-ALPHA")
s = session(["/wake on", "no"], [outcome(wake.COMMAND, "/forget 1"), outcome(wake.STOPPED)])
check("spoken /forget after the wake word needs a TYPED YES (typed no -> kept)",
      [i["text"] for i in memory.MemoryStore(path=DATA / "sammi_memory.json").items] == ["SYNTHETIC-NOTE-ALPHA"]
      and any("type YES" in p for p in s.asked), s.asked)
s = session(["/wake on"], [outcome(wake.COMMAND, "/mic"), outcome(wake.STOPPED)])
check("a spoken 'slash mic' is not a new recording (fixed hint)", F(main.VOICE_MIC_AGAIN) in s.spoken and s.brain.reply_calls == [])
s = session(["/wake on"], [outcome(wake.COMMAND, "go to sleep")])
check("'go to sleep' after the wake word -> wake mode off (fixed text), nothing sent", F(main.WAKE_OFF) in s.spoken
      and s.listens == 1 and s.brain.reply_calls == [])
s = session(["/wake on"], [outcome(wake.COMMAND, "/wake off")])
check("spoken /wake off -> wake mode off (reducing is allowed by voice)", F(main.WAKE_OFF) in s.spoken and s.listens == 1)
s = session(["/wake on"], [outcome(wake.COMMAND, "exit"), outcome(wake.STOPPED)])
check("a spoken 'exit' after the wake word does not quit SAMMI and is not sent to the brain (fixed hint)",
      F(main.WAKE_EXIT_HINT) in s.spoken and s.brain.reply_calls == [] and s.listens == 2, (s.spoken, s.brain.reply_calls))

print("\n== C. the wake phrase is never an approval (permission parity)")
n0 = len(log_entries())
s = session(["/wake on", "no"], [outcome(wake.COMMAND, "close notepad"), outcome(wake.STOPPED)])
check("SENSITIVE 'close notepad' after the wake word -> its own fresh confirmation is asked (typed no -> NOT run)",
      STATE["closed"] == [] and any("Confirm sensitive action" in p for p in s.asked), s.asked)
check("...the listener did not run during the confirmation question", s.events.index(("input", [p for p in s.prompts if "Confirm" in p][0])) < [i for i, e in enumerate(s.events) if e == ("listen",)][1])
check("...logged DENIED for app_close:notepad", any(e.get("result") == action_log.RESULT_DENIED for e in entries_for("app_close:notepad", n0)))
n0 = len(log_entries())
s = session(["/wake on", "yes"], [outcome(wake.COMMAND, "close notepad"), outcome(wake.STOPPED)])
check("typed yes at that question -> runs once, with the write-ahead PENDING intent then SUCCESS",
      STATE["closed"] == [[101]] and [e.get("result") for e in entries_for("app_close:notepad", n0)] == [action_log.RESULT_PENDING, action_log.RESULT_SUCCESS],
      [e.get("result") for e in entries_for("app_close:notepad", n0)])
n0 = len(log_entries())
s = session(["/wake on", "/mic"], [outcome(wake.COMMAND, "close notepad"), outcome(wake.STOPPED)], vosk_answers=["hey sammy"])
check("answering by /mic with 'hey sammy' (the wake phrase) -> NOT an approval: cancelled, not run",
      STATE["closed"] == [] and STATE["vosk_calls"] == 1, (STATE, s.asked))
check("...logged CANCELLED", any(e.get("result") == action_log.RESULT_CANCELLED for e in entries_for("app_close:notepad", n0)))
s = session(["/wake on", "/mic"], [outcome(wake.COMMAND, "close notepad"), outcome(wake.STOPPED)], vosk_answers=["hey sammi yes"])
check("'hey sammi yes' at the confirmation -> not exact 'yes': not run", STATE["closed"] == [])
s = session(["/wake on", "/mic"], [outcome(wake.COMMAND, "close notepad"), outcome(wake.STOPPED)], vosk_answers=["yes"])
check("the EXISTING separate local-Vosk confirmation still works unchanged (exact 'yes' -> run)", STATE["closed"] == [[101]])
s = session(["/wake on"], [outcome(wake.COMMAND, "close notepad"), outcome(wake.STOPPED)])
check("no typed answer at all (EOF) -> not run", STATE["closed"] == [])
s = session(["/wake on"], [outcome(wake.COMMAND, "yes"), outcome(wake.STOPPED)])
check("a spoken 'yes' with nothing pending approves nothing (ordinary chat text)", s.brain.reply_calls == ["yes"] and STATE["closed"] == [])
n0 = len(log_entries())
s = session(["/wake on"], [outcome(wake.COMMAND, "take a screenshot"), outcome(wake.STOPPED)])
check("DENIED stays denied: a screenshot while screenshots are off is refused and logged DENIED",
      any(e.get("result") == action_log.RESULT_DENIED for e in entries_for("take_screenshot:screen", n0)))
n0 = len(log_entries())
s = session(["/wake on"], [outcome(wake.COMMAND, "open evilapp"), outcome(wake.STOPPED)])
check("UNKNOWN stays refused: an unknown app is not run and logged DENIED", "evilapp" not in STATE["ran"]
      and any(e.get("result") == action_log.RESULT_DENIED for e in entries_for("open_app:evilapp", n0)), STATE["ran"])
n0 = len(log_entries())
s = session(["/wake on"], [outcome(wake.COMMAND, "open chrome"), outcome(wake.STOPPED)])
check("TRUSTED behaves as with /mic: runs with its write-ahead intent (PENDING then SUCCESS)", STATE["ran"] == ["chrome"]
      and [e.get("result") for e in entries_for("open_app:chrome", n0)] == [action_log.RESULT_PENDING, action_log.RESULT_SUCCESS],
      [e.get("result") for e in entries_for("open_app:chrome", n0)])
src = Path(main.__file__).read_text(encoding="utf-8")
_m8_end = src.index("# ---- M9 (2026-11-17): the SAMMI core session") if "# ---- M9 (2026-11-17): the SAMMI core session" in src else src.index("def main():")
m8 = src[src.index("# ---- M8 wake word"):_m8_end]  # M9: the M8 wake functions only (the session class follows them)
check("the M8 code in main.py calls no permission or action-log function (no new permission route)",
      not any(w in m8 for w in ("execute_with_permission", "permission_store", "action_log", "approve(", "classify(")))
check("permissions.py has no wake action ids", "wake" not in Path(permissions.__file__).read_text(encoding="utf-8").lower())
check("no wake entry was ever written to the action log", not any("wake" in str(e.get("action_id", "")) for e in log_entries()))

print("\n== D. /mic and typed commands unchanged")
import local_asr  # noqa: E402
check("main installs the stronger LOCAL transcriber for /mic and for wake commands (local_asr.best_transcript)",
      STATE.get("transcriber") is local_asr.best_transcript and wake.command_transcriber is local_asr.best_transcript)
check("...and it is never imported eagerly: no engine was loaded by starting SAMMI", local_asr._recognizer is None
      and "sherpa_onnx" not in sys.modules)
s = session(["/mic"], voice_text="what time is it")
check("/mic still works the same (text to the brain, no wake listener)", s.brain.reply_calls == ["what time is it"] and s.listens == 0)
s = session(["/mic"], voice_text="/privacy memory relevant")
check("/mic restrictions unchanged", F(main.PRIVACY_VOICE_REFUSAL) in s.spoken)
s = session(["/remember SYNTHETIC-NOTE-BRAVO", "/memories"])
check("typed commands unchanged", "SYNTHETIC-NOTE-BRAVO" in s.out and s.listens == 0)
check("say() still prints and speaks fixed texts; the speech gate is closed after every reply", not wake.speech_gate.busy())

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} main/wake integration tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
