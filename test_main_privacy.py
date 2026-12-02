"""
test_main_privacy.py -- remediation 2026-11-14 inside the REAL main() loop: /privacy controls, the fixed /forget
speech, invisible-character input, the 'still thinking' notice, and how main wires the brain.
Run: python test_main_privacy.py
Safe: brain, mic, Vosk and tools are fakes; settings/memory/permissions/action log and the profile file live in a
temp folder; speaking is recorded only. Synthetic notes only. No network, no Gemini, no microphone.
"""

import contextlib
import io
import os
import sys
import tempfile
import time
import types
from pathlib import Path
from unittest import mock

import action_log
import memory
import permissions
import privacy_context
import settings

BRAINS = []
STATE = {"voice_text": "", "reply_delay": 0.0}
SECRET = "SYNTHETIC-NOTE-ZETA quarterly exam plan"


class FakeBrain:
    def __init__(self, memory_text=""):
        BRAINS.append(self)
        self.init_memory_text = memory_text
        self.reply_calls, self.speech_calls, self.set_memory_calls, self.transcribe_calls = [], [], [], 0
        self.thinking_warning, self.history, self.last_request = "", [], None

    def reply(self, text):
        self.reply_calls.append(text)
        if STATE["reply_delay"]:
            time.sleep(STATE["reply_delay"])
        return "Brain answer."

    def transcribe(self, _wav):
        self.transcribe_calls += 1
        return STATE["voice_text"]

    def speech_text(self, text):
        self.speech_calls.append(text)
        return text

    def set_memory(self, text):
        self.set_memory_calls.append(text)


fb = types.ModuleType("brain")
fb.Brain, fb.BrainError = FakeBrain, type("BrainError", (Exception,), {})
fm = types.ModuleType("mic")
fm.MicError = type("MicError", (Exception,), {})
fm.listen = lambda brain: brain.transcribe(b"wav")
MIC_ALLOWED = []
fm.allow_live_audio = lambda: MIC_ALLOWED.append(1)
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
DATA = Path(tempfile.mkdtemp(prefix="sammi_mpriv_"))
PROFILE = DATA / "profile_summary.txt"


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def session(lines, speech="en"):
    BRAINS.clear()
    s = types.SimpleNamespace(prompts=[], spoken=[])
    it = iter(list(lines) + ["exit"])

    def inp(prompt=""):
        s.prompts.append(prompt)
        return next(it, "exit")
    out = io.StringIO()
    main.voice_on = True
    with contextlib.ExitStack() as st:
        for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                          (action_log, "sammi_action_log.json")):
            st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
        st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", PROFILE))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=lambda text, synth=None, play=None: s.spoken.append(text) or {}))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: s.spoken.append(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": speech, "SAMMI_FAST_VOICE": "1", "SAMMI_VOICE": ""}))
        st.enter_context(mock.patch("builtins.input", side_effect=inp))
        st.enter_context(contextlib.redirect_stdout(out))
        main.main()
    s.out, s.brain = out.getvalue(), BRAINS[-1]
    s.asked = [p for p in s.prompts if p != "Umer: "]
    return s


def saved(key):
    return settings.SettingsStore(path=DATA / "sammi_settings.json").get(key)


F = voice.fix_pronunciation

print("\n== A. main wires the brain without personal data")
s = session(["hello"])
check("Brain is created with NO notes (memory_text='')", s.brain.init_memory_text == "", repr(s.brain.init_memory_text)[:60])
check("a privacy ContextPolicy is attached to the brain", isinstance(getattr(s.brain, "context_policy", None), privacy_context.ContextPolicy))
check("the interactive app switches the live microphone on (only here)", MIC_ALLOWED != [])
check("plain chat still goes to the brain", s.brain.reply_calls == ["hello"])
s = session([f"/remember {SECRET}", "/memories"])
check("after /remember main no longer pushes notes into the brain (set_memory not called)", s.brain.set_memory_calls == [])
s = session(["hello again"])
check("with a saved note present, the Brain is STILL created with no notes", s.brain.init_memory_text == ""
      and SECRET in (DATA / "sammi_memory.json").read_text(encoding="utf-8"), repr(s.brain.init_memory_text)[:60])

