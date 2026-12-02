"""
test_main_file_create.py -- Milestone 6.2 Phase B: creating a folder / empty .txt inside the REAL main() chat loop.

Run:  python test_main_file_create.py
Safe: brain, mic, Vosk and tools are fakes; the REAL file_manager and file_create decision logic run on a temporary
folder tree (a fake home in %TEMP%). file_create's native layer (NtCreateFile etc., blocked by the offline runner on
purpose) is replaced by a path-based stand-in; the real native behaviour was proven in M6.2 Phase A / D1.
Permissions and the action log live in temporary folders; speaking is recorded only. No network, no Gemini.
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import action_log as real_action_log
import file_create
import file_manager
import memory
import permissions as real_permissions
import settings

BRAIN_INSTANCES = []
VOICE_TEXT = ""
VOSK_TEXT = "yes"


class BrainError(Exception):
    pass


class FakeBrain:
    def __init__(self, memory_text=""):
        BRAIN_INSTANCES.append(self)
        self.reply_calls, self.speech_calls, self.thinking_warning = [], [], ""

    def reply(self, text):
        self.reply_calls.append(text)
        return "Brain answer."

    def transcribe(self, _wav):
        return VOICE_TEXT

    def speech_text(self, text):
        self.speech_calls.append(text)
        return text

    def set_memory(self, text):
        pass


fake_brain = types.ModuleType("brain")
fake_brain.Brain, fake_brain.BrainError = FakeBrain, BrainError
fake_mic = types.ModuleType("mic")
fake_mic.MicError = type("MicError", (Exception,), {})
fake_mic.listen = lambda brain: brain.transcribe(b"wav")
fake_vosk = types.ModuleType("vosk_confirmation")
fake_vosk.listen_for_confirmation = lambda: VOSK_TEXT
fake_tools = types.ModuleType("tools")
fake_tools.APPS = {}
fake_tools.match_action = lambda text: None
fake_tools.run_action = lambda action: (True, "ran")
fake_tools.extract_app_name = lambda text: None
fake_tools.validate_installed_target = lambda *a, **k: (False, "no", None)
fake_tools.find_installed_app = lambda q: types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None,
                                                                target=None, reason="no", candidates=())
fake_tools.open_installed_app = lambda *a, **k: (False, "no")
sys.modules["brain"], sys.modules["mic"], sys.modules["vosk_confirmation"], sys.modules["tools"] = fake_brain, fake_mic, fake_vosk, fake_tools

import main  # noqa: E402
import voice  # noqa: E402
import voice_fast  # noqa: E402

passed = failed = 0
REAL_VALIDATE, REAL_CHECK, REAL_CREATE = file_manager.validate_folder, file_create.check_create, file_create.create
REAL_SEARCH = file_manager.search


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def section(title):
    print(f"\n== {title}")


class PathOps:
    """Path-based stand-in for file_create's native layer (offline runner blocks native calls on purpose)."""

    def __init__(self):
        self.opened, self.closed = [], []

    def open_dir(self, path):
        os.lstat(path)
        token = ("dir", path, len(self.opened))
        self.opened.append(token)
        return token

    def info(self, h):
        st = os.lstat(h[1])
        return file_create.HandleInfo(getattr(st, "st_file_attributes", 0), st.st_size)

    def final_path(self, h):
        return "\\\\?\\" + os.path.realpath(h[1])

    def create_child(self, lock, name, folder):
        target = os.path.join(lock[1], name)
        if os.path.lexists(target):
            return file_create.STATUS_OBJECT_NAME_COLLISION, None
        if folder:
            os.mkdir(target)
        else:
            os.close(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL))
        token = ("child", target, len(self.opened))
        self.opened.append(token)
        return file_create.STATUS_SUCCESS, token

    def close(self, h):
        self.closed.append(h)


