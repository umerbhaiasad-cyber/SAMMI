"""
test_main_file_trash.py -- Milestone 6.4: SAMMI Trash (move ONE file into SAMMI_Trash) inside the REAL main() chat loop.

Run:  python test_main_file_trash.py
Safe: brain, mic, Vosk and tools are fakes; the REAL file_manager and file_move decision logic run on a temporary
folder tree (a fake home in %TEMP%). file_move's native layer (NtCreateFile / NtSetInformationFile, blocked by the
offline runner on purpose) is replaced by a path-based stand-in; the real native behaviour of the unchanged file_move.py
was proven in M6.3 B1b-p and again by the M6.4 real-native proof. Permissions and the action log live in temporary
folders; speaking is recorded only. No network, no Gemini. The wrappers around file_move.check_move / file_move.move
record exactly what main.py created and passed on (question-time binding checked with `is`).
"""

import contextlib
import hashlib
import inspect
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
ACCEPTED_FILE_MOVE_SHA256 = "1A71F791ADFE02AA92B0C4609781E970374D4E57003A37B864291C55357677D2"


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
F = voice.fix_pronunciation  # what the English voice actually receives (SAMMI -> Sammy)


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
    """Path-based stand-in for file_move's native layer (the real one is proven in B1b-p and the M6.4 proof)."""

    def __init__(self, world):
        self.world = world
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
        extra = self.world.extra_attrs.get(os.path.normcase(h["path"]), 0)
        return file_move.HandleInfo(getattr(lst, "st_file_attributes", 0) | extra, st.st_size, st.st_nlink, st.st_dev, st.st_ino, st.st_mtime_ns)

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
        if self.world.before_rename:
            self.world.before_rename()
        if self._reparse(dst_lock["path"]):
            return file_move.STATUS_REPARSE_POINT_NOT_RESOLVED
        target = os.path.join(dst_lock["path"], name)
        if os.path.lexists(target) and not os.path.samefile(target, fh["path"]):
            return file_move.STATUS_OBJECT_NAME_COLLISION  # ReplaceIfExists FALSE: never overwrite
        os.rename(fh["path"], target)  # stand-in only; file_move itself never renames by path
        fh["path"] = target
        return file_move.STATUS_SUCCESS

    def close(self, h):
        self.closed.append(h["n"])


class World:
    def __init__(self, trash=True):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sammi_mft_test_"))
        self.home = os.path.join(self.tmp, "home")
        self.data = os.path.join(self.tmp, "data")
        self.outside = os.path.join(self.tmp, "outside")
        os.makedirs(self.data)
        os.makedirs(self.outside)
        for d in ("Documents\\Work\\Deep", "Documents\\SAMMI\\_testing", "Desktop\\Inbox"):
            os.makedirs(os.path.join(self.home, d))
        if trash:
            os.makedirs(self.p("Documents", "SAMMI_Trash"))
        Path(self.p("Documents", "Work", "a.txt")).write_bytes(b"AAA")
        Path(self.p("Documents", "Work", "keep.txt")).write_bytes(b"KEEP")
        Path(self.p("Documents", "Work", "Deep", "deep.txt")).write_bytes(b"DEEP")
        Path(self.p("Documents", "top.txt")).write_bytes(b"TOP")
        Path(self.p("Documents", "SAMMI", "secret.txt")).write_bytes(b"SAMMI DATA")
        Path(self.outside, "outside.txt").write_bytes(b"OUTSIDE")
        self.ops, self.plans, self.move_calls = [], [], []
        self.move_override = None
        self.on_question = None
        self.before_rename = None
        self.extra_attrs = {}

    def p(self, *parts):
        return os.path.join(self.home, *parts)

    def t(self, *parts):
        return self.p("Documents", "SAMMI_Trash", *parts)

    def lstat(self, path):
        st = os.lstat(path)
        extra = self.extra_attrs.get(os.path.normcase(str(path)), 0)
        if not extra:
            return st

        class S:
            pass
        s = S()
        for k in ("st_mode", "st_dev", "st_ino", "st_size", "st_mtime_ns", "st_nlink"):
            setattr(s, k, getattr(st, k))
        s.st_file_attributes = getattr(st, "st_file_attributes", 0) | extra
        return s

    def tree(self):
        """Every file (relative path, bytes, file id) under the temporary root: the whole-state comparison."""
        out = {}
        for dirpath, dirnames, filenames in os.walk(self.tmp):
            if os.path.normcase(dirpath).startswith(os.path.normcase(self.data)):
                continue
            for n in filenames:
                full = os.path.join(dirpath, n)
                out[os.path.relpath(full, self.tmp)] = (Path(full).read_bytes(), os.stat(full).st_ino)
            for n in dirnames:
                out[os.path.relpath(os.path.join(dirpath, n), self.tmp) + "\\"] = None
        return out

    def close(self):
        for dirpath, _d, filenames in os.walk(self.tmp):
            for n in filenames:
                try:
                    os.chmod(os.path.join(dirpath, n), stat.S_IWRITE)
                except OSError:
                    pass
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
        plan = REAL_CHECK(op, src_root, src_rel, dst_root, dst_parent, new_name, world.home, {}, proj, lstat=world.lstat)
        world.plans.append((plan, (op, src_root, src_rel, dst_root, dst_parent, new_name)))
        return plan

    def move(op, src_root, src_rel, dst_root=None, dst_parent="", new_name=None, *a, expected=None, expected_dirs=None, **k):
        world.move_calls.append((expected, expected_dirs, (op, src_root, src_rel, dst_root, dst_parent, new_name)))
        if world.move_override is not None:
            return world.move_override(op)
        ops = MoveOps(world)
        world.ops.append(ops)
        return REAL_MOVE(op, src_root, src_rel, dst_root, dst_parent, new_name, world.home, {}, proj,
                         expected=expected, expected_dirs=expected_dirs, lstat=world.lstat, ops=ops)

    class CapturingStore(REAL_STORE):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            STORES.append(self)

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
        st.enter_context(mock.patch.object(file_create, "create", lambda kind, root, parent, name, *a, **k:
                                           REAL_CREATE(kind, root, parent, name, world.home, {}, proj, ops=CreateOps())))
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
    """Path-based stand-in for file_create's native layer (as in test_main_file_move.py)."""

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


