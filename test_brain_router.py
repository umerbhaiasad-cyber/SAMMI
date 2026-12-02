"""
test_brain_router.py -- Phase 1 "Brain" (2026-11-25): plain speech -> one checked tool call -> SAMMI's own handlers.
Run: python test_brain_router.py
Safe: Gemini is a fake (no network), no app/window/screenshot is really used, data lives in temp folders, nothing is
spoken. The REAL sammi_core, tool_registry, tool_executor, permission gate, action log and draft store run.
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
os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY") or "test-key-not-real"
os.environ.pop("SAMMI_BRAIN", None)
os.environ.pop("SAMMI_THINKING", None)

import action_log  # noqa: E402
import brain as brain_module  # noqa: E402
import drafts  # noqa: E402
import interaction as ix  # noqa: E402
import memory  # noqa: E402
import permissions  # noqa: E402
import privacy_context  # noqa: E402
import settings  # noqa: E402
import tool_executor  # noqa: E402
import tool_registry as reg  # noqa: E402
import tools  # noqa: E402

passed = failed = 0
REAL_OUT = sys.stdout  # the sessions below redirect stdout; results must still be printed


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}", file=REAL_OUT)
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}", file=REAL_OUT)


print("\n== A. the tool list and its checks")
names = [t["name"] for t in reg.TOOLS]
# 2026-11-26: + send_draft (it only shows the draft with a Send question; Umer's click sends it)
# 2026-11-26 (Dexter video): + open_folder, play_youtube, web_answer (tested in test_quick_actions.py)
# 2026-11-27 Dexter plan (overnight run, tested in test_dexter_*.py): + get_weather (Phase B), + arrange_windows,
# media_control, change_volume, play_music, search_site (Phases D, E, I), + send_whatsapp, open_whatsapp_chat,
# set_reminder (Phases F, G), + run_routine (Phase D item 5)
check("exactly the 27 approved tools", sorted(names) == sorted((
    "open_app", "open_site", "window_control", "volume_status", "take_screenshot", "find_files", "create_item",
    "move_or_rename", "trash_file", "list_drafts", "show_draft", "open_draft", "write_email", "send_draft",
    "open_folder", "play_youtube", "web_answer", "get_weather", "arrange_windows", "media_control", "change_volume",
    "play_music", "search_site", "send_whatsapp", "open_whatsapp_chat", "set_reminder", "run_routine")), names)
check("no tool for settings, forgetting, wake, deleting drafts, connecting Gmail or confirming",
      not any(w in n for n in names for w in ("privacy", "trust", "forget", "wake", "delete", "gmail", "setup",
                                              "confirm", "voice"))
      # 2026-11-27 decision D5 (Umer): send_whatsapp works like send_draft -- it only SHOWS the message with a Send card;
      # send_message:whatsapp is SENSITIVE (asked every time, never remembered). test_dexter_whatsapp.py proves it.
      and [n for n in names if "send" in n] == ["send_draft", "send_whatsapp"])
check("every tool has an executor method", all(callable(getattr(tool_executor._Run, n, None)) for n in names))
ok = reg.check_calls([("open_app", {"name": " chrome "})])
check("a good call is accepted and cleaned", ok == [reg.ToolCall("open_app", {"name": "chrome"})], ok)
ok = reg.check_calls([("show_draft", {"number": 2.0})])
check("a whole float number is accepted as an integer", ok and ok[0].args == {"number": 2} and type(ok[0].args["number"]) is int, ok)
ok = reg.check_calls([("find_files", {"query": "resume"})])
check("missing optional arguments become ''", ok and ok[0].args == {"query": "resume", "folder": ""}, ok)
ok = reg.check_calls([("volume_status", None), ("volume_status", {})])
check("exact duplicate calls run once", ok and len(ok) == 1, ok)
bad = {
    "unknown tool": [("run_command", {"command": "dir"})],
    "unknown argument": [("open_app", {"name": "chrome", "args": "--x"})],
    "missing required": [("open_app", {})],
    "empty required": [("open_app", {"name": "  "})],
    "wrong type": [("open_app", {"name": 5})],
    "value not on the list": [("open_site", {"name": "evil.example"})],
    "bad window action": [("window_control", {"action": "kill", "app": "chrome"})],
    "boolean as number": [("show_draft", {"number": True})],
    "number zero": [("open_draft", {"number": 0})],
    "text number": [("open_draft", {"number": "1"})],
    "control characters": [("create_item", {"kind": "file", "name": "a\nb", "folder": "docs"})],
    "hidden bidi character": [("trash_file", {"name": "a‮txt.exe", "folder": "docs"})],
    "too long": [("find_files", {"query": "x" * 301})],
    "args not an object": [("open_app", ["chrome"])],
    "one bad call poisons the good one": [("open_app", {"name": "chrome"}), ("nope", {})],
    "too many calls": [("show_draft", {"number": n}) for n in range(1, 6)],
    "no calls": [],
}
for label, calls in bad.items():
    check(f"refused: {label}", reg.check_calls(calls) is None, reg.check_calls(calls))
ok = reg.check_calls([("write_email", {"subject": "Hi", "body": "line one\nline two"})])
check("an email body's line breaks become spaces", ok and ok[0].args["body"] == "line one line two", ok)
text = reg.router_instructions("You are SAMMI.\n\nHonesty:\n- You yourself can only talk.")
check("the router instructions replace the old 'you can only talk' section",
      "You are SAMMI." in text and "can only talk" not in text and "call the tool" in text)

print("\n== B. which sentences stay on the local fast path")
for sentence in ("open chrome", "Open Chrome please", "can you open chrome for me", "chrome kholo", "open google chrome",
                 "hey sammi open youtube", "opne chorme", "start the calculator app"):
    action = tools.match_action(sentence)
    check(f"local: {sentence!r}", action is not None and tool_executor.is_simple_open(sentence, action), action)
for sentence in ("open chrome and tell me the volume", "open youtube and gmail", "take a screenshot and then open notepad",
                 "minimize chrome and open the calculator", "open chrome and search for cats", "open youtube in chrome"):
    action = tools.match_action(sentence)
    check(f"to the brain: {sentence!r}", action is not None and not tool_executor.is_simple_open(sentence, action), action)

FOLDERS = {"docs": r"C:\Users\X\Documents", "desk": r"C:\Users\X\Desktop", "pics": r"C:\Users\X\Pictures"}
print("\n== C. folder names are matched on the laptop")
for spoken, want in (("docs", ("docs", "")), ("documents", ("docs", "")), ("my Documents folder", ("docs", "")),
                     ("Desktop", ("desk", "")), ("picture", ("pics", "")), ("documents\\Work", ("docs", "Work")),
                     ("docs/Work/Old", ("docs", "Work\\Old")), ("downloads", None), ("", None), ("C:\\Windows", None)):
    got = tool_executor.resolve_folder(spoken, FOLDERS)
    check(f"{spoken!r} -> {want}", got == want, got)

print("\n== D. Brain.route() with a fake Gemini client")


def part(text=None, call=None, thought=False):
    fc = None if call is None else types.SimpleNamespace(name=call[0], args=call[1])
    return types.SimpleNamespace(text=text, function_call=fc, thought=thought)


def response(*parts):
    from google.genai import types as gt
    content = gt.Content(role="model", parts=[gt.Part(text="x")])
    holder = types.SimpleNamespace(parts=list(parts))
    return types.SimpleNamespace(candidates=[types.SimpleNamespace(content=holder)]), content


class FakeClient:
    def __init__(self, replies):
        self.replies, self.requests = list(replies), []
        self.models = types.SimpleNamespace(generate_content=self._generate)

    def _generate(self, model, contents, config):
        self.requests.append((list(contents), config))
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def new_brain(*replies):
    b = brain_module.Brain(memory_text="")
    b.client = FakeClient(replies)
    return b


r_call = response(part(text="I opened it!"), part(call=("open_app", {"name": "chrome"})))[0]
b = new_brain(r_call)
result = b.route("open chrome and be quick")
check("a tool call comes back as (name, args); Gemini's own claim is not used as the answer",
      result.calls == [("open_app", {"name": "chrome"})] and result.text == "", result)
check("exactly ONE request per sentence", len(b.client.requests) == 1)
check("a tool exchange is not added to the chat history", b.history == [])
contents, config = b.client.requests[0]
declared = [d.name for d in config.tools[0].function_declarations]
check("the request offers exactly the registry's tools", declared == names, declared)
check("the library never runs tools by itself", config.automatic_function_calling.disable is True)
check("SAMMI's router instructions are used", "call the tool" in config.system_instruction
      and "You yourself can only talk" not in config.system_instruction)
check("the request ends with Umer's sentence", contents[-1].role == "user" and contents[-1].parts[0].text == "open chrome and be quick")
good, good_content = response(part(text="Paris."), part(text="secret thinking", thought=True))
good.candidates[0].content.role = "model"
b = new_brain(good)
result = b.route("what is the capital of France")
check("a plain answer comes back as text; thought parts are left out", result.calls == [] and result.text == "Paris.", result)
check("a chat exchange is kept in the local history (question + answer)", len(b.history) == 2 and b.history[0].role == "user", b.history)
check("/privacy last gets counts only", b.last_request and b.last_request["history_items_sent"] == 0, b.last_request)
b = new_brain(response()[0])
try:
    b.route("hm")
    check("an empty / malformed reply raises BrainError", False)
except brain_module.BrainError as e:
    check("an empty / malformed reply raises BrainError", "nothing" in str(e).lower(), e)


class ServerError(Exception):
    def __init__(self, code):
        super().__init__(f"{code} X")
        self.code = code


b = new_brain(ServerError(504), r_call)
try:
    b.route("x")
    check("504 is never resent", False)
except brain_module.BrainError:
    check("504 is never resent", len(b.client.requests) == 1)
with mock.patch.object(brain_module.time, "sleep", lambda s: None):
    b = new_brain(ServerError(503), r_call)
    check("503 is retried once", b.route("x").calls and len(b.client.requests) == 2)

print("\n== E. the real core with a fake brain")
import mic  # noqa: E402
import sammi_core  # noqa: E402
import wake  # noqa: E402

RouteReply = brain_module.RouteReply
STATE = {"routed": [], "replied": [], "next": [], "opened": [], "spoken_flags": []}


class FakeBrain:
    def __init__(self, memory_text=""):
        self.thinking_warning, self.history, self.last_request = "", [], None

    def reply(self, text):
        STATE["replied"].append(text)
        return "Old chat answer."

    def route(self, text, spoken=False):
        STATE["routed"].append(text)
        STATE["spoken_flags"].append(spoken)
        item = STATE["next"].pop(0) if STATE["next"] else RouteReply("Chat answer.", [])
        if isinstance(item, Exception):
            raise item
        return item

    def speech_text(self, text):
        return text


def calls(*items):
    return RouteReply("", list(items))


DATA = Path(tempfile.mkdtemp(prefix="sammi_router_t_"))
WORK = DATA / "Documents"
WORK.mkdir()
(WORK / "report.txt").write_text("x", encoding="utf-8")


@contextlib.contextmanager
def core_session(answers=(), installed=None):
    for p in DATA.glob("*.json"):
        p.unlink()
    STATE.update(routed=[], replied=[], next=[], opened=[], spoken_flags=[])
    ui = ix.FakeUI(list(answers))
    spoken = []
    not_found = tools.AppLookup(False, "not_found", None, None, None, "I could not find an app with that name in the Start Menu.", [])
    previous = ix.set_ui(ui)
    sammi_core.set_speaker(lambda t, u: spoken.append(t))
    sammi_core.voice_on = True
    try:
        with contextlib.ExitStack() as st:
            for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"),
                              (permissions, "sammi_permissions.json"), (action_log, "sammi_action_log.json"),
                              (drafts, "sammi_drafts.json")):
                st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
            st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
            st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": "en"}))
            st.enter_context(mock.patch.object(sammi_core, "Brain", FakeBrain))
            st.enter_context(mock.patch.object(mic, "allow_live_audio", lambda: None))
            st.enter_context(mock.patch.object(mic, "set_transcriber", lambda fn: None))
            st.enter_context(mock.patch.object(wake, "command_transcriber", wake.command_transcriber, create=True))
            st.enter_context(mock.patch.object(sammi_core, "_open_developer_app",
                                               lambda a, t: (STATE["opened"].append(a["key"]) or True, f"Opening {a['label']}.")))
            st.enter_context(mock.patch.object(tools, "find_installed_app", lambda q, *a, **k: (installed or not_found)))
            st.enter_context(mock.patch.object(sammi_core.laptop_control, "volume_status", lambda: (True, "Volume is at 50%.")))
            st.enter_context(contextlib.redirect_stdout(io.StringIO()))
            sess = sammi_core.SammiSession()
            sess.ui, sess.spoken = ui, spoken
            yield sess
            sess.close()
    finally:
        ix.set_ui(previous)
        sammi_core.set_speaker(None)


def audit():
    p = DATA / "sammi_action_log.json"
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    rows = raw.get("entries", raw.get("actions", [])) if isinstance(raw, dict) else raw
    return [(r.get("action_id"), r.get("result")) for r in rows]


def said(sess):
    return " | ".join(sess.spoken)


def screen(sess):
    return sess.ui.screen_text()


with core_session() as s:
    # 2026-12-02 (Umer: "Gemini 3 sec had"; test_last_job.py H): a test / tool session never installs the Gemini ear
    check("outside the real app the Gemini ear is not installed (no audio is ever sent by a test)",
          sammi_core.urdu_ears.cloud_ear is None)
    s.handle_turn("open chrome", ix.TYPED)
    check("an exact command stays local: no Gemini call", STATE["routed"] == [] and STATE["opened"] == ["chrome"], STATE)
    s.handle_turn("what's the volume?", ix.TYPED)
    check("the local volume question stays local", STATE["routed"] == [])
    s.handle_turn("/drafts", ix.TYPED)
    check("/drafts stays local", STATE["routed"] == [])

with core_session() as s:
    STATE["next"] = [calls(("open_app", {"name": "chrome"}), ("volume_status", {}))]
    s.handle_turn("open chrome and tell me the volume", ix.TYPED)
    check("two actions: one Gemini call, both run through the gate, the old chat path unused",
          len(STATE["routed"]) == 1 and STATE["replied"] == [] and STATE["opened"] == ["chrome"]
          and [a for a, r in audit() if r == "SUCCESS"] == ["open_app:chrome", "read_volume:current"], audit())
    check("ONE spoken reply made of the local results", len(s.spoken) == 1 and "Opening Chrome." in said(s) and "50%" in said(s), s.spoken)

with core_session() as s:
    STATE["next"] = [calls(("open_app", {"name": "chrome"}), ("format_disk", {}))]
    s.handle_turn("do the thing", ix.TYPED)
    check("an unknown tool in the answer runs NOTHING", STATE["opened"] == [] and audit() == []
          and tool_executor.MSG_NOTHING_RUN.split(",")[0] in said(s), (STATE["opened"], s.spoken))

with core_session() as s:
    STATE["next"] = [sammi_core.BrainError("No answer from Gemini: test")]
    s.handle_turn("pull up my stuff", ix.TYPED)
    check("a Gemini error runs nothing and says so", STATE["opened"] == [] and "No answer from Gemini" in screen(s))
    STATE["next"] = [sammi_core.BrainError("No answer from Gemini: test")]
    s.handle_turn("create a file for my taxes", ix.TYPED)
    check("on a Gemini error a file request still gets the local help", sammi_core.CREATE_HELP[:30] in screen(s))
    STATE["next"] = [sammi_core.BrainError("No answer from Gemini: test")]
    s.handle_turn("open spotify", ix.TYPED)
    check("on a Gemini error an unknown app still gets the local reason", "could not find an app" in screen(s))

with core_session() as s:
    for sentence in ("find my resume file", "make a new folder called x in documents",
                     "rename report.txt to final.txt in documents", "delete report.txt from documents"):
        STATE["routed"] = []
        s.handle_turn(sentence, ix.TYPED)
        check(f"typed plain-language file request goes to the brain: {sentence!r}", STATE["routed"] == [sentence], STATE["routed"])
    for sentence in ("find my resume file", "make a new folder called x", "delete my report", "move the report to desktop"):
        for source in (ix.MIC, ix.WAKE):
            STATE["routed"] = []
            s.spoken.clear()
            s.handle_turn(sentence, source)
            check(f"spoken file request is still refused and never sent ({source}): {sentence!r}",
                  STATE["routed"] == [] and "by voice" in said(s), (STATE["routed"], s.spoken))
    STATE["routed"] = []
    s.handle_turn("/privacy", ix.TYPED)
    s.handle_turn("/wake status", ix.TYPED)
    s.handle_turn("/draft show 1", ix.TYPED)
    s.handle_turn("/voicez", ix.TYPED)
    s.handle_turn("/nonsense", ix.TYPED)
    check("no slash command is ever given to the tool router", STATE["routed"] == [], STATE["routed"])
    check("/privacy says that command text goes to Gemini", "plain-language" in screen(s))

with core_session() as s:
    STATE["next"] = [calls(("find_files", {"query": "report", "folder": ""})),
                     calls(("create_item", {"kind": "file", "name": "a", "folder": "documents"})),
                     calls(("trash_file", {"name": "report.txt", "folder": "documents"}))]
    for _ in range(3):
        s.handle_turn("zzz please", ix.MIC)
    check("a spoken sentence can never reach a file tool, even if the model asks",
          audit() == [] and (WORK / "report.txt").exists() and s.spoken.count(s.spoken[0]) == 3 and "by voice" in s.spoken[0], (audit(), s.spoken))

with core_session() as s:
    STATE["next"] = [calls(("create_item", {"kind": "file", "name": "notes", "folder": "downloads"}))]
    s.handle_turn("create notes on downloads please", ix.TYPED)
    STATE["next"] = [calls(("open_app", {"name": "calculator"}))]
    s.handle_turn("pull up the sums thing", ix.TYPED)
    check("an unknown folder changes nothing", "not a folder name I know" in said(s) and audit()[0][0] == "open_app:calculator", audit())

seen = []
with core_session(answers=["yes"]) as s:
    s.permission_store.folders = lambda: {"docs": str(WORK)}
    with mock.patch.object(sammi_core, "handle_create", lambda *a: seen.append(a[:4]) or "made"):
        STATE["next"] = [calls(("create_item", {"kind": "file", "name": "notes", "folder": "documents\\Work"}))]
        s.handle_turn("could you set up a notes file in documents work", ix.TYPED)
    with mock.patch.object(sammi_core, "handle_move", lambda *a: seen.append(a[:6]) or "moved"):
        STATE["next"] = [calls(("move_or_rename", {"operation": "rename", "source": "a.txt", "folder": "documents", "new_name": "b.txt"})),]
        s.handle_turn("give a.txt in documents the name b.txt", ix.TYPED)
    with mock.patch.object(sammi_core, "handle_trash", lambda *a: seen.append(a[:2]) or "trashed"):
        STATE["next"] = [calls(("trash_file", {"name": "a.txt", "folder": "documents"}))]
        s.handle_turn("get rid of a.txt in documents", ix.TYPED)
    with mock.patch.object(sammi_core, "handle_find", lambda *a: seen.append(a[:2]) or "found"):
        STATE["next"] = [calls(("find_files", {"query": "invoice", "folder": "documents"}))]
        s.handle_turn("any invoice in documents?", ix.TYPED)
check("create / rename / trash / find reach the existing handlers with the right parts",
      seen == [("file", "notes.txt", "docs", "Work"), ("rename", "docs", "a.txt", "docs", "", "b.txt"),
               ("docs", "a.txt"), ("invoice", "docs")], seen)

with core_session(answers=["no"]) as s:
    STATE["next"] = [calls(("window_control", {"action": "close", "app": "notepad"}))]
    with mock.patch.object(sammi_core, "_close_target", lambda n: ("Notepad", r"C:\Windows\notepad.exe", None)), \
         mock.patch.object(sammi_core.app_control, "find_app_windows", lambda *a: ([101], [])), \
         mock.patch.object(sammi_core.app_control, "close_app_windows", lambda *a: STATE["opened"].append("CLOSED")):
        s.handle_turn("shut notepad down for me", ix.TYPED)
    check("a brain-requested close still asks Umer; 'no' closes nothing",
          any("Confirm sensitive action" in q for q in s.ui.questions(ix.PERMISSION)) and STATE["opened"] == []
          and audit() == [("app_close:notepad", "DENIED")], audit())

with core_session() as s:
    STATE["next"] = [calls(("window_control", {"action": "minimize", "app": "winlogon.exe /f"}))]
    s.handle_turn("hide the system thing", ix.TYPED)
    check("an unidentified window name is refused", "cannot identify that app" in said(s) and audit() == [], s.spoken)

print("\n== F. write_email")
mail = {"to": "ali@example.com", "subject": "Meeting tomorrow", "body": "Hi Ali,\n\nCan we meet at 10?"}
with core_session() as s:
    STATE["next"] = [calls(("write_email", dict(mail)))]
    s.handle_turn("write an email to ali@example.com about tomorrow's meeting", ix.TYPED)
    saved = drafts.DraftStore(path=DATA / "sammi_drafts.json").list()
    check("saved as ONE local draft with the address Umer typed",
          len(saved) == 1 and saved[0].to == "ali@example.com" and saved[0].body == "Hi Ali, Can we meet at 10?", saved)
    check("shown on screen; address, subject and body are never spoken",
          "Can we meet at 10?" in screen(s) and not any(x in said(s) for x in ("ali@", "Meeting tomorrow", "meet at 10")), s.spoken)

with core_session() as s:
    STATE["next"] = [calls(("write_email", dict(mail, to="invented@example.com")))]
    s.handle_turn("write an email to Ali about tomorrow's meeting", ix.TYPED)
    check("an address Umer never typed is NOT used; nothing saved yet",
          drafts.DraftStore(path=DATA / "sammi_drafts.json").list() == () and s.pending_email is not None
          and "invented@" not in screen(s))
    STATE["routed"] = []
    s.handle_turn("ali@example.com", ix.TYPED)
    saved = drafts.DraftStore(path=DATA / "sammi_drafts.json").list()
    check("typing the address next saves the draft locally (not sent to Gemini)",
          len(saved) == 1 and saved[0].to == "ali@example.com" and STATE["routed"] == [] and s.pending_email is None, saved)

with core_session() as s:
    STATE["next"] = [calls(("write_email", dict(mail, to="li@example.com")))]
    s.handle_turn("write an email to ali@example.com about the meeting", ix.TYPED)
    check("part of a typed address is not accepted as the address",
          drafts.DraftStore(path=DATA / "sammi_drafts.json").list() == () and s.pending_email is not None)
    s.handle_turn("ali@@bad", ix.TYPED)
    check("a bad address keeps the written email and explains", s.pending_email is not None and "one plain address" in screen(s))
    s.handle_turn("open chrome", ix.TYPED)
    check("any other command drops the unsaved email and runs normally",
          s.pending_email is None and tool_executor.MSG_EMAIL_DROPPED in screen(s) and STATE["opened"] == ["chrome"]
          and drafts.DraftStore(path=DATA / "sammi_drafts.json").list() == ())
    STATE["next"] = [calls(("write_email", dict(mail, to="")))]
    s.handle_turn("write a leave email", ix.TYPED)
    s.handle_turn("ali@example.com", ix.MIC)
    check("a spoken address never saves the email", drafts.DraftStore(path=DATA / "sammi_drafts.json").list() == ())

# 2026-11-26 (Umer): an email may be WRITTEN by voice. It is shown on screen (never spoken), a spoken address is never
# used (it is typed), and without Gmail it is only saved as a draft.
with core_session() as s:
    STATE["next"] = [calls(("write_email", dict(mail)))]
    s.handle_turn("write an email to ali@example.com about the meeting", ix.WAKE)
    check("by voice the email is written and shown, not saved yet: even a spoken address is not used",
          drafts.DraftStore(path=DATA / "sammi_drafts.json").list() == () and s.pending_email is not None
          and "Can we meet at 10?" in screen(s) and tool_executor.MSG_EMAIL_NEEDS_ADDRESS in s.spoken, s.spoken)
    check("...nothing of the email is spoken", not any(x in said(s) for x in ("ali@", "Meeting tomorrow", "meet at 10")), s.spoken)
    s.handle_turn("open chrome", ix.WAKE)
    check("...a spoken command meanwhile leaves the written email waiting", s.pending_email is not None)
    s.handle_turn("ali@example.com", ix.TYPED)
    saved = drafts.DraftStore(path=DATA / "sammi_drafts.json").list()
    check("...typing the address saves it; Gmail not connected -> saved only, says how to connect, nothing sent",
          len(saved) == 1 and saved[0].to == "ali@example.com"
          and tool_executor.MSG_EMAIL_SAVED_NO_GMAIL.format(n=1) in s.spoken and "/gmail setup" in said(s), s.spoken)
    STATE["next"] = [calls(("show_draft", {"number": 1}))]
    s.spoken.clear()
    s.handle_turn("read me my first draft", ix.MIC)
    check("by voice a draft cannot be shown", "by typing" in said(s), s.spoken)
    STATE["next"] = [calls(("write_email", dict(mail, body="y" * 2000)))]
    s.handle_turn("write a very long email to ali@example.com", ix.TYPED)
    check("a too-long email is refused whole, never cut", len(drafts.DraftStore(path=DATA / "sammi_drafts.json").list()) == 1
          and "too long" in said(s), s.spoken)

print("\n== F1. Gmail sending (fake Gmail; only a 'yes' on the Send question sends)")
SENT_MAILS = []


@contextlib.contextmanager
def fake_gmail(connected=True, outcome="sent"):
    SENT_MAILS.clear()
    message = {"sent": "The email was sent from your Gmail.", "failed": "Gmail did not accept the email, so it was not sent.",
               "unknown": "Gmail did not answer in time, so I do not know if the email was sent."}[outcome]
    with mock.patch.object(sammi_core.gmail_send, "is_connected", lambda vault=None: connected), \
         mock.patch.object(sammi_core.gmail_send, "send",
                           lambda to, subject, body, **k: SENT_MAILS.append((to, subject, body)) or (outcome, message)):
        yield


def gmail_audit():
    return [r for r in audit() if r[0] == "send_email:gmail"]


with core_session(answers=["yes"]) as s, fake_gmail():
    STATE["next"] = [calls(("write_email", dict(mail, to="")))]
    s.handle_turn("write a leave email", ix.WAKE)
    s.handle_turn("ali@example.com", ix.TYPED)
    questions = s.ui.questions(ix.PERMISSION)
    check("typed address + Gmail connected -> the FULL email is shown, then ONE Send question",
          len(questions) == 1 and "from your Gmail now" in questions[0] and "Confirm sensitive action" in questions[0]
          and "SENT from your Gmail" in screen(s) and "Can we meet at 10?" in screen(s), questions)
    check("'yes' -> sent exactly once, exactly the shown draft", SENT_MAILS == [("ali@example.com", "Meeting tomorrow",
                                                                                 "Hi Ali, Can we meet at 10?")], SENT_MAILS)
    check("...logged SENSITIVE: PENDING first, then SUCCESS (write-ahead)",
          gmail_audit() == [("send_email:gmail", "PENDING"), ("send_email:gmail", "SUCCESS")], gmail_audit())
    check("...the spoken reply says sent, without address, subject or body",
          sammi_core.SEND_DONE.format(n=1) in s.spoken and not any(x in said(s) for x in ("ali@", "Meeting", "meet at")),
          s.spoken)
    check("...the action log has no address, subject or body",
          not any(x in (DATA / "sammi_action_log.json").read_text(encoding="utf-8") for x in ("ali@", "Meeting", "meet at")))

with core_session(answers=["no"]) as s, fake_gmail():
    STATE["next"] = [calls(("write_email", dict(mail)))]
    s.handle_turn("write an email to ali@example.com about tomorrow's meeting", ix.TYPED)
    check("'no' on the Send question -> nothing sent, the draft is kept, DENIED logged",
          SENT_MAILS == [] and len(drafts.DraftStore(path=DATA / "sammi_drafts.json").list()) == 1
          and gmail_audit() == [("send_email:gmail", "DENIED")], gmail_audit())

with core_session(answers=[]) as s, fake_gmail():
    STATE["next"] = [calls(("write_email", dict(mail)))]
    s.handle_turn("write an email to ali@example.com about tomorrow's meeting", ix.TYPED)
    check("no answer (card closed / window gone) -> nothing sent, CANCELLED", SENT_MAILS == []
          and gmail_audit() == [("send_email:gmail", "CANCELLED")], gmail_audit())

with core_session(answers=["yes"]) as s, fake_gmail():
    drafts.DraftStore(path=DATA / "sammi_drafts.json").create("li@example.com", "Hello", "Short note.")
    STATE["next"] = [calls(("send_draft", {"number": 1}))]
    s.handle_turn("send my first draft", ix.WAKE)
    check("send_draft by voice -> preview + Send question; only the 'yes' answer sends",
          len(s.ui.questions(ix.PERMISSION)) == 1 and SENT_MAILS == [("li@example.com", "Hello", "Short note.")]
          and not any(x in said(s) for x in ("li@", "Hello", "Short note")), (SENT_MAILS, s.spoken))
    STATE["next"] = [calls(("send_draft", {"number": 7}))]
    s.handle_turn("send draft seven", ix.WAKE)
    check("a draft number that does not exist -> fixed reply, nothing sent", drafts.msg_no_such_draft(7) in s.spoken
          and len(SENT_MAILS) == 1)

with core_session(answers=["yes"]) as s, fake_gmail(connected=False):
    drafts.DraftStore(path=DATA / "sammi_drafts.json").create("li@example.com", "Hello", "Short note.")
    s.handle_turn("/draft send 1", ix.TYPED)
    check("/draft send N without Gmail -> 'not connected', no question, nothing sent",
          s.ui.questions(ix.PERMISSION) == [] and SENT_MAILS == [] and sammi_core.gmail_send.MSG_NOT_CONNECTED in s.spoken)

with core_session(answers=["yes"]) as s, fake_gmail(outcome="unknown"):
    drafts.DraftStore(path=DATA / "sammi_drafts.json").create("li@example.com", "Hello", "Short note.")
    s.handle_turn("/draft send 1", ix.TYPED)
    check("Gmail gives no answer -> NOT retried, the log entry stays PENDING (unknown outcome)",
          len(SENT_MAILS) == 1 and gmail_audit() == [("send_email:gmail", "PENDING")] and "do not know" in said(s), gmail_audit())

with core_session(answers=["yes"]) as s, fake_gmail(outcome="failed"):
    drafts.DraftStore(path=DATA / "sammi_drafts.json").create("li@example.com", "Hello", "Short note.")
    s.handle_turn("/draft send 1", ix.TYPED)
    check("Gmail refuses -> FAILED logged, fixed message", gmail_audit()[-1] == ("send_email:gmail", "FAILED")
          and "not sent" in said(s), gmail_audit())

with core_session(answers=["yes"]) as s, fake_gmail():
    store = drafts.DraftStore(path=DATA / "sammi_drafts.json")
    store.create("li@example.com", "Hello", "Short note.")
    real_ask = s.ui.ask

    def ask_and_change(kind, prompt):
        sammi_core._draft_store(s.draft_box).edit(1, "body", "Changed after the preview.")
        return real_ask(kind, prompt)
    with mock.patch.object(s.ui, "ask", ask_and_change):
        s.handle_turn("/draft send 1", ix.TYPED)
    check("the draft changed between the preview and the click -> nothing sent", SENT_MAILS == []
          and sammi_core.SEND_CHANGED.format(n=1) in s.spoken, (SENT_MAILS, s.spoken))

with core_session(answers=["yes"]) as s, fake_gmail():
    drafts.DraftStore(path=DATA / "sammi_drafts.json").create("li@example.com", "Hello", "Short note.")
    clock = [1000.0]
    with mock.patch.object(sammi_core.time, "monotonic", lambda: clock[0]):
        real_ask = s.ui.ask

        def late_ask(kind, prompt):
            clock[0] += sammi_core.HANDOFF_EXPIRY_SECONDS + 1
            return real_ask(kind, prompt)
        with mock.patch.object(s.ui, "ask", late_ask):
            s.handle_turn("/draft send 1", ix.TYPED)
    check("a click more than 120 s after the preview -> expired, nothing sent", SENT_MAILS == []
          and sammi_core.SEND_EXPIRED.format(n=1) in s.spoken, s.spoken)

print("\n== F1b. /gmail commands (local; setup typed only; never to Gemini)")
with core_session() as s:
    setup_calls = []
    with mock.patch.object(sammi_core.gmail_send, "setup", lambda **k: setup_calls.append(1) or (False, "x")):
        s.handle_turn("/gmail setup", ix.WAKE)
    check("spoken /gmail setup -> refused, nothing started", sammi_core.GMAIL_VOICE_REFUSAL in s.spoken
          and setup_calls == [] and STATE["routed"] == [] and audit() == [], (s.spoken, setup_calls))
    s.handle_turn("/gmail setup", ix.TYPED)
    check("typed /gmail setup in a TEST never opens a browser or touches Windows' credentials",
          "can be connected only in the" in said(s), s.spoken)  # (speech says "Sammy" for SAMMI)
    check("...the attempt is audited (GRANT intent, then FAILED)", [r for r in audit() if r[0] == "send_email:gmail"]
          == [("send_email:gmail", "PENDING"), ("send_email:gmail", "FAILED")], audit())
    s.handle_turn("/gmail status", ix.WAKE)
    s.handle_turn("/gmail", ix.TYPED)
    s.handle_turn("/gmail fly away", ix.TYPED)
    check("/gmail status (also by voice) and help stay local", s.spoken[-3:] == [
        sammi_core.gmail_send.MSG_STATUS_OFF, sammi_core.gmail_send.MSG_STATUS_OFF, sammi_core.GMAIL_HELP]
          and STATE["routed"] == [], s.spoken)
    with mock.patch.object(sammi_core.gmail_send, "is_connected", lambda vault=None: True), \
         mock.patch.object(sammi_core.gmail_send, "disconnect", lambda: (True, "Gmail is disconnected. The sign-in was removed from this laptop.")):
        s.handle_turn("/gmail disconnect", ix.WAKE)
    check("/gmail disconnect works by voice too (it only removes a power) and is audited",
          "Gmail is disconnected" in said(s) and [r for r in audit() if r[0] == "send_email:gmail"][-2:]
          == [("send_email:gmail", "PENDING"), ("send_email:gmail", "SUCCESS")], audit())

print("\n== F1d. smoothness: fixed replies are cached as audio only in the real app")
prewarm_calls, voice_starts = [], []
with mock.patch.object(sammi_core.voice_fast, "prewarm", lambda phrases, *a, **k: prewarm_calls.append(list(phrases))), \
     mock.patch.object(sammi_core.local_tts, "start_in_background", lambda: voice_starts.append(1)), \
     mock.patch.object(sammi_core.threading, "Thread",
                       lambda target=None, args=(), **k: types.SimpleNamespace(start=lambda: target(*args))):
    with core_session() as s:
        pass
    check("in a test program neither the voice-cache warm-up nor the laptop voice starts", prewarm_calls == [] and voice_starts == [])
    # 2026-11-26: the real-app path also loads the smart end-of-turn VAD and hands over the "SAMMI stop" switch;
    # both are stubbed / restored here (no native engine in tests, no switch left behind).
    # 2026-12-01: it also installs and loads the Urdu second ear (urdu_ears.py), stubbed / restored the same way.
    ear_loads = []
    with mock.patch.object(sammi_core.gmail_send, "live_allowed", lambda: True), \
         mock.patch.object(sammi_core.turn_end, "default_detector", lambda: None), \
         mock.patch.object(sammi_core.urdu_ears, "start_in_background", lambda: ear_loads.append(1)), \
         mock.patch.object(sammi_core.gemini_ears, "warm_up_in_background", lambda: ear_loads.append("gemini")), \
         mock.patch.object(sammi_core.urdu_ears, "cloud_ear", None), \
         mock.patch.object(sammi_core.wake, "second_ear", None), \
         mock.patch.dict(sammi_core._barge, {"wake_mode": None}), core_session() as s:
        installed_ear = sammi_core.wake.second_ear
        installed_cloud = sammi_core.urdu_ears.cloud_ear
    # 2026-12-02 (Umer: "Gemini 3 sec had"; test_last_job.py H): + the Gemini ear and its connection warm-up (stubbed)
    check("in the real app the Urdu second ear is installed and loaded once",
          installed_ear is sammi_core.urdu_ears.second_opinion and ear_loads == [1, "gemini"], (installed_ear, ear_loads))
    check("in the real app the Gemini ear is installed for commands the laptop cannot understand",
          installed_cloud is sammi_core.gemini_ears.hear, installed_cloud)
    phrases = prewarm_calls[0] if prewarm_calls else []
    check("in the real app the warm-up starts once with SAMMI's own fixed phrases only",
          len(prewarm_calls) == 1 and "Opening YouTube." in phrases and "Opening Chrome." in phrases
          and "Screenshot saved." in phrases and reg.NOT_CAUGHT in phrases and all(len(p) <= 80 for p in phrases), prewarm_calls)
    check("...and the laptop voice (Jenny) is started once", voice_starts == [1], voice_starts)

print("\n== F1c. the router rules for email")
rules = reg.ROUTER_RULES
check("Gemini is told email works by voice, not to ask for the address, and never to claim it was sent",
      "Email works by voice" in rules and "Do NOT ask who it is for" in rules and "Never say an email was sent" in rules
      and "sending email" not in rules)

print("\n== F2. spoken text is marked as a (maybe misheard) transcript")
with core_session() as s:
    STATE["next"] = [calls(("open_site", {"name": "youtube"})), RouteReply("Chat answer.", [])]
    s.handle_turn("o been you'd you", ix.WAKE)
    s.handle_turn("how are you", ix.TYPED)
    check("a spoken sentence is routed with spoken=True, a typed one with spoken=False",
          STATE["spoken_flags"] == [True, False] and STATE["opened"] == ["youtube"], STATE)
spoken_text = reg.router_instructions("You are SAMMI.\n\nHonesty:\n- x", spoken=True)
check("spoken instructions say it may be misheard, give the fixed 'not caught' reply and forbid jokes about it",
      "mishears" in spoken_text and reg.NOT_CAUGHT in spoken_text and "Never joke" in spoken_text
      and "mishears" not in reg.router_instructions("You are SAMMI.\n\nHonesty:\n- x"))
b = new_brain(r_call)
b.route("oben chrom", spoken=True)
check("Brain.route(spoken=True) sends the spoken rules", "mishears" in b.client.requests[0][1].system_instruction)
b = new_brain(r_call)
b.route("open chrome")
check("Brain.route() for typed text does not", "mishears" not in b.client.requests[0][1].system_instruction)

print("\n== G. switches and old brains")
with core_session() as s:
    with mock.patch.dict(os.environ, {"SAMMI_BRAIN": "off"}):
        s.handle_turn("how are you", ix.TYPED)
        s.handle_turn("find my resume file", ix.TYPED)
        s.handle_turn("open chrome and tell me the volume", ix.TYPED)
    check("SAMMI_BRAIN=off: the old behaviour (plain chat, local help, local open)",
          STATE["routed"] == [] and STATE["replied"] == ["how are you"] and STATE["opened"] == ["chrome"], STATE)

with core_session() as s:
    s.handle_turn("how are you", ix.TYPED)
    check("plain chat uses the one router call and speaks Gemini's answer",
          STATE["routed"] == ["how are you"] and STATE["replied"] == [] and "Chat answer." in said(s))

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} brain router tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