print("\n== B. /privacy controls (local; enabling needs a typed YES)")
s = session(["/privacy"])
check("/privacy prints what can leave the laptop and speaks a fixed text",
      "What can leave this laptop" in s.out and "saved notes: off" in s.out and "profile summary (profile_summary.txt): off" in s.out
      and s.spoken[-1] == F("Your privacy settings are on screen."), s.spoken[-1:])
check("/privacy never reaches Gemini", s.brain.reply_calls == [])
s = session(["/privacy memory relevant", "no"])
check("memory relevant + 'no' -> stays off", saved("privacy_memory") == "off" and any("Type YES" in p for p in s.asked))
s = session(["/privacy memory relevant", "YES"])
check("memory relevant + typed YES -> saved 'relevant'", saved("privacy_memory") == "relevant")
s = session(["/privacy memory off"])
check("memory off -> saved 'off' WITHOUT any question", saved("privacy_memory") == "off" and s.asked == [], s.asked)
s = session(["/privacy profile on"])
check("profile on without profile_summary.txt -> refused, no question", saved("privacy_profile") == "off" and s.asked == []
      and "no approved profile summary" in s.out.lower())
PROFILE.write_text("Synthetic approved summary.", encoding="utf-8")
s = session(["/privacy profile on", "YES"])
check("profile on with the file + typed YES -> saved 'on'", saved("privacy_profile") == "on")
s = session(["/privacy profile off"])
check("profile off -> saved 'off', no question", saved("privacy_profile") == "off" and s.asked == [])
s = session(["/privacy history 3", "/privacy history 21", "/privacy history x"])
check("history 3 saved; 21 and 'x' refused with help", saved("history_turns") == "3" and s.spoken.count(F(main.PRIVACY_HELP)) == 2)
session(["/privacy memory relevant", "YES"])
s = session(["/privacy preview when is my quarterly exam"])
check("preview shows note NUMBERS on screen and never the note text", "saved notes: 1 (of 1" in s.out and SECRET not in s.out, s.out[-400:])
check("preview sends nothing", s.brain.reply_calls == [] and "Nothing was sent" in s.out)
STATE["voice_text"] = "/privacy memory off"
s = session(["/mic"])
check("/privacy from a spoken /mic command is refused and changes nothing",
      F(main.PRIVACY_VOICE_REFUSAL) in s.spoken and saved("privacy_memory") == "relevant")
session(["/privacy memory off"])

print("\n== C. /forget never speaks the note (English and Urdu speech modes)")
s = session(["/forget 1"])
check("English mode: the spoken reply is the fixed text", F(memory.MSG_FORGOT) in s.spoken, s.spoken)
check("English mode: the note text reaches no speech function", not any(SECRET in x for x in s.spoken))
check("English mode: the note is really removed", SECRET not in (DATA / "sammi_memory.json").read_text(encoding="utf-8"))
session([f"/remember {SECRET}"])
s = session(["/forget quarterly"], speech="ur")
check("Urdu mode: only the fixed text goes to brain.speech_text (Gemini)", s.brain.speech_calls == [memory.MSG_FORGOT], s.brain.speech_calls)
check("Urdu mode: the note text never reaches speech_text", not any(SECRET in x for x in s.brain.speech_calls))
check("Urdu mode: the note is removed", SECRET not in (DATA / "sammi_memory.json").read_text(encoding="utf-8"))

print("\n== D. invisible characters and the 'still thinking' notice")
s = session(["﻿exit", "hello"])
check("a BOM-prefixed 'exit' exits (it is not sent to Gemini)", s.brain.reply_calls == [])
s = session(["​/privacy​"])
check("zero-width characters around /privacy are ignored (handled locally)", "What can leave this laptop" in s.out and s.brain.reply_calls == [])
check("clean_input keeps inner text unchanged", main.clean_input("﻿ hello  world ​") == "hello  world")
with mock.patch.object(main, "THINKING_NOTICE_SECONDS", 0.02):
    STATE["reply_delay"] = 0.3
    s = session(["slow question"])
    STATE["reply_delay"] = 0.0
    check("a slow reply prints 'still thinking' on screen (not spoken)", "still thinking" in s.out and not any("still thinking" in x for x in s.spoken))
    s = session(["fast question"])
    time.sleep(0.05)
    check("a fast reply prints no notice", "still thinking" not in s.out)