def entries(world):
    path = Path(world.data) / "sammi_action_log.json"
    return real_action_log.ActionLog(path).entries() if path.exists() else []


def log_text(world):
    path = Path(world.data) / "sammi_action_log.json"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def asked(s):
    return [x for x in s.prompts if x != "Umer: " and "Type YES" not in x]


NAMES = ("a.txt", "keep", "deep", "top.txt", "Work", "Deep", "Inbox", "secret", "report", "photo", "\\", "docs")


def leaks(s):
    heard = s.spoken + s.brain.speech_calls + s.brain.reply_calls
    return [b for b in NAMES for h in heard if b in h]


def add_docs(world):
    return [f"/folders add docs {world.p('Documents')}", "YES"]


def ok_trashed(w, rel_src, name, content):
    return not os.path.lexists(w.p("Documents", *rel_src.split("\\"))) and Path(w.t(name)).read_bytes() == content


FIXED_TEXTS = None


def fixed_texts():
    global FIXED_TEXTS
    if FIXED_TEXTS is None:
        vals = {getattr(file_move, n) for n in dir(file_move) if n.startswith("R_") and isinstance(getattr(file_move, n), str)}
        vals |= {main.TRASH_MISSING, main.TRASH_EXISTS, main.TRASH_ALREADY, real_permissions.FOLDER_OFF_REASON,
                 "The action did not complete.", ""}
        FIXED_TEXTS = vals
    return FIXED_TEXTS


# ---- tests ---------------------------------------------------------------------------------------
def test_permission_level():
    section("A. trash_file is SENSITIVE: ask every time, never remembered (M4 guarantees kept)")
    d = real_permissions.decide
    dec = d("trash_file:docs")
    check("trash_file:<alias> is SENSITIVE, asks every time, can never be remembered",
          dec.level == real_permissions.SENSITIVE and dec.ask_user and not dec.can_remember and not dec.run_directly, dec)
    check("a folder grant never makes trashing trusted",
          d("trash_file:docs", {"folder_access:docs": r"C:\Users\Umer\Documents"}).level == real_permissions.SENSITIVE)
    check("a stored 'trash_file:docs' entry still cannot make it trusted",
          d("trash_file:docs", {"trash_file:docs": None}).level == real_permissions.SENSITIVE)
    store = REAL_STORE(Path(tempfile.mkdtemp(prefix="sammi_mft_perm_")) / "p.json")
    check("approve() cannot remember trashing", store.approve("trash_file:docs")[0] is False)
    shutil.rmtree(str(store.path.parent), ignore_errors=True)
    check("the existing sensitive kinds are all still there (nothing removed)",
          {"delete_file", "permanent_delete", "overwrite_file", "move_file", "rename_file", "create_file", "create_folder", "app_close"}
          <= real_permissions.SENSITIVE_KINDS)
    check("trash_file is not developer-trusted, not persistable, not a feature grant",
          not any(x.startswith("trash_file") for x in real_permissions.DEV_TRUSTED | real_permissions.FEATURE_GRANTS)
          and "trash_file" not in real_permissions.PERSISTABLE_KINDS)


def test_routing():
    section("B. fail-closed routing: lead word trash / delete is always local; everything else unchanged")
    w = World()
    try:
        approved = ("please", "pls", "plz", "kindly", "sammi", "can you", "could you", "would you", "will you",
                    "i want to", "i'd like to", "i need to", "let's", "lets")
        local = ["trash", "delete", "trash it", "delete the meeting from my calendar", "Delete everything", "TRASH report",
                 "I want to delete my account, how?",  # accepted fail-closed false positive (polite phrase + lead word)
                 "trash report.txt", "delete docs", "Sammi, delete my old notes", "trash all\\a.txt", "trash Bad*Alias\\a.txt"]
        local += [f"{p} trash report" for p in approved] + [f"{p} delete report" for p in approved]
        s = run_session(w, local)
        check(f"all {len(local)} lead-word trash/delete texts were answered locally with the fixed help text",
              s.spoken.count(F(main.TRASH_HELP)) == len(local), (s.spoken.count(F(main.TRASH_HELP)), len(local), s.spoken[:2]))
        check("...Gemini was never called (no reply, no transcription), so nothing reached its chat history",
              s.brain.reply_calls == [] and s.brain.transcribe_calls == 0, (s.brain.reply_calls[:3], s.brain.transcribe_calls))
        check("...no question was asked, nothing was logged, nothing changed", asked(s) == [] and rows(w) == [], (asked(s)[:2], rows(w)[:2]))
        check("...the examples are printed on screen, never spoken", "trash docs\\Work\\old.txt" in s.out and not any("docs" in x for x in s.spoken))
        check("...the help text names no user words and says nothing is deleted permanently",
              not leaks(s) and "Nothing is ever deleted permanently" in main.TRASH_HELP and "\\" not in main.TRASH_HELP)
        gemini = ["how do I delete a git branch?", "what is a trash can", "deleted scenes from the movie", "trashy novels?", "deleteme"]
        s = run_session(w, gemini)
        check("texts whose lead word is not trash/delete still go to Gemini", s.brain.reply_calls == gemini, s.brain.reply_calls)
        check("move / rename / create / find / slash commands are not taken by the trash rule",
              not any(main.is_trash_request(x) for x in ("move docs\\a.txt to desk", "rename docs\\a.txt to b.txt", "create folder SAMMI_Trash in docs",
                                                         "find files trash", "/folders remove docs", "/forget 1")))
        check("the move rule does not take trash/delete texts", not main.is_move_request("trash docs\\a.txt") and not main.is_move_request("delete docs\\a.txt"))
    finally:
        w.close()


