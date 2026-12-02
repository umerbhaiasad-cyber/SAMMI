"""
test_file_create.py -- tests for file_create.py (Milestone 6.2 Phase A: create a folder or an empty .txt file).

Run:  python test_file_create.py
Everything happens in fresh temporary folders under %TEMP% that this test creates and removes again; a fake "home"
stands in for C:\\Users\\Umer. No project file, backup, SAMMI data or real user folder is touched; no network, no
Gemini. Real junctions are created inside the temporary folder.
"""

import ast
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

import file_create as fc
import file_manager as fm

passed = failed = 0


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


def snapshot(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for n in dirnames + filenames:
            p = os.path.join(dirpath, n)
            st = os.lstat(p)
            data = b""
            if stat.S_ISREG(st.st_mode):
                with open(p, "rb") as f:
                    data = f.read()
            out.append((p, st.st_size, st.st_mtime_ns, data))
    return sorted(out)


class Tree:
    def __init__(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sammi_fc_test_"))
        self.home = os.path.join(self.tmp, "home")
        self.outside = os.path.join(self.tmp, "outside")
        for d in ("Documents\\Work", "Documents\\SAMMI\\_testing", "Downloads\\SAMMI_Vosk_POC", "AppData\\Local", "Desktop"):
            os.makedirs(os.path.join(self.home, d))
        os.makedirs(self.outside)
        Path(self.home, "Documents", "existing.txt").write_bytes(b"keep me")
        Path(self.home, "Documents", "Work", "plan.txt").write_bytes(b"plan")
        self.links = []
        self.env = {}
        self.project = os.path.join(self.tmp, "project_x")

    def p(self, *parts):
        return os.path.join(self.home, *parts)

    def junction(self, link, target):
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        self.links.append(link)

    def create(self, kind, root, parent, name, **k):
        k.setdefault("ops", PathOps())
        return fc.create(kind, root, parent, name, self.home, self.env, self.project, **k)

    def plan(self, kind, root, parent, name, **k):
        return fc.check_create(kind, root, parent, name, self.home, self.env, self.project, **k)

    def close(self):
        for link in reversed(self.links):
            try:
                os.rmdir(link)
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)


class PathOps:
    """Stands in for the native layer in offline tests (the offline runner blocks native calls on purpose).
    It behaves like the real one where the decision logic depends on it: opening a folder never follows a link (lstat),
    the 'real location' is the resolved path, creating refuses an existing name (any case) and refuses when the
    locked folder has become a reparse point. The real native behaviour is proven separately (TOCTOU live check)."""

    def __init__(self):
        self.opened, self.closed, self.children = [], [], []

    def open_dir(self, path):
        st = os.lstat(path)  # raises FileNotFoundError like CreateFile would
        token = ("dir", path, len(self.opened))
        self.opened.append(token)
        return token

    def info(self, handle):
        st = os.lstat(handle[1])
        return fc.HandleInfo(getattr(st, "st_file_attributes", 0), st.st_size)

    def final_path(self, handle):
        return "\\\\?\\" + os.path.realpath(handle[1])

    def create_child(self, lock, name, folder):
        self.children.append((lock, name, folder))
        if os.lstat(lock[1]).st_file_attributes & fm.FILE_ATTRIBUTE_REPARSE_POINT:
            return fc.STATUS_REPARSE_POINT_ENCOUNTERED, None
        target = os.path.join(lock[1], name)
        if os.path.lexists(target):
            return fc.STATUS_OBJECT_NAME_COLLISION, None
        if folder:
            os.mkdir(target)
        else:
            os.close(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL))
        token = ("child", target, len(self.opened))
        self.opened.append(token)
        return fc.STATUS_SUCCESS, token

    def close(self, handle):
        self.closed.append(handle)