print("\n== E. local commands never reach Gemini")
s = session(["/privacy", "/memories", "/voice list", "/permissions", "/trusted", "/folders", "/volume 50", "/screenshot status",
             "trash docs\\a.txt", "delete the meeting", "move docs\\a.txt to docs\\b", "create folder x in docs", "find files report"])
check("13 local commands: brain.reply was never called", s.brain.reply_calls == [], s.brain.reply_calls)

print("\n== F. profile/memory changes are audited (final review 2026-11-14; PERMISSION GRANT/REVOKE, no text)")
LOG_FILE = DATA / "sammi_action_log.json"


def privacy_rows():
    if not LOG_FILE.exists():
        return []
    return [(e["action_id"], e.get("event_type"), e["result"], e.get("invocation_id"))
            for e in action_log.ActionLog(path=LOG_FILE).entries() if e["action_id"].startswith("privacy:")]


def new_rows(before):
    return privacy_rows()[len(before):]


b = privacy_rows()
session(["/privacy memory relevant", "YES"])
r = new_rows(b)
check("memory relevant + YES -> GRANT privacy:memory PENDING then SUCCESS (same invocation id)",
      [x[:3] for x in r] == [("privacy:memory", "GRANT", "PENDING"), ("privacy:memory", "GRANT", "SUCCESS")]
      and r[0][3] and r[0][3] == r[1][3], r)
b = privacy_rows()
session(["/privacy memory relevant", "YES"])
check("enabling again when already on writes no new audit row", new_rows(b) == [], new_rows(b))
b = privacy_rows()
session(["/privacy memory off"])
check("memory off -> REVOKE privacy:memory PENDING then SUCCESS",
      [x[:3] for x in new_rows(b)] == [("privacy:memory", "REVOKE", "PENDING"), ("privacy:memory", "REVOKE", "SUCCESS")], new_rows(b))
b = privacy_rows()
session(["/privacy memory relevant", "no"])
check("memory relevant + 'no' -> no audit row and still off", new_rows(b) == [] and saved("privacy_memory") == "off", new_rows(b))
b = privacy_rows()
session(["/privacy memory off"])
check("memory off when already off -> no audit row", new_rows(b) == [], new_rows(b))
b = privacy_rows()
session(["/privacy profile on", "YES", "/privacy profile off"])
check("profile on (file + YES) and off -> GRANT then REVOKE privacy:profile, each SUCCESS",
      [x[:3] for x in new_rows(b)] == [("privacy:profile", "GRANT", "PENDING"), ("privacy:profile", "GRANT", "SUCCESS"),
                                       ("privacy:profile", "REVOKE", "PENDING"), ("privacy:profile", "REVOKE", "SUCCESS")], new_rows(b))
# (Until the final closure 2026-11-15 a check here asserted that history changes were NOT audited; they now are, see G.)
b = privacy_rows()
session(["/privacy history 4", "/privacy history 2"])
check("history 3 -> 4 -> 2: GRANT then REVOKE privacy:history, each SUCCESS (direction only)",
      [x[:3] for x in new_rows(b)] == [("privacy:history", "GRANT", "PENDING"), ("privacy:history", "GRANT", "SUCCESS"),
                                       ("privacy:history", "REVOKE", "PENDING"), ("privacy:history", "REVOKE", "SUCCESS")]
      and saved("history_turns") == "2", new_rows(b))
session([f"/remember {SECRET}"])
log_text = LOG_FILE.read_text(encoding="utf-8")
check("the action log holds no note text, profile text or message text",
      SECRET not in log_text and "Synthetic approved summary" not in log_text and "quarterly" not in log_text)
with mock.patch.object(action_log.ActionLog, "begin_permission_change", lambda self, ev, aid: (False, "x", None)):
    b = privacy_rows()
    s = session(["/privacy memory relevant", "YES"])
    check("enabling FAILS CLOSED when the audit intent cannot be written (stays off, fixed refusal spoken)",
          saved("privacy_memory") == "off" and F(main.PRIVACY_AUDIT_REFUSED["privacy_memory"]) in s.spoken and new_rows(b) == [],
          s.spoken[-2:])
    s = session(["/privacy profile on", "YES"])
    check("profile enabling also fails closed without an audit intent", saved("privacy_profile") == "off"
          and F(main.PRIVACY_AUDIT_REFUSED["privacy_profile"]) in s.spoken)
