"""
test_file_move.py -- tests for file_move.py (Milestone 6.3 Phase A: rename / move one file inside authorized folders).

Run:  python test_file_move.py
Everything happens in fresh temporary folders under %TEMP% (a fake "home"); real junctions and real hard links are
created there. The native layer (NtCreateFile / NtSetInformationFile, blocked by the offline runner on purpose) is
replaced by a path-based stand-in for the decision logic; the real native behaviour is proven by the separate
real-native proof script. No project file, backup, SAMMI data or real user folder is touched; no network, no Gemini.
"""

import ast
import os
import shutil
import stat
import struct
import sys
import tempfile
from pathlib import Path

import file_manager as fm
import file_move as mv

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


def write(p, data):
    Path(p).write_bytes(data)


def read(p):
    return Path(p).read_bytes()


def snapshot(root):
    out = []
    for d, ds, fs in os.walk(root, followlinks=False):
        for n in ds + fs:
            p = os.path.join(d, n)
            st = os.lstat(p)
            out.append((p, st.st_size, st.st_mtime_ns, read(p) if stat.S_ISREG(st.st_mode) else b""))
    return sorted(out)


class PathOps:
    """Path-based stand-in for file_move's native layer. Behaves like the real one where the decision logic depends on
    it: a lock never follows a link (lstat), the 'real location' is the resolved path, the file is opened relative to
    the locked folder, a rename refuses an existing target that is a different file, and a locked folder that has
    become a reparse point makes opening / renaming fail like STATUS_REPARSE_POINT_NOT_RESOLVED (0xC0000280).
    B1b-a: lower folders are opened relative to the parent token (open_child_dir); volume / file_id are os.stat's
    st_dev / st_ino, which equal FILE_ID_INFO on this laptop (B1b-m N0)."""

    def __init__(self):
        self.opened, self.closed, self.renames = [], [], []
        self.dir_paths, self.child_opens = [], []

    def _tok(self, kind, path):
        t = {"kind": kind, "path": path, "n": len(self.opened)}
        self.opened.append(t["n"])
        return t

    def open_dir(self, path):
        os.lstat(path)
        self.dir_paths.append(path)
        return self._tok("dir", path)

    def open_child_dir(self, lock, name):
        if "\\" in name or "/" in name or not name:
            raise ValueError("one plain name only")
        if self._reparse(lock["path"]):
            return mv.STATUS_REPARSE_POINT_NOT_RESOLVED, None
        p = os.path.join(lock["path"], name)
        if not os.path.lexists(p):
            return mv.STATUS_OBJECT_NAME_NOT_FOUND, None
        if not stat.S_ISDIR(os.stat(p).st_mode):
            return mv.STATUS_OBJECT_PATH_NOT_FOUND, None
        self.child_opens.append((lock["path"], name))
        return mv.STATUS_SUCCESS, self._tok("dir", p)

    def info(self, h):
        st, lst = os.stat(h["path"]), os.lstat(h["path"])
        return mv.HandleInfo(getattr(lst, "st_file_attributes", 0), st.st_size, st.st_nlink, st.st_dev, st.st_ino, st.st_mtime_ns)

    def final_path(self, h):
        return "\\\\?\\" + os.path.realpath(h["path"])

    def _reparse(self, path):
        return bool(getattr(os.lstat(path), "st_file_attributes", 0) & fm.FILE_ATTRIBUTE_REPARSE_POINT)

    def _open(self, lock, name):
        if self._reparse(lock["path"]):
            return mv.STATUS_REPARSE_POINT_NOT_RESOLVED, None
        p = os.path.join(lock["path"], name)
        if not os.path.lexists(p):
            return mv.STATUS_OBJECT_NAME_NOT_FOUND, None
        if os.path.isdir(p):
            return mv.STATUS_FILE_IS_A_DIRECTORY, None
        return mv.STATUS_SUCCESS, self._tok("file", p)

    def open_file(self, lock, name):
        return self._open(lock, name)

    def open_probe(self, lock, name):
        return self._open(lock, name)

    def rename(self, fh, dst_lock, name):
        self.renames.append((fh["path"], dst_lock["path"], name))
        if self._reparse(dst_lock["path"]):
            return mv.STATUS_REPARSE_POINT_NOT_RESOLVED
        target = os.path.join(dst_lock["path"], name)
        if os.path.lexists(target) and not os.path.samefile(target, fh["path"]):
            return mv.STATUS_OBJECT_NAME_COLLISION
        os.rename(fh["path"], target)  # stand-in only; file_move itself never renames by path
        fh["path"] = target
        return mv.STATUS_SUCCESS

    def close(self, h):
        self.closed.append(h["n"])

    def balanced(self):
        return sorted(self.opened) == sorted(self.closed)


class FakeOps(PathOps):
    def __init__(self, **over):
        super().__init__()
        self.over = over

    def open_dir(self, path):
        return self.over["open_dir"](self, path) if "open_dir" in self.over else super().open_dir(path)

    def open_child_dir(self, lock, name):
        return self.over["open_child_dir"](self, lock, name) if "open_child_dir" in self.over else super().open_child_dir(lock, name)

    def close(self, h):
        super().close(h)
        if "close" in self.over:
            self.over["close"](self, h)

    def info(self, h):
        if "info" in self.over:
            r = self.over["info"](self, h)
            if r is not None:
                return r
        return super().info(h)

    def final_path(self, h):
        if "final_path" in self.over:
            r = self.over["final_path"](self, h)
            if r is not None:
                return r
        return super().final_path(h)

    def open_file(self, lock, name):
        return self.over["open_file"](self, lock, name) if "open_file" in self.over else super().open_file(lock, name)

    def open_probe(self, lock, name):
        return self.over["open_probe"](self, lock, name) if "open_probe" in self.over else super().open_probe(lock, name)

    def rename(self, fh, dst_lock, name):
        return self.over["rename"](self, fh, dst_lock, name) if "rename" in self.over else super().rename(fh, dst_lock, name)


class Tree:
    def __init__(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sammi_fmv_test_"))
        self.home = os.path.join(self.tmp, "home")
        self.outside = os.path.join(self.tmp, "outside")
        for d in ("Documents\\Work", "Documents\\Archive", "Documents\\SAMMI\\_testing", "Desktop\\Inbox", "Downloads\\SAMMI_Vosk_POC", "AppData\\Local"):
            os.makedirs(os.path.join(self.home, d))
        os.makedirs(self.outside)
        write(self.p("Documents", "Work", "a.txt"), b"AAA")
        write(self.p("Documents", "Work", "keep.txt"), b"KEEP")
        write(self.p("Documents", "SAMMI", "secret.txt"), b"SAMMI DATA")
        self.links = []
        self.project = os.path.join(self.tmp, "project_x")

    def p(self, *parts):
        return os.path.join(self.home, *parts)

    def junction(self, link, target):
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        self.links.append(link)

    def plan(self, op, src_root, src_rel, dst_root=None, dst_parent="", new_name=None, **k):
        return mv.check_move(op, src_root, src_rel, dst_root, dst_parent, new_name, self.home, {}, self.project, **k)

    def move(self, op, src_root, src_rel, dst_root=None, dst_parent="", new_name=None, **k):
        """Test helper: unless a test passes them itself, expected / expected_dirs come from a check_move() made right
        before the call (the 'question'). Tests that must omit them call mv.move() directly."""
        k.setdefault("ops", PathOps())
        if "expected" not in k or "expected_dirs" not in k:
            plan = self.plan(op, src_root, src_rel, dst_root, dst_parent, new_name,
                             **{x: k[x] for x in ("lstat", "stat_fn", "validate") if x in k})
            if plan.ok:
                k.setdefault("expected", plan.identity)
                k.setdefault("expected_dirs", plan.dirs)
        return mv.move(op, src_root, src_rel, dst_root, dst_parent, new_name, self.home, {}, self.project, **k)

    def raw_move(self, op, src_root, src_rel, dst_root=None, dst_parent="", new_name=None, **k):
        """mv.move() exactly as given (no helper defaults)."""
        return mv.move(op, src_root, src_rel, dst_root, dst_parent, new_name, self.home, {}, self.project, **k)

    def close(self):
        for link in reversed(self.links):
            try:
                os.rmdir(link)
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)