class World:
    def __init__(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sammi_mfc_test_"))
        self.home = os.path.join(self.tmp, "home")
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(self.data)
        for d in ("Documents\\Work", "Documents\\SAMMI\\_testing", "Desktop"):
            os.makedirs(os.path.join(self.home, d))
        Path(self.home, "Documents", "existing.txt").write_bytes(b"keep me")
        self.ops = []

    def p(self, *parts):
        return os.path.join(self.home, *parts)

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class Session:
    pass


def run_session(world, lines, voice_text="", vosk_text="yes", speech="en"):
    global VOICE_TEXT, VOSK_TEXT
    VOICE_TEXT, VOSK_TEXT = voice_text, vosk_text
    BRAIN_INSTANCES.clear()
    s = Session()
    s.prompts, s.spoken = [], []
    typed = iter(list(lines) + ["exit"])

    def input_line(prompt=""):
        s.prompts.append(prompt)
        return next(typed, "exit")

    def create(kind, root, parent, name, *a, **k):
        ops = PathOps()
        world.ops.append(ops)
        return REAL_CREATE(kind, root, parent, name, world.home, {}, world.p("project_x"), ops=ops)

    main.voice_on = True
    main.fast_ok = True
    out = io.StringIO()
    data = Path(world.data)
    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(settings, "DEFAULT_PATH", data / "sammi_settings.json"))
        st.enter_context(mock.patch.object(memory, "DEFAULT_PATH", data / "sammi_memory.json"))
        st.enter_context(mock.patch.object(real_permissions, "DEFAULT_PATH", data / "sammi_permissions.json"))
        st.enter_context(mock.patch.object(real_action_log, "DEFAULT_PATH", data / "sammi_action_log.json"))
        st.enter_context(mock.patch.object(file_manager, "validate_folder", lambda path, *a, **k: REAL_VALIDATE(path, world.home, {}, world.p("project_x"))))
        st.enter_context(mock.patch.object(file_create, "check_create", lambda kind, root, parent, name, *a, **k: REAL_CHECK(kind, root, parent, name, world.home, {}, world.p("project_x"))))
        st.enter_context(mock.patch.object(file_create, "create", create))
        st.enter_context(mock.patch.object(file_manager, "search", lambda folders, query, *a, **k: REAL_SEARCH(folders, query, world.home, {}, world.p("project_x"))))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=lambda text, synth=None, play=None: s.spoken.append(text) or {}))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: s.spoken.append(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_VOICE": "", "SAMMI_SPEECH": speech, "SAMMI_FAST_VOICE": "1"}))
        st.enter_context(mock.patch("builtins.input", side_effect=input_line))
        st.enter_context(contextlib.redirect_stdout(out))
        main.main()
    s.out = out.getvalue()
    s.brain = BRAIN_INSTANCES[-1]
    return s


def rows(world, prefix=""):
    path = Path(world.data) / "sammi_action_log.json"
    if not path.exists():
        return []
    return [(r["action_id"], r["level"], r["result"]) for r in real_action_log.ActionLog(path).entries() if r["action_id"].startswith(prefix)]


def asked(s):
    return [x for x in s.prompts if x != "Umer: " and "Type YES" not in x]


def leaks(s):
    bad = ["Invoices", "notes", "Secret", "docs", "Documents", "Work", "\\", ".txt"]
    heard = s.spoken + s.brain.speech_calls + s.brain.reply_calls
    return [b for b in bad for h in heard if b in h]


def add_docs(world):
    return [f"/folders add docs {world.p('Documents')}", "YES"]


# ---- tests ---------------------------------------------------------------------------------------
def test_permission_level():
    section("A. create_folder / create_file are SENSITIVE (M4 guarantees kept)")
    d = real_permissions.decide
    check("create_folder:<alias> and create_file:<alias> are SENSITIVE: ask every time, never remembered",
          all(d(f"{k}:docs").level == real_permissions.SENSITIVE and d(f"{k}:docs").ask_user and not d(f"{k}:docs").can_remember
              for k in ("create_folder", "create_file")))
    check("a folder grant never makes a create trusted", d("create_folder:docs", {"folder_access:docs": r"C:\Users\Umer\Documents"}).level == real_permissions.SENSITIVE)
    store = real_permissions.PermissionStore(Path(tempfile.mkdtemp(prefix="sammi_mfc_perm_")) / "p.json")
    check("approve() cannot remember a create", store.approve("create_folder:docs")[0] is False)
    shutil.rmtree(str(store.path.parent), ignore_errors=True)
    check("other SENSITIVE kinds unchanged", all(d(f"{k}:x").level == real_permissions.SENSITIVE for k in ("delete_file", "rename_file", "move_file", "app_close")))


def test_create_flow():
    section("B. create folder / file: asks every time, creates on yes, honest and private replies")
    w = World()
    try:
        s = run_session(w, add_docs(w) + ["create folder Invoices in docs", "yes", "create file notes 2026.txt in docs\\Work", "yes",
                                          "create folder Secret in docs", "no"])
        q = asked(s)
        check("each create asked its own fresh question, showing what will be created (on screen)",
              len(q) == 3 and "create folder docs\\Invoices" in q[0] and "create empty text file docs\\Work\\notes 2026.txt" in q[1]
              and "create folder docs\\Secret" in q[2], q)
        check("folder and empty file were created on 'yes'", os.path.isdir(w.p("Documents", "Invoices"))
              and os.path.getsize(w.p("Documents", "Work", "notes 2026.txt")) == 0)
        check("'no' created nothing", not os.path.exists(w.p("Documents", "Secret")))
        check("spoken replies are fixed texts", "I created the folder." in s.spoken and "I created the empty text file." in s.spoken
              and "Okay, I will not do that." in s.spoken, s.spoken)
        check("names and places are printed on screen only", "Created: docs\\Invoices" in s.out and "Created: docs\\Work\\notes 2026.txt" in s.out)
        check("nothing spoken or sent to the brain contains a name, folder or path", not leaks(s), leaks(s))
        check("Gemini never asked", s.brain.reply_calls == [])
        check("logged SENSITIVE PENDING/SUCCESS twice, then DENIED for 'no' (only the folder name in the log)",
              rows(w, "create_") == [("create_folder:docs", "SENSITIVE", "PENDING"), ("create_folder:docs", "SENSITIVE", "SUCCESS"),
                                     ("create_file:docs", "SENSITIVE", "PENDING"), ("create_file:docs", "SENSITIVE", "SUCCESS"),
                                     ("create_folder:docs", "SENSITIVE", "DENIED")], rows(w, "create_"))
        log_text = (Path(w.data) / "sammi_action_log.json").read_text(encoding="utf-8")
        check("the action log contains no created name or path", not any(x in log_text for x in ("Invoices", "notes", "Secret", "Work\\\\")))
        check("every native handle was closed", all(set(o.opened) == set(o.closed) for o in w.ops) and len(w.ops) == 2)
        s = run_session(w, ["create folder Again in docs", "/trust", "create folder Again in docs", "cancel", "create folder Again in docs", "yes please"])
        check("'/trust' cannot remember a create; 'cancel' and anything but a plain yes create nothing",
              not os.path.exists(w.p("Documents", "Again")) and len(asked(s)) == 3)
        s = run_session(w, ["create folder ByVoice in docs", "/mic"], vosk_text="yes")
        check("a typed create may be CONFIRMED by voice through the local Vosk exact 'yes' (SENSITIVE path)",
              os.path.isdir(w.p("Documents", "ByVoice")) and rows(w, "create_folder")[-1] == ("create_folder:docs", "SENSITIVE", "SUCCESS"))
        s = run_session(w, ["create folder NotHeard in docs", "/mic"], vosk_text="maybe")
        check("an unclear voice confirmation creates nothing", not os.path.exists(w.p("Documents", "NotHeard")))
    finally:
        w.close()


def test_refusals():
    section("C. refusals before any question: unauthorized, invalid, existing, protected")
    w = World()
    try:
        s = run_session(w, ["create folder X in docs"])
        check("no folder authorized: refused without a question, logged DENIED",
              asked(s) == [] and real_permissions.FOLDER_OFF_REASON in s.out and rows(w, "create_") == [("create_folder:docs", "DENIED", "DENIED")])
        cmds = ["create file notes.md in docs", "create file run.exe in docs", "create file existing.txt in docs", "create folder EXISTING.TXT in docs",
                "create folder x in docs\\SAMMI", "create folder x in docs\\Nope", "create folder con in docs", "create folder x in docs\\..\\Desktop",
                "create folder x in nope", "create folder x in Bad*Alias"]
        s = run_session(w, add_docs(w) + cmds)
        check("no question was asked for any refused request", asked(s) == [], asked(s))
        for text in (file_create.R_EXTENSION, file_create.R_EXISTS, file_create.R_PROTECTED, file_create.R_PARENT_MISSING, file_create.R_NAME,
                     file_create.R_PARENT_FORM, real_permissions.FOLDER_OFF_REASON, "not a folder name I know"):
            check(f"explains: {text[:45]}", text in s.out)
        check("nothing new was created and existing.txt is unchanged",
              sorted(os.listdir(w.p("Documents"))) == ["SAMMI", "Work", "existing.txt"] and Path(w.p("Documents", "existing.txt")).read_bytes() == b"keep me"
              and os.listdir(w.p("Documents", "SAMMI")) == ["_testing"])
        check("refusals are logged DENIED (no SENSITIVE PENDING)", all(r[2] == "DENIED" for r in rows(w, "create_")))
        check("Gemini never asked", s.brain.reply_calls == [])
    finally:
        w.close()


def test_voice_and_routing():
    section("D. /mic create commands are refused; routing stays local; other sentences still reach Gemini")
    w = World()
    try:
        run_session(w, add_docs(w))
        before = rows(w)
        for spoken in ("create folder Invoices in docs", "make a new folder", "create file x.txt in docs"):
            s = run_session(w, ["/mic"], voice_text=spoken)
            check(f"voice {spoken!r}: refused with the explanation, nothing created, no question, no log",
                  main.MIC_FILE_REFUSAL in s.spoken and asked(s) == [] and not os.path.exists(w.p("Documents", "Invoices")) and rows(w) == before)
        s = run_session(w, ["make a new folder", "create a file for me", "new folder", "how do I create a folder", "create a story", "make me laugh"])
        check("requests to create a folder/file in other words get the local help, never Gemini", s.out.count(main.CREATE_HELP) == 3, s.out.count(main.CREATE_HELP))
        check("other sentences still go to Gemini", s.brain.reply_calls == ["how do I create a folder", "create a story", "make me laugh"], s.brain.reply_calls)
        check("parse_create_command", main.parse_create_command("create folder Plans in Progress in docs\\Work 2026") == ("folder", "Plans in Progress", "docs", "Work 2026")
              and main.parse_create_command("Make File a.txt in Docs") == ("file", "a.txt", "docs", "")
              and main.parse_create_command("create folder x") == ("folder", "", None, None)
              and main.parse_create_command("create a folder") is None)
        s = run_session(w, ["find files existing"])
        check("M6.1 search still works next to create", "I found 1 match. They are on screen." in s.spoken)
    finally:
        w.close()


def test_urdu_speech():
    section("E. Urdu speech mode (spoken text goes through Gemini): still fixed texts only")
    w = World()
    try:
        s = run_session(w, add_docs(w) + ["create folder Invoices in docs", "yes"], speech="ur")
        check("text handed to Gemini for Urdu speech has no name, folder or path", s.brain.speech_calls and not leaks(s), s.brain.speech_calls)
    finally:
        w.close()


def main_tests():
    for t in (test_permission_level, test_create_flow, test_refusals, test_voice_and_routing, test_urdu_speech):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME MAIN/FILE-CREATE TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} main/file-create integration tests passed.")


if __name__ == "__main__":
    main_tests()
