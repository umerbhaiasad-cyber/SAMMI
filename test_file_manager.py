"""
test_file_manager.py -- tests for file_manager.py (Milestone 6.1 Phase A: authorized folders + read-only search).

Run:  python test_file_manager.py
Everything happens in fresh temporary folders (under %TEMP%) that this test creates and removes again; a fake "home"
folder stands in for C:\\Users\\Umer. No project file, backup, SAMMI data, real Documents/Downloads folder, network or
Gemini is touched. Real junctions are created inside the temporary folder; symbolic links are tried and SKIPPED when
Windows does not allow creating them. Hidden / system / cloud-placeholder attributes are simulated with fake directory
entries (setting real attributes would need a native call, which the offline runner blocks).
"""

import ast
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

import file_manager as fm

passed = failed = skipped = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def skip(name, why):
    global skipped
    skipped += 1
    print(f"  SKIP  {name} ({why})")


def section(title):
    print(f"\n== {title}")


# ---- helpers ------------------------------------------------------------------------------------
def make(path, data=b""):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def junction(link, target):
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


def snapshot(root):
    """Every file and folder below root with size and modification time (to prove nothing changed)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for n in dirnames + filenames:
            p = os.path.join(dirpath, n)
            st = os.lstat(p)
            out.append((p, st.st_size, st.st_mtime_ns, st.st_mode))
    return sorted(out)


class Tree:
    """A temporary fake home: <tmp>\\home with Documents, Desktop, Downloads, AppData, OneDrive ..."""

    def __init__(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sammi_fm_test_"))
        self.home = os.path.join(self.tmp, "home")
        self.outside = os.path.join(self.tmp, "outside")
        for d in ("Documents", "Desktop", "Downloads", "AppData\\Local\\x", "OneDrive\\Docs", "Documents\\SAMMI\\_testing",
                  "Downloads\\SAMMI_Vosk_POC\\model", "Downloads\\SAMMI_update2", "Downloads\\SAMMIX"):
            os.makedirs(os.path.join(self.home, d), exist_ok=True)
        os.makedirs(self.outside, exist_ok=True)
        self.links = []

    def p(self, *parts):
        return os.path.join(self.home, *parts)

    def junction(self, link, target):
        junction(link, target)
        self.links.append(link)

    def close(self):
        for link in reversed(self.links):
            try:
                os.rmdir(link)  # removes the junction itself, never its target
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)


class FakeStat:
    def __init__(self, mode, attrs=0, size=0):
        self.st_mode, self.st_file_attributes, self.st_size, self.st_mtime = mode, attrs, size, 0.0


DIR, FILE = stat.S_IFDIR | 0o777, stat.S_IFREG | 0o666


class FakeEntry:
    def __init__(self, parent, name, mode=FILE, attrs=0, symlink=False, junction_=False, stat_error=None):
        self.name, self.path = name, os.path.join(parent, name)
        self._stat, self._symlink, self._junction, self._error = FakeStat(mode, attrs, 7), symlink, junction_, stat_error

    def is_symlink(self):
        return self._symlink

    def is_junction(self):
        return self._junction

    def stat(self, follow_symlinks=True):
        if follow_symlinks:
            raise AssertionError("search must never follow links")
        if self._error:
            raise self._error
        return self._stat


class FakeDirs:
    """scandir replacement: {folder: [FakeEntry] or an exception}. Records every folder listed."""

    def __init__(self, tree):
        self.tree, self.listed = tree, []

    def __call__(self, path):
        self.listed.append(path)
        value = self.tree.get(path, [])
        if isinstance(value, BaseException):
            raise value

        class Listing:
            def __enter__(self_inner):
                return iter(value)

            def __exit__(self_inner, *a):
                return False
        return Listing()


def ok_validate(folder, *a, **k):
    return fm.FolderCheck(True, "ok", folder)


class Clock:
    def __init__(self, step=0.0):
        self.t, self.step = 0.0, step

    def __call__(self):
        self.t += self.step
        return self.t


# ---- tests --------------------------------------------------------------------------------------
def test_module_shape():
    section("A. module shape: read-only, standard library only, no AI / network / process / native code")
    tree = ast.parse(Path(fm.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    check("imports only os, re, stat, time, unicodedata, collections, pathlib",
          imported == {"os", "re", "stat", "time", "unicodedata", "collections", "pathlib"}, str(imported))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    writers = {"remove", "unlink", "rename", "replace", "renames", "mkdir", "makedirs", "rmdir", "removedirs", "rmtree",
               "write", "write_text", "write_bytes", "truncate", "chmod", "utime", "symlink", "link", "startfile",
               "system", "popen", "Popen", "move", "copy", "copyfile", "touch", "open", "fdopen", "send2trash"}
    check("no function that creates, writes, renames, moves, deletes, opens or runs anything is named",
          not names & writers, str(names & writers))
    check("no brain / tools / permissions / main / ctypes / socket / subprocess / shutil import",
          not imported & {"brain", "tools", "permissions", "main", "ctypes", "socket", "subprocess", "shutil", "google",
                          "urllib", "http", "requests", "winreg", "_winapi"})
    check("limits are the approved values", (fm.SEARCH_MAX_DEPTH, fm.SEARCH_MAX_ENTRIES, fm.SEARCH_MAX_SECONDS, fm.SEARCH_MAX_RESULTS)
          == (6, 20000, 3.0, 20))
    check("attribute constants match Windows (winnt.h)", (fm.FILE_ATTRIBUTE_HIDDEN, fm.FILE_ATTRIBUTE_SYSTEM, fm.FILE_ATTRIBUTE_REPARSE_POINT,
          fm.FILE_ATTRIBUTE_OFFLINE, fm.FILE_ATTRIBUTE_RECALL_ON_OPEN, fm.FILE_ATTRIBUTE_PINNED, fm.FILE_ATTRIBUTE_UNPINNED,
          fm.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS) == (2, 4, 0x400, 0x1000, 0x40000, 0x80000, 0x100000, 0x400000))
    if hasattr(stat, "FILE_ATTRIBUTE_HIDDEN"):
        check("...and Python's own stat constants", (stat.FILE_ATTRIBUTE_HIDDEN, stat.FILE_ATTRIBUTE_SYSTEM, stat.FILE_ATTRIBUTE_REPARSE_POINT,
              stat.FILE_ATTRIBUTE_OFFLINE) == (fm.FILE_ATTRIBUTE_HIDDEN, fm.FILE_ATTRIBUTE_SYSTEM, fm.FILE_ATTRIBUTE_REPARSE_POINT, fm.FILE_ATTRIBUTE_OFFLINE))


def test_names():
    section("B. Windows / Unicode file names (check_name)")
    good = ["report.txt", "Resume (copy).pdf", "a.b.c.txt", "رپورٹ.docx", "notes 2026", "caf\u00e9.txt", "cafe\u0301.txt",
            "\U0001F600 smile.png", "x" * 255, "con2.txt", "comx", "nul_file", ".gitignore", "lpt10"]
    for n in good:
        check(f"accepted: {n[:30]!r}", fm.check_name(n) is None, str(fm.check_name(n)))
    bad = ["", ".", "..", "a<b", "a>b", 'a"b', "a/b", "a\\b", "a|b", "a?b", "a*b", "a:b", "tab\tname", "nl\nname",
           "nul\x00x", "evil\u202etxt.exe", "zero\u200bwidth", "line\u2028sep", "trailing.", "trailing ", " leading",
           "con", "CON", "con.txt", "Con .txt", "prn", "aux.log", "nul", "com1", "COM9.txt", "lpt1", "lpt9", "com0", "lpt0",
           "com\u00b9", "lpt\u00b2.txt", "conin$", "CONOUT$", "x" * 256, None, 5, b"bytes"]
    for n in bad:
        check(f"refused: {n!r:.40}", fm.check_name(n) is not None)


def test_paths():
    section("C. path form (clean_path): plain local C:\\ paths only")
    for p, want in [(r"C:\Users\Umer\Documents", r"C:\Users\Umer\Documents"), ("C:\\Users\\Umer\\Documents\\", r"C:\Users\Umer\Documents"),
                    (r"d:\data\x", r"d:\data\x"), (r"C:\Users\Umer\رپورٹس", r"C:\Users\Umer\رپورٹس"),
                    (Path(r"C:\Users\Umer\Desktop"), r"C:\Users\Umer\Desktop")]:
        check(f"accepted: {p!s}", fm.clean_path(p) == (None, want), str(fm.clean_path(p)))
    for p in [r"\\server\share\x", r"\\?\C:\Users\Umer\Documents", r"\\.\C:\x", "C:/Users/Umer", r"C:\Users/Umer",
              r"Users\Umer", r"C:Users\Umer", r"C:\Users\Umer\file.txt:secret", r"C:\Users\..\Windows", r"C:\Users\.\Umer",
              "C:\\Users\\\\Umer", "C:\\", "C:", "", r"C:\Users\Umer\con", r"C:\Users\Umer\dots.", r"C:\Users\Umer\sp ",
              "C:\\Users\\Umer\\" + "x" * 300, "C:\\Users\\Umer\\a\u202eb", None, 7, r"C:\Users\Umer\a*b", "\u0000"]:
        check(f"refused: {p!r:.50}", fm.clean_path(p)[0] is not None)


def test_protected():
    section("D. permanent SAMMI exclusions (is_protected)")
    home = r"C:\Users\Umer"
    env = {}
    for p in [r"C:\Users\Umer\Documents\SAMMI", r"C:\Users\Umer\Documents\SAMMI\SAMMI\sammi_permissions.json",
              r"c:\users\umer\documents\sammi\_testing\logs", r"C:\USERS\UMER\DOCUMENTS\SAMMI\SAMMI_backup_20261111_144605",
              r"C:\Users\Umer\Downloads\SAMMI_Vosk_POC", r"C:\Users\Umer\Downloads\sammi_vosk_poc\vosk-model-small-en-us-0.15\am",
              r"C:\Users\Umer\Downloads\SAMMI_update2\x.py", os.path.dirname(os.path.abspath(fm.__file__))]:
        check(f"protected: {p}", fm.is_protected(p, home, environ=env))
    for p in [r"C:\Users\Umer\Documents", r"C:\Users\Umer\Documents\SAMMI2", r"C:\Users\Umer\Documents\SAMMI.txt",
              r"C:\Users\Umer\Downloads", r"C:\Users\Umer\Downloads\SAMMIX", r"C:\Users\Umer\Downloads\notes\SAMMI_x",
              r"C:\Users\Umer\Desktop\SAMMI"]:
        check(f"not protected (only the exact places): {p}", not fm.is_protected(p, home, environ=env))
    env = {"SAMMI_VOSK_MODEL_PATH": r"C:\Users\Umer\Models\vosk"}
    check("the configured Vosk model folder is protected", fm.is_protected(r"C:\Users\Umer\Models\vosk\conf", home, environ=env))
    check("the project folder (where file_manager.py is) is always protected",
          fm.is_protected(os.path.join(os.path.dirname(os.path.abspath(fm.__file__)), "main.py"), r"C:\Elsewhere", environ={}))
    real_roots = fm.protected_roots(environ={})
    check("default roots use the real home: <home>\\Documents\\SAMMI is protected",
          os.path.normcase(os.path.join(str(Path.home()), "Documents", "SAMMI")) in real_roots)


def test_validate_real_folders():
    section("E. validate_folder on a real temporary folder tree (fake home)")
    t = Tree()
    try:
        env = {}
        v = lambda p, **k: fm.validate_folder(p, t.home, environ=k.get("environ", env), project_dir=t.p("project_not_here"))  # noqa: E731
        r = v(t.p("Documents"))
        check("a normal folder inside home is accepted and its real path returned", r.ok and os.path.normcase(r.path) == os.path.normcase(t.p("Documents")), str(r))
        r = v(t.p("DOCUMENTS"))
        check("letter case does not matter; the real (true-case) path is returned", r.ok and r.path == t.p("Documents"), str(r))
        check("a trailing backslash is accepted", v(t.p("Documents") + "\\").ok)
        os.makedirs(t.p("رپورٹس", "2026"))
        check("a Unicode (Urdu) folder name is accepted", v(t.p("رپورٹس", "2026")).ok, str(v(t.p("رپورٹس", "2026"))))
        check("the home folder itself is refused", v(t.home).reason == fm.R_OUTSIDE)
        check("a folder outside home is refused", v(t.outside).reason == fm.R_OUTSIDE)
        check("a sibling whose name starts like home is refused (home2)", (os.makedirs(t.home + "2") or v(t.home + "2")).reason == fm.R_OUTSIDE)
        check("AppData (any letter case) is refused", v(t.p("AppData", "Local", "x")).reason == fm.R_APPDATA and v(t.p("appdata", "Local")).reason == fm.R_APPDATA)
        check("a folder named OneDrive... is refused", v(t.p("OneDrive", "Docs")).reason == fm.R_ONEDRIVE)
        os.makedirs(t.p("Cloud", "Mine"))
        check("the folder named by the OneDrive environment variable is refused",
              v(t.p("Cloud", "Mine"), environ={"OneDrive": t.p("Cloud")}).reason == fm.R_ONEDRIVE)
        for p in [t.p("Documents", "SAMMI"), t.p("Documents", "SAMMI", "_testing"), t.p("Downloads", "SAMMI_Vosk_POC", "model"),
                  t.p("Downloads", "SAMMI_update2")]:
            check(f"protected SAMMI place refused: {os.path.relpath(p, t.home)}", v(p).reason == fm.R_PROTECTED, str(v(p)))
        check("Downloads\\SAMMIX (not SAMMI_) is allowed", v(t.p("Downloads", "SAMMIX")).ok)
        check("the given project folder is refused", (os.makedirs(t.p("project_not_here")) or v(t.p("project_not_here"))).reason == fm.R_PROTECTED)
        check("a missing folder is refused", v(t.p("Documents", "nope")).reason == fm.R_MISSING)
        make(t.p("Documents", "file.txt"))
        check("a file is not a folder", v(t.p("Documents", "file.txt")).reason == fm.R_NOT_DIR)
        t.junction(t.p("DocsLink"), t.p("Documents"))
        check("a junction is refused", v(t.p("DocsLink")).reason == fm.R_UNSAFE, str(v(t.p("DocsLink"))))
        os.makedirs(t.p("Documents", "Sub"))
        check("a folder reached THROUGH a junction is refused", v(t.p("DocsLink", "Sub")).reason == fm.R_UNSAFE, str(v(t.p("DocsLink", "Sub"))))
        t.junction(t.p("Desktop", "ToProtected"), t.p("Documents", "SAMMI"))
        check("a junction pointing into SAMMI's folder is refused", not v(t.p("Desktop", "ToProtected")).ok)
        t.junction(t.p("Desktop", "ToOutside"), t.outside)
        check("a junction pointing outside home is refused", not v(t.p("Desktop", "ToOutside")).ok)
        try:
            os.symlink(t.p("Documents"), t.p("DocsSymlink"), target_is_directory=True)
            check("a directory symbolic link is refused", v(t.p("DocsSymlink")).reason == fm.R_UNSAFE)
        except OSError as e:
            skip("a directory symbolic link is refused", f"symlinks cannot be created here ({type(e).__name__})")
        check("a path longer than 260 characters is refused", v(t.p("x" * 300)).reason == fm.R_LONG)
        check("'..' inside the path is refused (form check)", v(t.p("Documents") + "\\..\\Desktop").reason == fm.R_FORM)

        real_lstat = os.lstat
        for name, attr in [("hidden", fm.FILE_ATTRIBUTE_HIDDEN), ("system", fm.FILE_ATTRIBUTE_SYSTEM),
                           ("cloud placeholder (recall on data access)", fm.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS),
                           ("offline", fm.FILE_ATTRIBUTE_OFFLINE), ("reparse point attribute", fm.FILE_ATTRIBUTE_REPARSE_POINT)]:
            def lstat(p, attr=attr):
                st = real_lstat(p)
                if os.path.normcase(p) == os.path.normcase(t.p("Documents")):
                    return FakeStat(st.st_mode, attr)
                return st
            check(f"a {name} folder is refused", fm.validate_folder(t.p("Documents", "Sub"), t.home, environ={}, lstat=lstat).reason == fm.R_UNSAFE)

        def home_hidden(p):
            st = real_lstat(p)
            return FakeStat(st.st_mode, fm.FILE_ATTRIBUTE_REPARSE_POINT) if os.path.normcase(p) == os.path.normcase(t.home) else st
        check("a home folder that is itself a reparse point is refused", fm.validate_folder(t.p("Documents"), t.home, environ={}, lstat=home_hidden).reason == fm.R_UNSAFE)

        def denied(p):
            raise PermissionError("access denied")
        check("a folder that cannot be inspected is refused", fm.validate_folder(t.p("Documents"), t.home, environ={}, lstat=denied).reason == fm.R_UNSAFE)
        check("a real location that differs (8.3 short name / hidden link) is refused",
              fm.validate_folder(t.p("Documents"), t.home, environ={}, realpath=lambda p: t.p("Desktop")).reason == fm.R_REAL)
        check("a \\\\?\\ form returned by realpath is refused (fail closed)",
              fm.validate_folder(t.p("Documents"), t.home, environ={}, realpath=lambda p: "\\\\?\\" + p).reason == fm.R_REAL)

        def boom(p):
            raise RuntimeError("unexpected")
        check("an unexpected error refuses (fail closed)", fm.validate_folder(t.p("Documents"), t.home, environ={}, realpath=boom).reason == fm.R_ERROR)
        before = snapshot(t.tmp)
        for p in [t.p("Documents"), t.p("Documents", "nope"), t.p("Documents", "SAMMI")]:
            v(p)
        check("checking folders changes nothing on disk", snapshot(t.tmp) == before)
    finally:
        t.close()


def test_search_real_tree():
    section("F. search on a real temporary folder tree")
    t = Tree()
    try:
        docs, desk = t.p("Documents"), t.p("Desktop")
        make(os.path.join(docs, "CV", "Resume_2026.docx"), b"x" * 10)
        make(os.path.join(docs, "Old", "resume_draft.txt"))
        make(os.path.join(docs, "Jobs", "Resume (copy).pdf"))
        make(os.path.join(docs, "notes.txt"))
        make(os.path.join(docs, "رپورٹ resume.txt"))
        make(os.path.join(docs, "Re\u0301sume\u0301 final.txt"))           # decomposed accents (NFD)
        make(os.path.join(docs, "SAMMI", "resume_secret.txt"))              # protected: never found
        make(os.path.join(docs, "SAMMI", "_testing", "resume_log.txt"))
        os.makedirs(os.path.join(docs, "Resumes Folder"))
        make(os.path.join(desk, "RESUME desk.txt"))
        make(os.path.join(t.outside, "resume_outside.txt"))
        t.junction(os.path.join(docs, "OutsideLink"), t.outside)          # junction: never followed
        t.junction(os.path.join(docs, "ProtectedLink"), os.path.join(docs, "SAMMI"))
        deep = docs
        for i in range(8):
            deep = os.path.join(deep, f"level{i + 1}")
        make(os.path.join(deep, "resume_deep.txt"))
        folders = {"documents": docs, "desktop": desk}
        before = snapshot(t.tmp)
        r = fm.search(folders, "resume", t.home, environ={}, project_dir=t.p("nope"))
        found = sorted((m.alias, m.relative) for m in r.matches)
        want = sorted([("desktop", "RESUME desk.txt"), ("documents", "CV\\Resume_2026.docx"), ("documents", "Old\\resume_draft.txt"),
                       ("documents", "Jobs\\Resume (copy).pdf"), ("documents", "رپورٹ resume.txt"), ("documents", "Resumes Folder")])
        check("finds every matching name (files and folders, any case, Unicode) in both folders", found == want, str(found))
        check("folders are marked as folders", [m.is_dir for m in r.matches if m.name == "Resumes Folder"] == [True])
        check("file size comes from the listing (no file opened)", [m.size for m in r.matches if m.name == "Resume_2026.docx"] == [10])
        check("nothing inside SAMMI's protected folder is ever found", not any("secret" in m.name or "resume_log" in m.name for m in r.matches))
        check("junctions are never followed (nothing from outside or through the protected link)",
              not any("outside" in m.name or "secret" in m.name for m in r.matches) and not any("Link" in m.relative for m in r.matches))
        check("a folder deeper than 6 levels is not searched, and the result says so",
              not any("deep" in m.name for m in r.matches) and "depth" in r.stopped and not r.complete, str(r.stopped))
        check("searching changed nothing on disk", snapshot(t.tmp) == before)
        r2 = fm.search(folders, "résumé", t.home, environ={}, project_dir=t.p("nope"))
        check("accented query matches a name stored with decomposed accents (Unicode normalisation)",
              [m.name for m in r2.matches] == ["Re\u0301sume\u0301 final.txt"], str([m.name for m in r2.matches]))
        r3 = fm.search(folders, "RESUME 2026", t.home, environ={}, project_dir=t.p("nope"))
        check("every word must match (multi-word, case-insensitive)", [m.name for m in r3.matches] == ["Resume_2026.docx"])
        r4 = fm.search({"documents": docs}, "resume", t.home, environ={}, project_dir=t.p("nope"), max_depth=10)
        check("with a deeper limit the deep file is found and the search is complete",
              any(m.name == "resume_deep.txt" for m in r4.matches) and r4.complete, str(r4.stopped))
        check("results are in a stable order", [m.relative for m in fm.search(folders, "resume", t.home, environ={}, project_dir=t.p("nope")).matches]
              == [m.relative for m in r.matches])
        r5 = fm.search({"bad": t.p("Documents", "SAMMI"), "documents": docs}, "notes", t.home, environ={}, project_dir=t.p("nope"))
        check("a folder that fails the safety check is skipped and reported; the others are searched",
              r5.folders_refused == ("bad",) and [m.name for m in r5.matches] == ["notes.txt"] and not r5.complete)
        r6 = fm.search({"documents": docs}, "resume", t.home, environ={}, project_dir=t.p("nope"), max_results=2, max_depth=10)
        check("more matches than the result limit: 2 shown, marked incomplete ('results')",
              len(r6.matches) == 2 and "results" in r6.stopped and not r6.complete)
        r7 = fm.search({"documents": docs}, "resume", t.home, environ={}, project_dir=t.p("nope"), max_entries=3)
        check("item limit reached: stops and says so ('entries')", "entries" in r7.stopped and r7.scanned == 3 and not r7.complete)
        r8 = fm.search({"documents": docs}, "resume", t.home, environ={}, project_dir=t.p("nope"), clock=Clock(step=1.0), max_seconds=3.0)
        check("time limit reached: stops and says so ('time')", "time" in r8.stopped and not r8.complete)
        os.makedirs(t.p("Docs2"))
        t.junction(t.p("Docs2", "j"), docs)
        check("an authorized folder that has since become reached through a junction is refused at search time",
              fm.search({"x": t.p("Docs2", "j")}, "resume", t.home, environ={}).folders_refused == ("x",))
    finally:
        t.close()


def test_search_fake_entries():
    section("G. search: attributes, links, unreadable folders and odd names (fake directory entries)")
    root = r"C:\Users\Umer\Documents"
    sub = os.path.join(root, "sub")
    dirs = FakeDirs({
        root: [FakeEntry(root, "report hidden.txt", attrs=fm.FILE_ATTRIBUTE_HIDDEN),
               FakeEntry(root, "report system.txt", attrs=fm.FILE_ATTRIBUTE_SYSTEM),
               FakeEntry(root, "report cloud.txt", attrs=fm.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS),
               FakeEntry(root, "report offline.txt", attrs=fm.FILE_ATTRIBUTE_OFFLINE),
               FakeEntry(root, "report pinned.txt", attrs=fm.FILE_ATTRIBUTE_PINNED),
               FakeEntry(root, "report reparse.txt", attrs=fm.FILE_ATTRIBUTE_REPARSE_POINT),
               FakeEntry(root, "report symlink.txt", symlink=True),
               FakeEntry(root, "report junction", DIR, junction_=True),
               FakeEntry(root, "report reparse dir", DIR, attrs=fm.FILE_ATTRIBUTE_REPARSE_POINT),
               FakeEntry(root, "report locked.txt", stat_error=PermissionError("locked")),
               FakeEntry(root, "report trailing.", ),
               FakeEntry(root, "con.txt"),
               FakeEntry(root, "report \u202eexe.txt"),
               FakeEntry(root, "report ok.txt"),
               FakeEntry(root, "sub", DIR),
               FakeEntry(root, "noaccess", DIR)],
        sub: [FakeEntry(sub, "report in sub.txt")],
        os.path.join(root, "report junction"): [FakeEntry(root, "report behind junction.txt")],
        os.path.join(root, "report reparse dir"): [FakeEntry(root, "report behind reparse.txt")],
        os.path.join(root, "noaccess"): PermissionError("denied"),
    })
    r = fm.search({"documents": root}, "report", r"C:\Users\Umer", environ={}, scandir=dirs, validate=ok_validate)
    names = sorted(m.name for m in r.matches)
    check("only the normal items are found (hidden, system, cloud, offline, pinned, reparse, links all skipped)",
          names == ["report in sub.txt", "report ok.txt"], str(names))
    check("folders behind a junction or reparse point are never listed",
          not any("junction" in p or "reparse" in p for p in dirs.listed), str(dirs.listed))
    check("an item that cannot be read and a folder that cannot be listed are counted", r.unreadable == 2, str(r.unreadable))
    check("names Windows/SAMMI cannot handle safely are skipped and counted", r.skipped_names == 3, str(r.skipped_names))
    check("...so the result is honestly marked incomplete", not r.complete)
    clean = FakeDirs({root: [FakeEntry(root, "a.txt"), FakeEntry(root, "report.txt")]})
    r2 = fm.search({"documents": root}, "report", r"C:\Users\Umer", environ={}, scandir=clean, validate=ok_validate)
    check("a clean folder gives a complete result", r2.complete and [m.name for m in r2.matches] == ["report.txt"] and r2.scanned == 2)
    prot = os.path.join(r"C:\Users\Umer", "Documents", "SAMMI")
    p_dirs = FakeDirs({root: [FakeEntry(root, "SAMMI", DIR), FakeEntry(root, "report.txt")],
                       prot: [FakeEntry(prot, "report secret.txt")]})
    r3 = fm.search({"documents": root}, "report", r"C:\Users\Umer", environ={}, scandir=p_dirs, validate=ok_validate)
    check("the protected SAMMI folder inside Documents is never listed", prot not in p_dirs.listed and [m.name for m in r3.matches] == ["report.txt"])
    check("even a folder named exactly like a query match is not entered when protected (no listing)", r3.complete)
    dl = os.path.join(r"C:\Users\Umer", "Downloads")
    d_dirs = FakeDirs({dl: [FakeEntry(dl, "SAMMI_Vosk_POC", DIR), FakeEntry(dl, "sammi_report", DIR), FakeEntry(dl, "report.zip")]})
    r4 = fm.search({"downloads": dl}, "report", r"C:\Users\Umer", environ={}, scandir=d_dirs, validate=ok_validate)
    check("Downloads\\SAMMI_* folders are neither listed nor returned", [m.name for m in r4.matches] == ["report.zip"] and d_dirs.listed == [dl])
    r5 = fm.search({}, "report", r"C:\Users\Umer", environ={})
    check("no authorized folders -> nothing found, nothing listed", r5.matches == () and r5.scanned == 0)


def test_queries():
    section("H. query rules")
    for q, want in [("resume", ("resume",)), ("  Resume   2026 ", ("resume", "2026")), ("RÉSUMÉ", ("résumé",)), ("رپورٹ", ("رپورٹ",)),
                    ("a b c d e f g h", tuple("abcdefgh")), ("report.docx", ("report.docx",))]:
        check(f"query {q!r} -> {want}", fm.normalize_query(q) == want, str(fm.normalize_query(q)))
    for q in ["", "   ", "*.txt", "res?me", "C:\\Users", "a/b", "a|b", '"quoted"', "<x>", "a b c d e f g h i", "x" * 101,
              "bell\x07", "evil\u202e", "zero\u200bwidth", None, 5, b"resume"]:
        check(f"query {q!r:.30} refused", fm.normalize_query(q) is None)
    check("search with a refused query returns None (nothing is listed)", fm.search({"d": "C:\\x"}, "*.txt", scandir=FakeDirs({})) is None)


def test_spoken_summary():
    section("I. spoken summary never contains a file name or path; incomplete results are said honestly")
    m = fm.Match("documents", "CV\\Resume_2026.docx", "Resume_2026.docx", False, 10, 0.0)
    full = fm.SearchResult((m, m), True, frozenset(), 50, 0, 0, ())
    s = fm.spoken_summary(full)
    check("complete result: counts only", s == "I found 2 matches. They are on screen.", s)
    check("no name, folder alias or path in the spoken text", not any(x in s for x in ("Resume", "CV", "documents", "\\", ".docx")))
    part = fm.SearchResult((m,), False, frozenset({"results", "entries", "time", "depth"}), 20000, 2, 1, ("desktop",))
    s = fm.spoken_summary(part)
    check("incomplete result names every reason", all(x in s for x in ("not complete", "more matches", "too many items", "too long",
                                                                       "too deep", "could not be read", "unusual names", "1 authorized folder failed")), s)
    check("...and still no name, alias or path", not any(x in s for x in ("Resume", "CV", "desktop", "documents", "\\")), s)
    check("one match: singular", fm.spoken_summary(fm.SearchResult((m,), True, frozenset(), 1, 0, 0, ())) == "I found 1 match. They are on screen.")
    check("no match", fm.spoken_summary(fm.SearchResult((), True, frozenset(), 5, 0, 0, ())) == "I found no matching files or folders.")
    check("two refused folders: plural wording", "2 authorized folders failed the safety check, so I did not search them."
          in fm.spoken_summary(fm.SearchResult((), False, frozenset(), 0, 0, 0, ("a", "b"))))
    check("refused query", fm.spoken_summary(None) == "I could not use that search. Please use plain words without symbols.")


def main():
    for t in (test_module_shape, test_names, test_paths, test_protected, test_validate_real_folders, test_search_real_tree,
              test_search_fake_entries, test_queries, test_spoken_summary):
        t()
    print(f"\n{passed} passed, {failed} failed, {skipped} skipped")
    if failed:
        raise SystemExit(1)
    print(f"All {passed} file_manager tests passed.")


if __name__ == "__main__":
    sys.exit(main())