# ---- tests --------------------------------------------------------------------------------------
def test_module_shape():
    section("A. module shape: rename / move through handles only; no delete, overwrite, copy or path-based rename")
    tree = ast.parse(Path(mv.__file__).read_text(encoding="utf-8"))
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
    check("module-level imports: os, stat, struct, collections, types, file_manager",
          top == {"os", "stat", "struct", "collections", "types", "file_manager"}, str(top))
    check("ctypes and _winapi only inside the native layer", inner.get("ctypes") == {"_ctypes"} and inner.get("_winapi") == {"open_dir", "close"}
          and set(inner) == {"ctypes", "_winapi"}, str(inner))
    path_ops = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                and n.func.value.id in ("os", "shutil") and n.func.attr in ("rename", "renames", "replace", "remove", "unlink", "rmdir",
                                                                              "removedirs", "rmtree", "move", "copy", "copy2", "copyfile", "link",
                                                                              "symlink", "truncate", "mkdir", "makedirs", "open")]
    check("no path-based os/shutil rename, replace, delete, copy, link, create or open call", path_ops == [], str([ast.dump(c.func) for c in path_ops]))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    check("no delete / overwrite / copy / hard-link / write function is named",
          not names & {"MoveFileExW", "MoveFileW", "DeleteFileW", "CopyFileW", "CreateHardLinkW", "SetFileInformationByHandle", "NtDeleteFile",
                       "WriteFile", "FILE_SUPERSEDE", "FILE_OVERWRITE", "FILE_OVERWRITE_IF", "FILE_OPEN_IF", "FILE_CREATE", "MOVEFILE_REPLACE_EXISTING",
                       "MOVEFILE_COPY_ALLOWED", "write", "unlink", "send2trash"}, str(names & {"write", "unlink", "FILE_CREATE"}))
    builtin_open = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open"]
    check("the built-in open() is never called", builtin_open == [])
    check("ReplaceIfExists is the constant 0 (never overwrite); the only disposition is FILE_OPEN (1)",
          mv.REPLACE_IF_EXISTS == 0 and mv.FILE_OPEN == 1 and "REPLACE_IF_EXISTS" in names)
    check("ALLOWED_API is exactly NtCreateFile, NtSetInformationFile, GetFinalPathNameByHandleW, GetFileInformationByHandle, "
          "GetFileInformationByHandleEx (B1b-a: the only addition)",
          {k: set(v) for k, v in mv.ALLOWED_API.items()} == {"ntdll": {"NtCreateFile", "NtSetInformationFile"},
                                                             "kernel32": {"GetFinalPathNameByHandleW", "GetFileInformationByHandle",
                                                                          "GetFileInformationByHandleEx"}})
    try:
        mv.ALLOWED_API["ntdll"] = frozenset({"NtDeleteFile"})
        frozen = False
    except TypeError:
        frozen = True
    check("ALLOWED_API cannot be changed at run time", frozen)
    for dll, name in (("kernel32", "MoveFileExW"), ("kernel32", "DeleteFileW"), ("kernel32", "CopyFileW"), ("kernel32", "CreateHardLinkW"),
                      ("kernel32", "SetFileInformationByHandle"), ("ntdll", "NtDeleteFile"), ("kernel32", "DeviceIoControl"), ("ntdll", "NtCreateFile_x")):
        try:
            mv.check_api(dll, name)
            refused = False
        except mv.ApiNotAllowed:
            refused = True
        check(f"{dll}.{name} refused before ctypes is touched", refused)
    check("Windows constants match Microsoft's headers",
          (mv.DELETE, mv.SYNCHRONIZE, mv.FILE_LIST_DIRECTORY, mv.FILE_TRAVERSE, mv.FILE_READ_ATTRIBUTES, mv.FILE_SHARE_READ, mv.FILE_SHARE_WRITE,
           mv.FILE_FLAG_BACKUP_SEMANTICS, mv.FILE_FLAG_OPEN_REPARSE_POINT, mv.FILE_NON_DIRECTORY_FILE, mv.FILE_OPEN_REPARSE_POINT,
           mv.FILE_RENAME_INFORMATION_CLASS, mv.STATUS_OBJECT_NAME_COLLISION, mv.STATUS_SHARING_VIOLATION, mv.STATUS_REPARSE_POINT_NOT_RESOLVED,
           mv.STATUS_NOT_SAME_DEVICE, mv.STATUS_FILE_IS_A_DIRECTORY)
          == (0x10000, 0x100000, 0x1, 0x20, 0x80, 0x1, 0x2, 0x02000000, 0x00200000, 0x40, 0x00200000, 10, 0xC0000035, 0xC0000043,
              0xC0000280, 0xC00000D4, 0xC00000BA))
    check("B1b-a constants: 0xC0000281 STATUS_DIRECTORY_IS_A_REPARSE_POINT, 0xC0000280 is STATUS_REPARSE_POINT_NOT_RESOLVED "
          "(the old name is gone), FILE_DIRECTORY_FILE 1, FileIdInfo class 18 / 24 bytes",
          mv.STATUS_DIRECTORY_IS_A_REPARSE_POINT == 0xC0000281 and mv.STATUS_REPARSE_POINT_NOT_RESOLVED == 0xC0000280
          and not hasattr(mv, "STATUS_REPARSE_POINT_ENCOUNTERED") and mv.FILE_DIRECTORY_FILE == 1 and mv.FILE_ID_INFO_CLASS == 18
          and mv.FILE_ID_INFO_SIZE == 24)
    check("folder locks share READ|WRITE but never DELETE; the file handle shares READ only",
          mv.FOLDER_LOCK_SHARE == 3 and not mv.FOLDER_LOCK_SHARE & 4 and mv.FILE_SHARE == 1 and mv.FILE_ACCESS & mv.DELETE)
    for f in ("file_create.py", "file_manager.py"):
        check(f"{f} is untouched by M6.3 (no rename call)", "NtSetInformationFile" not in Path(os.path.dirname(mv.__file__), f).read_text(encoding="utf-8"))


def test_rename_and_move():
    section("B. rename and move through the handle layer")
    t = Tree()
    try:
        docs = t.p("Documents")
        before_id = os.stat(t.p("Documents", "Work", "a.txt")).st_ino
        plan = t.plan("rename", docs, "Work\\a.txt", new_name="b.txt")
        check("check_move() checks everything and changes nothing", plan.ok and plan.src_relative == "Work\\a.txt" and plan.dst_relative == "Work\\b.txt"
              and os.path.exists(t.p("Documents", "Work", "a.txt")) and not os.path.exists(t.p("Documents", "Work", "b.txt")))
        ops = PathOps()
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", expected=plan.identity, ops=ops)
        check("rename a.txt -> b.txt: done and verified", r.ok and r.verified and r.dst_relative == "Work\\b.txt", r)
        check("same file (id), same content; the other file untouched",
              os.stat(t.p("Documents", "Work", "b.txt")).st_ino == before_id and read(t.p("Documents", "Work", "b.txt")) == b"AAA"
              and read(t.p("Documents", "Work", "keep.txt")) == b"KEEP" and not os.path.exists(t.p("Documents", "Work", "a.txt")))
        check("all handles closed; exactly one rename through the file handle", ops.balanced() and len(ops.renames) == 1)
        ops = PathOps()
        mplan = t.plan("move", docs, "Work\\b.txt", t.p("Desktop"), "Inbox")
        r = t.move("move", docs, "Work\\b.txt", t.p("Desktop"), "Inbox", ops=ops)
        check("move Documents\\Work\\b.txt -> Desktop\\Inbox: done and verified", r.ok and r.verified and r.dst_relative == "Inbox\\b.txt"
              and read(t.p("Desktop", "Inbox", "b.txt")) == b"AAA" and not os.path.exists(t.p("Documents", "Work", "b.txt")), r)
        check("...one lock per folder from the drive root (B1b-a chain) + the file handle, all closed",
              ops.balanced() and len(ops.opened) == len(mplan.dirs) + 1, f"{len(ops.opened)} vs {len(mplan.dirs) + 1}")
        r = t.move("move", t.p("Desktop"), "Inbox\\b.txt", docs, "")
        check("move into the authorized folder itself (no subfolder)", r.ok and os.path.exists(t.p("Documents", "b.txt")), r)
        write(t.p("Documents", "Work", "report.txt"), b"R")
        rid = os.stat(t.p("Documents", "Work", "report.txt")).st_ino
        r = t.move("rename", docs, "Work\\report.txt", new_name="Report.TXT")
        check("case-only rename report.txt -> Report.TXT: allowed (the target is the very same file)",
              r.ok and "Report.TXT" in os.listdir(t.p("Documents", "Work")) and os.stat(t.p("Documents", "Work", "Report.TXT")).st_ino == rid, r)
        write(t.p("Documents", "Work", "\u0631\u067e\u0648\u0631\u0679.txt"), b"U")
        r = t.move("rename", docs, "Work\\\u0631\u067e\u0648\u0631\u0679.txt", new_name="report 2026.txt")
        check("Unicode (Urdu) name renamed", r.ok and read(t.p("Documents", "Work", "report 2026.txt")) == b"U", r)
    finally:
        t.close()