session(["/privacy memory relevant", "YES"])
with mock.patch.object(action_log.ActionLog, "begin_permission_change", lambda self, ev, aid: (False, "x", None)):
    s = session(["/privacy memory off"])
    check("turning memory OFF is never blocked by logging (fail-open reduction, warning printed)",
          saved("privacy_memory") == "off" and "[action log]" in s.out)
check("handle_privacy_command without a log store keeps the legacy behaviour (status works)",
      main.handle_privacy_command("/privacy", settings.SettingsStore(path=DATA / "sammi_settings.json"),
                                  memory.MemoryStore(path=DATA / "sammi_memory.json"), FakeBrain())[0]
      == "Your privacy settings are on screen.")
session(["/forget 1"])

print("\n== G. /privacy history changes are audited (final closure 2026-11-15; id + direction only, never the number)")
b = privacy_rows()
session(["/privacy history 2"])
check("history set to its current value (2) -> no audit row", new_rows(b) == [] and saved("history_turns") == "2", new_rows(b))
b = privacy_rows()
session(["/privacy history 21", "/privacy history x"])
check("refused history values (21, 'x') -> no audit row, unchanged", new_rows(b) == [] and saved("history_turns") == "2", new_rows(b))
b = privacy_rows()
s = session(["/privacy history 0"])
r = new_rows(b)
check("history 2 -> 0 (less goes to Gemini) -> REVOKE privacy:history, same invocation id, no question",
      [x[:3] for x in r] == [("privacy:history", "REVOKE", "PENDING"), ("privacy:history", "REVOKE", "SUCCESS")]
      and r[0][3] and r[0][3] == r[1][3] and s.asked == [], (r, s.asked))
hist_entries = [e for e in action_log.ActionLog(path=LOG_FILE).entries() if e["action_id"] == "privacy:history"]
check("privacy:history rows hold only the fixed id: no number, no message, empty error",
      hist_entries and all(e["action_id"] == "privacy:history" and e.get("error", "") == "" and e["level"] == action_log.PERMISSION
                           for e in hist_entries), hist_entries[-1:] if hist_entries else None)
with mock.patch.object(action_log.ActionLog, "begin_permission_change", lambda self, ev, aid: (False, "x", None)):
    b = privacy_rows()
    s = session(["/privacy history 10"])
    check("a LARGER history window FAILS CLOSED without an audit intent (stays 0, fixed refusal spoken)",
          saved("history_turns") == "0" and F(main.PRIVACY_AUDIT_REFUSED["history_turns"]) in s.spoken and new_rows(b) == [],
          (saved("history_turns"), s.spoken[-2:]))
session(["/privacy history 5"])
with mock.patch.object(action_log.ActionLog, "begin_permission_change", lambda self, ev, aid: (False, "x", None)):
    s = session(["/privacy history 1"])
    check("a SMALLER history window is never blocked by logging (saved 1, warning printed)",
          saved("history_turns") == "1" and "[action log]" in s.out, saved("history_turns"))
FRESH = Path(tempfile.mkdtemp(prefix="sammi_mpriv_hist_"))
fresh_prefs = settings.SettingsStore(path=FRESH / "sammi_settings.json")
fresh_log = action_log.ActionLog(path=FRESH / "sammi_action_log.json")
with contextlib.redirect_stdout(io.StringIO()):
    main.handle_privacy_command(f"/privacy history {privacy_context.DEFAULT_HISTORY_TURNS}", fresh_prefs,
                                memory.MemoryStore(path=FRESH / "sammi_memory.json"), FakeBrain(), fresh_log)
check("nothing saved yet: setting the DEFAULT (6) is not a change -> no audit row",
      [e for e in fresh_log.entries() if e["action_id"].startswith("privacy:")] == [])
with contextlib.redirect_stdout(io.StringIO()):
    main.handle_privacy_command("/privacy history 7", fresh_prefs, memory.MemoryStore(path=FRESH / "sammi_memory.json"),
                                FakeBrain(), fresh_log)
check("from the default 6 to 7 -> GRANT privacy:history (compared with the effective value)",
      [(e["action_id"], e.get("event_type"), e["result"]) for e in fresh_log.entries()]
      == [("privacy:history", "GRANT", "PENDING"), ("privacy:history", "GRANT", "SUCCESS")], fresh_log.entries())
session(["/privacy history 6"])

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} main privacy tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
