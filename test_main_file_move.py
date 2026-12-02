"""
test_main_file_move.py -- Milestone 6.3 Phase B2: rename / move ONE file inside the REAL main() chat loop.

Run:  python test_main_file_move.py
Safe: brain, mic, Vosk and tools are fakes; the REAL file_manager and file_move decision logic run on a temporary
folder tree (a fake home in %TEMP%). file_move's native layer (NtCreateFile / NtSetInformationFile, blocked by the
offline runner on purpose) is replaced by a path-based stand-in; the real native behaviour was proven in M6.3 B1b-p.
Permissions and the action log live in temporary folders; speaking is recorded only. No network, no Gemini.
The wrappers around file_move.check_move / file_move.move record exactly what main.py created and passed on, so the
question-time binding (the SAME plan.identity / plan.dirs objects) can be checked with `is`.
"""

import contextlib
import io
import os
import shutil
import stat
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import action_log as real_action_log
import file_create
import file_manager
import file_move
import memory
import permissions as real_permissions
import settings

BRAIN_INSTANCES = []
STORES = []
VOICE_TEXT = ""
VOSK = {"text": "yes", "raise": False, "calls": 0}
MIC = {"calls": 0}


class BrainError(Exception):
    pass


class FakeBrain:
    def __init__(self, memory_text=""):
        BRAIN_INSTANCES.append(self)
        self.reply_calls, self.speech_calls, self.transcribe_calls, self.thinking_warning = [], [], 0, ""

    def reply(self, text):
        self.reply_calls.append(text)
        return "Brain answer."

    def transcribe(self, _wav):
        self.transcribe_calls += 1
        return VOICE_TEXT

    def speech_text(self, text):
        self.speech_calls.append(text)
        return text

    def set_memory(self, text):
        pass


def _fake_listen(brain):
    MIC["calls"] += 1
    return brain.transcribe(b"wav")


def _fake_vosk():
    VOSK["calls"] += 1
    if VOSK["raise"]:
        raise RuntimeError("local recognizer failed")
    return VOSK["text"]


fake_brain = types.ModuleType("brain")
fake_brain.Brain, fake_brain.BrainError = FakeBrain, BrainError
fake_mic = types.ModuleType("mic")
fake_mic.MicError = type("MicError", (Exception,), {})
fake_mic.listen = _fake_listen
fake_vosk = types.ModuleType("vosk_confirmation")
fake_vosk.listen_for_confirmation = _fake_vosk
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
REAL_VALIDATE, REAL_SEARCH = file_manager.validate_folder, file_manager.search
REAL_CHECK, REAL_MOVE = file_move.check_move, file_move.move
REAL_CREATE, REAL_CHECK_CREATE = file_create.create, file_create.check_create
REAL_STORE = real_permissions.PermissionStore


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


class MoveOps:
    """Path-based stand-in for file_move's native layer (the real one is proven in B1b-p)."""

    def __init__(self):
        self.opened, self.closed, self.renames = [], [], []

    def _tok(self, kind, path):
        t = {"kind": kind, "path": path, "n": len(self.opened)}
        self.opened.append(t["n"])
        return t

    def _reparse(self, path):
        return bool(getattr(os.lstat(path), "st_file_attributes", 0) & file_manager.FILE_ATTRIBUTE_REPARSE_POINT)

    def open_dir(self, path):
        os.lstat(path)
        return self._tok("dir", path)

    def open_child_dir(self, lock, name):
        if self._reparse(lock["path"]):
            return file_move.STATUS_REPARSE_POINT_NOT_RESOLVED, None
        p = os.path.join(lock["path"], name)
        if not os.path.lexists(p):
            return file_move.STATUS_OBJECT_NAME_NOT_FOUND, None
        if not stat.S_ISDIR(os.stat(p).st_mode):
            return file_move.STATUS_OBJECT_PATH_NOT_FOUND, None
        return file_move.STATUS_SUCCESS, self._tok("dir", p)

    def info(self, h):
        st, lst = os.stat(h["path"]), os.lstat(h["path"])
        return file_move.HandleInfo(getattr(lst, "st_file_attributes", 0), st.st_size, st.st_nlink, st.st_dev, st.st_ino, st.st_mtime_ns)

    def final_path(self, h):
        return "\\\\?\\" + os.path.realpath(h["path"])

    def _open(self, lock, name):
        if self._reparse(lock["path"]):
            return file_move.STATUS_REPARSE_POINT_NOT_RESOLVED, None
        p = os.path.join(lock["path"], name)
        if not os.path.lexists(p):
            return file_move.STATUS_OBJECT_NAME_NOT_FOUND, None
        if os.path.isdir(p):
            return file_move.STATUS_FILE_IS_A_DIRECTORY, None
        return file_move.STATUS_SUCCESS, self._tok("file", p)

    def open_file(self, lock, name):
        return self._open(lock, name)

    def open_probe(self, lock, name):
        return self._open(lock, name)

    def rename(self, fh, dst_lock, name):
        self.renames.append((fh["path"], dst_lock["path"], name))
        if self._reparse(dst_lock["path"]):
            return file_move.STATUS_REPARSE_POINT_NOT_RESOLVED
        target = os.path.join(dst_lock["path"], name)
        if os.path.lexists(target) and not os.path.samefile(target, fh["path"]):
            return file_move.STATUS_OBJECT_NAME_COLLISION
        os.rename(fh["path"], target)  # stand-in only; file_move itself never renames by path
        fh["path"] = target
        return file_move.STATUS_SUCCESS

    def close(self, h):
        self.closed.append(h["n"])