def test_never_overwrite():
    section("C. never overwrite")
    t = Tree()
    try:
        docs = t.p("Documents")
        write(t.p("Documents", "Archive", "a.txt"), b"ARCHIVE COPY")
        before = snapshot(t.tmp)
        for label, r in (("rename onto an existing name", t.move("rename", docs, "Work\\a.txt", new_name="keep.txt")),
                         ("rename onto an existing name in other case", t.move("rename", docs, "Work\\a.txt", new_name="KEEP.TXT")),
                         ("move onto an existing file", t.move("move", docs, "Work\\a.txt", docs, "Archive"))):
            check(f"refused: {label}", not r.ok and r.reason == mv.R_EXISTS, r)
        check("...nothing changed at all", snapshot(t.tmp) == before)
        racing = FakeOps(rename=lambda self, fh, dl, n: mv.STATUS_OBJECT_NAME_COLLISION)
        r = t.move("rename", docs, "Work\\a.txt", new_name="late.txt", ops=racing)
        check("a name appearing between check and rename: Windows (ReplaceIfExists FALSE) refuses, reported as exists",
              r.reason == mv.R_EXISTS and os.path.exists(t.p("Documents", "Work", "a.txt")) and racing.balanced())
        other_id = os.stat(t.p("Documents", "Work", "keep.txt")).st_ino
        probe = FakeOps(open_probe=lambda self, lock, n: (mv.STATUS_SUCCESS, self._tok("file", os.path.join(lock["path"], "keep.txt"))))
        r = t.move("rename", docs, "Work\\a.txt", new_name="A.TXT", ops=probe)
        check("case-only rename whose target turns out to be a DIFFERENT file (case-sensitive folder): refused as exists",
              r.reason == mv.R_EXISTS and probe.renames == [] and probe.balanced() and other_id != os.stat(t.p("Documents", "Work", "a.txt")).st_ino)
    finally:
        t.close()


def test_names_and_scope():
    section("D. names, extension and scope")
    t = Tree()
    try:
        docs = t.p("Documents")
        for new, why in (("a.exe", mv.R_EXTENSION), ("a", mv.R_EXTENSION), ("a.txt.exe", mv.R_EXTENSION), ("a.md", mv.R_EXTENSION),
                         ("con.txt", mv.R_NAME), ("a.txt.", mv.R_NAME), ("a\\b.txt", mv.R_NAME), ("a:b.txt", mv.R_NAME), ("evil\u202etxt.txt", mv.R_NAME),
                         ("", mv.R_NAME), (None, mv.R_NAME), ("a.txt", mv.R_SAME), ("x" * 256 + ".txt", mv.R_NAME)):
            r = t.plan("rename", docs, "Work\\a.txt", new_name=new)
            check(f"rename to {new!r:.30} refused ({why[:30]})", not r.ok and r.reason == why, r)
        check("a full path over 260 characters is refused", t.plan("rename", docs, "Work\\a.txt", new_name="y" * 240 + ".txt").reason == mv.R_LONG)
        for rel in ("..\\x.txt", "Work\\..\\a.txt", "C:\\a.txt", "\\Work\\a.txt", "Work/a.txt", "Work\\", "", None):
            check(f"source form refused: {rel!r}", t.plan("rename", docs, rel, new_name="z.txt").reason == mv.R_PATH)
        check("move into the same folder is refused", t.plan("move", docs, "Work\\a.txt", docs, "Work").reason == mv.R_SAME_FOLDER)
        check("an unknown operation is refused", t.plan("copy", docs, "Work\\a.txt").reason == mv.R_OP)
        check("move to a destination given with '..' is refused", t.plan("move", docs, "Work\\a.txt", docs, "..\\Desktop").reason == mv.R_PATH)
        check("nothing was changed by any refused request", sorted(os.listdir(t.p("Documents", "Work"))) == ["a.txt", "keep.txt"])
    finally:
        t.close()


def test_places():
    section("E. places: authorized, not protected, real normal folders, a real normal file")
    t = Tree()
    try:
        docs = t.p("Documents")
        check("source inside SAMMI's protected folder is refused (even typed explicitly)",
              t.plan("rename", docs, "SAMMI\\secret.txt", new_name="x.txt").reason == mv.R_PROTECTED)
        check("moving INTO SAMMI's protected folder is refused", t.plan("move", docs, "Work\\a.txt", docs, "SAMMI").reason == mv.R_PROTECTED)
        check("...also deeper (_testing)", t.plan("move", docs, "Work\\a.txt", docs, "SAMMI\\_testing").reason == mv.R_PROTECTED)
        check("moving into Downloads\\SAMMI_* is refused", t.plan("move", docs, "Work\\a.txt", t.p("Downloads"), "SAMMI_Vosk_POC").reason == mv.R_PROTECTED)
        write(t.p("Downloads", "SAMMI_notes.txt"), b"SAMMI FILE")
        check("a protected FILE whose folder is not protected (Downloads\\SAMMI_notes.txt) is refused as a source",
              t.plan("rename", t.p("Downloads"), "SAMMI_notes.txt", new_name="x.txt").reason == mv.R_PROTECTED)
        write(t.p("Documents", "Work", "SAMMI_plan.txt"), b"P")
        check("moving a file INTO a protected name in an unprotected folder (Downloads\\SAMMI_plan.txt) is refused",
              t.plan("move", docs, "Work\\SAMMI_plan.txt", t.p("Downloads"), "").reason == mv.R_PROTECTED)
        for root in (t.p("AppData", "Local"), t.outside, t.home, t.p("Documents", "SAMMI")):
            check(f"unauthorized source root refused: {os.path.relpath(root, t.tmp)}", t.plan("rename", root, "x.txt", new_name="y.txt").reason == mv.R_ROOT)
        check("unauthorized destination root refused", t.plan("move", docs, "Work\\a.txt", t.p("AppData", "Local"), "").reason == mv.R_ROOT)
        check("a missing source is refused", t.plan("rename", docs, "Work\\nope.txt", new_name="x.txt").reason == mv.R_MISSING)
        check("a missing source folder is refused", t.plan("rename", docs, "Nope\\a.txt", new_name="x.txt").reason == mv.R_PLACE_MISSING)
        check("a missing destination folder is refused", t.plan("move", docs, "Work\\a.txt", docs, "Nope").reason == mv.R_PLACE_MISSING)
        os.makedirs(t.p("Documents", "Work", "Sub"))
        check("a folder as the source is refused (files only)", t.plan("rename", docs, "Work\\Sub", new_name="Sub2").reason == mv.R_NOT_FILE)
        t.junction(t.p("Documents", "Link"), t.outside)
        write(os.path.join(t.outside, "o.txt"), b"OUT")
        check("a source reached through a junction is refused", t.plan("rename", docs, "Link\\o.txt", new_name="x.txt").reason == mv.R_PLACE_UNSAFE)
        check("a destination that is a junction is refused", t.plan("move", docs, "Work\\a.txt", docs, "Link").reason == mv.R_PLACE_UNSAFE)
        real_lstat = os.lstat

        class S:
            def __init__(self, st, attrs):
                self.st_mode, self.st_file_attributes, self.st_size = st.st_mode, attrs, st.st_size
        for label, attr in (("hidden", fm.FILE_ATTRIBUTE_HIDDEN), ("system", fm.FILE_ATTRIBUTE_SYSTEM), ("cloud placeholder", fm.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS),
                            ("reparse point", fm.FILE_ATTRIBUTE_REPARSE_POINT)):
            def fake(p, attr=attr):
                st = real_lstat(p)
                return S(st, attr) if os.path.normcase(p) == os.path.normcase(t.p("Documents", "Work", "a.txt")) else st
            check(f"a {label} source file is refused", t.plan("rename", docs, "Work\\a.txt", new_name="x.txt", lstat=fake).reason == mv.R_NOT_FILE)
        drive = FakeOps(info=lambda self, h: (mv.HandleInfo(0x10, 0, 1, 999, 1, 0) if h["kind"] == "dir" and h["path"].endswith("Inbox") else None))
        r = t.move("move", docs, "Work\\a.txt", t.p("Desktop"), "Inbox", ops=drive)
        check("a destination whose volume (by handle) differs from the planned identity is refused as changed (B1b-a), nothing moved",
              r.reason == mv.R_CHANGED and os.path.exists(t.p("Documents", "Work", "a.txt")) and drive.balanced() and drive.renames == [])

        class Dev:
            def __init__(self, st, dev):
                self._st, self.st_dev = st, dev

            def __getattr__(self, n):
                return getattr(self._st, n)
        inbox_n = os.path.normcase(t.p("Desktop", "Inbox"))
        other_volume = (lambda p: Dev(real_lstat(p), real_lstat(p).st_dev ^ (1 << 40)) if os.path.normcase(p) == inbox_n else real_lstat(p))
        check("a destination folder on another volume (st_dev at planning, same drive letter) is refused as another drive",
              t.plan("move", docs, "Work\\a.txt", t.p("Desktop"), "Inbox", lstat=other_volume).reason == mv.R_DRIVE)
        check("nothing was moved by any refused request", read(t.p("Documents", "Work", "a.txt")) == b"AAA" and os.listdir(t.outside) == ["o.txt"])
    finally:
        t.close()