def test_parsing():
    section("C. parse_trash_command: valid forms, quotes, everything else -> help")
    P = main.parse_trash_command
    check("trash <folder>\\<path>", P("trash docs\\Work\\a.txt") == ("ok", "docs", "Work\\a.txt"), P("trash docs\\Work\\a.txt"))
    check("delete is the same command (still only a move to SAMMI_Trash)", P("delete docs\\Work\\a.txt") == ("ok", "docs", "Work\\a.txt"))
    check("letter case of verb and folder name", P("TRASH Docs\\a.txt") == ("ok", "docs", "a.txt"))
    check("polite phrase", P("please trash docs\\a.txt") == ("ok", "docs", "a.txt") and P("Sammi, delete docs\\a.txt") == ("ok", "docs", "a.txt"))
    check("quoted target with spaces and 'to'", P('trash "docs\\Work\\a to b.txt"') == ("ok", "docs", "Work\\a to b.txt"))
    check("names kept as typed (double spaces not collapsed)", P("trash docs\\a  b.txt") == ("ok", "docs", "a  b.txt"))
    for text in ("trash", "delete", "trash docs", "trash docs\\", "trash \\a.txt", "trash all\\a.txt", "trash Bad*Alias\\a.txt",
                 'trash "docs\\a.txt', 'trash docs\\"a".txt', 'trash "docs\\a.txt" "x"', "trash.", "trash-docs\\a.txt", "delete: docs\\a.txt"):
        check(f"malformed -> help: {text!r}", P(text) == ("help",), P(text))
    check("not a trash request at all -> None", P("move docs\\a.txt to desk") is None and P("trashy docs\\a.txt") is None and P("") is None)
    check("relative parts are passed on unchanged for file_move to judge (traversal is refused there, not hidden here)",
          P("trash docs\\..\\x.txt") == ("ok", "docs", "..\\x.txt") and P("trash docs\\C:\\x.txt") == ("ok", "docs", "C:\\x.txt"))


def test_normal_flow():
    section("D. normal behaviour: one authorized file moved into SAMMI_Trash after one typed yes")
    w = World()
    try:
        ino = os.stat(w.p("Documents", "Work", "a.txt")).st_ino
        before = w.tree()
        s = run_session(w, add_docs(w) + ["trash docs\\Work\\a.txt", "yes"])
        q = asked(s)
        check("exactly one fresh SENSITIVE question, showing both places and that it is not a permanent delete",
              len(q) == 1 and q[0].startswith("SAMMI: Confirm sensitive action: move docs\\Work\\a.txt to SAMMI Trash (not a permanent delete)?")
              and "/mic for voice" in q[0], q)
        check("the details line shows source, trash place, size and modified time on screen",
              "To be moved to SAMMI Trash (not deleted): docs\\Work\\a.txt -> docs\\SAMMI_Trash\\a.txt (3 bytes, modified" in s.out)
        check("the file is now in SAMMI_Trash with the same bytes and the SAME file id (moved, not copied)",
              ok_trashed(w, "Work\\a.txt", "a.txt", b"AAA") and os.stat(w.t("a.txt")).st_ino == ino)
        after = w.tree()
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        check("nothing else in the whole temporary tree changed (only the old and the new name)",
              changed == {os.path.join("home", "Documents", "Work", "a.txt"), os.path.join("home", "Documents", "SAMMI_Trash", "a.txt")}, changed)
        check("spoken reply is the fixed done text", s.spoken[-1] == F(main.TRASH_DONE), s.spoken[-1:])
        check("the result is printed on screen", "Moved to SAMMI Trash: docs\\Work\\a.txt -> docs\\SAMMI_Trash\\a.txt" in s.out)
        check("audit: trash_file:docs SENSITIVE PENDING then SUCCESS (folder name only)",
              rows(w, "trash_file") == [("trash_file:docs", "SENSITIVE", "PENDING"), ("trash_file:docs", "SENSITIVE", "SUCCESS")], rows(w))
        check("check_move ran once at question time; move() once after yes; destination = SAME authorized folder + SAMMI_Trash",
              len(w.plans) == 1 and len(w.move_calls) == 1 and w.plans[0][1] == ("move", w.p("Documents"), "Work\\a.txt", w.p("Documents"), "SAMMI_Trash", None)
              and w.move_calls[0][2] == ("move", w.p("Documents"), "Work\\a.txt", w.p("Documents"), "SAMMI_Trash", None), (w.plans[-1:], w.move_calls[-1:]))
        check("move() received the SAME plan.identity and plan.dirs objects created at question time (checked with 'is')",
              w.move_calls[0][0] is w.plans[0][0].identity and w.move_calls[0][1] is w.plans[0][0].dirs)
        check("every native handle was closed", all(sorted(o.opened) == sorted(o.closed) for o in w.ops) and len(w.ops) == 1)
        check("Gemini never asked; nothing spoken names a file, folder or path", s.brain.reply_calls == [] and not leaks(s), leaks(s))
        # files directly in the authorized folder, deeper files, many file types, read-only, empty, unicode, no extension
        cases = [("top.txt", b"TOP"), ("Work\\Deep\\deep.txt", b"DEEP")]
        for name, data in (("report.pdf", b"%PDF"), ("photo.JPG", b"\xff\xd8"), ("notes.docx", b"PK"), ("song.mp3", b"ID3"),
                           ("archive.zip", b"PK\x03"), ("noext", b"N"), ("empty.txt", b""), ("صورة ملف.txt", b"U"), ("a b  c.txt", b"S"),
                           ("readonly.txt", b"RO"), ("script.py", b"print(1)")):
            Path(w.p("Documents", "Work", name)).write_bytes(data)
            cases.append(("Work\\" + name, data))
        os.chmod(w.p("Documents", "Work", "readonly.txt"), stat.S_IREAD)
        lines = []
        for rel, _data in cases:
            lines += [f'trash "docs\\{rel}"', "yes"]
        s = run_session(w, lines)
        bad = [rel for rel, data in cases if not ok_trashed(w, rel, rel.split("\\")[-1], data)]
        check(f"{len(cases)} more files (root level, deep, pdf/jpg/docx/mp3/zip/py, no extension, empty, unicode, spaces, read-only) "
              "each needed its own question and was moved intact", bad == [] and len(asked(s)) == len(cases), (bad, len(asked(s))))
        check("...each SUCCESS logged", rows(w, "trash_file").count(("trash_file:docs", "SENSITIVE", "SUCCESS")) == 1 + len(cases))
    finally:
        w.close()