class World:
    def __init__(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sammi_mfm_test_"))
        self.home = os.path.join(self.tmp, "home")
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(self.data)
        for d in ("Documents\\Work", "Documents\\Archive", "Documents\\SAMMI\\_testing", "Desktop\\Inbox"):
            os.makedirs(os.path.join(self.home, d))
        Path(self.p("Documents", "Work", "a.txt")).write_bytes(b"AAA")
        Path(self.p("Documents", "Work", "keep.txt")).write_bytes(b"KEEP")
        Path(self.p("Documents", "SAMMI", "secret.txt")).write_bytes(b"SAMMI DATA")
        self.ops, self.plans, self.move_calls = [], [], []
        self.move_override = None
        self.on_question = None

    def p(self, *parts):
        return os.path.join(self.home, *parts)

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class Session:
    pass


def run_session(world, lines, voice_text="", vosk_text="yes", vosk_raise=False, speech="en"):
    global VOICE_TEXT
    VOICE_TEXT = voice_text
    VOSK["text"], VOSK["raise"], VOSK["calls"], MIC["calls"] = vosk_text, vosk_raise, 0, 0
    BRAIN_INSTANCES.clear()
    s = Session()
    s.prompts, s.spoken = [], []
    typed = iter(list(lines) + ["exit"])
    proj = world.p("project_x")

    def input_line(prompt=""):
        s.prompts.append(prompt)
        if prompt.startswith("SAMMI: Confirm sensitive action") and world.on_question:
            world.on_question(prompt)
        return next(typed, "exit")

    def check_move(op, src_root, src_rel, dst_root=None, dst_parent="", new_name=None, *a, **k):
        plan = REAL_CHECK(op, src_root, src_rel, dst_root, dst_parent, new_name, world.home, {}, proj)
        world.plans.append(plan)
        return plan

    def move(op, src_root, src_rel, dst_root=None, dst_parent="", new_name=None, *a, expected=None, expected_dirs=None, **k):
        world.move_calls.append((expected, expected_dirs))
        if world.move_override is not None:
            return world.move_override(op)
        ops = MoveOps()
        world.ops.append(ops)
        return REAL_MOVE(op, src_root, src_rel, dst_root, dst_parent, new_name, world.home, {}, proj,
                         expected=expected, expected_dirs=expected_dirs, ops=ops)

    class CapturingStore(REAL_STORE):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            STORES.append(self)

    def create(kind, root, parent, name, *a, **k):
        return REAL_CREATE(kind, root, parent, name, world.home, {}, proj, ops=CreateOps())

    main.voice_on = True
    main.fast_ok = True
    out = io.StringIO()
    data = Path(world.data)
    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(settings, "DEFAULT_PATH", data / "sammi_settings.json"))
        st.enter_context(mock.patch.object(memory, "DEFAULT_PATH", data / "sammi_memory.json"))
        st.enter_context(mock.patch.object(real_permissions, "DEFAULT_PATH", data / "sammi_permissions.json"))
        st.enter_context(mock.patch.object(real_permissions, "PermissionStore", CapturingStore))
        st.enter_context(mock.patch.object(real_action_log, "DEFAULT_PATH", data / "sammi_action_log.json"))
        st.enter_context(mock.patch.object(file_manager, "validate_folder", lambda path, *a, **k: REAL_VALIDATE(path, world.home, {}, proj)))
        st.enter_context(mock.patch.object(file_manager, "search", lambda folders, query, *a, **k: REAL_SEARCH(folders, query, world.home, {}, proj)))
        st.enter_context(mock.patch.object(file_move, "check_move", check_move))
        st.enter_context(mock.patch.object(file_move, "move", move))
        st.enter_context(mock.patch.object(file_create, "create", create))
        st.enter_context(mock.patch.object(file_create, "check_create", lambda kind, root, parent, name, *a, **k:
                                           REAL_CHECK_CREATE(kind, root, parent, name, world.home, {}, proj)))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=lambda text, synth=None, play=None: s.spoken.append(text) or {}))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: s.spoken.append(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_VOICE": "", "SAMMI_SPEECH": speech, "SAMMI_FAST_VOICE": "1"}))
        st.enter_context(mock.patch("builtins.input", side_effect=input_line))
        st.enter_context(contextlib.redirect_stdout(out))
        main.main()
    s.out = out.getvalue()
    s.brain = BRAIN_INSTANCES[-1]
    s.mic_calls, s.vosk_calls = MIC["calls"], VOSK["calls"]
    return s


class CreateOps:
    """Path-based stand-in for file_create's native layer (as in test_main_file_create.py)."""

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


def rows(world, prefix=""):
    path = Path(world.data) / "sammi_action_log.json"
    if not path.exists():
        return []
    return [(r["action_id"], r["level"], r["result"]) for r in real_action_log.ActionLog(path).entries() if r["action_id"].startswith(prefix)]


def log_text(world):
    path = Path(world.data) / "sammi_action_log.json"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def asked(s):
    return [x for x in s.prompts if x != "Umer: " and "Type YES" not in x]


NAMES = ("a.txt", "b.txt", "keep", "x.txt", "y.txt", "Work", "Inbox", "Archive", "secret", "\\")


def leaks(s):
    heard = s.spoken + s.brain.speech_calls + s.brain.reply_calls
    return [b for b in NAMES for h in heard if b in h]


def add_folders(world, desk=True):
    lines = [f"/folders add docs {world.p('Documents')}", "YES"]
    if desk:
        lines += [f"/folders add desk {world.p('Desktop')}", "YES"]
    return lines


# ---- tests ---------------------------------------------------------------------------------------
def test_permission_level():
    section("A. rename_file / move_file are SENSITIVE (M4 guarantees kept)")
    d = real_permissions.decide
    check("rename_file:<alias> and move_file:<alias> are SENSITIVE: ask every time, never remembered",
          all(d(f"{k}:docs").level == real_permissions.SENSITIVE and d(f"{k}:docs").ask_user and not d(f"{k}:docs").can_remember
              for k in ("rename_file", "move_file")))
    check("a folder grant never makes a rename / move trusted",
          d("move_file:docs", {"folder_access:docs": r"C:\Users\Umer\Documents"}).level == real_permissions.SENSITIVE)
    store = REAL_STORE(Path(tempfile.mkdtemp(prefix="sammi_mfm_perm_")) / "p.json")
    check("approve() cannot remember a rename or move", store.approve("rename_file:docs")[0] is False and store.approve("move_file:docs")[0] is False)
    shutil.rmtree(str(store.path.parent), ignore_errors=True)


def test_routing():
    section("B. fail-closed routing: lead word move / rename is always local; everything else is unchanged")
    w = World()
    try:
        local = ["move report to final", "move report to friday", "move it to final", "move the meeting to Friday", "move on",
                 "let's move to the next topic", "Can you move my appointment to 5pm?", "rename report to final", "Rename Report",
                 "Sammi, move report to final", "MOVE report TO final", "move", "rename"]
        # the approved fixed list, written out here so a phrase dropped from main.py is noticed
        approved = ("please", "pls", "plz", "kindly", "sammi", "can you", "could you", "would you", "will you",
                    "i want to", "i'd like to", "i need to", "let's", "lets")
        check("main.py's polite-phrase list is exactly the approved list", set(main._MOVE_LEAD_PHRASES) == set(approved)
              and len(main._MOVE_LEAD_PHRASES) == len(approved), main._MOVE_LEAD_PHRASES)
        local += [f"{p} move report to final" for p in approved] + [f"{p} rename report to final" for p in approved]
        s = run_session(w, local)
        helps = s.spoken.count(main.MOVE_HELP) + s.spoken.count(main.MOVE_AMBIGUOUS)
        check(f"all {len(local)} lead-word move/rename texts were answered locally with the fixed help / ambiguous text",
              helps == len(local), (helps, len(local), [x for x in s.spoken if x not in (main.MOVE_HELP, main.MOVE_AMBIGUOUS)][:3]))
        check("...Gemini was never called for any of them (no reply, no transcription), so nothing reached its chat history",
              s.brain.reply_calls == [] and s.brain.transcribe_calls == 0, (s.brain.reply_calls[:3], s.brain.transcribe_calls))
        check("...no question was asked and nothing was logged", asked(s) == [] and rows(w) == [], (asked(s)[:2], rows(w)[:2]))
        check("...the help text names no user words and offers the rephrase example",
              not leaks(s) and "Help me move the meeting to Friday" in main.MOVE_HELP and "\\" not in main.MOVE_HELP and "\\" not in main.MOVE_AMBIGUOUS)
        check("...the examples are printed on screen (not spoken)", "rename docs\\Work\\a.txt to b.txt" in s.out
              and not any("docs" in x for x in s.spoken))
        gemini = ["how do I move money to savings?", "help me move the meeting to Friday", "how do I rename a column in Excel",
                  "moveit now", "I'd really like to move it"]
        s = run_session(w, gemini)
        check("texts whose lead word is not move/rename still go to Gemini", s.brain.reply_calls == gemini, s.brain.reply_calls)
        check("lead-word helper: one polite phrase only, word boundary, any case",
              main.move_lead_word("Please move x")[0] == "move" and main.move_lead_word("please please move x")[0] == "please"
              and main.move_lead_word("moveit")[0] == "moveit" and main.move_lead_word("  RENAME a to b")[0] == "rename"
              and main.move_lead_word("sammi, rename a")[0] == "rename" and main.move_lead_word("")[0] == "")
        check("create and find commands are not taken by the move rule",
              not main.is_move_request("create folder x in docs") and not main.is_move_request("find files report"))
    finally:
        w.close()


def test_parsing():
    section("C. parse_move_command: valid forms, quotes, no 'to' -> help, several 'to' / bad quotes -> ambiguous")
    P = main.parse_move_command
    check("unquoted rename", P("rename docs\\Work\\a.txt to b.txt") == ("ok", "rename", "docs", "Work\\a.txt", "docs", "", "b.txt"), P("rename docs\\Work\\a.txt to b.txt"))
    check("unquoted move", P("move docs\\Work\\a.txt to desk\\Inbox") == ("ok", "move", "docs", "Work\\a.txt", "desk", "Inbox", None))
    check("letter case: verb, 'TO' and folder names", P("Move Docs\\a.txt TO Desk") == ("ok", "move", "docs", "a.txt", "desk", "", None))
    check("move into the authorized folder itself", P("move docs\\Work\\a.txt to desk") == ("ok", "move", "docs", "Work\\a.txt", "desk", "", None))
    check("quoted rename with 'to' inside both names", P('rename "docs\\Work\\a to b.txt" to "c to d.txt"')
          == ("ok", "rename", "docs", "Work\\a to b.txt", "docs", "", "c to d.txt"))
    check("quoted move with 'to' in the file name", P('move "docs\\x to y.txt" to "desk\\Inbox"') == ("ok", "move", "docs", "x to y.txt", "desk", "Inbox", None))
    check("names kept as typed (double spaces not collapsed)", P("rename docs\\Work\\a  b.txt to c  d.txt") == ("ok", "rename", "docs", "Work\\a  b.txt", "docs", "", "c  d.txt"))
    check("'photo' / 'toast' are not delimiters", P("rename docs\\photo.txt to toast.txt") == ("ok", "rename", "docs", "photo.txt", "docs", "", "toast.txt")
          and P("rename docs\\photo.txt") == ("help",))
    for text in ("move on", "rename docs\\a.txt", "move docs\\a.txt desk", "move", "rename", "move.", "let's move to the next topic", "move to London"):
        check(f"no 'to' delimiter -> help: {text!r}", P(text) == ("help",), P(text))
    for text in ("rename docs\\a to b.txt to c.txt", "move docs\\a.txt to desk to x", "move a to b to c to d"):
        check(f"two or more 'to' (unquoted) -> ambiguous: {text!r}", P(text) == ("ambiguous",), P(text))
    for text in ('rename "docs\\a.txt to b.txt', 'rename "docs\\a.txt" to b.txt', 'rename "docs\\a.txt" to "b.txt" to "c.txt"',
                 'rename "docs\\a" "b"', 'move docs\\a.txt to "desk"'):
        check(f"malformed quotes -> ambiguous: {text!r}", P(text) == ("ambiguous",), P(text))
    for text in ("rename docs\\a.txt to sub\\b.txt", "rename a.txt to b.txt", "rename Bad*Alias\\a.txt to b.txt", "rename all\\a.txt to b.txt",
                 "move docs\\a.txt to Bad*Alias", "move the meeting to Friday", "rename docs\\ to b.txt"):
        check(f"other malformed form -> help: {text!r}", P(text) == ("help",), P(text))
    check("not a move at all -> None", P("create folder x in docs") is None and P("moveit x to y") is None)


def test_flow_and_binding():
    section("D. flow: one question each, the SAME question-time plan objects passed to move(), private replies, audit")
    w = World()
    try:
        s = run_session(w, add_folders(w) + ["rename docs\\Work\\a.txt to b.txt", "yes", "move docs\\Work\\b.txt to desk\\Inbox", "yes",
                                             "move docs\\Work\\keep.txt to desk\\Inbox", "no"])
        q = asked(s)
        check("three operations, three fresh questions showing the places on screen",
              len(q) == 3 and "rename docs\\Work\\a.txt -> docs\\Work\\b.txt" in q[0] and "move docs\\Work\\b.txt -> desk\\Inbox\\b.txt" in q[1]
              and "move docs\\Work\\keep.txt -> desk\\Inbox\\keep.txt" in q[2] and all("/mic for voice" in x for x in q), q)
        check("renamed, then moved; 'no' moved nothing", Path(w.p("Desktop", "Inbox", "b.txt")).read_bytes() == b"AAA"
              and not os.path.exists(w.p("Documents", "Work", "a.txt")) and Path(w.p("Documents", "Work", "keep.txt")).read_bytes() == b"KEEP")
        check("check_move ran exactly once per command (never again in run); move() ran only after 'yes'",
              len(w.plans) == 3 and len(w.move_calls) == 2, (len(w.plans), len(w.move_calls)))
        check("move() received the SAME plan.identity and plan.dirs objects created at question time (identity checked with 'is')",
              all(w.move_calls[i][0] is w.plans[i].identity and w.move_calls[i][1] is w.plans[i].dirs for i in range(2)))
        check("the details line shows size and modified time on screen", "To be renamed: docs\\Work\\a.txt -> docs\\Work\\b.txt (3 bytes, modified" in s.out)
        check("spoken replies are fixed texts", s.spoken[-3:] == ["I renamed the file.", "I moved the file.", "Okay, I will not do that."], s.spoken[-3:])
        check("names and places printed on screen", "Renamed: docs\\Work\\a.txt -> docs\\Work\\b.txt" in s.out and "Moved: docs\\Work\\b.txt -> desk\\Inbox\\b.txt" in s.out)
        check("nothing spoken or sent to the brain contains a name, folder or path; Gemini never asked", not leaks(s) and s.brain.reply_calls == [], leaks(s))
        check("audit: SENSITIVE PENDING/SUCCESS for each yes, DENIED for no (folder name only)",
              rows(w, "rename_file") + rows(w, "move_file") == [("rename_file:docs", "SENSITIVE", "PENDING"), ("rename_file:docs", "SENSITIVE", "SUCCESS"),
                                                                 ("move_file:docs", "SENSITIVE", "PENDING"), ("move_file:docs", "SENSITIVE", "SUCCESS"),
                                                                 ("move_file:docs", "SENSITIVE", "DENIED")], rows(w))
        check("the action log file contains no file name, subfolder or path", not any(x in log_text(w) for x in ("a.txt", "b.txt", "keep", "Work", "Inbox")))
        check("every native handle was closed", all(sorted(o.opened) == sorted(o.closed) for o in w.ops) and len(w.ops) == 2)
        Path(w.p("Documents", "Work", "x.txt")).write_bytes(b"X")

        def replace_folder(_prompt):
            os.rename(w.p("Documents", "Work"), w.p("Documents", "Work_old"))
            os.makedirs(w.p("Documents", "Work"))
            os.rename(w.p("Documents", "Work_old", "x.txt"), w.p("Documents", "Work", "x.txt"))
            w.on_question = None
        w.on_question = replace_folder
        s = run_session(w, ["rename docs\\Work\\x.txt to y.txt", "yes"])
        check("the source folder replaced by a different real folder while the question was open: refused (changed), nothing renamed, FAILED",
              s.spoken[-1] == file_move.R_CHANGED and os.path.exists(w.p("Documents", "Work", "x.txt")) and not os.path.exists(w.p("Documents", "Work", "y.txt"))
              and rows(w, "rename_file")[-1] == ("rename_file:docs", "SENSITIVE", "FAILED"), (s.spoken[-1:], rows(w, "rename_file")[-2:]))

        def replace_file(_prompt):
            os.remove(w.p("Documents", "Work", "x.txt"))
            Path(w.p("Documents", "Work", "x.txt")).write_bytes(b"A DIFFERENT FILE")
            w.on_question = None
        w.on_question = replace_file
        s = run_session(w, ["rename docs\\Work\\x.txt to y.txt", "yes"])
        check("the file deleted and recreated as a different file while the question was open: refused (changed), nothing renamed",
              s.spoken[-1] == file_move.R_CHANGED and not os.path.exists(w.p("Documents", "Work", "y.txt")), s.spoken[-1:])
    finally:
        w.close()


def test_confirmation():
    section("E. exactly one confirmation: typed yes, or /mic + LOCAL Vosk at the question (context B)")
    w = World()
    try:
        run_session(w, add_folders(w))
        for answer in ("YES", "yes."):
            Path(w.p("Documents", "Work", "t.txt")).write_bytes(b"T")
            s = run_session(w, ["rename docs\\Work\\t.txt to u.txt", answer])
            check(f"typed {answer!r} acts (existing M4 tolerance), one question", len(asked(s)) == 1 and os.path.exists(w.p("Documents", "Work", "u.txt")))
            os.remove(w.p("Documents", "Work", "u.txt"))
        for answer, result in (("no", "DENIED"), ("cancel", "CANCELLED"), ("", "CANCELLED"), ("yes please", "CANCELLED"), ("/trust", "CANCELLED")):
            s = run_session(w, ["rename docs\\Work\\a.txt to z.txt", answer])
            check(f"typed {answer!r}: nothing renamed, logged {result}, one question",
                  len(asked(s)) == 1 and os.path.exists(w.p("Documents", "Work", "a.txt")) and rows(w, "rename_file")[-1][2] == result, rows(w, "rename_file")[-1:])
        s = run_session(w, ["rename docs\\Work\\a.txt to v.txt", "/mic"], vosk_text="yes")
        check("context B: a TYPED command confirmed by /mic + local Vosk exact 'yes' -> renamed, SUCCESS (the command-refusal rule does not block it)",
              os.path.exists(w.p("Documents", "Work", "v.txt")) and rows(w, "rename_file")[-1] == ("rename_file:docs", "SENSITIVE", "SUCCESS")
              and s.vosk_calls == 1, rows(w, "rename_file")[-1:])
        check("...Gemini's mic.listen was never called at the question; no transcription", s.mic_calls == 0 and s.brain.transcribe_calls == 0)
        for text, raise_, result in (("no", False, "DENIED"), ("", False, "CANCELLED"), ("yeah", False, "CANCELLED"), ("yes", True, "CANCELLED")):
            s = run_session(w, ["rename docs\\Work\\v.txt to w.txt", "/mic"], vosk_text=text, vosk_raise=raise_)
            label = "an exception" if raise_ else repr(text)
            check(f"context B: Vosk {label}: nothing renamed, logged {result}, mic.listen never called",
                  os.path.exists(w.p("Documents", "Work", "v.txt")) and rows(w, "rename_file")[-1][2] == result and s.mic_calls == 0, rows(w, "rename_file")[-1:])
        check("the Vosk transcript appears in no log entry", "yeah" not in log_text(w))
    finally:
        w.close()


def test_mic_command_refused():
    section("F. context A: a SPOKEN /mic command is refused (privacy NOT MET: its audio already went to Gemini for transcription)")
    w = World()
    try:
        run_session(w, add_folders(w))
        before, plans = rows(w), len(w.plans)
        for spoken in ("rename docs\\Work\\a.txt to b.txt", "move docs\\Work\\a.txt to desk\\Inbox", "move the meeting to Friday"):
            s = run_session(w, ["/mic"], voice_text=spoken)
            check(f"spoken {spoken[:30]!r}: the transcription stand-in WAS called (audio reached Gemini: NOT MET), then refused; "
                  "no plan, no question, no log, no reply",
                  s.brain.transcribe_calls == 1 and main.MIC_FILE_REFUSAL in s.spoken and asked(s) == [] and rows(w) == before
                  and len(w.plans) == plans and s.brain.reply_calls == [] and os.path.exists(w.p("Documents", "Work", "a.txt")))
    finally:
        w.close()


def test_authorization():
    section("G. folder grants: both folders checked before the question and again right before acting")
    w = World()
    try:
        s = run_session(w, ["rename docs\\Work\\a.txt to b.txt"])
        check("no folder authorized: refused without a question, logged DENIED", asked(s) == [] and real_permissions.FOLDER_OFF_REASON in s.spoken
              and rows(w) == [("rename_file:docs", "DENIED", "DENIED")], rows(w))
        os.makedirs(w.p("Documents", "Inbox"))  # a same-named place inside the SOURCE folder must not stand in for the destination
        s = run_session(w, add_folders(w, desk=False) + ["move docs\\Work\\a.txt to desk\\Inbox"])
        check("destination folder not authorized: refused without a question with the 'not authorized' reason, logged DENIED",
              asked(s) == [] and rows(w, "move_file") == [("move_file:docs", "DENIED", "DENIED")] and os.path.exists(w.p("Documents", "Work", "a.txt"))
              and s.spoken[-1] == voice.fix_pronunciation(real_permissions.FOLDER_OFF_REASON) and w.plans == [], (s.spoken[-1:], len(w.plans)))
        os.rmdir(w.p("Documents", "Inbox"))
        run_session(w, [f"/folders add desk {w.p('Desktop')}", "YES"])

        def revoke(_prompt):
            STORES[-1].disable_folder("desk")
            w.on_question = None
        w.on_question = revoke
        s = run_session(w, ["move docs\\Work\\a.txt to desk\\Inbox", "yes"])
        check("the destination grant removed while the question was open: nothing moved, FAILED with the fixed reason",
              os.path.exists(w.p("Documents", "Work", "a.txt")) and s.spoken[-1] == real_permissions.FOLDER_OFF_REASON
              and rows(w, "move_file")[-1] == ("move_file:docs", "SENSITIVE", "FAILED") and w.move_calls == [], (s.spoken[-1:], rows(w, "move_file")[-1:]))
        run_session(w, [f"/folders add desk {w.p('Desktop')}", "YES"])

        def repoint(_prompt):
            STORES[-1].disable_folder("docs")
            STORES[-1].enable_folder("docs", w.p("Desktop"))
            w.on_question = None
        w.on_question = repoint
        s = run_session(w, ["rename docs\\Work\\a.txt to b.txt", "yes"])
        check("the source folder name re-pointed to another folder while the question was open: nothing renamed, FAILED",
              os.path.exists(w.p("Documents", "Work", "a.txt")) and rows(w, "rename_file")[-1] == ("rename_file:docs", "SENSITIVE", "FAILED")
              and w.move_calls == [], rows(w, "rename_file")[-1:])
    finally:
        w.close()


def test_results():
    section("H. results: SUCCESS / LINK_ADDED -> SUCCESS; VERIFY / REDIRECTED -> PENDING unresolved; others FAILED; planning refusals DENIED")
    w = World()
    try:
        run_session(w, add_folders(w))
        mr = file_move.MoveResult
        for reason, outcome in ((file_move.R_LINK_ADDED, "SUCCESS"), (file_move.R_CHANGED, "FAILED"), (file_move.R_EXISTS, "FAILED"),
                                (file_move.R_IN_USE, "FAILED"), (file_move.R_HARDLINK, "FAILED"), (file_move.R_FAILED, "FAILED"),
                                (file_move.R_ERROR, "FAILED")):
            w.move_override = lambda op, reason=reason: mr(False, reason, op, "Work\\a.txt", "Work\\b.txt", reason == file_move.R_LINK_ADDED)
            s = run_session(w, ["rename docs\\Work\\a.txt to b.txt", "yes"])
            check(f"{reason[:45]!r}: logged {outcome}, spoken as the fixed text",
                  rows(w, "rename_file")[-2:] == [("rename_file:docs", "SENSITIVE", "PENDING"), ("rename_file:docs", "SENSITIVE", outcome)]
                  and s.spoken[-1] == reason, (rows(w, "rename_file")[-2:], s.spoken[-1:]))
        for reason in (file_move.R_VERIFY, file_move.R_REDIRECTED):
            n_before = len(rows(w, "rename_file"))
            w.move_override = lambda op, reason=reason: mr(False, reason, op, "Work\\a.txt", "Work\\b.txt", False)
            s = run_session(w, ["rename docs\\Work\\a.txt to b.txt", "yes"])
            new = rows(w, "rename_file")[n_before:]
            check(f"{reason[:40]!r}: ONLY a PENDING record (outcome unknown, no final record), fixed text spoken, note printed",
                  new == [("rename_file:docs", "SENSITIVE", "PENDING")] and s.spoken[-1] == reason and "stays PENDING" in s.out, (new, s.spoken[-1:]))
            check("...the screen says where it was planned (names on screen only)", "Planned: docs\\Work\\a.txt -> docs\\Work\\b.txt" in s.out)
            s = run_session(w, [])
            check("...the next start reports the unresolved record by action id only", "unresolved PENDING" in s.out and "rename_file:docs" in s.out)
        w.move_override = None
        os.link(w.p("Documents", "SAMMI", "secret.txt"), w.p("Documents", "Work", "alias.txt"))
        cmds = [("rename docs\\Work\\a.txt to a.md", file_move.R_EXTENSION), ("rename docs\\Work\\a.txt to keep.txt", file_move.R_EXISTS),
                ("rename docs\\SAMMI\\secret.txt to s.txt", file_move.R_PROTECTED), ("rename docs\\Work\\nope.txt to n.txt", file_move.R_MISSING),
                ("rename docs\\Work\\alias.txt to x.txt", file_move.R_HARDLINK), ("move docs\\Work\\a.txt to docs\\Work", file_move.R_SAME_FOLDER),
                ("move docs\\Work\\a.txt to docs\\SAMMI", file_move.R_PROTECTED)]
        before = len(rows(w))
        s = run_session(w, [c for c, _r in cmds])
        check("planning refusals: no question asked", asked(s) == [], asked(s))
        for (c, reason), spoken in zip(cmds, s.spoken[-len(cmds):]):
            # say() speaks voice.fix_pronunciation(text) (e.g. SAMMI -> Sammy); the screen shows the text unchanged
            check(f"refused before asking with the fixed reason: {reason[:45]}", spoken == voice.fix_pronunciation(reason)
                  and f"SAMMI: {reason}" in s.out, spoken)
        check("...logged DENIED (no SENSITIVE PENDING)", all(r[2] == "DENIED" and r[1] == "DENIED" for r in rows(w)[before:]), rows(w)[before:])
        check("nothing changed by the refusals", sorted(os.listdir(w.p("Documents", "Work"))) == ["a.txt", "alias.txt", "keep.txt"])
    finally:
        w.close()


def test_outcome_unknown_contract():
    section("I. the OUTCOME_UNKNOWN contract of execute_with_permission (exact representation)")
    U = main.OUTCOME_UNKNOWN
    check("OUTCOME_UNKNOWN is falsy and prints as OUTCOME_UNKNOWN", bool(U) is False and repr(U) == "OUTCOME_UNKNOWN")
    tmp = Path(tempfile.mkdtemp(prefix="sammi_mfm_gate_"))
    try:
        store, log = REAL_STORE(tmp / "p.json"), real_action_log.ActionLog(tmp / "log.json")

        def gate(action_id, ret, answer="yes", st=None):
            with mock.patch("builtins.input", return_value=answer), contextlib.redirect_stdout(io.StringIO()):
                return main.execute_with_permission({"action_id": action_id, "label": "test", "run": (lambda: ret) if not callable(ret) else ret},
                                                    st or store, log, None)

        def last(n):
            return [(e["action_id"], e["level"], e["result"]) for e in log.entries()][-n:]
        status, message = gate("sim_delete:x", (U, "m1"))
        check("SENSITIVE + (OUTCOME_UNKNOWN, msg): status 'uncertain', message kept, ONLY the PENDING record, listed as unresolved",
              (status, message) == ("uncertain", "m1") and last(1) == [("sim_delete:x", "SENSITIVE", "PENDING")]
              and any(u["action_id"] == "sim_delete:x" for u in log.unresolved_intents()), (status, message, last(2)))
        status, message = gate("read_volume:current", (U, "m2"))
        check("TRUSTED + (OUTCOME_UNKNOWN, msg): 'uncertain', the intent stays unresolved",
              status == "uncertain" and last(1) == [("read_volume:current", "TRUSTED", "PENDING")]
              and any(u["action_id"] == "read_volume:current" for u in log.unresolved_intents()), (status, last(2)))

        class NewActionStore:
            def classify(self, action_id, target=None):
                return real_permissions.Decision(real_permissions.NEW_ACTION, False, True, True, "new")
        status, _m = gate("open_installed_app:demo", (U, "m3"), st=NewActionStore())
        check("no PENDING record (NEW_ACTION) + OUTCOME_UNKNOWN: logged FAILED (the marker is falsy)",
              status == "failed" and last(1) == [("open_installed_app:demo", "NEW_ACTION", "FAILED")], (status, last(1)))
        for label, ret, want_status, want in (("(True, m)", (True, "m"), "success", "SUCCESS"), ("(False, m)", (False, "m"), "failed", "FAILED"),
                                              ("(None, m)", (None, "m"), "failed", "FAILED"), ("a bare None", None, "failed", "FAILED"),
                                              ("(OUTCOME_UNKNOWN,) of the wrong length", (U,), "failed", "FAILED"),
                                              ("another falsy object (0, m)", (0, "m"), "failed", "FAILED")):
            status, _m = gate("read_volume:current", ret if ret is not None else (lambda: None))
            check(f"TRUSTED + {label}: {want_status}, final record {want} (behaviour unchanged)",
                  status == want_status and last(1) == [("read_volume:current", "TRUSTED", want)], (status, last(2)))
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)