def test_hard_links():
    section("F. hard links: refused, checked through the handle before and after")
    t = Tree()
    try:
        docs = t.p("Documents")
        os.link(t.p("Documents", "SAMMI", "secret.txt"), t.p("Documents", "Work", "alias.txt"))  # a second name for SAMMI data
        check("os.lstat (scandir-style) data cannot see it, os.stat can: link count 2", os.stat(t.p("Documents", "Work", "alias.txt")).st_nlink == 2)
        check("a file with two names (one inside SAMMI's folder) is refused at planning", t.plan("rename", docs, "Work\\alias.txt", new_name="x.txt").reason == mv.R_HARDLINK)
        check("...and for a move", t.plan("move", docs, "Work\\alias.txt", t.p("Desktop"), "Inbox").reason == mv.R_HARDLINK)
        check("...the SAMMI name is untouched", read(t.p("Documents", "SAMMI", "secret.txt")) == b"SAMMI DATA")
        two = FakeOps(info=lambda self, h: (lambda st: mv.HandleInfo(0x20, st.st_size, 2, st.st_dev, st.st_ino, st.st_mtime_ns))(os.stat(h["path"]))
                      if h["kind"] == "file" else None)
        r = t.move("rename", docs, "Work\\a.txt", new_name="x.txt", ops=two)
        check("a link count of 2 seen THROUGH THE HANDLE (link added after planning) refuses, nothing renamed",
              r.reason == mv.R_HARDLINK and two.renames == [] and os.path.exists(t.p("Documents", "Work", "a.txt")) and two.balanced())
        def after_link(self, h):
            if h["kind"] != "file":
                return None
            st = os.stat(h["path"])
            # the second name appears only once the rename happened (B1b-a re-reads the file before the rename)
            return mv.HandleInfo(0x20, st.st_size, 1 if not self.renames else 2, st.st_dev, st.st_ino, st.st_mtime_ns)
        late = FakeOps(info=after_link)
        r = t.move("rename", docs, "Work\\a.txt", new_name="y.txt", ops=late)
        check("a link added by someone else DURING the rename: done (only SAMMI's name changed) but reported honestly",
              not r.ok and r.reason == mv.R_LINK_ADDED and r.verified and os.path.exists(t.p("Documents", "Work", "y.txt")) and late.balanced())
    finally:
        t.close()