def test_confirmation():
    section("E. confirmation: one per command, typed yes or /mic + LOCAL Vosk at the question; never reused")
    w = World()
    try:
        run_session(w, add_docs(w))
        for answer, result in (("no", "DENIED"), ("cancel", "CANCELLED"), ("", "CANCELLED"), ("yes please", "CANCELLED"),
                               ("/trust", "CANCELLED"), ("maybe", "CANCELLED"), ("y", "CANCELLED")):
            s = run_session(w, ["trash docs\\Work\\a.txt", answer])
            check(f"typed {answer!r}: nothing moved, logged {result}, one question",
                  len(asked(s)) == 1 and os.path.exists(w.p("Documents", "Work", "a.txt")) and not os.path.exists(w.t("a.txt"))
                  and rows(w, "trash_file")[-1][2] == result, (rows(w, "trash_file")[-1:], asked(s)))
        s = run_session(w, ["trash docs\\Work\\a.txt", "/mic"], vosk_text="yes")
        check("a TYPED command confirmed by /mic + local Vosk exact 'yes' -> moved, SUCCESS", ok_trashed(w, "Work\\a.txt", "a.txt", b"AAA")
              and rows(w, "trash_file")[-1] == ("trash_file:docs", "SENSITIVE", "SUCCESS") and s.vosk_calls == 1, rows(w, "trash_file")[-1:])
        check("...Gemini's mic.listen was never called at the question; no transcription", s.mic_calls == 0 and s.brain.transcribe_calls == 0)
        for text, raise_, result in (("no", False, "DENIED"), ("", False, "CANCELLED"), ("yeah", False, "CANCELLED"), ("yes", True, "CANCELLED")):
            s = run_session(w, ["trash docs\\Work\\keep.txt", "/mic"], vosk_text=text, vosk_raise=raise_)
            label = "an exception" if raise_ else repr(text)
            check(f"Vosk {label}: nothing moved, logged {result}, mic.listen never called",
                  os.path.exists(w.p("Documents", "Work", "keep.txt")) and rows(w, "trash_file")[-1][2] == result and s.mic_calls == 0, rows(w, "trash_file")[-1:])
        Path(w.p("Documents", "Work", "x1.txt")).write_bytes(b"1")
        Path(w.p("Documents", "Work", "x2.txt")).write_bytes(b"2")
        s = run_session(w, ["trash docs\\Work\\x1.txt", "yes", "trash docs\\Work\\x2.txt", "no"])
        check("a yes for one file is never reused: the next file is asked again and 'no' keeps it",
              len(asked(s)) == 2 and os.path.exists(w.t("x1.txt")) and os.path.exists(w.p("Documents", "Work", "x2.txt")))
        successes = rows(w, "trash_file").count(("trash_file:docs", "SENSITIVE", "SUCCESS"))
        s = run_session(w, ["trash docs\\Work\\x2.txt", "yes", "yes", "yes"])
        check("extra 'yes' lines after the action do nothing more (they go to Gemini as chat, nothing is trashed again)",
              len(asked(s)) == 1 and os.path.exists(w.t("x2.txt")) and s.brain.reply_calls == ["yes", "yes"]
              and rows(w, "trash_file").count(("trash_file:docs", "SENSITIVE", "SUCCESS")) == successes + 1, (asked(s), s.brain.reply_calls))
        check("the Vosk transcript appears in no log entry", "yeah" not in log_text(w))
    finally:
        w.close()


def test_stale_confirmation():
    section("F. stale confirmation: changes made while the question is open are refused (question-time binding)")
    w = World()
    try:
        run_session(w, add_docs(w))

        def touch(_p):
            Path(w.p("Documents", "Work", "a.txt")).write_bytes(b"CHANGED")
            w.on_question = None
        w.on_question = touch
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("file content changed after the question: refused (changed), nothing moved, FAILED",
              s.spoken[-1] == file_move.R_CHANGED and os.path.exists(w.p("Documents", "Work", "a.txt")) and not os.path.exists(w.t("a.txt"))
              and rows(w, "trash_file")[-1] == ("trash_file:docs", "SENSITIVE", "FAILED"), (s.spoken[-1:], rows(w)[-1:]))

        def replace(_p):
            os.remove(w.p("Documents", "Work", "keep.txt"))
            Path(w.p("Documents", "Work", "keep.txt")).write_bytes(b"KEEP")
            w.on_question = None
        w.on_question = replace
        s = run_session(w, ["trash docs\\Work\\keep.txt", "yes"])
        check("file deleted and recreated with the same name and bytes after the question: refused (different file id), nothing moved",
              s.spoken[-1] == file_move.R_CHANGED and not os.path.exists(w.t("keep.txt")), s.spoken[-1:])

        def swap_trash(_p):
            os.rename(w.t(), w.p("Documents", "Trash_old"))
            os.makedirs(w.t())
            w.on_question = None
        w.on_question = swap_trash
        s = run_session(w, ["trash docs\\Work\\keep.txt", "yes"])
        check("SAMMI_Trash replaced by a different real folder after the question: refused, nothing moved",
              s.spoken[-1] == file_move.R_CHANGED and os.path.exists(w.p("Documents", "Work", "keep.txt")) and os.listdir(w.t()) == [], s.spoken[-1:])
        os.rmdir(w.t())
        os.rename(w.p("Documents", "Trash_old"), w.t())

        def junction_trash(_p):
            os.rename(w.t(), w.p("Documents", "Trash_old2"))
            import _winapi
            _winapi.CreateJunction(w.outside, w.t())
            w.on_question = None
        w.on_question = junction_trash
        s = run_session(w, ["trash docs\\Work\\keep.txt", "yes"])
        check("SAMMI_Trash swapped for a junction to a folder OUTSIDE after the question: refused, nothing reached the outside folder",
              os.path.exists(w.p("Documents", "Work", "keep.txt")) and sorted(os.listdir(w.outside)) == ["outside.txt"]
              and rows(w, "trash_file")[-1][2] in ("FAILED", "DENIED"), (s.spoken[-1:], os.listdir(w.outside)))
        os.rmdir(w.t())
        os.rename(w.p("Documents", "Trash_old2"), w.t())

        def collide(_p):
            Path(w.t("keep.txt")).write_bytes(b"ALREADY IN TRASH")
            w.on_question = None
        w.on_question = collide
        s = run_session(w, ["trash docs\\Work\\keep.txt", "yes"])
        check("a file with the same name put into SAMMI_Trash while the question was open: never overwritten, nothing moved",
              Path(w.t("keep.txt")).read_bytes() == b"ALREADY IN TRASH" and Path(w.p("Documents", "Work", "keep.txt")).read_bytes() == b"KEEP"
              and rows(w, "trash_file")[-1][2] == "FAILED", (s.spoken[-1:], rows(w)[-1:]))
        os.remove(w.t("keep.txt"))

        def collide_late():
            Path(w.t("keep.txt")).write_bytes(b"RACE")
            w.before_rename = None
        w.before_rename = collide_late
        s = run_session(w, ["trash docs\\Work\\keep.txt", "yes"])
        check("a same-named file appearing at the last moment (right before the rename): Windows refuses, never overwritten, fixed text",
              Path(w.t("keep.txt")).read_bytes() == b"RACE" and Path(w.p("Documents", "Work", "keep.txt")).read_bytes() == b"KEEP"
              and s.spoken[-1] == F(main.TRASH_EXISTS) and rows(w, "trash_file")[-1][2] == "FAILED", s.spoken[-1:])
    finally:
        w.close()