class FakeOps(PathOps):
    """PathOps with one behaviour replaced (for failure branches)."""

    def __init__(self, **over):
        super().__init__()
        self.over = over

    def open_dir(self, path):
        if "open_dir" in self.over:
            return self.over["open_dir"](path)
        return super().open_dir(path)

    def info(self, handle):
        if "info" in self.over and handle[0] in self.over.get("info_for", ("dir", "child")):
            return self.over["info"](handle)
        return super().info(handle)

    def final_path(self, handle):
        if "final_path" in self.over and handle[0] in self.over.get("final_for", ("dir", "child")):
            return self.over["final_path"](handle)
        return super().final_path(handle)

    def create_child(self, lock, name, folder):
        if "create_child" in self.over:
            self.children.append((lock, name, folder))
            return self.over["create_child"](lock, name, folder)
        return super().create_child(lock, name, folder)


# ---- tests --------------------------------------------------------------------------------------
def test_module_shape():
    section("A. module shape: creates only (FILE_CREATE relative to a locked handle); never overwrites, renames, moves or deletes")
    tree = ast.parse(Path(fc.__file__).read_text(encoding="utf-8"))
    top, inner = set(), {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            top |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top.add((node.module or "").split(".")[0])
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for node in ast.walk(fn):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        inner.setdefault(a.name, set()).add(fn.name)
    check("module-level imports are only os, stat, collections, types and file_manager", top == {"os", "stat", "collections", "types", "file_manager"}, str(top))
    check("ctypes and _winapi are imported only inside the native layer functions",
          inner.get("ctypes") == {"_ctypes"} and inner.get("_winapi") == {"open_dir", "close"} and set(inner) == {"ctypes", "_winapi"}, str(inner))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    forbidden = {"remove", "unlink", "rmdir", "removedirs", "rmtree", "rename", "renames", "replace", "move", "copy", "copyfile",
                 "write", "write_text", "write_bytes", "writelines", "truncate", "O_TRUNC", "O_APPEND", "O_CREAT", "O_EXCL", "chmod",
                 "utime", "symlink", "link", "startfile", "system", "Popen", "makedirs", "mkdir", "send2trash", "fdopen",
                 "FILE_SUPERSEDE", "FILE_OVERWRITE", "FILE_OVERWRITE_IF", "FILE_OPEN_IF", "DeleteFileW", "MoveFileExW",
                 "SetFileAttributesW", "DeviceIoControl", "NtSetInformationFile", "WriteFile"}
    check("no path-based create (os.mkdir / os.open), no delete / rename / move / write / overwrite / attribute call is named",
          not names & forbidden, str(names & forbidden))
    builtin_open = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open"]
    check("the built-in open() is never called (no existing file is ever opened)", builtin_open == [])
    check("the only create disposition is FILE_CREATE (2: fail if it exists)", fc.FILE_CREATE == 2 and "FILE_CREATE" in names)
    check("ALLOWED_API is exactly NtCreateFile, GetFinalPathNameByHandleW, GetFileInformationByHandle",
          {k: set(v) for k, v in fc.ALLOWED_API.items()} == {"ntdll": {"NtCreateFile"}, "kernel32": {"GetFinalPathNameByHandleW", "GetFileInformationByHandle"}})

    def change():
        fc.ALLOWED_API["ntdll"] = frozenset({"NtDeleteFile"})
    try:
        change()
        frozen = False
    except TypeError:
        frozen = True
    check("ALLOWED_API cannot be changed at run time", frozen)
    for dll, name in (("kernel32", "DeleteFileW"), ("kernel32", "MoveFileExW"), ("kernel32", "SetFileAttributesW"), ("kernel32", "DeviceIoControl"),
                      ("ntdll", "NtSetInformationFile"), ("ntdll", "NtDeleteFile"), ("kernel32", "CreateFileW"), ("ntdll", "NtCreateFile_x")):
        try:
            fc.check_api(dll, name)
            refused = False
        except fc.ApiNotAllowed:
            refused = True
        check(f"{dll}.{name} refused before ctypes is touched", refused)
    check("Windows constants match Microsoft's headers",
          (fc.FILE_LIST_DIRECTORY, fc.FILE_TRAVERSE, fc.FILE_READ_ATTRIBUTES, fc.SYNCHRONIZE, fc.FILE_SHARE_READ, fc.OPEN_EXISTING,
           fc.FILE_FLAG_BACKUP_SEMANTICS, fc.FILE_FLAG_OPEN_REPARSE_POINT, fc.FILE_DIRECTORY_FILE, fc.FILE_SYNCHRONOUS_IO_NONALERT,
           fc.FILE_NON_DIRECTORY_FILE, fc.FILE_OPEN_REPARSE_POINT, fc.OBJ_CASE_INSENSITIVE, fc.STATUS_OBJECT_NAME_COLLISION,
           fc.STATUS_REPARSE_POINT_ENCOUNTERED, fc.ERROR_SHARING_VIOLATION)
          == (0x1, 0x20, 0x80, 0x100000, 0x1, 3, 0x02000000, 0x00200000, 0x1, 0x20, 0x40, 0x00200000, 0x40, 0xC0000035, 0xC0000280, 32))
    check("the parent lock is share-READ only (no FILE_SHARE_WRITE / FILE_SHARE_DELETE) with list-directory access",
          fc.FILE_SHARE_READ == 1 and fc.PARENT_LOCK_ACCESS & fc.FILE_LIST_DIRECTORY)
    check("no brain / tools / permissions / main / network / process import",
          not (top | set(inner)) & {"brain", "tools", "permissions", "main", "socket", "subprocess", "shutil", "google"})
    fm_src = Path(fm.__file__).read_text(encoding="utf-8")
    check("file_manager.py (M6.1) still has no create/write call: creation lives only in file_create.py",
          "mkdir(" not in fm_src and "os.open(" not in fm_src and "NtCreateFile" not in fm_src)


def test_create_folder_and_file():
    section("B. creating a folder and an empty .txt file")
    t = Tree()
    try:
        docs = t.p("Documents")
        before = snapshot(t.tmp)
        r = t.create("folder", docs, "", "Invoices")
        check("a new folder is created in the authorized folder", r.ok and r.verified and os.path.isdir(t.p("Documents", "Invoices")), str(r))
        check("result gives the relative place and the real full path", r.relative == "Invoices" and r.path == t.p("Documents", "Invoices"))
        check("the new folder is empty", os.listdir(t.p("Documents", "Invoices")) == [])
        r = t.create("file", docs, "Work", "notes 2026.txt")
        path = t.p("Documents", "Work", "notes 2026.txt")
        check("a new empty .txt file is created in a subfolder", r.ok and r.verified and os.path.isfile(path) and os.path.getsize(path) == 0, str(r))
        check("relative place uses the subfolder", r.relative == "Work\\notes 2026.txt")
        r = t.create("file", docs, "", "\u0631\u067e\u0648\u0631\u0679.TXT")
        check("Unicode (Urdu) name and upper-case .TXT are accepted", r.ok and os.path.getsize(t.p("Documents", "\u0631\u067e\u0648\u0631\u0679.TXT")) == 0)
        r = t.create("folder", docs, "Invoices", "2026 Q1")
        check("a folder inside the folder created before", r.ok and os.path.isdir(t.p("Documents", "Invoices", "2026 Q1")))
        after = snapshot(t.tmp)
        old = {x[0]: x for x in before}
        new = {x[0]: x for x in after}
        check("every item that existed before is unchanged (size, time, content)",
              all(new.get(p) == x for p, x in old.items() if os.path.isfile(p)) and set(old) <= set(new))
        check("exactly the 4 new items were added",
              sorted(set(x[0] for x in after) - set(old)) == sorted([t.p("Documents", "Invoices"), t.p("Documents", "Invoices", "2026 Q1"),
                                                                   t.p("Documents", "Work", "notes 2026.txt"), t.p("Documents", "\u0631\u067e\u0648\u0631\u0679.TXT")]))
        plan = t.plan("file", docs, "Work", "todo.txt")
        check("check_create() checks everything and creates nothing", plan.ok and plan.relative == "Work\\todo.txt" and not os.path.exists(t.p("Documents", "Work", "todo.txt")))
    finally:
        t.close()


def test_never_overwrite():
    section("C. never overwrite: anything with that name already there -> nothing changes")
    t = Tree()
    try:
        docs = t.p("Documents")
        os.makedirs(t.p("Documents", "Reports"))
        before = snapshot(t.tmp)
        cases = [("file", "", "existing.txt", "file over an existing file"), ("file", "", "EXISTING.TXT", "file over an existing file (other letter case)"),
                 ("folder", "", "existing.txt", "folder over an existing file"), ("folder", "", "Reports", "folder over an existing folder"),
                 ("folder", "", "reports", "folder over an existing folder (other letter case)"), ("file", "Work", "plan.txt", "file in a subfolder over an existing file")]
        for kind, parent, name, label in cases:
            r = t.create(kind, docs, parent, name)
            check(f"refused: {label}", not r.ok and r.reason == fc.R_EXISTS, str(r))
        check("check_create() already reports 'exists' (so the confirmation question is never asked for it)",
              t.plan("file", docs, "", "existing.txt").reason == fc.R_EXISTS and t.plan("folder", docs, "", "REPORTS").reason == fc.R_EXISTS)
        check("...and nothing at all changed (the existing file still says 'keep me')",
              snapshot(t.tmp) == before and Path(t.p("Documents", "existing.txt")).read_bytes() == b"keep me")

        racing = FakeOps(create_child=lambda lock, name, folder: (fc.STATUS_OBJECT_NAME_COLLISION, None))
        check("something appearing between the check and the create: NtCreateFile(FILE_CREATE) refuses, reported as exists",
              t.create("folder", docs, "", "Late", ops=racing).reason == fc.R_EXISTS and not os.path.exists(t.p("Documents", "Late")))
        ops = PathOps()
        t.create("file", docs, "", "one.txt", ops=ops)
        check("the native create gets ONE plain name relative to the locked parent (never a path)",
              ops.children == [(("dir", docs, 0), "one.txt", False)], str(ops.children))
    finally:
        t.close()


def test_names():
    section("D. names: Windows-safe; files must be .txt")
    t = Tree()
    try:
        docs = t.p("Documents")
        for name in ["a.b.txt", "My Notes.txt", "x.exe.txt", "caf\u00e9.txt", "n" * 120 + ".txt"]:
            check(f"file name accepted: {name[:30]!r}", t.plan("file", docs, "", name).ok, str(t.plan("file", docs, "", name)))
        for name, why in [("notes", fc.R_EXTENSION), ("notes.md", fc.R_EXTENSION), ("run.exe", fc.R_EXTENSION), ("x.lnk", fc.R_EXTENSION),
                          ("script.bat", fc.R_EXTENSION), ("doc.txt.exe", fc.R_EXTENSION), (".txt", fc.R_EXTENSION), ("..txt", fc.R_EXTENSION),
                          ("a .txt", fc.R_EXTENSION), ("a..txt", fc.R_EXTENSION), ("txt", fc.R_EXTENSION),
                          ("a.txt.", fc.R_NAME), ("a.txt ", fc.R_NAME), ("a.txt:secret", fc.R_NAME), ("con.txt", fc.R_NAME), ("NUL.txt", fc.R_NAME),
                          ("a\u202etxt.exe", fc.R_NAME), ("a\\b.txt", fc.R_NAME), ("a/b.txt", fc.R_NAME), ("..", fc.R_NAME), ("", fc.R_NAME),
                          (None, fc.R_NAME), ("x" * 256 + ".txt", fc.R_NAME)]:
            r = t.plan("file", docs, "", name)
            check(f"file name refused: {name!r:.30} ({why[:25]})", not r.ok and r.reason == why, str(r))
        for name in ["con", "aux", "lpt1", "Folder.", "Folder ", "a*b", "a:b", "..", ""]:
            check(f"folder name refused: {name!r}", t.plan("folder", docs, "", name).reason == fc.R_NAME)
        check("an unknown kind is refused", t.plan("shortcut", docs, "", "x.lnk").reason == fc.R_KIND)
        check("a full path longer than 260 characters is refused",
              t.plan("folder", docs, "", "y" * (fm.MAX_PATH_CHARS - len(docs))).reason == fc.R_LONG)
        check("no refused name created anything", not any(n.endswith(".exe") or n.endswith(".lnk") for n in os.listdir(docs)))
    finally:
        t.close()


def test_places():
    section("E. places: only real, existing, normal folders inside an authorized folder")
    t = Tree()
    try:
        docs = t.p("Documents")
        check("parent with '..' is refused", t.plan("folder", docs, "..\\Desktop", "x").reason == fc.R_PARENT_FORM)
        for parent in ["Work\\..", "C:\\Users", "\\Work", "Work\\", "Work/Sub", "Work:x", ".", "Work\\con"]:
            check(f"parent form refused: {parent!r}", t.plan("folder", docs, parent, "x").reason == fc.R_PARENT_FORM)
        check("a missing parent is refused (no folders are created on the way)",
              t.plan("folder", docs, "Nope\\Deeper", "x").reason == fc.R_PARENT_MISSING and not os.path.exists(t.p("Documents", "Nope")))
        Path(t.p("Documents", "afile")).write_bytes(b"")
        check("a parent that is a file is refused", t.plan("file", docs, "afile", "x.txt").reason == fc.R_PARENT_UNSAFE)
        t.junction(t.p("Documents", "OutLink"), t.outside)
        check("a parent that is a junction (to outside) is refused, nothing created outside",
              t.create("file", docs, "OutLink", "x.txt").reason == fc.R_PARENT_UNSAFE and os.listdir(t.outside) == [])
        t.junction(t.p("Documents", "ProtLink"), t.p("Documents", "SAMMI"))
        check("a parent that is a junction into SAMMI's folder is refused",
              not t.create("folder", docs, "ProtLink", "x").ok and not os.path.exists(t.p("Documents", "SAMMI", "x")))
        t.junction(t.p("DocsLink"), docs)
        check("an authorized folder reached through a junction is refused", t.create("folder", t.p("DocsLink"), "", "x").reason == fc.R_ROOT)
        check("SAMMI's protected folder as the place is refused", t.create("file", docs, "SAMMI", "x.txt").reason == fc.R_PROTECTED)
        check("...also deeper inside it (_testing)", t.create("file", docs, "SAMMI\\_testing", "x.txt").reason == fc.R_PROTECTED)
        os.rename(t.p("Documents", "SAMMI"), t.p("Documents", "SAMMI_moved_for_test"))
        check("creating a folder that WOULD BE SAMMI's protected place is refused",
              t.create("folder", docs, "", "SAMMI").reason == fc.R_PROTECTED and not os.path.exists(t.p("Documents", "SAMMI")))
        os.rename(t.p("Documents", "SAMMI_moved_for_test"), t.p("Documents", "SAMMI"))
        check("Downloads\\SAMMI_* is refused", t.create("file", t.p("Downloads"), "SAMMI_Vosk_POC", "x.txt").reason == fc.R_PROTECTED)
        check("creating Downloads\\SAMMI_new is refused", t.create("folder", t.p("Downloads"), "", "SAMMI_new").reason == fc.R_PROTECTED)
        for root in (t.p("AppData", "Local"), t.outside, t.home, t.p("Documents", "SAMMI"), t.p("Missing")):
            check(f"unauthorized/unsafe root refused: {os.path.relpath(root, t.tmp)}", t.create("folder", root, "", "x").reason == fc.R_ROOT)
        real_lstat = os.lstat

        class FakeStat:
            def __init__(self, mode, attrs):
                self.st_mode, self.st_file_attributes = mode, attrs

        def hidden_work(p):
            st = real_lstat(p)
            if os.path.normcase(p) == os.path.normcase(t.p("Documents", "Work")):
                return FakeStat(st.st_mode, fm.FILE_ATTRIBUTE_HIDDEN)
            return st
        check("a hidden folder on the way is refused (simulated attribute)",
              t.plan("file", docs, "Work", "x.txt", lstat=hidden_work).reason == fc.R_PARENT_UNSAFE)

        def denied(p):
            if os.path.normcase(p) == os.path.normcase(t.p("Documents", "Work")):
                raise PermissionError("denied")
            return real_lstat(p)
        check("a folder on the way that cannot be inspected is refused", t.plan("file", docs, "Work", "x.txt", lstat=denied).reason == fc.R_PARENT_UNSAFE)
    finally:
        t.close()


def test_failures():
    section("F. failures are reported honestly and never raise")
    t = Tree()
    try:
        docs = t.p("Documents")

        denied = FakeOps(create_child=lambda lock, name, folder: (0xC0000022, None))  # STATUS_ACCESS_DENIED
        check("Windows refusing the folder: reported, nothing created",
              t.create("folder", docs, "", "Blocked", ops=denied).reason == fc.R_FAILED and not os.path.exists(t.p("Documents", "Blocked")))
        check("Windows refusing the file: reported", t.create("file", docs, "", "blocked.txt", ops=FakeOps(create_child=lambda *a: (0xC0000022, None))).reason == fc.R_FAILED)
        moved = FakeOps(final_path=lambda h: "\\\\?\\" + os.path.join(t.outside, "Moved"), final_for=("child",))
        r = t.create("folder", docs, "", "Moved", ops=moved)
        check("created but its real location does not match: honestly reported, not deleted",
              not r.ok and r.reason == fc.R_VERIFY and os.path.isdir(t.p("Documents", "Moved")) and "did not delete" in r.reason)
        wrong = FakeOps(info=lambda h: fc.HandleInfo(fc.FILE_ATTRIBUTE_DIRECTORY, 0), info_for=("child",))
        check("a 'file' that turns out to be a folder: not verified", t.create("file", docs, "", "odd.txt", ops=wrong).reason == fc.R_VERIFY)
        big = FakeOps(info=lambda h: fc.HandleInfo(0x20, 5), info_for=("child",))
        check("a new file that is not 0 bytes: not verified", t.create("file", docs, "", "big.txt", ops=big).reason == fc.R_VERIFY)

        def boom(*a, **k):
            raise RuntimeError("unexpected")
        check("an unexpected error while checking: refused (fail closed)", t.create("folder", docs, "", "X", validate=boom).reason == fc.R_ERROR)
        check("an unexpected error while creating: refused", t.create("folder", docs, "", "Y", ops=FakeOps(create_child=boom)).reason == fc.R_FAILED)
        check("native layer unavailable (e.g. no ctypes): refused, nothing created",
              t.create("folder", docs, "", "Z", ops=FakeOps(open_dir=boom)).reason == fc.R_FAILED and not os.path.exists(t.p("Documents", "Z")))
    finally:
        t.close()


def test_spoken():
    section("G. spoken text never contains a name or path")
    t = Tree()
    try:
        docs = t.p("Documents")
        results = [t.create("folder", docs, "", "Secret Project"), t.create("file", docs, "Work", "salary 2026.txt"),
                   t.create("file", docs, "", "existing.txt"), t.create("folder", docs, "SAMMI", "x"), t.create("file", docs, "", "bad.exe")]
        texts = [fc.spoken_result(r) for r in results]
        check("success texts", texts[:2] == ["I created the folder.", "I created the empty text file."], str(texts))
        check("no name, folder or path in any spoken text",
              not any(x in s for s in texts for x in ("Secret", "salary", "existing", "Work", "Documents", "SAMMI_", "\\", ".exe")), str(texts))
        check("every refusal reason is a fixed text", all(s in {fc.R_EXISTS, fc.R_PROTECTED, fc.R_EXTENSION} for s in texts[2:]), str(texts[2:]))
        check("spoken_result(None) is safe", fc.spoken_result(None) == fc.R_ERROR)
    finally:
        t.close()


def test_toctou():
    section("H. TOCTOU regression: a folder swapped or changed between the final check and the create")
    t = Tree()
    try:
        docs = t.p("Documents")
        work = t.p("Documents", "Work")

        class SwapParent(PathOps):  # the attacker strikes exactly between check_create() and the lock
            def open_dir(self, path):
                if os.path.normcase(path) == os.path.normcase(work) and not os.path.exists(work + "_real"):
                    os.rename(work, work + "_real")
                    t.junction(work, t.outside)
                return super().open_dir(path)
        for kind, name in (("folder", "NewFolder"), ("file", "new.txt")):
            ops = SwapParent()
            r = t.create(kind, docs, "Work", name, ops=ops)
            check(f"parent replaced by a junction to outside ({kind}): refused as changed", not r.ok and r.reason == fc.R_CHANGED, str(r))
            check(f"...NOTHING created outside, nothing in the real folder, no native create attempted ({kind})",
                  os.listdir(t.outside) == [] and os.listdir(work + "_real") == ["plan.txt"] and ops.children == [])
            check(f"...the lock handle was closed ({kind})", ops.opened and set(ops.opened) == set(ops.closed))
            os.rmdir(work)
            t.links.remove(work)
            os.rename(work + "_real", work)

        os.makedirs(os.path.join(t.outside, "Sub"))
        sub_parent = t.p("Documents", "Work", "Sub")
        os.makedirs(sub_parent)

        class SwapAncestor(PathOps):  # an ANCESTOR becomes a junction to an outside copy holding a REAL "Sub" folder
            def open_dir(self, path):
                if not os.path.exists(work + "_real"):
                    os.rename(work, work + "_real")
                    t.junction(work, t.outside)
                return super().open_dir(path)
        ops = SwapAncestor()
        r = t.create("folder", docs, "Work\\Sub", "Deep", ops=ops)
        check("ancestor replaced by a junction (the parent opened is a REAL folder, but outside): refused as changed",
              not r.ok and r.reason == fc.R_CHANGED, str(r))
        check("...NOTHING created in the outside copy, no native create attempted", os.listdir(os.path.join(t.outside, "Sub")) == [] and ops.children == [])
        os.rmdir(work)
        t.links.remove(work)
        os.rename(work + "_real", work)

        converted = FakeOps(create_child=lambda lock, name, folder: (fc.STATUS_REPARSE_POINT_ENCOUNTERED, None))
        r = t.create("folder", docs, "Work", "AfterLock", ops=converted)
        check("the locked, empty parent turned into a junction in place (STATUS_REPARSE_POINT_ENCOUNTERED): refused, nothing created",
              not r.ok and r.reason == fc.R_CHANGED and not os.path.exists(t.p("Documents", "Work", "AfterLock")) and os.listdir(t.outside) == ["Sub"])
        check("...lock handle closed", set(converted.opened) == set(converted.closed))

        def sharing(path):
            e = OSError("in use")
            e.winerror = 32
            raise e
        check("the parent is open elsewhere for writing/deleting (sharing violation): refused as in use, nothing created",
              t.create("folder", docs, "Work", "Busy", ops=FakeOps(open_dir=sharing)).reason == fc.R_IN_USE and not os.path.exists(t.p("Documents", "Work", "Busy")))

        def gone(path):
            raise FileNotFoundError(path)
        check("the parent vanished before the lock: refused as changed", t.create("folder", docs, "Work", "Gone", ops=FakeOps(open_dir=gone)).reason == fc.R_CHANGED)
        for label, attrs in (("a reparse point", fc.FILE_ATTRIBUTE_DIRECTORY | fm.FILE_ATTRIBUTE_REPARSE_POINT),
                             ("hidden", fc.FILE_ATTRIBUTE_DIRECTORY | fm.FILE_ATTRIBUTE_HIDDEN),
                             ("a cloud placeholder", fc.FILE_ATTRIBUTE_DIRECTORY | fm.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS),
                             ("not a folder", 0x20)):
            ops = FakeOps(info=lambda h, a=attrs: fc.HandleInfo(a, 0), info_for=("dir",))
            check(f"the locked object is {label}: refused as changed, no native create", t.create("folder", docs, "Work", "Q", ops=ops).reason == fc.R_CHANGED and ops.children == [])
        for label, fp in (("a network (UNC) path", "\\\\?\\UNC\\server\\share\\Work"), ("not a \\\\?\\ path", work), ("another folder", "\\\\?\\" + t.outside)):
            ops = FakeOps(final_path=lambda h, fp=fp: fp, final_for=("dir",))
            check(f"the locked folder's real location is {label}: refused as changed", t.create("folder", docs, "Work", "Q", ops=ops).reason == fc.R_CHANGED and ops.children == [])
        ops = FakeOps(create_child=lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
        t.create("folder", docs, "Work", "Leak", ops=ops)
        check("handles are closed even when the native create raises", set(ops.opened) == set(ops.closed) and ops.opened)
        ops = PathOps()
        r = t.create("file", docs, "Work", "fine.txt", ops=ops)
        check("normal create: lock + child handle both closed afterwards", r.ok and set(ops.opened) == set(ops.closed) and len(ops.opened) == 2)
        check("_WinOps.create_child refuses anything but ONE plain name (no path can reach NtCreateFile)",
              all(_raises(lambda n=n: fc._WinOps().create_child(0, n, True)) for n in ("a\\b", "..\\x", "C:\\x", "a/b", "", "x" * 256)))
    finally:
        t.close()


def _raises(fn):
    try:
        fn()
    except ValueError:
        return True
    except Exception:  # noqa: BLE001
        return False
    return False


def test_native_arguments():
    section("I. the real native layer passes the documented arguments (calls replaced by recorders, no native call made)")
    from unittest import mock
    calls = []
    ops = fc._WinOps()

    def recorder(name):
        def call(*args):
            calls.append((name, args))
            return 0
        return call
    ops._fn = lambda dll, name: (fc.check_api(dll, name), recorder(name))[1]
    status, child = ops.create_child(1234, "Report 2026", True)
    name, args = calls[-1]
    oa = args[2]._obj
    check("NtCreateFile: disposition FILE_CREATE, ONE name relative to the lock handle, FILE_OPEN_REPARSE_POINT, directory",
          name == "NtCreateFile" and args[7] == fc.FILE_CREATE and oa.RootDirectory == 1234 and oa.ObjectName.contents.Buffer == "Report 2026"
          and args[8] & fc.FILE_OPEN_REPARSE_POINT and args[8] & fc.FILE_DIRECTORY_FILE and not args[8] & fc.FILE_NON_DIRECTORY_FILE
          and oa.Attributes == fc.OBJ_CASE_INSENSITIVE and args[1] == fc.CHILD_ACCESS and status == 0, str(args[7:9]))
    ops.create_child(1234, "new.txt", False)
    args = calls[-1][1]
    check("...for a file: FILE_NON_DIRECTORY_FILE, still FILE_CREATE, no write access requested",
          args[7] == fc.FILE_CREATE and args[8] & fc.FILE_NON_DIRECTORY_FILE and not args[8] & fc.FILE_DIRECTORY_FILE and not args[1] & 0x40000006)
    seen = []
    with mock.patch("_winapi.CreateFile", side_effect=lambda *a: seen.append(a) or 99):
        h = ops.open_dir(r"C:\Users\Umer\Documents\Work")
    check("the parent lock: CreateFile(path, list|traverse|read-attributes|synchronize, share READ only, OPEN_EXISTING, backup|open-reparse-point)",
          h == 99 and seen[0][1:6] == (fc.PARENT_LOCK_ACCESS, fc.FILE_SHARE_READ, 0, fc.OPEN_EXISTING,
                                       fc.FILE_FLAG_BACKUP_SEMANTICS | fc.FILE_FLAG_OPEN_REPARSE_POINT), str(seen))
    check("_plain() accepts only \\\\?\\<drive>:\\ paths", fc._plain("\\\\?\\C:\\Users\\x") == "C:\\Users\\x" and fc._plain("\\\\?\\UNC\\s\\x") is None
          and fc._plain("C:\\x") is None and fc._plain(None) is None)


def main():
    for t in (test_module_shape, test_create_folder_and_file, test_never_overwrite, test_names, test_places, test_failures, test_spoken,
              test_toctou, test_native_arguments):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        raise SystemExit(1)
    print(f"All {passed} file_create tests passed.")


if __name__ == "__main__":
    sys.exit(main())