def test_toctou():
    section("G. TOCTOU: folders swapped, file replaced, destination converted, file in use")
    t = Tree()
    try:
        docs = t.p("Documents")
        work = t.p("Documents", "Work")
        os.makedirs(os.path.join(t.outside, "WorkCopy"))
        write(os.path.join(t.outside, "WorkCopy", "a.txt"), b"OUTSIDE")

        class SwapSource(PathOps):  # B1b-a: the swap happens while the chain walk reaches the folder (open_child_dir)
            def open_child_dir(self, lock, name):
                if os.path.normcase(os.path.join(lock["path"], name)) == os.path.normcase(work) and not os.path.exists(work + "_real"):
                    os.rename(work, work + "_real")
                    t.junction(work, os.path.join(t.outside, "WorkCopy"))
                return super().open_child_dir(lock, name)
        ops = SwapSource()
        r = t.move("move", docs, "Work\\a.txt", t.p("Desktop"), "Inbox", ops=ops)
        check("source folder swapped for a junction before the lock: refused as changed", r.reason == mv.R_CHANGED, r)
        check("...the OUTSIDE file was not moved, nothing landed in the destination, nothing renamed",
              read(os.path.join(t.outside, "WorkCopy", "a.txt")) == b"OUTSIDE" and os.listdir(t.p("Desktop", "Inbox")) == [] and ops.renames == [] and ops.balanced())
        os.rmdir(work)
        t.links.remove(work)
        os.rename(work + "_real", work)
        inbox = t.p("Desktop", "Inbox")

        class SwapDest(PathOps):
            def open_child_dir(self, lock, name):
                if os.path.normcase(os.path.join(lock["path"], name)) == os.path.normcase(inbox) and not os.path.exists(inbox + "_real"):
                    os.rename(inbox, inbox + "_real")
                    t.junction(inbox, t.outside)
                return super().open_child_dir(lock, name)
        ops = SwapDest()
        r = t.move("move", docs, "Work\\a.txt", t.p("Desktop"), "Inbox", ops=ops)
        check("destination folder swapped for a junction before the lock: refused, nothing moved outside",
              r.reason == mv.R_CHANGED and sorted(os.listdir(t.outside)) == ["WorkCopy"] and os.path.exists(t.p("Documents", "Work", "a.txt")) and ops.balanced())
        os.rmdir(inbox)
        t.links.remove(inbox)
        os.rename(inbox + "_real", inbox)
        desk = t.p("Desktop")
        os.makedirs(os.path.join(t.outside, "Inbox"))

        class SwapAncestor(PathOps):
            def open_child_dir(self, lock, name):
                if os.path.normcase(os.path.join(lock["path"], name)) == os.path.normcase(inbox) and not os.path.exists(desk + "_real"):
                    os.rename(desk, desk + "_real")
                    t.junction(desk, t.outside)
                return super().open_child_dir(lock, name)
        ops = SwapAncestor()
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("an ANCESTOR of the destination swapped (the locked folder is a REAL folder, but outside): refused",
              r.reason == mv.R_CHANGED and os.listdir(os.path.join(t.outside, "Inbox")) == [] and ops.renames == [] and ops.balanced())
        os.rmdir(desk)
        t.links.remove(desk)
        os.rename(desk + "_real", desk)
        conv = FakeOps(rename=lambda self, fh, dl, n: mv.STATUS_REPARSE_POINT_NOT_RESOLVED)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=conv)
        check("destination turned into a junction in place after locking (0xC0000280 STATUS_REPARSE_POINT_NOT_RESOLVED): refused, nothing moved",
              r.reason == mv.R_CHANGED and os.path.exists(t.p("Documents", "Work", "a.txt")) and conv.balanced())
        plan = t.plan("rename", docs, "Work\\a.txt", new_name="b.txt")
        write(t.p("Documents", "Work", "a.txt"), b"REPLACED CONTENT")
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", expected=plan.identity)
        check("the file changed between the question and the action (expected identity): refused, nothing renamed",
              r.reason == mv.R_CHANGED and os.path.exists(t.p("Documents", "Work", "a.txt")) and not os.path.exists(t.p("Documents", "Work", "b.txt")))
        swapped = FakeOps(info=lambda self, h: (lambda st: mv.HandleInfo(0x20, st.st_size, 1, st.st_dev, st.st_ino + 1, st.st_mtime_ns))(os.stat(h["path"]))
                          if h["kind"] == "file" else None)
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", ops=swapped)
        check("the opened file is not the planned file (different id through the handle): refused", r.reason == mv.R_CHANGED and swapped.renames == [] and swapped.balanced())
        elsewhere = FakeOps(final_path=lambda self, h: ("\\\\?\\" + os.path.join(t.outside, "a.txt")) if h["kind"] == "file" else None)
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", ops=elsewhere)
        check("the opened file's real location is unexpected: refused", r.reason == mv.R_CHANGED and elsewhere.renames == [] and elsewhere.balanced())
        busy = FakeOps(open_file=lambda self, lock, n: (mv.STATUS_SHARING_VIOLATION, None))
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", ops=busy)
        check("the file is open in another program (sharing violation): refused as in use", r.reason == mv.R_IN_USE and busy.balanced())

        def locked(self, path):
            e = OSError("busy")
            e.winerror = 32
            raise e
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", ops=FakeOps(open_dir=locked))
        check("a folder lock refused (sharing violation): refused as in use", r.reason == mv.R_IN_USE)
        busy_child = FakeOps(open_child_dir=lambda self, lock, n: (mv.STATUS_SHARING_VIOLATION, None))
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", ops=busy_child)
        check("a lower folder lock refused (sharing violation, relative open): refused as in use, every handle closed",
              r.reason == mv.R_IN_USE and busy_child.balanced() and busy_child.renames == [])
        bad_dir = FakeOps(info=lambda self, h: mv.HandleInfo(0x10 | fm.FILE_ATTRIBUTE_REPARSE_POINT, 0, 1, 1, 1, 0) if h["kind"] == "dir" else None)
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", ops=bad_dir)
        check("the locked folder is a reparse point (by handle): refused, lock closed", r.reason == mv.R_CHANGED and bad_dir.balanced() and bad_dir.renames == [])
        noverify = FakeOps(final_path=lambda self, h: ("\\\\?\\" + os.path.join(t.outside, "zz.txt")) if h["kind"] == "file" and h["path"].endswith("b.txt") else None)
        r = t.move("rename", docs, "Work\\a.txt", new_name="b.txt", ops=noverify)
        check("Windows reported the rename but the file's real location is elsewhere: R_REDIRECTED (B1b-a), not moved again, nothing deleted",
              not r.ok and r.reason == mv.R_REDIRECTED and os.path.exists(t.p("Documents", "Work", "b.txt")) and noverify.balanced()
              and len(noverify.renames) == 1)

        def boom(self, *a):
            raise RuntimeError("unexpected")
        for k in ("open_file", "rename", "open_dir", "open_child_dir"):
            ops = FakeOps(**{k: boom})
            r = t.move("rename", docs, "Work\\b.txt", new_name="c.txt", ops=ops)
            check(f"an unexpected error in {k}: refused, every handle closed", r.reason == mv.R_FAILED and ops.balanced() and os.path.exists(t.p("Documents", "Work", "b.txt")))
        check("_WinOps refuses anything but ONE plain name before any native call",
              all(_raises(lambda n=n: mv._WinOps().open_file(1, n)) and _raises(lambda n=n: mv._WinOps().rename(1, 2, n))
                  for n in ("a\\b", "..\\x", "C:\\x", "a/b", "", "a:b", "x" * 256)))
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
    section("H. the real native layer passes the documented arguments (recorders, no native call)")
    from unittest import mock
    calls = []
    ops = mv._WinOps()

    def rec(name):
        def call(*args):
            calls.append((name, args))
            return 0
        return call
    ops._fn = lambda dll, name: (mv.check_api(dll, name), rec(name))[1]
    ops.open_file(4321, "a.txt")
    name, args = calls[-1]
    oa = args[2]._obj
    check("NtCreateFile: FILE_OPEN, DELETE|read-attributes|synchronize, share READ, one name relative to the source lock, no reparse following, files only",
          name == "NtCreateFile" and args[7] == mv.FILE_OPEN and args[1] == mv.FILE_ACCESS and args[6] == mv.FILE_SHARE and oa.RootDirectory == 4321
          and oa.ObjectName.contents.Buffer == "a.txt" and args[8] & mv.FILE_NON_DIRECTORY_FILE and args[8] & mv.FILE_OPEN_REPARSE_POINT
          and oa.Attributes == mv.OBJ_CASE_INSENSITIVE, str(args[1:9]))
    ops.rename(1111, 2222, "b.txt")
    name, args = calls[-1]
    raw = args[2].raw
    replace, root, length = struct.unpack("<I4xQI", raw[:20])
    check("NtSetInformationFile: FileRenameInformation (10), ReplaceIfExists 0, RootDirectory = destination lock, one name",
          name == "NtSetInformationFile" and args[0] == 1111 and args[4] == 10 and replace == 0 and root == 2222 and raw[20:20 + length].decode("utf-16-le") == "b.txt",
          str((replace, root, length)))
    seen = []
    with mock.patch("_winapi.CreateFile", side_effect=lambda *a: seen.append(a) or 77):
        ops.open_dir(r"C:\Users\Umer\Documents\Work")
    check("folder lock: CreateFile(list|traverse|read-attributes|synchronize, share READ|WRITE (no DELETE), OPEN_EXISTING, backup|open-reparse-point)",
          seen[0][1:6] == (mv.FOLDER_LOCK_ACCESS, mv.FOLDER_LOCK_SHARE, 0, mv.OPEN_EXISTING, mv.FILE_FLAG_BACKUP_SEMANTICS | mv.FILE_FLAG_OPEN_REPARSE_POINT), str(seen))
    check("_plain() accepts only \\\\?\\<drive>:\\ paths", mv._plain("\\\\?\\C:\\x") == "C:\\x" and mv._plain("\\\\?\\UNC\\s\\x") is None and mv._plain("C:\\x") is None)
    ops.open_child_dir(5555, "Work")
    name, args = calls[-1]
    oa = args[2]._obj
    check("B1b-a NtCreateFile for a lower folder: FILE_OPEN, lock access, share READ|WRITE (no DELETE), one name relative to the PARENT "
          "handle, folders only, never following a link",
          name == "NtCreateFile" and args[7] == mv.FILE_OPEN and args[1] == mv.FOLDER_LOCK_ACCESS and args[6] == mv.FOLDER_LOCK_SHARE
          and not args[6] & 4 and oa.RootDirectory == 5555 and oa.ObjectName.contents.Buffer == "Work" and args[8] & mv.FILE_DIRECTORY_FILE
          and args[8] & mv.FILE_OPEN_REPARSE_POINT and not args[8] & mv.FILE_NON_DIRECTORY_FILE, str(args[1:9]))
    check("open_child_dir refuses anything but ONE plain name before any native call",
          all(_raises(lambda n=n: mv._WinOps().open_child_dir(1, n)) for n in ("a\\b", "..\\x", "C:\\x", "a/b", "", "a:b", "x" * 256)))
    mode = {"ex": 1}
    icalls = []

    def irec(name):
        def call(*args):
            icalls.append((name, args))
            if name == "GetFileInformationByHandleEx":
                if not mode["ex"]:
                    return 0
                obj = args[2]._obj
                obj.VolumeSerialNumber = (1 << 64) - 1
                for i in range(16):
                    obj.FileId[i] = i + 1
            return 1
        return call
    iops = mv._WinOps()
    iops._fn = lambda dll, name: (mv.check_api(dll, name), irec(name))[1]
    hi = iops.info(9999)
    ex = [a for n, a in icalls if n == "GetFileInformationByHandleEx"]
    check("info(): GetFileInformationByHandleEx with FileIdInfo (18) and a 24-byte buffer on the same handle",
          len(ex) == 1 and ex[0][0] == 9999 and ex[0][1] == 18 and ex[0][3] == 24, str(ex))
    check("info(): the full 64-bit volume serial and the full 128-bit file id are kept (no truncation)",
          hi.volume == (1 << 64) - 1 and hi.file_id == int.from_bytes(bytes(range(1, 17)), "little") and hi.file_id >> 64 > 0, str(hi))
    mode["ex"] = 0
    try:
        iops.info(9999)
        no_fallback = False
    except OSError:
        no_fallback = True
    check("info(): FileIdInfo failing raises (fail closed) -- no fallback to the 32-bit serial / 64-bit index", no_fallback)