def test_refusals():
    section("G. security refusals before any question: unauthorized, traversal, collisions, links, protected, hidden ...")
    w = World()
    try:
        s = run_session(w, ["trash docs\\Work\\a.txt"])
        check("no folder authorized: refused without a question, logged DENIED, no plan made",
              asked(s) == [] and s.spoken[-1] == F(real_permissions.FOLDER_OFF_REASON) and rows(w) == [("trash_file:docs", "DENIED", "DENIED")] and w.plans == [], rows(w))
        run_session(w, add_docs(w))
        s = run_session(w, ["trash desk\\Inbox\\x.txt"])
        check("another, unauthorized folder name: refused without a question", asked(s) == [] and s.spoken[-1] == F(real_permissions.FOLDER_OFF_REASON))
        Path(w.t("dup.txt")).write_bytes(b"OLD")
        Path(w.p("Documents", "Work", "dup.txt")).write_bytes(b"NEW")
        Path(w.p("Documents", "Work", "DUP2.TXT")).write_bytes(b"NEW2")
        Path(w.t("dup2.txt")).write_bytes(b"OLD2")
        os.link(w.p("Documents", "SAMMI", "secret.txt"), w.p("Documents", "Work", "alias.txt"))
        Path(w.p("Documents", "Work", "hid.txt")).write_bytes(b"H")
        Path(w.p("Documents", "Work", "sys.txt")).write_bytes(b"S")
        w.extra_attrs[os.path.normcase(w.p("Documents", "Work", "hid.txt"))] = file_manager.FILE_ATTRIBUTE_HIDDEN
        w.extra_attrs[os.path.normcase(w.p("Documents", "Work", "sys.txt"))] = file_manager.FILE_ATTRIBUTE_SYSTEM
        Path(w.t("intrash.txt")).write_bytes(b"T")
        os.makedirs(w.t("sub"))
        Path(w.t("sub", "deeper.txt")).write_bytes(b"D")
        import _winapi
        _winapi.CreateJunction(w.outside, w.p("Documents", "Link"))
        cases = [
            ("trash docs\\Work\\dup.txt", main.TRASH_EXISTS, "same name already in SAMMI_Trash (never overwritten)"),
            ("trash docs\\Work\\DUP2.TXT", main.TRASH_EXISTS, "same name in another letter case already in SAMMI_Trash"),
            ("trash docs\\..\\outside\\outside.txt", file_move.R_PATH, "'..' traversal"),
            ("trash docs\\Work\\..\\..\\x.txt", file_move.R_PATH, "nested '..' traversal"),
            ("trash docs\\C:\\Windows\\win.ini", file_move.R_PATH, "a drive inside the path"),
            ("trash docs\\Work/a.txt", file_move.R_PATH, "a forward slash"),
            ("trash docs\\Work\\a.txt:secret", file_move.R_PATH, "an alternate data stream"),
            ("trash docs\\Work\\\\a.txt", file_move.R_PATH, "an empty path part"),
            ("trash docs\\Work\\nothere.txt", file_move.R_MISSING, "a missing file"),
            ("trash docs\\Nope\\a.txt", file_move.R_PLACE_MISSING, "a missing subfolder"),
            ("trash docs\\Work", file_move.R_NOT_FILE, "a folder instead of a file"),
            ("trash docs\\Work\\Deep", file_move.R_NOT_FILE, "a deeper folder"),
            ("trash docs\\Work\\alias.txt", file_move.R_HARDLINK, "a file with a second name (hard link to SAMMI data)"),
            ("trash docs\\Work\\hid.txt", file_move.R_NOT_FILE, "a hidden file"),
            ("trash docs\\Work\\sys.txt", file_move.R_NOT_FILE, "a system file"),
            ("trash docs\\SAMMI\\secret.txt", file_move.R_PROTECTED, "a file inside SAMMI's own folders"),
            ("trash docs\\Link\\outside.txt", file_move.R_PLACE_UNSAFE, "a file reached through a junction"),
            ("trash docs\\SAMMI_Trash\\intrash.txt", main.TRASH_ALREADY, "a file already in SAMMI_Trash"),
            ("trash docs\\sammi_trash\\sub\\deeper.txt", main.TRASH_ALREADY, "a file deeper inside SAMMI_Trash (any letter case)"),
            ("trash docs\\SAMMI_Trash", main.TRASH_ALREADY, "the SAMMI_Trash folder itself"),
            ("trash docs\\con.txt", file_move.R_PATH, "a reserved Windows device name"),
        ]
        for text, reason, label in cases:
            before = w.tree()
            n_plans = len(w.move_calls)
            s = run_session(w, [text])
            check(f"{label}: refused WITHOUT a question, fixed reason, logged DENIED, nothing changed anywhere, move() never called",
                  asked(s) == [] and s.spoken[-1] == F(reason) and rows(w, "trash_file")[-1] == ("trash_file:docs", "DENIED", "DENIED")
                  and w.tree() == before and len(w.move_calls) == n_plans, (s.spoken[-1:], rows(w)[-1:], asked(s)))
        check("the outside folder and SAMMI's data were never touched",
              sorted(os.listdir(w.outside)) == ["outside.txt"] and Path(w.p("Documents", "SAMMI", "secret.txt")).read_bytes() == b"SAMMI DATA")
    finally:
        w.close()


