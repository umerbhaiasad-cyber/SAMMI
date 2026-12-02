"""
test_folder_permission.py -- Milestone 6.1 Phase B: folder grants in permissions.py.

Run:  python test_folder_permission.py
Pure permission tests: temporary permission files only; nothing on disk is searched or changed; no network, no Gemini.
"""

import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

import permissions as p

passed = failed = 0
ROOTS = (r"c:\program files",)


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


TEMP_DIRS = []


def store(folder=None, data=None):
    if folder is None:
        folder = tempfile.mkdtemp(prefix="sammi_fp_")
        TEMP_DIRS.append(folder)
    folder = Path(folder)
    path = folder / "sammi_permissions.json"
    if data is not None:
        path.write_text(json.dumps(data), encoding="utf-8")
    return p.PermissionStore(path, allowed_roots=ROOTS), path


DOCS = r"C:\Users\Umer\Documents"
DESK = r"C:\Users\Umer\Desktop"


def test_names_and_forms():
    section("A. folder names and folder path form")
    for a in ["documents", "docs2", "my_files", "work-2026", "a", "x" * 24]:
        check(f"alias accepted: {a}", p.valid_folder_alias(a))
    for a in ["", "all", "Docs", "my docs", "../x", "a/b", "c:", "x" * 25, "_lead", "-lead", "ümlaut", None, 5, "docs\n"]:
        check(f"alias refused: {a!r}", not p.valid_folder_alias(a))
    for t in [DOCS, r"C:\Users\Umer\رپورٹس", r"d:\data"]:
        check(f"folder form accepted: {t}", p.folder_target_problem(t) is None, str(p.folder_target_problem(t)))
    for t in ["", None, r"\\server\share", r"\\?\C:\Users\Umer", "C:/Users/Umer", r"Users\Umer", r"C:\Users\..\Windows",
              r"C:\Users\.\Umer", "C:\\Users\\\\Umer", r"C:\Users\Umer\x:stream", r"C:\Users\Umer\dots.", " C:\\Users",
              "C:\\Users\\Umer\\a\u202eb", r"C:\Users\Umer\a*b", "C:\\" + "x" * 300, 7]:
        check(f"folder form refused: {t!r:.40}", p.folder_target_problem(t) is not None)


def test_decide():
    section("B. decide(): folder_search only inside authorized folders; M4 order unchanged")
    granted = {"folder_access:documents": DOCS}
    d = p.decide
    check("folder_search:<alias> without a grant -> DENIED, no question",
          d("folder_search:documents").level == p.DENIED and not d("folder_search:documents").ask_user)
    check("folder_search:<alias> with its grant -> TRUSTED", d("folder_search:documents", granted).level == p.TRUSTED)
    check("a grant for one folder does not open another", d("folder_search:desktop", granted).level == p.DENIED)
    check("folder_search:all with no folder -> DENIED (tells how to add one)",
          d("folder_search:all").level == p.DENIED and "/folders add" in d("folder_search:all").reason)
    check("folder_search:all with at least one folder -> TRUSTED", d("folder_search:all", granted).level == p.TRUSTED)
    check("a screenshot or app approval is not a folder grant",
          d("folder_search:all", {"take_screenshot:screen": None, "open_installed_app:spotify": r"c:\program files\s\s.exe"}).level == p.DENIED)
    check("folder_access:<alias> itself is not a runnable action (UNKNOWN)", d("folder_access:documents", granted).level == p.UNKNOWN)
    check("folder grants never make a sensitive kind trusted",
          all(d(f"{k}:documents", granted).level == p.SENSITIVE for k in ("rename_file", "move_file", "delete_file", "overwrite_file")))
    check("denied kinds stay denied", d("run_shell:documents", granted).level == p.DENIED)
    check("developer trusted actions unchanged", d("open_app:chrome").level == p.TRUSTED and d("read_volume:current").level == p.TRUSTED)
    check("no folder kind became sensitive, persistable or developer-trusted (Phase B adds no file changes)",
          not {"folder_search", "folder_access"} & (p.SENSITIVE_KINDS | p.PERSISTABLE_KINDS | p.DENIED_KINDS)
          and not any(x.startswith("folder_") for x in p.DEV_TRUSTED))