def test_privacy_urdu_and_neighbours():
    section("J. Urdu speech mode stays name-free; M6.1 search and M6.2 create still work in the same session")
    w = World()
    try:
        s = run_session(w, add_folders(w) + ["rename docs\\Work\\a.txt to b.txt", "yes", "move report to final"], speech="ur")
        check("text handed to Gemini for Urdu speech has no name, folder or path", s.brain.speech_calls and not leaks(s), leaks(s))
        check("...and Gemini got no reply request", s.brain.reply_calls == [])
        s = run_session(w, ["create folder Fresh in docs", "yes", "create folder ByVoice in docs", "/mic", "find files keep",
                            "move docs\\Work\\b.txt to desk\\Inbox", "yes"], vosk_text="yes")
        check("M6.2 create (typed yes and local Vosk yes) still works next to M6.3", os.path.isdir(w.p("Documents", "Fresh"))
              and os.path.isdir(w.p("Documents", "ByVoice")) and rows(w, "create_folder")[-1] == ("create_folder:docs", "SENSITIVE", "SUCCESS"))
        check("M6.1 search still works next to M6.3", "I found 1 match. They are on screen." in s.spoken, s.spoken)
        check("...and the move in the same session worked", os.path.exists(w.p("Desktop", "Inbox", "b.txt")) and s.spoken[-1] == "I moved the file.")
    finally:
        w.close()


def main_tests():
    for t in (test_permission_level, test_routing, test_parsing, test_flow_and_binding, test_confirmation, test_mic_command_refused,
              test_authorization, test_results, test_outcome_unknown_contract, test_privacy_urdu_and_neighbours):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME MAIN/FILE-MOVE TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} main/file-move integration tests passed.")


if __name__ == "__main__":
    main_tests()