def test_trash_folder_rules():
    section("H. the SAMMI_Trash folder: never created by SAMMI, must be a real normal folder")
    w = World(trash=False)
    try:
        s = run_session(w, add_docs(w) + ["trash docs\\Work\\a.txt"])
        check("SAMMI_Trash missing: refused without a question with the fixed text; nothing created; DENIED",
              asked(s) == [] and s.spoken[-1] == F(main.TRASH_MISSING) and not os.path.lexists(w.t())
              and os.path.exists(w.p("Documents", "Work", "a.txt")) and rows(w, "trash_file")[-1] == ("trash_file:docs", "DENIED", "DENIED"), s.spoken[-1:])
        check("...the existing M6.2 create command is shown on screen (not spoken)",
              "To create it, type: create folder SAMMI_Trash in docs" in s.out and not any("create folder" in x for x in s.spoken))
        s = run_session(w, ["trash docs\\Nope\\a.txt"])
        check("missing subfolder AND missing SAMMI_Trash: still refused without a question", asked(s) == [] and s.spoken[-1] == F(main.TRASH_MISSING))
        import _winapi
        _winapi.CreateJunction(w.outside, w.t())
        s = run_session(w, ["trash docs\\Work\\a.txt"])
        check("SAMMI_Trash is a junction (to a folder outside): refused without a question, nothing moved outside",
              asked(s) == [] and s.spoken[-1] == F(file_move.R_PLACE_UNSAFE) and sorted(os.listdir(w.outside)) == ["outside.txt"], s.spoken[-1:])
        os.rmdir(w.t())
        Path(w.t()).write_bytes(b"I am a file named SAMMI_Trash")
        s = run_session(w, ["trash docs\\Work\\a.txt"])
        check("SAMMI_Trash is a FILE, not a folder: refused without a question, the file untouched",
              asked(s) == [] and s.spoken[-1] == F(file_move.R_PLACE_UNSAFE) and Path(w.t()).read_bytes() == b"I am a file named SAMMI_Trash", s.spoken[-1:])
        os.remove(w.t())
        os.makedirs(w.t())
        w.extra_attrs[os.path.normcase(w.t())] = file_manager.FILE_ATTRIBUTE_HIDDEN
        s = run_session(w, ["trash docs\\Work\\a.txt"])
        check("SAMMI_Trash hidden: refused without a question", asked(s) == [] and s.spoken[-1] == F(file_move.R_PLACE_UNSAFE), s.spoken[-1:])
        w.extra_attrs.clear()
        s = run_session(w, ["create folder SAMMI_Trash in docs"])
        check("the create command is the existing M6.2 SENSITIVE path (not reached for an existing folder: refused, no question)",
              rows(w, "create_folder")[-1][0] == "create_folder:docs")
        os.rmdir(w.t())
        os.makedirs(w.p("Documents", "sammi_trash"))
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("an existing folder named in another letter case (sammi_trash) is used; nothing new created",
              os.path.exists(w.p("Documents", "sammi_trash", "a.txt")) and sorted(x for x in os.listdir(w.p("Documents")) if "trash" in x.lower()) == ["sammi_trash"])
    finally:
        w.close()


def test_mic_command_refused():
    section("I. a SPOKEN /mic trash command is refused (privacy NOT MET for spoken commands, unchanged)")
    w = World()
    try:
        run_session(w, add_docs(w))
        before = rows(w)
        for spoken in ("trash docs\\Work\\a.txt", "delete docs\\Work\\a.txt", "delete the meeting"):
            s = run_session(w, ["/mic"], voice_text=spoken)
            check(f"spoken {spoken!r}: refused with the fixed text; no plan, no question, no log, no reply, nothing moved",
                  s.brain.transcribe_calls == 1 and F(main.MIC_FILE_REFUSAL) in s.spoken and asked(s) == [] and rows(w) == before
                  and w.plans == [] and s.brain.reply_calls == [] and os.path.exists(w.p("Documents", "Work", "a.txt")))
    finally:
        w.close()


def test_authorization_in_run():
    section("J. the folder grant is checked before the question AND again right before acting")
    w = World()
    try:
        run_session(w, add_docs(w))

        def revoke(_p):
            STORES[-1].disable_folder("docs")
            w.on_question = None
        w.on_question = revoke
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("the grant removed while the question was open: nothing moved, FAILED with the fixed reason, move() never called",
              os.path.exists(w.p("Documents", "Work", "a.txt")) and s.spoken[-1] == F(real_permissions.FOLDER_OFF_REASON)
              and rows(w, "trash_file")[-1] == ("trash_file:docs", "SENSITIVE", "FAILED") and w.move_calls == [], (s.spoken[-1:], rows(w)[-1:]))
        run_session(w, add_docs(w))
        os.makedirs(w.p("Desktop", "SAMMI_Trash"))

        def repoint(_p):
            st = STORES[-1]
            st.disable_folder("docs")
            w.repointed = st.enable_folder("docs", w.p("Desktop"))
            w.on_question = None
        w.on_question = repoint
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("(setup) the grant was really re-pointed to another folder during the question", bool(w.repointed and w.repointed[0]), w.repointed)
        check("the grant pointed at another folder while the question was open: nothing moved anywhere, FAILED",
              os.path.exists(w.p("Documents", "Work", "a.txt")) and os.listdir(w.p("Desktop", "SAMMI_Trash")) == []
              and rows(w, "trash_file")[-1][2] == "FAILED" and w.move_calls == [], (s.spoken[-1:], rows(w)[-1:]))
    finally:
        w.close()


