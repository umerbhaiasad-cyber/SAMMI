"""
test_main_drafts.py -- M7 local email drafts inside the REAL main() loop.
Phase B: /draft commands are handled locally (never by Gemini), spoken replies are fixed texts, voice may only list
draft numbers. Phase C: delete (typed yes only) and the SENSITIVE mail handoff (fresh confirmation every time,
blocked for browsers, never sends).
Run: python test_main_drafts.py
Safe: brain, mic, Vosk, tools, speech and the mail launcher are fakes; data files live in a temp folder; nothing is
sent, spoken or opened. Synthetic draft text only. No network, no Gemini, no microphone.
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

import action_log
import drafts
import memory
import permissions
import privacy_context
import settings

BRAINS = []
STATE = {"voice_text": "", "vosk": "yes", "vosk_calls": 0, "progid": "Outlook.URL.mailto.15", "launch_error": None}
LAUNCHED = []
TO = "synthetic.friend@example.com"
SUBJ = "SYNTH-SUBJ body shop update"
BODY = "SYNTH-BODY to subject body | see you"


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


def fake_vosk():
    STATE["vosk_calls"] += 1
    return STATE["vosk"]


fb = types.ModuleType("brain")
fb.Brain, fb.BrainError = FakeBrain, type("BrainError", (Exception,), {})
fm = types.ModuleType("mic")
fm.MicError = type("MicError", (Exception,), {})
fm.listen = lambda brain: STATE["voice_text"]
fm.allow_live_audio = lambda: None
fv = types.ModuleType("vosk_confirmation")
fv.listen_for_confirmation = fake_vosk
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
DATA = Path(tempfile.mkdtemp(prefix="sammi_mdrafts_"))
DRAFTS_FILE = DATA / "sammi_drafts.json"
LOG_FILE = DATA / "sammi_action_log.json"
F = voice.fix_pronunciation


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def fake_launch(url):
    if STATE["launch_error"]:
        raise STATE["launch_error"]
    LAUNCHED.append(url)


def session(lines, voice_text=None, speech="en", progid=None, vosk="yes", launch_error=None, monotonic=None):
    BRAINS.clear()
    STATE.update(voice_text=voice_text or "", vosk=vosk, vosk_calls=0, launch_error=launch_error,
                 progid="Outlook.URL.mailto.15" if progid is None else progid)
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
                          (action_log, "sammi_action_log.json"), (drafts, "sammi_drafts.json")):
            st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
        st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=lambda text, synth=None, play=None: s.spoken.append(text) or {}))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: s.spoken.append(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": speech, "SAMMI_FAST_VOICE": "1", "SAMMI_VOICE": ""}))
        st.enter_context(mock.patch.object(drafts, "read_mailto_progid",
                                           STATE["progid"] if callable(STATE["progid"]) else (lambda: STATE["progid"])))
        if hasattr(main, "_launch_mailto"):
            st.enter_context(mock.patch.object(main, "_launch_mailto", fake_launch))
        if monotonic is not None:
            st.enter_context(mock.patch.object(main.time, "monotonic", monotonic))
        st.enter_context(mock.patch("builtins.input", side_effect=inp))
        st.enter_context(contextlib.redirect_stdout(out))
        main.main()
    s.out, s.brain = out.getvalue(), BRAINS[-1]
    s.asked = [p for p in s.prompts if p != "Umer: "]
    return s


def reset():
    for p in DATA.glob("*"):
        if p.is_file():
            p.unlink()
    LAUNCHED.clear()


def stored():
    return drafts.DraftStore(path=DRAFTS_FILE)


def content_in(texts):
    return [t for t in texts if any(x in t for x in ("SYNTH-", "synthetic.friend", "secret.person"))]


def leaks(s):
    """Draft content anywhere it must never go: speech, Gemini (chat or Urdu speech text), questions, the action log."""
    log = LOG_FILE.read_text(encoding="utf-8") if LOG_FILE.exists() else ""
    return content_in(s.spoken + s.brain.speech_calls + s.brain.reply_calls + s.asked + [log])


NEW = f"/draft new {TO} | {SUBJ} | {BODY}"

# ============================================================================== Phase B
print("\n== B1. typed commands are handled locally; nothing reaches Gemini or speech")
reset()
s = session(["hello there"])
check("startup without a /draft command does not create or read the drafts file", not DRAFTS_FILE.exists())
check("ordinary chat still reaches the brain", s.brain.reply_calls == ["hello there"])
s = session([NEW])
check("/draft new saves draft 1 (subject containing 'body', body containing '|', 'to', 'subject')",
      [(d.id, d.to, d.subject, d.body) for d in stored().list()] == [(1, TO, SUBJ, BODY)], stored().list())
check("...spoken reply is exactly the fixed 'Draft 1 saved.'", s.spoken == [F("Draft 1 saved.")], s.spoken)
check("...the full draft is printed on screen", TO in s.out and SUBJ in s.out and BODY in s.out)
check("...nothing went to the brain; no content spoken, asked or logged", s.brain.reply_calls == [] and leaks(s) == [], leaks(s))
s = session(["/drafts"])
check("/drafts prints number, recipient and subject; speaks only a count",
      f"1. to {TO}" in s.out and SUBJ[:20] in s.out and s.spoken == [F("You have 1 draft. They are on the screen.")], (s.out, s.spoken))
check("...no brain call, no leak", s.brain.reply_calls == [] and leaks(s) == [])
s = session(["/draft show 1"])
check("/draft show 1 prints the full draft; speaks 'Draft 1 is on the screen.'",
      BODY in s.out and s.spoken == [F("Draft 1 is on the screen.")] and leaks(s) == [], s.spoken)
s = session(["/draft edit 1 body new SYNTH-BODY text with subject and to words"])
check("/draft edit 1 body changes only the body; fixed spoken reply",
      stored().get(1).body == "new SYNTH-BODY text with subject and to words" and stored().get(1).subject == SUBJ
      and s.spoken == [F("Draft 1 updated.")] and leaks(s) == [], s.spoken)
s = session(["/draft edit 1 to a@b.com, c@d.com"])
check("edit with two recipients refused with the fixed one-recipient text; draft unchanged",
      stored().get(1).to == TO and s.spoken == [F(drafts.MSG_ONE_RECIPIENT)], s.spoken)
s = session(["/draft new secret.person@example.com | SYNTH-S | " + "x" * 1501])
check("over-long body refused (count only in the reply); nothing saved; nothing sent",
      len(stored().list()) == 1 and "1501 characters" in s.spoken[0] and leaks(s) == [] and s.brain.reply_calls == [], s.spoken)

print("\n== B2. malformed and unknown draft commands stay local (never forwarded to Gemini)")
for line, expected in ((f"/draft new {TO} {SUBJ} {BODY}", drafts.MSG_NEW_USAGE), ("/draft show x", drafts.MSG_BAD_ID),
                       ("/draft show 99", drafts.msg_no_such_draft(99)), ("/draft forward 1", drafts.MSG_UNKNOWN),
                       ("/draftt something SYNTH-X", drafts.MSG_UNKNOWN), ("/drafts SYNTH-X", drafts.MSG_LIST_USAGE),
                       ("/draft edit 1 cc x@y.com", drafts.MSG_EDIT_USAGE), ("/draft edit 9 body x", drafts.msg_no_such_draft(9))):
    s = session([line])
    check(f"{line[:38]!r} -> fixed local reply; brain never called", s.spoken == [F(expected)] and s.brain.reply_calls == [] and leaks(s) == [],
          (s.spoken, s.brain.reply_calls))
s = session(["ï»¿" + NEW, "ï»¿/drafts"])
check("Phase D regression: '/draft new' / '/drafts' behind a mis-decoded BOM stay local (refused), never reach the brain",
      s.brain.reply_calls == [] and s.spoken == [F(drafts.MSG_UNKNOWN)] * 2 and leaks(s) == [], (s.brain.reply_calls, s.spoken))
s = session(["/draft"])
check("/draft alone prints the command list; speaks a fixed text", "/draft new address | subject | body" in s.out
      and s.spoken == [F(main.DRAFT_HELP_SPOKEN)])
s = session(["/draft new " + "a@b.co | s | " + "y" * 4100])
check("an over-long command is refused before parsing, locally", s.spoken == [F(drafts.MSG_COMMAND_TOO_LONG)] and s.brain.reply_calls == [])

print("\n== B3. voice: only /drafts (numbers only); everything else is refused")
reset()
session([NEW, "/draft new b.person@example.com | SYNTH-S2 | SYNTH-B2"])
s = session(["/mic"], voice_text="/drafts")
check("spoken /drafts -> draft NUMBERS and a count only; no address/subject/body spoken OR printed",
      s.spoken == [F("You have 2 drafts, number 1 and 2. To see them, type /drafts.")]
      and content_in([s.out]) == [] and leaks(s) == [] and s.brain.reply_calls == [], (s.spoken, content_in([s.out])))
for spoken_cmd in (f"/draft new {TO} | SYNTH-V | SYNTH-V", "/draft show 1", "/draft edit 1 body SYNTH-V", "/draft delete 1",
                   "/draft open 1", "/draft", "/drafts 1", "/draftt"):
    before = [d.as_dict() for d in stored().list()]
    s = session(["/mic"], voice_text=spoken_cmd)
    check(f"spoken {spoken_cmd[:28]!r} -> refused with the fixed text; drafts unchanged; nothing opened or sent",
          s.spoken == [F(main.DRAFT_VOICE_REFUSAL)] and [d.as_dict() for d in stored().list()] == before
          and LAUNCHED == [] and s.brain.reply_calls == [] and s.asked == [] and leaks(s) == [], (s.spoken, s.asked))
reset()
s = session(["/mic"], voice_text="/drafts")
check("spoken /drafts with no drafts -> fixed 'no saved drafts'", s.spoken == [F(main.DRAFT_LIST_NONE)])
for i in range(12):
    drafts.DraftStore(path=DRAFTS_FILE).create(f"p{i}@example.com", f"SYNTH-{i}", "")
s = session(["/mic"], voice_text="/drafts")
check("spoken /drafts with 12 drafts names at most 10 numbers, then 'and 2 more'",
      s.spoken == [F("You have 12 drafts, number 1, 2, 3, 4, 5, 6, 7, 8, 9 and 10, and 2 more. To see them, type /drafts.")], s.spoken)

print("\n== B4. Urdu speech mode: only fixed texts go to brain.speech_text (Gemini)")
reset()
s = session([NEW, "/drafts", "/draft show 1", "/draft edit 1 subject SYNTH-NEW subject"], speech="ur")
check("Urdu mode: speech_text received only fixed texts (no address, subject or body)",
      s.brain.speech_calls and content_in(s.brain.speech_calls) == [] and s.brain.reply_calls == [], s.brain.speech_calls)

print("\n== B5. persistence and storage problems through main()")
reset()
session([NEW])
s = session(["/draft show 1"])
check("draft survives a SAMMI restart", BODY in s.out)
DRAFTS_FILE.write_text("{broken", encoding="utf-8")
s = session(["/drafts"])
check("broken drafts file -> [drafts] warning printed, renamed, empty list, fixed reply",
      "[drafts] The drafts file was broken" in s.out and s.spoken == [F(main.DRAFT_LIST_NONE)]
      and list(DATA.glob("sammi_drafts.corrupt-*.json")), s.out)
s = session(["/drafts", "/drafts"])
check("after the recovery the new (empty) file loads cleanly: no further [drafts] warning", s.out.count("[drafts]") == 0)
reset()


# ============================================================================== Phase C
def log_entries(action_id):
    if not LOG_FILE.exists():
        return []
    return [(e["result"], e["level"], e["approval_requested"], e["approval_granted"])
            for e in json.loads(LOG_FILE.read_text(encoding="utf-8"))["entries"] if e["action_id"] == action_id]


def seed(*items):
    reset()
    store = drafts.DraftStore(path=DRAFTS_FILE)
    for to, subj, body in items:
        store.create(to, subj, body)


def url_of(n):
    d = stored().get(n)
    return drafts.build_mailto(d.to, d.subject, d.body)


DEL, OPEN = main.DRAFT_DELETE_ACTION, main.MAIL_HANDOFF_ACTION
print("\n== C0. permissions: two new SENSITIVE kinds, add-only; no sending permission is used")
check("mail_handoff:draft is SENSITIVE (asks every time, never remembered)",
      permissions.decide(OPEN).level == permissions.SENSITIVE and permissions.decide(OPEN).ask_user and not permissions.decide(OPEN).can_remember)
check("draft_delete:draft is SENSITIVE", permissions.decide(DEL).level == permissions.SENSITIVE)
check("a saved 'approval' can never make the handoff trusted",
      permissions.decide(OPEN, {OPEN: None}).level == permissions.SENSITIVE)
with tempfile.TemporaryDirectory() as tmp:
    check("approve() refuses to remember the handoff or a deletion",
          permissions.PermissionStore(Path(tmp) / "p.json").approve(OPEN)[0] is False
          and permissions.PermissionStore(Path(tmp) / "p2.json").approve(DEL)[0] is False)
# 2026-11-26: Gmail sending is its own SENSITIVE action "send_email:gmail" (gmail_send.py); the handoff stays separate
check("the handoff does not reuse send_email / send_message", OPEN.split(":")[0] not in {"send_email", "send_message"}
      and main.GMAIL_SEND_ACTION == "send_email:gmail" and main.GMAIL_SEND_ACTION != OPEN)
check("the core has no SMTP sending code (no smtplib / sendmail / send_message); Gmail goes only through gmail_send",
      not any(x in Path(main.__file__).read_text(encoding="utf-8") for x in ("smtplib", "sendmail", ".send_message("))
      and Path(main.__file__).read_text(encoding="utf-8").count("gmail_send.send(") == 1)

print("\n== C1. /draft delete: typed yes only, audited without content")
seed((TO, SUBJ, BODY), ("b.person@example.com", "SYNTH-2", "SYNTH-B2"))
s = session(["/draft delete 1", "yes"])
check("typed 'yes' -> draft 1 deleted, draft 2 kept, fixed reply", stored().ids() == (2,) and s.spoken == [F("Draft 1 deleted.")], (stored().ids(), s.spoken))
check("...one typed question naming the draft NUMBER only (no content), without a /mic option",
      len(s.asked) == 1 and "draft 1" in s.asked[0] and "/mic" not in s.asked[0] and content_in(s.asked) == [], s.asked)
check("...the preview (address/subject) was printed on screen before the question", TO in s.out)
check("...action log: SENSITIVE intent then SUCCESS for draft_delete:draft; no content anywhere",
      log_entries(DEL) == [("PENDING", "SENSITIVE", True, True), ("SUCCESS", "SENSITIVE", True, True)] and leaks(s) == [], log_entries(DEL))
seed((TO, SUBJ, BODY))
s = session(["/draft delete 1", "no"])
check("'no' -> kept; DENIED logged (asked, not granted)", stored().ids() == (1,) and s.spoken == [F("Okay, draft 1 is kept.")]
      and log_entries(DEL) == [("DENIED", "SENSITIVE", True, False)], log_entries(DEL))
for answer in ("maybe", "", "yes please", "y", "haan", "/mic"):
    seed((TO, SUBJ, BODY))
    s = session(["/draft delete 1", answer], vosk="yes")
    check(f"answer {answer!r} -> kept (CANCELLED); local Vosk never consulted", stored().ids() == (1,) and STATE["vosk_calls"] == 0
          and log_entries(DEL) == [("CANCELLED", "SENSITIVE", True, None)], (stored().ids(), log_entries(DEL)))
seed((TO, SUBJ, BODY))
s = session(["/draft delete 1", "YES"])
check("'YES' (any case, like the other typed confirmations) deletes", stored().ids() == ())
seed((TO, SUBJ, BODY))
s = session(["/draft delete 1"])  # the typed answer never comes (EOF)
check("no answer (EOF) -> kept, CANCELLED", stored().ids() == (1,) and log_entries(DEL) == [("CANCELLED", "SENSITIVE", True, None)])
s = session(["/draft delete 7"])
check("deleting a nonexistent draft -> fixed text, no question, nothing logged", s.asked == [] and s.spoken == [F(drafts.msg_no_such_draft(7))]
      and log_entries(DEL) == [("CANCELLED", "SENSITIVE", True, None)])
with mock.patch.object(action_log.ActionLog, "begin_sensitive", lambda self, a: (False, "intent could not be written", None)):
    s = session(["/draft delete 1", "yes"])
check("intent cannot be written -> NOT deleted, fixed reply", stored().ids() == (1,) and s.spoken == [F(main.DRAFT_DELETE_NOT_LOGGED.format(n=1))], s.spoken)
with mock.patch.object(permissions.PermissionStore, "classify", lambda self, a, t=None: permissions.Decision(permissions.UNKNOWN, False, False, False, "no")):
    s = session(["/draft delete 1"])
check("if the permission rules ever stop calling it SENSITIVE -> refused without a question (fail closed)",
      stored().ids() == (1,) and s.asked == [] and s.spoken == [F(main.DRAFT_DELETE_REFUSED)], (s.asked, s.spoken))

print("\n== C2. /draft open: SENSITIVE handoff to an allowed desktop email app; never sends")
seed((TO, SUBJ, BODY), ("b.person@example.com", "SYNTH-2", "SYNTH-B2"))
s = session(["/draft open 1", "yes"])
check("typed 'yes' -> exactly draft 1's mailto: link handed to the launcher once", LAUNCHED == [url_of(1)], LAUNCHED)
check("...spoken reply says nothing was sent and Umer presses Send", s.spoken == [F(main.HANDOFF_DONE.format(n=1))]
      and "Nothing was sent" in main.HANDOFF_DONE and "sent." not in main.HANDOFF_DONE.replace("Nothing was sent", ""), s.spoken)
check("...the FULL draft and the handler name were printed before the question",
      "SAMMI will NOT send it" in s.out and BODY in s.out and "Outlook.URL.mailto.15" in s.out)
check("...the question is the standard SENSITIVE one, names the number only, offers /mic",
      len(s.asked) == 1 and s.asked[0].startswith("SAMMI: Confirm sensitive action: open draft 1 in your email app")
      and "/mic" in s.asked[0] and content_in(s.asked) == [], s.asked)
check("...action log: SENSITIVE intent + SUCCESS for mail_handoff:draft, no content",
      log_entries(OPEN) == [("PENDING", "SENSITIVE", True, True), ("SUCCESS", "SENSITIVE", True, True)] and leaks(s) == [], log_entries(OPEN))
check("...the draft is NOT deleted after the handoff (kept until Umer deletes it)", stored().ids() == (1, 2))
check("...the launched link has no raw line break and only subject/body parameters",
      "\n" not in LAUNCHED[0] and "\r" not in LAUNCHED[0] and [p.split("=")[0] for p in LAUNCHED[0].split("?", 1)[1].split("&")] == ["subject", "body"])
LAUNCHED.clear()
s = session(["/draft open 2", "yes"])
check("confirming draft 2 hands off ONLY draft 2", LAUNCHED == [url_of(2)], LAUNCHED)
LAUNCHED.clear()
s = session(["/draft open 1", "no"])
check("'no' -> nothing opened; DENIED logged", LAUNCHED == [] and log_entries(OPEN)[-1] == ("DENIED", "SENSITIVE", True, False)
      and s.spoken == [F("Okay, I will not do that.")], s.spoken)
for answer in ("maybe", "", "cancel", "yes please", "yeah", "haan", "y", "ok"):
    s = session(["/draft open 1", answer])
    check(f"typed {answer!r} -> nothing opened (only an exact yes counts)", LAUNCHED == [] and log_entries(OPEN)[-1][0] in {"CANCELLED", "DENIED"},
          log_entries(OPEN)[-1])
s = session(["/draft open 1", "/mic"], vosk="yes")
check("'/mic' + local Vosk exact 'yes' -> opened (spoken YES stays available for the handoff)",
      LAUNCHED == [url_of(1)] and STATE["vosk_calls"] == 1, (LAUNCHED, STATE["vosk_calls"]))
for heard in ("", "yeah", "yes please", "no", "haan", "yes yes", "open draft one", "s"):
    LAUNCHED.clear()
    s = session(["/draft open 1", "/mic"], vosk=heard)
    check(f"'/mic' + Vosk heard {heard!r} -> nothing opened", LAUNCHED == [] and STATE["vosk_calls"] == 1, LAUNCHED)
LAUNCHED.clear()
s = session(["/draft open 1", "yes", "/draft open 1", "no", "/draft open 2"])
check("each handoff asks again: yes, then no, then no answer -> exactly ONE launch (approval never reused)",
      LAUNCHED == [url_of(1)] and len(s.asked) == 3, (LAUNCHED, s.asked))
LAUNCHED.clear()
s = session(["/draft open 9"])
check("open a nonexistent draft -> fixed text, no question, nothing opened", s.asked == [] and LAUNCHED == []
      and s.spoken == [F(drafts.msg_no_such_draft(9))])

print("\n== C3. the confirmation is bound to that draft and expires")
fps = iter(["A", "B"])
with mock.patch.object(drafts.Draft, "fingerprint", lambda self: next(fps)):
    s = session(["/draft open 1", "yes"])
check("draft content changed between preview and yes -> nothing opened; FAILED logged",
      LAUNCHED == [] and s.spoken == [F(main.HANDOFF_CHANGED.format(n=1))] and log_entries(OPEN)[-1][0] == "FAILED", s.spoken)
clock = iter([1000.0] + [1000.0 + main.HANDOFF_EXPIRY_SECONDS + 1] * 50)
s = session(["/draft open 1", "yes"], monotonic=lambda: next(clock))
check(f"yes given more than {main.HANDOFF_EXPIRY_SECONDS} s after the preview -> expired, nothing opened",
      LAUNCHED == [] and s.spoken == [F(main.HANDOFF_EXPIRED.format(n=1))], s.spoken)
clock = iter([1000.0] + [1000.0 + main.HANDOFF_EXPIRY_SECONDS - 1] * 50)
s = session(["/draft open 1", "yes"], monotonic=lambda: next(clock))
check("yes within the time limit -> opened", LAUNCHED == [url_of(1)], LAUNCHED)
LAUNCHED.clear()
progids = iter(["Outlook.URL.mailto.15", "ChromeHTML"])
s = session(["/draft open 1", "yes"], progid=lambda: next(progids))
check("email-link handler switched to a browser during the question -> nothing opened",
      LAUNCHED == [] and s.spoken == [F(main.HANDOFF_HANDLER_CHANGED.format(n=1))], s.spoken)
progids = iter(["Outlook.URL.mailto.15", "Thunderbird.Url.mailto"])
s = session(["/draft open 1", "yes"], progid=lambda: next(progids))
check("handler switched to another (allowed) app during the question -> still nothing opened", LAUNCHED == [])

print("\n== C4. browser / unknown handler: blocked (this laptop today: ChromeHTML)")
s = session(["/draft open 1"], progid="ChromeHTML")
check("ChromeHTML -> refused WITHOUT a question; nothing opened; draft kept", s.asked == [] and LAUNCHED == [] and stored().get(1) is not None)
check("...spoken reason names the browser, never the draft content", s.spoken == [F(drafts.check_mail_handler("ChromeHTML").reason)]
      and leaks(s) == [], s.spoken)
check("...the draft content is not even printed (nothing to confirm)", BODY not in s.out)
check("...DENIED logged with the fixed reason (no content)", log_entries(OPEN)[-1] == ("DENIED", "DENIED", False, None))
for prog in ("", "MSEdgeHTM", "BraveHTML", "SomeUnknown.mailto"):
    s = session(["/draft open 1"], progid=prog)
    check(f"handler {prog!r} -> refused, no question, nothing opened", s.asked == [] and LAUNCHED == [])

print("\n== C5. launcher failure and privacy of the whole flow")
s = session(["/draft open 1", "yes"], launch_error=OSError("no association"))
check("Windows cannot open the handler -> fixed failure text, FAILED logged, draft kept",
      s.spoken == [F(main.HANDOFF_FAILED.format(n=1))] and log_entries(OPEN)[-1][0] == "FAILED" and stored().get(1) is not None, s.spoken)
s = session(["/draft open 1", "yes", "/draft delete 2", "yes", "/drafts"], speech="ur")
check("Urdu mode handoff + delete: only fixed texts reach brain.speech_text; no brain chat",
      content_in(s.brain.speech_calls) == [] and s.brain.reply_calls == [] and leaks(s) == [], s.brain.speech_calls)
log_text = LOG_FILE.read_text(encoding="utf-8")
check("the whole action log contains no address, subject or body", content_in([log_text]) == [] and "example.com" not in log_text)
check("main._launch_mailto calls os.startfile with the link only (one argument)", "os.startfile(url)" in Path(main.__file__).read_text(encoding="utf-8"))
reset()

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} main/drafts integration tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