def test_store():
    section("C. PermissionStore: enable / disable / list / persist")
    s, path = store()
    check("no folders at the start", s.folders() == {})
    ok, msg = s.enable_folder("documents", DOCS)
    check("enable_folder saves one folder", ok and s.folders() == {"documents": DOCS}, msg)
    saved = json.loads(path.read_text(encoding="utf-8"))
    check("saved as one schema-v1 entry with source user and the folder as target",
          saved["version"] == 1 and saved["trusted_actions"][0]["action_id"] == "folder_access:documents"
          and saved["trusted_actions"][0]["source"] == "user" and saved["trusted_actions"][0]["target"] == DOCS)
    s2 = p.PermissionStore(path, allowed_roots=ROOTS)
    check("it is still there after a restart", s2.folders() == {"documents": DOCS} and s2.warning == "")
    check("the same name twice is refused", not s2.enable_folder("documents", DESK)[0])
    check("the same folder under another name is refused (letter case ignored)", not s2.enable_folder("docs", DOCS.upper())[0])
    for alias, target in [("all", DESK), ("Bad Name", DESK), ("ok", r"\\server\x"), ("ok", "relative\\x"), ("ok", None)]:
        check(f"refused: enable_folder({alias!r}, {target!r})", not s2.enable_folder(alias, target)[0])
    check("...and nothing was added", s2.folders() == {"documents": DOCS})
    s3, _ = store()
    for i in range(p.MAX_FOLDERS):
        s3.enable_folder(f"f{i}", rf"C:\Users\Umer\F{i}")
    check(f"at most {p.MAX_FOLDERS} folders", len(s3.folders()) == p.MAX_FOLDERS and not s3.enable_folder("extra", r"C:\Users\Umer\X")[0])
    s4, path4 = store()
    with mock.patch.object(p.PermissionStore, "_save", side_effect=OSError("disk full")):
        ok, msg = s4.enable_folder("documents", DOCS)
    check("save fails -> NOT authorized", not ok and s4.folders() == {} and not path4.exists(), msg)
    check("approve() can never create a folder grant", not s4.approve("folder_access:documents", DOCS)[0] and s4.folders() == {})
    ok, msg = s2.disable_folder("documents")
    check("disable_folder removes it and saves", ok and s2.folders() == {} and p.PermissionStore(path, allowed_roots=ROOTS).folders() == {})
    check("removing an unknown folder is refused politely", not s2.disable_folder("nope")[0])
    s5, path5 = store()
    s5.enable_folder("documents", DOCS)
    with mock.patch.object(p.PermissionStore, "_save", side_effect=OSError("locked")):
        ok, msg = s5.disable_folder("documents")
    check("remove + save fails: removed in this session at once, warns it may come back",
          not ok and s5.folders() == {} and "may come back" in msg and p.PermissionStore(path5, allowed_roots=ROOTS).folders() == {"documents": DOCS})
    s6, _ = store()
    s6.enable_folder("documents", DOCS)
    s6.enable_feature("take_screenshot:screen")
    n = [e["action_id"] for e in s6.user_entries()].index("folder_access:documents") + 1
    ok, _ = s6.revoke(n)
    check("/untrust <n> removes a folder like any approval; the screenshot switch stays",
          ok and s6.folders() == {} and s6.feature_enabled("take_screenshot:screen"))
    s6.enable_folder("desktop", DESK)
    ok, _ = s6.reset()
    check("/permission-reset removes all folders too", ok and s6.folders() == {} and not s6.feature_enabled("take_screenshot:screen"))
    s7, _ = store(data={"version": 1, "trusted_actions": []})
    s7._storage_unavailable = True
    check("unreadable permission file -> cannot authorize", not s7.enable_folder("documents", DOCS)[0])


def test_loading():
    section("D. loading: forged or broken folder entries are rejected")
    good = {"action_id": "folder_access:documents", "approved_at": "2026-11-11 12:00:00", "source": "user", "target": DOCS}
    bad = [
        dict(good, action_id="folder_access:all"), dict(good, action_id="folder_access:Docs"),
        dict(good, action_id="folder_access:forged", source="developer"), dict(good, action_id="folder_access:nosource", source=None),
        dict(good, target=r"\\server\share"), dict(good, target="relative\\x"),
        dict(good, target=r"C:\Users\..\Windows"), dict(good, target=None), dict(good, target=5), dict(good, approved_at=""),
        dict(good, action_id="folder_access:x" + "y" * 30),
    ]
    s, _ = store(data={"version": 1, "trusted_actions": [good] + bad})
    check("only the valid folder entry is kept", s.folders() == {"documents": DOCS}, str(s.folders()))
    check("a warning tells that entries were ignored", "were not valid" in s.warning)
    s2, _ = store(data={"version": 1, "trusted_actions": [dict(good, target=r"C:\Windows")]})
    check("a forged but well-formed target loads (the disk check before every search refuses it; see test_main_files)",
          s2.folders() == {"documents": r"C:\Windows"})
    check("existing installed-app entries still load next to folders",
          store(data={"version": 1, "trusted_actions": [good, {"action_id": "open_installed_app:spotify", "approved_at": "x",
                                                            "source": "user", "target": r"c:\program files\spotify\spotify.exe"}]})[0].user_trusted_ids()
          == {"folder_access:documents", "open_installed_app:spotify"})


def main():
    try:
        for t in (test_names_and_forms, test_decide, test_store, test_loading):
            t()
    finally:
        import shutil
        for d in TEMP_DIRS:
            shutil.rmtree(d, ignore_errors=True)
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME FOLDER PERMISSION TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} folder permission tests passed.")


if __name__ == "__main__":
    main()