def test_spoken():
    section("I. spoken text never contains a name or path")
    t = Tree()
    try:
        docs = t.p("Documents")
        rs = [t.move("rename", docs, "Work\\a.txt", new_name="salary 2026.txt"), t.move("move", docs, "Work\\keep.txt", t.p("Desktop"), "Inbox"),
              t.move("rename", docs, "SAMMI\\secret.txt", new_name="x.txt"), t.move("rename", docs, "Work\\salary 2026.txt", new_name="x.exe")]
        texts = [mv.spoken_result(r) for r in rs]
        check("success texts", texts[:2] == ["I renamed the file.", "I moved the file."], str(texts))
        check("no name, folder or path in any spoken text",
              not any(x in s for s in texts for x in ("salary", "keep.txt", "secret.txt", "a.txt", "Work", "Inbox", "Documents", "\\")), str(texts))
        check("refusals are fixed texts", texts[2:] == [mv.R_PROTECTED, mv.R_EXTENSION], str(texts[2:]))
        check("spoken_result(None) is safe", mv.spoken_result(None) == mv.R_ERROR)
        fixed = (mv.R_VERIFY, mv.R_REDIRECTED, mv.R_ERROR, mv.R_CHANGED)
        check("B1b-a texts (uncertain, redirected, missing binding, changed) contain no name, folder or path",
              not any(x in s for s in fixed for x in ("\\", ".txt", "Work", "Inbox", "Documents", ":")), str(fixed))
        check("the uncertain text no longer claims the change was done", "done" not in mv.R_VERIFY.lower() and "can't say for sure" in mv.R_VERIFY)
    finally:
        t.close()


def _info_with(target, extra=0, vol_xor=0, id_xor=0, when=None, kind="dir"):
    """FakeOps.info override: for the handle of `target` (folder or file), add attributes / flip identity bits,
    optionally only while when(self) is true."""
    def f(self, h):
        if h["kind"] != kind or os.path.normcase(h["path"]) != os.path.normcase(target) or (when is not None and not when(self)):
            return None
        st, lst = os.stat(h["path"]), os.lstat(h["path"])
        return mv.HandleInfo(getattr(lst, "st_file_attributes", 0) | extra, st.st_size, st.st_nlink, st.st_dev ^ vol_xor,
                             st.st_ino ^ id_xor, st.st_mtime_ns)
    return f


def _no_handles(ops):
    return ops.opened == [] and ops.renames == []


def test_binding():
    section("J. mandatory question-time binding: expected and expected_dirs are required, validated and compared")
    t = Tree()
    try:
        docs, desk = t.p("Documents"), t.p("Desktop")
        a = t.p("Documents", "Work", "a.txt")
        plan = t.plan("move", docs, "Work\\a.txt", desk, "Inbox")
        d = plan.dirs
        chain_src, chain_dst = mv._chain(t.p("Documents", "Work")), mv._chain(t.p("Desktop", "Inbox"))
        want = []
        for p in chain_src + chain_dst:
            if os.path.normcase(p) not in {os.path.normcase(x) for x in want}:
                want.append(p)
        check("plan.dirs = every folder from the drive root to the source AND destination folders, each once, in walk order",
              [e[0] for e in d] == want and d[0][0] == os.path.splitdrive(a)[0] + "\\", str([e[0] for e in d][:3]))
        check("plan.dirs identities are exactly os.lstat's (st_dev 64-bit, st_ino) for every level; plan.identity has the volume",
              all((os.lstat(p).st_dev, os.lstat(p).st_ino) == (v, i) for p, v, i in d)
              and plan.identity == (os.stat(a).st_dev, os.stat(a).st_ino, os.stat(a).st_size, os.stat(a).st_mtime_ns))
        before = snapshot(t.tmp)
        ops = PathOps()
        r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("both omitted: refused (R_ERROR) before any handle is opened; nothing changed",
              r.reason == mv.R_ERROR and _no_handles(ops) and snapshot(t.tmp) == before, r)
        ops = PathOps()
        r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", expected=None, expected_dirs=d, ops=ops)
        check("expected=None: refused (R_ERROR), no handle, nothing generated", r.reason == mv.R_ERROR and _no_handles(ops), r)
        ops = PathOps()
        r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", expected=plan.identity, expected_dirs=None, ops=ops)
        check("expected_dirs=None: refused (R_ERROR), no handle, nothing generated", r.reason == mv.R_ERROR and _no_handles(ops), r)
        v0, i0 = d[0][1], d[0][2]
        bad_dirs = {
            "empty tuple": (),
            "a list instead of a tuple": list(d),
            "an entry of the wrong length": ((d[0][0], v0),) + d[1:],
            "a text volume": ((d[0][0], str(v0), i0),) + d[1:],
            "a bool volume": ((d[0][0], True, i0),) + d[1:],
            "a negative volume": ((d[0][0], -1, i0),) + d[1:],
            "a volume >= 2**64": ((d[0][0], 1 << 64, i0),) + d[1:],
            "a file id >= 2**128": ((d[0][0], v0, 1 << 128),) + d[1:],
            "a relative path": d + (("Work", v0, i0),),
            "a duplicate path": d + (d[-1],),
            "the drive root missing": d[1:],
            "a gap in the chain": d[:2] + d[3:],
            "a non-normalised path": d[:1] + ((d[1][0] + "\\", d[1][1], d[1][2]),) + d[2:],
        }
        for label, dirs in bad_dirs.items():
            ops = PathOps()
            r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", expected=plan.identity, expected_dirs=dirs, ops=ops)
            check(f"malformed expected_dirs ({label}): R_ERROR before any handle", r.reason == mv.R_ERROR and _no_handles(ops), r)
        ident = plan.identity
        for label, e in (("3 values", ident[:3]), ("a list", list(ident)), ("5 values", ident + (0,)), ("a text id", (ident[0], str(ident[1])) + ident[2:]),
                         ("a negative size", ident[:2] + (-1, ident[3])), ("a bool volume", (True,) + ident[1:])):
            ops = PathOps()
            r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", expected=e, expected_dirs=d, ops=ops)
            check(f"malformed expected ({label}): R_ERROR before any handle", r.reason == mv.R_ERROR and _no_handles(ops), r)
        work_i = [e[0] for e in d].index(t.p("Documents", "Work"))
        other = t.plan("move", docs, "Work\\a.txt", docs, "Archive").dirs
        mism = {
            "one level's file id + 1": d[:work_i] + ((d[work_i][0], d[work_i][1], d[work_i][2] + 1),) + d[work_i + 1:],
            "a volume differing only in its upper 32 bits": d[:work_i] + ((d[work_i][0], d[work_i][1] ^ (1 << 40), d[work_i][2]),) + d[work_i + 1:],
            "dirs of a plan for a DIFFERENT destination": other,
            "the destination chain missing": tuple(e for e in d if os.path.normcase(e[0]) in {os.path.normcase(x) for x in chain_src}),
            "an extra (well-formed) entry": d + ((os.path.join(d[-1][0], "Extra"), d[-1][1], d[-1][2] + 7),),
        }
        for label, dirs in mism.items():
            ops = PathOps()
            r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", expected=plan.identity, expected_dirs=dirs, ops=ops)
            check(f"expected_dirs different from a fresh check ({label}): refused before any handle", r.reason in (mv.R_CHANGED, mv.R_ERROR)
                  and _no_handles(ops), r)
        ops = PathOps()
        r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", expected=ident[:3] + (ident[3] + 1,), expected_dirs=d, ops=ops)
        check("expected file identity different (modified time + 1): R_CHANGED before any handle", r.reason == mv.R_CHANGED and _no_handles(ops), r)
        check("nothing was moved by any refused call", snapshot(t.tmp) == before)
        handle_lie = FakeOps(info=_info_with(t.p("Documents", "Work"), id_xor=1))
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=handle_lie)
        check("supplied values EQUAL to a fresh check do not replace the handle walk: a level whose handle id differs is refused",
              r.reason == mv.R_CHANGED and handle_lie.renames == [] and handle_lie.balanced() and os.path.exists(a), r)
        ops = PathOps()
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("control: correct question-time values + unchanged folders: moved and verified", r.ok and r.verified and ops.balanced(), r)
    finally:
        t.close()