def test_outcomes():
    section("K. reliability: uncertain / redirected / link-added / failed / exception / interrupted outcomes")
    w = World()
    try:
        run_session(w, add_docs(w))
        mk = lambda reason, ok=False, verified=False: (lambda op: file_move.MoveResult(ok, reason, op, "Work\\a.txt", "SAMMI_Trash\\a.txt", verified))
        for reason, label in ((file_move.R_VERIFY, "R_VERIFY"), (file_move.R_REDIRECTED, "R_REDIRECTED")):
            w.move_override = mk(reason)
            s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
            check(f"{label}: OUTCOME_UNKNOWN -> the PENDING record stays unresolved (no SUCCESS, no FAILED), fixed text spoken, warning printed",
                  rows(w, "trash_file")[-1] == ("trash_file:docs", "SENSITIVE", "PENDING") and s.spoken[-1] == F(reason)
                  and "stays PENDING" in s.out and "Not confirmed. Planned: docs\\Work\\a.txt -> docs\\SAMMI_Trash\\a.txt" in s.out, (rows(w)[-1:], s.spoken[-1:]))
        s = run_session(w, [])
        check("...the unresolved records are reported at the next start", "unresolved PENDING records" in s.out)
        w.move_override = mk(file_move.R_LINK_ADDED, ok=False, verified=True)
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("R_LINK_ADDED: counted as done (SUCCESS), the honest fixed text spoken", rows(w, "trash_file")[-1][2] == "SUCCESS" and s.spoken[-1] == F(file_move.R_LINK_ADDED))
        for reason in (file_move.R_FAILED, file_move.R_IN_USE, file_move.R_CHANGED, file_move.R_ERROR):
            w.move_override = mk(reason)
            s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
            check(f"move refused ({reason[:40]}...): FAILED logged, the fixed reason spoken",
                  rows(w, "trash_file")[-1] == ("trash_file:docs", "SENSITIVE", "FAILED") and s.spoken[-1] == F(reason), s.spoken[-1:])
        w.move_override = mk(file_move.R_EXISTS)
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("collision reported by Windows at action time: the trash-specific fixed text", s.spoken[-1] == F(main.TRASH_EXISTS))

        def boom(op):
            raise RuntimeError("C:\\secret\\path\\a.txt exploded")
        w.move_override = boom
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("an unexpected exception: FAILED, no exception text (or path) in the log or the reply",
              rows(w, "trash_file")[-1][2] == "FAILED" and "exploded" not in log_text(w) and "secret" not in " ".join(s.spoken), s.spoken[-1:])

        def interrupt(op):
            raise KeyboardInterrupt
        w.move_override = interrupt
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("Ctrl+C during the move: interrupted, PENDING kept unresolved, never retried",
              rows(w, "trash_file")[-1] == ("trash_file:docs", "SENSITIVE", "PENDING") and "interrupted" in s.spoken[-1].lower(), s.spoken[-1:])
        w.move_override = None
        n_calls = len(w.move_calls)
        with mock.patch.object(real_action_log.ActionLog, "begin_sensitive", lambda self, aid: (False, "log failed", None)):
            s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        check("the approval cannot be logged: the move never runs, nothing moved, fixed text",
              os.path.exists(w.p("Documents", "Work", "a.txt")) and len(w.move_calls) == n_calls
              and s.spoken[-1] == F("The sensitive action was not run because its approval could not be logged."), (len(w.move_calls), n_calls, s.spoken[-1:]))

        class BrokenOps(MoveOps):
            def open_dir(self, path):
                raise OSError("native layer unavailable")
        real_ops = MoveOps
        try:
            globals()["MoveOps"] = BrokenOps
            s = run_session(w, ["trash docs\\Work\\a.txt", "yes"])
        finally:
            globals()["MoveOps"] = real_ops
        check("native layer failing at the first handle: nothing moved, FAILED, fixed text",
              os.path.exists(w.p("Documents", "Work", "a.txt")) and rows(w, "trash_file")[-1][2] == "FAILED" and s.spoken[-1] in (F(file_move.R_CHANGED), F(file_move.R_FAILED)), s.spoken[-1:])
    finally:
        w.close()


def test_privacy_and_audit():
    section("L. privacy: no names or paths in the action log, fixed audit texts, nothing to Gemini (also in Urdu speech mode)")
    w = World()
    try:
        run_session(w, add_docs(w))
        Path(w.t("dup.txt")).write_bytes(b"O")
        Path(w.p("Documents", "Work", "dup.txt")).write_bytes(b"N")
        Path(w.p("Documents", "Work", "report_private.txt")).write_bytes(b"P")
        s = run_session(w, ["trash docs\\Work\\report_private.txt", "yes", "trash docs\\Work\\dup.txt", "trash docs\\..\\x.txt",
                            "trash docs\\Work\\nothere.txt", "trash docs\\Work\\keep.txt", "no", "delete docs\\Work\\keep.txt", "cancel"])
        text = log_text(w)
        check("the action log file contains no file name, subfolder, folder path or the trash folder name",
              not any(x in text for x in ("report_private", "dup.txt", "keep", "nothere", "Work", "SAMMI_Trash", "outside", w.home, w.home.replace("\\", "\\\\"))), text[-400:])
        errs = [e.get("error", "") for e in entries(w) if e["action_id"].startswith("trash_file")]
        check("every audit 'error' value is exactly one of SAMMI's fixed texts (or empty)", all(e in fixed_texts() for e in errs), [e for e in errs if e not in fixed_texts()])
        check("audit ids hold only the folder name", {e["action_id"] for e in entries(w) if e["action_id"].startswith("trash")} == {"trash_file:docs"})
        check("nothing spoken names a file, folder or path; Gemini never asked or used", not leaks(s) and s.brain.reply_calls == [] and s.brain.transcribe_calls == 0, leaks(s))
        s = run_session(w, ["trash docs\\Work\\a.txt", "yes"], speech="ur")
        check("Urdu speech mode: only the fixed done text goes to Gemini for speech; no name or path",
              s.brain.speech_calls == [main.TRASH_DONE] and not leaks(s), s.brain.speech_calls)
        s = run_session(w, ["trash docs\\Work\\nothere_secret.txt"], speech="ur")
        check("Urdu speech mode refusal: only the fixed reason, no name", s.brain.speech_calls == [file_move.R_MISSING], s.brain.speech_calls)
        check("all trash texts are free of backslashes, folder names and file names",
              all("\\" not in t and "docs" not in t for t in (main.TRASH_HELP, main.TRASH_MISSING, main.TRASH_EXISTS, main.TRASH_ALREADY, main.TRASH_DONE)))
    finally:
        w.close()