def test_question_time_replacement():
    section("J2. a folder replaced by a DIFFERENT real folder between the question and the action")

    def replace(t, folder, keep_file=None):
        os.rename(folder, folder + "_old")
        os.makedirs(folder)
        return folder

    for label in ("the source folder", "the destination folder", "the authorized folder", "a folder above the authorized folder"):
        t = Tree()
        try:
            docs, desk = t.p("Documents"), t.p("Desktop")
            plan = t.plan("move", docs, "Work\\a.txt", desk, "Inbox")
            if label == "the source folder":
                replace(t, t.p("Documents", "Work"))
                os.rename(t.p("Documents", "Work_old", "a.txt"), t.p("Documents", "Work", "a.txt"))  # same file, new folder
            elif label == "the destination folder":
                replace(t, t.p("Desktop", "Inbox"))
            elif label == "the authorized folder":
                os.rename(docs, docs + "_old")
                os.makedirs(t.p("Documents", "Work"))
                os.rename(os.path.join(docs + "_old", "Work", "a.txt"), t.p("Documents", "Work", "a.txt"))
            else:
                os.rename(t.home, t.home + "_old")
                os.makedirs(t.p("Documents", "Work"))
                os.makedirs(t.p("Desktop", "Inbox"))
                os.rename(os.path.join(t.home + "_old", "Documents", "Work", "a.txt"), t.p("Documents", "Work", "a.txt"))
            ops = PathOps()
            r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", expected=plan.identity, expected_dirs=plan.dirs, ops=ops)
            check(f"{label} replaced after the question: refused (R_CHANGED) before any handle, nothing moved",
                  r.reason == mv.R_CHANGED and _no_handles(ops) and os.path.exists(t.p("Documents", "Work", "a.txt"))
                  and os.listdir(t.p("Desktop", "Inbox")) == [], r)
            if label == "the destination folder":
                fresh = t.plan("move", docs, "Work\\a.txt", desk, "Inbox")
                check("...whereas identities recomputed AFTER the change would be accepted (why B2 must pass the question-time plan)",
                      fresh.ok and fresh.dirs != plan.dirs and fresh.identity == plan.identity)
        finally:
            t.close()


def test_chain_walk():
    section("K. the lock chain: drive root by path, every lower folder relative to its parent; exact identities; attributes")
    t = Tree()
    try:
        docs, desk = t.p("Documents"), t.p("Desktop")
        plan = t.plan("move", docs, "Work\\a.txt", desk, "Inbox")
        ops = PathOps()
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        root = plan.dirs[0][0]
        check("only the drive root is opened by path; every other level relative to its parent's handle, one name each",
              r.ok and ops.dir_paths == [root] and len(ops.child_opens) == len(plan.dirs) - 1
              and all("\\" not in n for _p, n in ops.child_opens)
              and all(os.path.normcase(os.path.join(p, n)) in {os.path.normcase(e[0]) for e in plan.dirs} for p, n in ops.child_opens), r)
        os.rename(t.p("Desktop", "Inbox", "a.txt"), t.p("Documents", "Work", "a.txt"))
        cases = [
            ("a folder ABOVE the authorized folder (home) is a reparse point by handle", t.home, fm.FILE_ATTRIBUTE_REPARSE_POINT, 0, 0, mv.R_CHANGED),
            ("a folder above the authorized folder is offline", t.home, fm.FILE_ATTRIBUTE_OFFLINE, 0, 0, mv.R_CHANGED),
            ("a folder above the authorized folder is a cloud placeholder", t.home, fm.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS, 0, 0, mv.R_CHANGED),
            ("the drive root's file id differs", root, 0, 0, 1, mv.R_CHANGED),
            ("a level's volume differs ONLY in the upper 32 bits", t.home, 0, 1 << 40, 0, mv.R_CHANGED),
            ("a level's file id differs ONLY in the upper 64 bits", t.p("Documents", "Work"), 0, 0, 1 << 100, mv.R_CHANGED),
            ("a HIDDEN folder inside the authorized folder (the source folder)", t.p("Documents", "Work"), fm.FILE_ATTRIBUTE_HIDDEN, 0, 0, mv.R_CHANGED),
            ("a SYSTEM destination folder inside the authorized folder", t.p("Desktop", "Inbox"), fm.FILE_ATTRIBUTE_SYSTEM, 0, 0, mv.R_CHANGED),
        ]
        for label, target, extra, vx, ix, want in cases:
            ops = FakeOps(info=_info_with(target, extra, vx, ix))
            r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
            check(f"{label}: refused, nothing renamed, every handle closed",
                  r.reason == want and ops.renames == [] and ops.balanced() and os.path.exists(t.p("Documents", "Work", "a.txt")), r)
        ops = FakeOps(info=_info_with(t.home, fm.FILE_ATTRIBUTE_HIDDEN | fm.FILE_ATTRIBUTE_SYSTEM))
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("hidden/system ABOVE the authorized folder is tolerated (the drive root normally has them): moved", r.ok and ops.balanced(), r)
        os.rename(t.p("Desktop", "Inbox", "a.txt"), t.p("Documents", "Work", "a.txt"))
        wrong = FakeOps(final_path=lambda self, h: ("\\\\?\\" + t.outside) if h["kind"] == "dir" and h["path"].endswith("Desktop") else None)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=wrong)
        check("a level whose real path (by handle) is elsewhere: refused", r.reason == mv.R_CHANGED and wrong.renames == [] and wrong.balanced(), r)
        c281 = FakeOps(open_child_dir=lambda self, lock, n: (mv.STATUS_DIRECTORY_IS_A_REPARSE_POINT, None))
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=c281)
        check("a lower folder open returning 0xC0000281: refused as changed, every handle closed", r.reason == mv.R_CHANGED and c281.balanced(), r)

        def no_fileid(self, h):
            if h["kind"] == "dir" and os.path.normcase(h["path"]) == os.path.normcase(t.home):
                raise OSError("GetFileInformationByHandleEx(FileIdInfo) failed")
            return None
        nf = FakeOps(info=no_fileid)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=nf)
        check("FileIdInfo unavailable for a folder (info raises): refused, nothing renamed, every handle closed",
              not r.ok and nf.renames == [] and nf.balanced() and os.path.exists(t.p("Documents", "Work", "a.txt")), r)

        def no_fileid_file(self, h):
            if h["kind"] == "file":
                raise OSError("GetFileInformationByHandleEx(FileIdInfo) failed")
            return None
        nff = FakeOps(info=no_fileid_file)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=nff)
        check("FileIdInfo unavailable for the file: refused, nothing renamed, every handle closed",
              not r.ok and r.reason == mv.R_FAILED and nff.renames == [] and nff.balanced(), r)
        fx = FakeOps(info=_info_with(t.p("Documents", "Work", "a.txt"), vol_xor=1 << 50, kind="file"))
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=fx)
        check("the file's volume differs only in the upper bits (by handle): refused", r.reason == mv.R_CHANGED and fx.renames == [], r)
    finally:
        t.close()


def test_reread_before_rename():
    section("L. re-read of every held handle immediately before NtSetInformationFile")
    t = Tree()
    try:
        docs, desk = t.p("Documents"), t.p("Desktop")
        inbox = t.p("Desktop", "Inbox")
        a = t.p("Documents", "Work", "a.txt")

        class Opened(FakeOps):
            def open_file(self, lock, name):
                self.file_open = True
                return super().open_file(lock, name)

        def after_open(self):
            return getattr(self, "file_open", False) and not self.renames
        for label, target, extra, ix in (("the destination became a reparse point after the walk", inbox, fm.FILE_ATTRIBUTE_REPARSE_POINT, 0),
                                         ("a folder above the authorized folder changed identity after the walk", t.home, 0, 1),
                                         ("the source folder became hidden after the walk", t.p("Documents", "Work"), fm.FILE_ATTRIBUTE_HIDDEN, 0)):
            ops = Opened(info=_info_with(target, extra, 0, ix, when=after_open))
            r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
            check(f"{label}: refused at the re-read, the rename is never called, every handle closed",
                  r.reason == mv.R_CHANGED and ops.renames == [] and ops.balanced() and os.path.exists(a), r)
        calls = {"n": 0}

        def links_second(self, h):
            if h["kind"] != "file":
                return None
            calls["n"] += 1
            st = os.stat(h["path"])
            return mv.HandleInfo(0x20, st.st_size, 1 if calls["n"] == 1 else 2, st.st_dev, st.st_ino, st.st_mtime_ns)
        ops = FakeOps(info=links_second)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("a second name appears between opening the file and the rename: refused (hard link) at the re-read",
              r.reason == mv.R_HARDLINK and ops.renames == [] and ops.balanced(), r)
        calls["n"] = 0

        def mtime_second(self, h):
            if h["kind"] != "file":
                return None
            calls["n"] += 1
            st = os.stat(h["path"])
            return mv.HandleInfo(0x20, st.st_size, 1, st.st_dev, st.st_ino, st.st_mtime_ns + (0 if calls["n"] == 1 else 1))
        ops = FakeOps(info=mtime_second)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("the file is modified between opening it and the rename: refused at the re-read", r.reason == mv.R_CHANGED and ops.renames == [], r)
    finally:
        t.close()