def test_restore_and_no_delete():
    section("M. restore with the existing M6.3 move; no permanent deletion exists anywhere in the feature")
    w = World()
    try:
        s = run_session(w, add_docs(w) + ["trash docs\\Work\\a.txt", "yes", "move docs\\SAMMI_Trash\\a.txt to docs\\Work", "yes"])
        check("restore = M6.3 'move <folder>\\SAMMI_Trash\\<file> to <folder>\\<place>' (its own SENSITIVE question): file back, same bytes",
              Path(w.p("Documents", "Work", "a.txt")).read_bytes() == b"AAA" and not os.path.exists(w.t("a.txt")) and len(asked(s)) == 2
              and rows(w, "move_file")[-1] == ("move_file:docs", "SENSITIVE", "SUCCESS"))
        import ast
        import textwrap
        calls = []
        for f in (main.handle_trash, main.parse_trash_command, main.is_trash_request, main._trash_folder_missing):
            for node in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(f)))):
                if isinstance(node, ast.Call):
                    calls.append(ast.unparse(node.func))
        # M9 (2026-11-17): "_out" is print() routed through the interaction layer; the two checks right after this
        # one prove it is output-only (it may call nothing but interaction.show, which calls nothing but ui.show).
        allowed = {"permissions.make_action_id", "execute_with_permission", "permission_store.folders", "deny", "src_rel.split",
                   "TRASH_FOLDER.casefold", "file_move.check_move", "_trash_folder_missing", "print", "_out", "time.strftime", "time.localtime",
                   "os.path.normcase", "file_move.move", "file_move.spoken_result", "os.path.lexists", "os.path.join", "move_lead_word",
                   "rest.strip", "rest.count", "rest.partition", "alias.lower", "permissions.valid_folder_alias", "len",
                   "rest[0].isspace", "src_rel.split('\\\\', 1)[0].casefold"}
        check("the trash code calls ONLY known safe functions: no delete, write, rename-by-path, shell, native or Gemini call",
              set(calls) <= allowed, sorted(set(calls) - allowed))
        if hasattr(main, "_out"):  # M9: the output helper is output-only (no disk, shell, permission or audit call)
            import interaction
            out_calls = {ast.unparse(n.func) for n in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(main._out)))) if isinstance(n, ast.Call)}
            show_calls = {ast.unparse(n.func) for n in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(interaction.show)))) if isinstance(n, ast.Call)}
            check("M9: _out (used by the trash code instead of print) calls ONLY interaction.show", out_calls == {"interaction.show"}, out_calls)
            check("M9: interaction.show calls ONLY the interface's show (+ get_ui)", show_calls == {"get_ui().show", "get_ui"}, show_calls)
        check("the trash code changes the disk only through ONE file_move.move call (after ONE file_move.check_move); lexists only picks a message",
              calls.count("file_move.move") == 1 and calls.count("file_move.check_move") == 1 and calls.count("os.path.lexists") == 1, calls)
        check("file_move's native allow-list is unchanged (no delete function)",
              dict(file_move.ALLOWED_API) == {"ntdll": frozenset({"NtCreateFile", "NtSetInformationFile"}),
                                              "kernel32": frozenset({"GetFinalPathNameByHandleW", "GetFileInformationByHandle", "GetFileInformationByHandleEx"})})
        check("file_move never overwrites (REPLACE_IF_EXISTS is 0)", file_move.REPLACE_IF_EXISTS == 0)
        digest = hashlib.sha256(Path(file_move.__file__).read_bytes()).hexdigest().upper()
        check("file_move.py is byte-identical to the accepted M6.3 version", digest == ACCEPTED_FILE_MOVE_SHA256, digest)
    finally:
        w.close()


def test_existing_commands_unchanged():
    section("N. existing M6.2 / M6.3 commands are unchanged next to the new route")
    w = World()
    try:
        s = run_session(w, add_docs(w) + ["rename docs\\Work\\keep.txt to kept.txt", "yes", "move docs\\Work\\kept.txt to docs\\Work\\Deep", "yes",
                                          "create file new.txt in docs\\Work", "yes", "move the meeting to Friday"])
        check("rename, move and create still work with their own questions and audit ids",
              os.path.exists(w.p("Documents", "Work", "Deep", "kept.txt")) and len(asked(s)) == 3
              and [r[0] for r in rows(w) if r[2] == "SUCCESS" and r[0] != "folder_access:docs"][:3] == ["rename_file:docs", "move_file:docs", "create_file:docs"],
              rows(w))
        check("the M6.3 fail-closed help still answers 'move the meeting to Friday'", s.spoken[-1] == F(main.MOVE_HELP))
    finally:
        w.close()


if __name__ == "__main__":
    for t in (test_permission_level, test_routing, test_parsing, test_normal_flow, test_confirmation, test_stale_confirmation,
              test_refusals, test_trash_folder_rules, test_mic_command_refused, test_authorization_in_run, test_outcomes,
              test_privacy_and_audit, test_restore_and_no_delete, test_existing_commands_unchanged):
        try:
            t()
        except Exception as e:  # noqa: BLE001  a crashing section is a failure, never a pass
            failed += 1
            print(f"  FAIL  {t.__name__} crashed: {type(e).__name__}: {e}")
    print(f"\n{passed} passed, {failed} failed")
    print("All %d main/file-trash integration tests passed." % passed if failed == 0 else "SOME TESTS FAILED")
    sys.exit(1 if failed else 0)