def test_status_codes():
    section("M. reparse status codes: 0xC0000281 and 0xC0000280 are refusals as 'changed'")
    t = Tree()
    try:
        docs, desk = t.p("Documents"), t.p("Desktop")
        check("_status_reason: 0xC0000281 STATUS_DIRECTORY_IS_A_REPARSE_POINT -> R_CHANGED; 0xC0000280 -> R_CHANGED",
              mv._status_reason(0xC0000281) == mv.R_CHANGED and mv._status_reason(0xC0000280) == mv.R_CHANGED)
        for label, kw in (("rename returns 0xC0000281", {"rename": lambda self, fh, dl, n: mv.STATUS_DIRECTORY_IS_A_REPARSE_POINT}),
                          ("rename returns 0xC0000280", {"rename": lambda self, fh, dl, n: mv.STATUS_REPARSE_POINT_NOT_RESOLVED}),
                          ("opening the file returns 0xC0000281", {"open_file": lambda self, lock, n: (mv.STATUS_DIRECTORY_IS_A_REPARSE_POINT, None)})):
            ops = FakeOps(**kw)
            r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
            check(f"{label}: R_CHANGED, nothing moved, every handle closed",
                  r.reason == mv.R_CHANGED and os.path.exists(t.p("Documents", "Work", "a.txt")) and os.listdir(t.p("Desktop", "Inbox")) == []
                  and ops.balanced(), r)
    finally:
        t.close()


def test_after_rename():
    section("N. after a reported rename: proven place -> ok; proven elsewhere -> R_REDIRECTED; otherwise R_VERIFY")
    t = Tree()
    try:
        docs, desk = t.p("Documents"), t.p("Desktop")
        inbox = t.p("Desktop", "Inbox")

        def back():
            os.rename(t.p("Desktop", "Inbox", "a.txt"), t.p("Documents", "Work", "a.txt"))
        redirect = FakeOps(final_path=lambda self, h: ("\\\\?\\" + os.path.join(t.outside, "a.txt")) if h["kind"] == "file" and self.renames else None)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=redirect)
        check("real location after the rename is elsewhere: R_REDIRECTED, not ok, exactly ONE rename (never moved again)",
              not r.ok and r.reason == mv.R_REDIRECTED and len(redirect.renames) == 1 and redirect.balanced(), r)
        back()
        ops = FakeOps(info=_info_with(inbox, fm.FILE_ATTRIBUTE_REPARSE_POINT, when=lambda self: bool(self.renames)))
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("the destination folder is a reparse point after the rename: not ok (R_VERIFY), nothing deleted",
              not r.ok and r.reason == mv.R_VERIFY and ops.balanced(), r)
        back()
        ops = FakeOps(info=_info_with(inbox, 0, 0, 1, when=lambda self: bool(self.renames)))
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("the destination folder's identity differs after the rename: not ok (R_VERIFY)", not r.ok and r.reason == mv.R_VERIFY, r)
        back()

        def post_raise(self, h):
            if h["kind"] == "file" and self.renames:
                raise OSError("post-check failed")
            return None
        ops = FakeOps(info=post_raise)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("a post-rename check raises: R_VERIFY (outcome unknown), never R_FAILED, never success", r.reason == mv.R_VERIFY and ops.balanced(), r)
        back()

        def close_raise(self, h):
            if h["kind"] == "file" and self.renames:
                raise OSError("close failed")
        ops = FakeOps(close=close_raise)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("closing a handle fails AFTER Windows reported the rename: R_VERIFY (renamed flag), never R_FAILED; every close attempted",
              r.reason == mv.R_VERIFY and ops.balanced() and os.path.exists(t.p("Desktop", "Inbox", "a.txt")), r)
        back()

        def close_raise_before(self, h):
            if h["kind"] == "dir" and not self.renames:
                raise OSError("close failed")
        ops = FakeOps(close=close_raise_before, rename=lambda self, fh, dl, n: mv.STATUS_OBJECT_NAME_COLLISION)
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=ops)
        check("closing fails on a refusal (nothing renamed): R_FAILED, every close attempted", r.reason == mv.R_FAILED and ops.balanced(), r)
    finally:
        t.close()


def test_limitation_reparse_folders():
    section("O. documented limitation: a folder that became a junction (e.g. an emptied source folder) is refused later")
    t = Tree()
    try:
        docs, desk = t.p("Documents"), t.p("Desktop")
        plan = t.plan("move", docs, "Work\\a.txt", desk, "Inbox")
        os.makedirs(os.path.join(t.outside, "Work"))
        os.rename(t.p("Documents", "Work"), t.p("Documents", "Work_real"))
        t.junction(t.p("Documents", "Work"), os.path.join(t.outside, "Work"))
        ops = PathOps()
        r = t.raw_move("move", docs, "Work\\a.txt", desk, "Inbox", expected=plan.identity, expected_dirs=plan.dirs, ops=ops)
        check("the source folder is a junction at action time: refused at the fresh check, before any handle, nothing moved",
              not r.ok and r.reason in (mv.R_PLACE_UNSAFE, mv.R_MISSING) and _no_handles(ops), r)
        check("...a planning request through that folder is refused (R_PLACE_UNSAFE)",
              t.plan("move", docs, "Work\\x.txt", desk, "Inbox").reason == mv.R_PLACE_UNSAFE)
        os.rmdir(t.p("Documents", "Work"))
        t.links.remove(t.p("Documents", "Work"))
        os.rename(t.p("Documents", "Work_real"), t.p("Documents", "Work"))
        os.rename(t.p("Desktop", "Inbox"), t.p("Desktop", "Inbox_real"))
        t.junction(t.p("Desktop", "Inbox"), t.outside)
        check("a destination folder that is a junction is refused at planning (R_PLACE_UNSAFE)",
              t.plan("move", docs, "Work\\a.txt", desk, "Inbox").reason == mv.R_PLACE_UNSAFE)
        os.rmdir(t.p("Desktop", "Inbox"))
        t.links.remove(t.p("Desktop", "Inbox"))
        os.rename(t.p("Desktop", "Inbox_real"), t.p("Desktop", "Inbox"))
        conv = FakeOps(info=_info_with(t.p("Documents", "Work"), fm.FILE_ATTRIBUTE_REPARSE_POINT))
        r = t.move("move", docs, "Work\\a.txt", desk, "Inbox", ops=conv)
        check("a source folder converted in place (reparse by handle) at action time: refused (R_CHANGED), nothing moved",
              r.reason == mv.R_CHANGED and conv.renames == [] and conv.balanced() and os.path.exists(t.p("Documents", "Work", "a.txt")), r)
        os.rename(t.p("Documents"), t.p("Documents_real"))
        t.junction(t.p("Documents"), t.p("Documents_real"))
        check("an authorized folder that is itself a junction is refused (R_ROOT)", t.plan("move", docs, "Work\\a.txt", desk, "Inbox").reason == mv.R_ROOT)
        os.rmdir(t.p("Documents"))
        t.links.remove(t.p("Documents"))
        os.rename(t.p("Documents_real"), t.p("Documents"))
    finally:
        t.close()


def main():
    for t in (test_module_shape, test_rename_and_move, test_never_overwrite, test_names_and_scope, test_places, test_hard_links, test_toctou,
              test_native_arguments, test_spoken, test_binding, test_question_time_replacement, test_chain_walk, test_reread_before_rename,
              test_status_codes, test_after_rename, test_limitation_reparse_folders):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        raise SystemExit(1)
    print(f"All {passed} file_move tests passed.")


if __name__ == "__main__":
    sys.exit(main())
