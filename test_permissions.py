"""
test_permissions.py -- tests permissions.py (Milestone 4, Step 1).

No internet, no Gemini, no apps opened. Everything uses temporary folders, so your real
sammi_permissions.json, sammi_memory.json and sammi_settings.json are never touched.
Windows paths are only TEXT here (nothing is looked up on the disk), so this runs on Linux and Windows.

Run:  python test_permissions.py
"""

import ast
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

import permissions as p

passed = 0
failed = 0

ROOTS = (r"C:\Program Files", r"C:\Program Files (x86)", r"C:\Users\umer\AppData\Local\Programs")
SPOTIFY = r"C:\Program Files\Spotify\Spotify.exe"
SPOTIFY_LOWER = SPOTIFY.lower()
VLC = r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"
EVIL = r"C:\Program Files\Evil\Spotify.exe"


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def section(title):
    print(f"\n== {title}")


def new_store(folder, content=None):
    path = Path(folder) / "sammi_permissions.json"
    if content is not None:
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return p.PermissionStore(path, allowed_roots=ROOTS), path


def entry(action_id, target=SPOTIFY_LOWER, source="user", approved_at="2026-11-05 11:00:00"):
    return {"action_id": action_id, "approved_at": approved_at, "source": source, "target": target}


def file_ids(path):
    return [e["action_id"] for e in json.loads(Path(path).read_text(encoding="utf-8"))["trusted_actions"]]


def test_action_ids():
    section("A. action_id checking")
    check("clean id stays the same", p.normalize_action_id("open_app:chrome") == "open_app:chrome")
    check("case and spaces are tidied", p.normalize_action_id("  Open_Installed_App :  Spotify   Free ") == "open_installed_app:spotify free")
    check("make_action_id works", p.make_action_id("open_installed_app", "Spotify") == "open_installed_app:spotify")
    bad = ["", "open_app", ":chrome", "open_app:", None, 5, ["open_app:chrome"], b"open_app:chrome",
           "open_app:../x", "open_app:..", "open_app:a/b", "open_app:a\\b", "open_app:C:\\x",
           "open_app:x; calc", "open_app:x && calc", "open_app:x|y", 'open_app:"x"', "open_app:$(calc)",
           "open_app:x\ncalc", "open_app:x\rcalc", "open_app:x\tcalc", "open_app:x\x00calc", "open_app:x\x7fcalc",
           "open_app:\u212aal",            # Kelvin sign: would turn into a plain 'k' if lower-cased
           "open_app:caf\u00e9", "open_app:\u202etxt.exe",  # non-ASCII / right-to-left override
           "open_app:" + "a" * 65, "Open App:chrome", "1open:chrome", "open_app:-x", "open_app: .x",
           "open_app:" + " " * 300 + "x"]
    for b in bad:
        check(f"invalid id rejected: {b!r}", p.normalize_action_id(b) is None)
    check("make_action_id rejects a path as name", p.make_action_id("open_installed_app", "..\\..\\evil") is None)
    check("make_action_id rejects non-text", p.make_action_id("open_app", None) is None)


def test_classification():
    section("B. classification")
    with tempfile.TemporaryDirectory() as d:
        store, _ = new_store(d)
        c = store.classify
        r = c("open_app:chrome")
        check("developer trusted app -> TRUSTED, runs directly", r.level == p.TRUSTED and r.run_directly and not r.ask_user)
        for i in sorted(p.DEV_TRUSTED):
            check(f"developer list item is TRUSTED: {i}", c(i).level == p.TRUSTED)
        r = c("open_installed_app:spotify", SPOTIFY)
        check("new installed app -> NEW_ACTION (ask once, can remember)", r.level == p.NEW_ACTION and r.ask_user and r.can_remember and not r.run_directly)
        r = c("delete_file:report.pdf")
        check("sensitive -> SENSITIVE (ask every time, cannot remember)", r.level == p.SENSITIVE and r.ask_user and not r.can_remember and not r.run_directly)
        for k in sorted(p.SENSITIVE_KINDS):
            check(f"sensitive kind: {k}", c(f"{k}:x").level == p.SENSITIVE)
        r = c("control_app:spotify")
        check("unknown kind -> UNKNOWN, nothing runs, no question", r.level == p.UNKNOWN and not r.run_directly and not r.ask_user and not r.can_remember)
        r = c("run_shell:calc")
        check("denied kind -> DENIED, nothing runs, no question", r.level == p.DENIED and not r.run_directly and not r.ask_user and not r.can_remember)
        for k in sorted(p.DENIED_KINDS):
            check(f"denied kind: {k}", c(f"{k}:x").level == p.DENIED)
        check("broken id -> UNKNOWN", c("not an id").level == p.UNKNOWN and c(None).level == p.UNKNOWN)
        check("read_time other than 'now' is not trusted", c("read_time:tomorrow").level == p.UNKNOWN)
        check("open_app that is not in the developer list is UNKNOWN (deny), not trusted, not asked", c("open_app:spotify").level == p.UNKNOWN)
        check("open_site that is not in the developer list is UNKNOWN", c("open_site:evil").level == p.UNKNOWN)
        check("upper case id gets the same decision as lower case", c("OPEN_APP:Chrome").level == p.TRUSTED)
        check("an extra target does not change a developer decision", c("open_app:chrome", EVIL).level == p.TRUSTED)


def test_user_trust():
    section("C. user-approved trusted actions (installed apps, tied to the target)")
    with tempfile.TemporaryDirectory() as d:
        store, path = new_store(d)
        ok, _ = store.approve("open_installed_app:spotify", SPOTIFY)
        check("approving a NEW_ACTION works", ok and store.classify("open_installed_app:spotify", SPOTIFY).level == p.TRUSTED)
        saved = json.loads(path.read_text(encoding="utf-8"))["trusted_actions"]
        check("it is saved with source=user and the lower-case target", len(saved) == 1 and saved[0]["source"] == "user"
              and saved[0]["target"] == SPOTIFY_LOWER and saved[0]["action_id"] == "open_installed_app:spotify")
        check("approval is for THAT app only", store.classify("open_installed_app:discord", SPOTIFY).level == p.NEW_ACTION)
        check("approval does not give control of the app", store.classify("control_app:spotify", SPOTIFY).level == p.UNKNOWN)
        check("approval does not give file actions", store.classify("delete_file:spotify").level == p.SENSITIVE)
        check("approval does not give shell", store.classify("run_shell:spotify").level == p.DENIED)
        ok, msg = store.approve("open_installed_app:spotify", SPOTIFY)
        check("approving again is harmless", ok and "already" in msg and file_ids(path) == ["open_installed_app:spotify"])
        ok, msg = store.approve("open_app:chrome")
        check("approving a developer-trusted action adds nothing to the user list", ok and "already" in msg and len(store.user_entries()) == 1)


def test_target_binding():
    section("D. an approval is tied to the exact target")
    with tempfile.TemporaryDirectory() as d:
        store, path = new_store(d)
        store.approve("open_installed_app:spotify", SPOTIFY)
        r = store.classify("open_installed_app:spotify", EVIL)
        check("same name, DIFFERENT target -> NEW_ACTION again (not trusted, not run)", r.level == p.NEW_ACTION and not r.run_directly and r.ask_user)
        check("the reason says the place changed", "different place" in r.reason)
        r = store.classify("open_installed_app:spotify")
        check("same name, NO target -> UNKNOWN (nothing runs)", r.level == p.UNKNOWN and not r.run_directly and not r.ask_user)
        check("different letter case in the path is the same file", store.classify("open_installed_app:spotify", SPOTIFY.upper()).level == p.TRUSTED)
        r = store.classify("open_installed_app:spotify", r"C:\Users\umer\Downloads\Spotify.exe")
        check("an earlier approval does not make an unsafe target safe -> DENIED", r.level == p.DENIED and not r.ask_user)
        r = store.classify("open_installed_app:spotify", r"C:\Program Files\Spotify\cmd.exe")
        check("a blocked program is DENIED even for an approved name", r.level == p.DENIED)

        ok, _ = store.approve("open_installed_app:spotify", EVIL)
        check("Umer approving the NEW location replaces the old one (still one entry)",
              ok and len(store.user_entries()) == 1 and store.classify("open_installed_app:spotify", EVIL).level == p.TRUSTED)
        check("...and the old location is no longer trusted", store.classify("open_installed_app:spotify", SPOTIFY).level == p.NEW_ACTION)
        check("file has exactly one entry with the new target", json.loads(path.read_text(encoding="utf-8"))["trusted_actions"][0]["target"] == EVIL.lower())

        s2 = p.PermissionStore(path, allowed_roots=ROOTS)
        check("the binding survives a restart", s2.classify("open_installed_app:spotify", EVIL).level == p.TRUSTED
              and s2.classify("open_installed_app:spotify", SPOTIFY).level == p.NEW_ACTION)

        before = path.read_bytes()
        for t in [None, "", r"C:\Users\umer\Downloads\x.exe", r"C:\Windows\System32\cmd.exe", r"\\server\share\x.exe", "calc"]:
            ok, _ = store.approve("open_installed_app:vlc", t)
            check(f"approve with an unsafe/missing target is refused: {t!r}", not ok)
        check("refused approvals wrote nothing", path.read_bytes() == before and len(store.user_entries()) == 1)


def test_refusals():
    section("E. approve() refuses everything that is not a NEW_ACTION")
    with tempfile.TemporaryDirectory() as d:
        store, path = new_store(d)
        for aid in ["delete_file:report.pdf", "send_message:ali", "sim_delete:test.txt", "run_shell:calc",
                    "control_app:spotify", "read_time:tomorrow", "garbage", "", None, "open_app:../evil",
                    "open_installed_app:a/b", "open_app:spotify", "open_site:evil"]:
            ok, _ = store.approve(aid, SPOTIFY)
            check(f"refused: {aid!r}", not ok)
        check("nothing was written", not path.exists() and store.user_entries() == [])
        store.approve("open_installed_app:spotify", SPOTIFY)
        for aid in ["delete_file:report.pdf", "send_message:ali"]:
            check(f"after a trusted app exists, still SENSITIVE: {aid}", store.classify(aid, SPOTIFY).level == p.SENSITIVE)
            check(f"SENSITIVE approve still refused: {aid}", store.approve(aid, SPOTIFY)[0] is False)
        check("only the app is in the file", file_ids(path) == ["open_installed_app:spotify"])


def test_sensitive_beats_trusted():
    section("F. SENSITIVE / DENIED beat every trusted list")
    check("decide(): sensitive id inside user_trusted is still SENSITIVE",
          p.decide("delete_file:x", {"delete_file:x": SPOTIFY_LOWER}).level == p.SENSITIVE)
    check("decide(): denied id inside user_trusted is still DENIED",
          p.decide("run_shell:x", {"run_shell:x": SPOTIFY_LOWER}).level == p.DENIED)
    check("decide(): unknown id inside user_trusted is still UNKNOWN",
          p.decide("control_app:x", {"control_app:x": SPOTIFY_LOWER}).level == p.UNKNOWN)
    check("decide(): open_app inside user_trusted is still UNKNOWN",
          p.decide("open_app:x", {"open_app:x": SPOTIFY_LOWER}, SPOTIFY, ROOTS).level == p.UNKNOWN)
    with tempfile.TemporaryDirectory() as d:
        store, _ = new_store(d)
        store._user.append(entry("delete_file:x"))  # simulate a corrupted in-memory list
        check("store.classify: even a forced entry cannot make delete trusted", store.classify("delete_file:x").level == p.SENSITIVE)
    with mock.patch.object(p, "DEV_TRUSTED", frozenset({"delete_file:x", "open_app:chrome"})):
        check("even if the developer list wrongly contained a sensitive id, it stays SENSITIVE",
              p.decide("delete_file:x").level == p.SENSITIVE)


def test_persistence():
    section("G. persistence")
    with tempfile.TemporaryDirectory() as d:
        store, path = new_store(d)
        check("missing file: empty list, no warning, nothing created", store.user_entries() == [] and store.warning == "" and not path.exists())
        store.approve("open_installed_app:spotify", SPOTIFY)
        store.approve("open_installed_app:vlc media player", VLC)
        s2 = p.PermissionStore(path, allowed_roots=ROOTS)
        check("approvals survive a restart", s2.classify("open_installed_app:spotify", SPOTIFY).level == p.TRUSTED
              and s2.classify("open_installed_app:vlc media player", VLC).level == p.TRUSTED)
        data = json.loads(path.read_text(encoding="utf-8"))
        check("file has a version", data["version"] == 1)
        check("each entry has only action_id, approved_at, source, target",
              all(set(e) == {"action_id", "approved_at", "source", "target"} for e in data["trusted_actions"]))
        check("no temp files left", [x.name for x in Path(d).iterdir()] == ["sammi_permissions.json"])

        ok, msg = s2.revoke("1")
        check("revoke removes approval number 1", ok and s2.classify("open_installed_app:spotify", SPOTIFY).level == p.NEW_ACTION)
        s3 = p.PermissionStore(path, allowed_roots=ROOTS)
        check("a revoked permission stays revoked after restart", s3.classify("open_installed_app:spotify", SPOTIFY).level == p.NEW_ACTION
              and s3.classify("open_installed_app:vlc media player", VLC).level == p.TRUSTED)
        before = path.read_bytes()
        for arg in ["0", "9", "-1", "abc", "", "1.5", None]:
            ok, _ = s3.revoke(arg)
            check(f"revoke({arg!r}) is refused safely", not ok)
        check("bad revoke numbers change nothing", path.read_bytes() == before)

        ok, _ = s3.reset()
        check("reset removes all user approvals", ok and p.PermissionStore(path, allowed_roots=ROOTS).user_entries() == [])
        check("reset keeps developer defaults", s3.classify("open_app:chrome").level == p.TRUSTED)
        ok, _ = s3.reset()
        check("reset on an empty list is handled", not ok)


def test_developer_not_removable():
    section("H. developer trusted actions cannot be removed")
    with tempfile.TemporaryDirectory() as d:
        store, path = new_store(d)
        ok, _ = store.revoke("1")
        check("revoke 1 with an empty user list does not touch developer defaults", not ok and store.classify("open_app:chrome").level == p.TRUSTED)
        store.approve("open_installed_app:spotify", SPOTIFY)
        store.reset()
        check("reset keeps every developer item", all(store.classify(i).level == p.TRUSTED for i in p.DEV_TRUSTED))
        check("developer ids listed separately from user ids", "open_app:chrome" in store.developer_ids() and store.user_entries() == [])


def test_broken_files():
    section("I. broken files")
    cases = {
        "not JSON": "this is not json {{{",
        "a list": "[1, 2]",
        "trusted_actions is not a list": '{"version": 1, "trusted_actions": "oops"}',
        "missing schema version": '{"trusted_actions": []}',
        "unsupported schema version": '{"version": 2, "trusted_actions": []}',
        "boolean schema version": '{"version": true, "trusted_actions": []}',
    }
    for label, content in cases.items():
        with tempfile.TemporaryDirectory() as d:
            store, path = new_store(d, content)
            backups = [x for x in Path(d).iterdir() if ".corrupt-" in x.name]
            check(f"{label}: nothing trusted, warning, copy kept", store.user_entries() == [] and store.warning != ""
                  and len(backups) == 1 and backups[0].read_text(encoding="utf-8") == content)
            check(f"{label}: developer defaults still work", store.classify("open_app:chrome").level == p.TRUSTED)
            ok, _ = store.approve("open_installed_app:spotify", SPOTIFY)
            check(f"{label}: can save again afterwards", ok and file_ids(path) == ["open_installed_app:spotify"])
    with tempfile.TemporaryDirectory() as d:
        store, path = new_store(d, "")
        check("empty file: no warning, nothing trusted, nothing moved", store.warning == "" and store.user_entries() == [] and [x.name for x in Path(d).iterdir()] == ["sammi_permissions.json"])
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_permissions.json"
        path.write_bytes(b"\xff\xfe\x00bad bytes \x80\x81")
        store = p.PermissionStore(path, allowed_roots=ROOTS)
        check("not UTF-8: handled, warning, copy kept", store.user_entries() == [] and store.warning != ""
              and any(".corrupt-" in x.name for x in Path(d).iterdir()))
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_permissions.json"
        path.write_text("{{ broken", encoding="utf-8")
        (Path(d) / "sammi_permissions.corrupt-X.json").write_text("older", encoding="utf-8")
        store = p.PermissionStore(path, allowed_roots=ROOTS)
        check("an older backup is not overwritten", (Path(d) / "sammi_permissions.corrupt-X.json").read_text(encoding="utf-8") == "older")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_permissions.json"
        content = '{"version": 2, "trusted_actions": []}'
        path.write_text(content, encoding="utf-8")
        with mock.patch("permissions.os.replace", side_effect=PermissionError("locked")):
            store = p.PermissionStore(path, allowed_roots=ROOTS)
            before = path.read_bytes()
            ok, _ = store.approve("open_installed_app:spotify", SPOTIFY)
        check("unsupported schema cannot be overwritten when quarantine fails",
              not ok and store.user_entries() == [] and path.read_bytes() == before)


def test_invalid_entries():
    section("J. invalid entries are rejected")
    good = entry("open_installed_app:spotify")
    bad = [
        entry("delete_file:report.pdf"),
        entry("run_shell:calc"),
        entry("control_app:spotify"),
        entry("open_app:chrome"),                       # developer items do not live in the user file
        entry("open_site:evil"),
        entry("open_installed_app:../x"),
        entry("open_installed_app:Spotify"),            # not in clean form
        entry("open_installed_app:spotify", source="gemini"),
        entry("open_installed_app:vlc", source="developer"),
        entry("open_installed_app:vlc", approved_at=""),
        entry("open_installed_app:vlc", approved_at=123),
        {"action_id": "open_installed_app:vlc", "approved_at": "x", "source": "user"},   # no target
        entry("open_installed_app:vlc", target=None),
        entry("open_installed_app:vlc", target=""),
        entry("open_installed_app:vlc", target=r"C:\Program Files\VLC\VLC.exe"),         # not lower case = not clean
        entry("open_installed_app:vlc", target=r"c:\program files\vlc\..\..\x.exe"),
        entry("open_installed_app:vlc", target=r"c:\program files\vlc\vlc.bat"),
        entry("open_installed_app:vlc", target=r"c:\program files\vlc\cmd.exe"),
        entry("open_installed_app:vlc", target=r"\\server\share\vlc.exe"),
        entry("open_installed_app:vlc", target="vlc.exe"),
        "just text",
        5,
        None,
    ]
    with tempfile.TemporaryDirectory() as d:
        content = json.dumps({"version": 1, "trusted_actions": [good] + bad})
        store, path = new_store(d, content)
        check("only the valid entry is trusted", store.user_trusted_ids() == frozenset({"open_installed_app:spotify"}))
        check("a warning says entries were ignored", "not valid" in store.warning)
        check("the file is not changed just by loading", path.read_text(encoding="utf-8") == content)
        check("a rejected sensitive entry is not trusted", store.classify("delete_file:report.pdf").level == p.SENSITIVE)
        store.approve("open_installed_app:vlc", VLC)
        rejected_copies = [x for x in Path(d).iterdir() if ".rejected-" in x.name]
        check("before the first save, the original file is copied", len(rejected_copies) == 1 and rejected_copies[0].read_text(encoding="utf-8") == content)
        check("the saved file now has only valid entries", file_ids(path) == ["open_installed_app:spotify", "open_installed_app:vlc"])
    with tempfile.TemporaryDirectory() as d:
        store, _ = new_store(d, {"version": 1, "trusted_actions": [good, dict(good)]})
        check("duplicate entries are merged", len(store.user_entries()) == 1)
    with tempfile.TemporaryDirectory() as d:
        outside = entry("open_installed_app:tool", target=r"c:\users\umer\downloads\tool.exe")
        store, _ = new_store(d, {"version": 1, "trusted_actions": [outside]})
        check("a well-formed entry OUTSIDE the install folders loads, but is never trusted (checked on every decision)",
              store.classify("open_installed_app:tool", r"C:\Users\umer\Downloads\tool.exe").level == p.DENIED)


def test_failed_save():
    section("K. a failed save never grants permission")
    with tempfile.TemporaryDirectory() as d:
        store, path = new_store(d)
        with mock.patch("permissions.os.replace", side_effect=OSError("disk locked")):
            ok, msg = store.approve("open_installed_app:spotify", SPOTIFY)
        check("approve returns not-ok and says it was not granted", not ok and "did not grant" in msg)
        check("the app is still NEW_ACTION", store.classify("open_installed_app:spotify", SPOTIFY).level == p.NEW_ACTION)
        check("no file and no temp file left", list(Path(d).iterdir()) == [])

        store.approve("open_installed_app:spotify", SPOTIFY)
        before = path.read_bytes()
        with mock.patch("permissions.os.replace", side_effect=OSError("disk locked")):
            ok, _ = store.approve("open_installed_app:spotify", EVIL)
            check("failed re-approval at a new location: the old location stays, the new one is not granted", not ok
                  and store.classify("open_installed_app:spotify", SPOTIFY).level == p.TRUSTED
                  and store.classify("open_installed_app:spotify", EVIL).level == p.NEW_ACTION)
            ok, _ = store.revoke("1")
            check("failed revoke: permission is kept (not removed), and the user is told", not ok
                  and store.classify("open_installed_app:spotify", SPOTIFY).level == p.TRUSTED)
            ok, _ = store.reset()
            check("failed reset: nothing removed", not ok and len(store.user_entries()) == 1)
        check("the file on disk is unchanged after failed saves", path.read_bytes() == before)
        check("no temp files left", [x.name for x in Path(d).iterdir()] == ["sammi_permissions.json"])

    with tempfile.TemporaryDirectory() as d:
        store, path = new_store(d)
        with mock.patch("permissions.tempfile.mkstemp", side_effect=PermissionError("read-only folder")):
            ok, _ = store.approve("open_installed_app:spotify", SPOTIFY)
        check("cannot create the temp file: not granted", not ok and store.classify("open_installed_app:spotify", SPOTIFY).level == p.NEW_ACTION)


def test_fail_safe():
    section("L. fail-safe: errors mean deny")
    with mock.patch.object(p, "normalize_action_id", side_effect=RuntimeError("boom")):
        r = p.decide("open_app:chrome")
        check("decide(): an internal error gives UNKNOWN (deny)", r.level == p.UNKNOWN and not r.run_directly and not r.ask_user)
        with tempfile.TemporaryDirectory() as d:
            store, path = new_store(d)
            r = store.classify("open_app:chrome")
            try:
                ok, msg = store.approve("open_installed_app:spotify", SPOTIFY)
                raised = False
            except Exception:  # noqa: BLE001
                ok, msg, raised = True, "", True
            check("store.classify(): an internal error gives UNKNOWN (deny)", r.level == p.UNKNOWN and not r.run_directly)
            check("approve() during an internal error never raises and grants nothing", not raised and not ok and not path.exists())
    with tempfile.TemporaryDirectory() as d:
        store, _ = new_store(d)
        with mock.patch.object(p, "decide", side_effect=RuntimeError("boom")):
            check("store.classify() never raises", store.classify("open_app:chrome").level == p.UNKNOWN)
    with mock.patch.object(p, "check_app_target", side_effect=RuntimeError("boom")):
        r = p.decide("open_installed_app:spotify", {}, SPOTIFY, ROOTS)
        check("an error while checking a target gives UNKNOWN (deny)", r.level == p.UNKNOWN and not r.run_directly)
    check("decide(): a wrong type for user_trusted gives UNKNOWN (deny), not a crash",
          p.decide("open_installed_app:spotify", frozenset({"open_installed_app:spotify"}), SPOTIFY, ROOTS).level == p.UNKNOWN)
    unreadable = mock.patch.object(Path, "read_text", side_effect=PermissionError("locked"))
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_permissions.json"
        path.write_text(json.dumps({"version": 1, "trusted_actions": [entry("open_installed_app:spotify")]}), encoding="utf-8")
        with unreadable:
            store = p.PermissionStore(path, allowed_roots=ROOTS)
        before = path.read_bytes()
        ok, _ = store.approve("open_installed_app:vlc", VLC)
        check("unreadable file: nothing is trusted, file is not moved", store.user_entries() == [] and "could not read" in store.warning and path.exists())
        check("unreadable permission data cannot be overwritten by a new approval", not ok and path.read_bytes() == before)


def test_limit():
    section("M. size limit")
    with tempfile.TemporaryDirectory() as d:
        store, _ = new_store(d)
        with mock.patch.object(p, "MAX_USER_TRUSTED", 3):
            for i in range(3):
                check(f"approve #{i + 1}", store.approve(f"open_installed_app:app{i}", rf"C:\Program Files\App{i}\app{i}.exe")[0])
            ok, msg = store.approve("open_installed_app:app9", r"C:\Program Files\App9\app9.exe")
            check("the 4th approval is refused when the list is full", not ok and "full" in msg and len(store.user_entries()) == 3)
            ok, _ = store.approve("open_installed_app:app0", r"C:\Program Files\Other\app0.exe")
            check("moving an existing app to a new location still works when the list is full", ok and len(store.user_entries()) == 3)


def test_target_validation():
    section("N. shortcut target validation (check_app_target)")
    good = [SPOTIFY, VLC, r"C:\Users\umer\AppData\Local\Programs\Microsoft VS Code\Code.exe",
            r"c:\program files\app\app.exe", r"C:\Program Files\My App v2.1\My-App_x64.exe"]
    for t in good:
        ok, _, canon = p.check_app_target(t, ROOTS)
        check(f"accepted: {t}", ok and canon == t.lower())
    bad = {
        "empty": "", "None": None, "number": 5, "bytes": b"C:\\Program Files\\a.exe", "list": [SPOTIFY],
        "relative": r"Spotify\Spotify.exe", "just a name": "spotify.exe", "drive-relative": r"C:Program Files\a.exe",
        "UNC share": r"\\server\share\Program Files\a.exe", "device prefix": r"\\?\C:\Program Files\a.exe",
        "forward slashes": "C:/Program Files/a.exe", "mixed slashes": "C:\\Program Files/App\\a.exe",
        "dot-dot": r"C:\Program Files\App\..\..\Windows\System32\calc.exe",
        "dot-dot inside": r"C:\Program Files\..\Program Files\App\a.exe", "single dot": r"C:\Program Files\.\a.exe",
        "double backslash": "C:\\Program Files\\\\a.exe", "ends with backslash": "C:\\Program Files\\App\\",
        "stream": r"C:\Program Files\App\a.exe:evil", "stream data": r"C:\Program Files\App\a.exe::$DATA",
        "trailing space": r"C:\Program Files\App\a.exe ", "leading space": r" C:\Program Files\App\a.exe",
        "trailing dot": r"C:\Program Files\App\a.exe.", "folder ends with space": "C:\\Program Files\\App \\a.exe",
        "folder ends with dot": r"C:\Program Files\App.\a.exe",
        "env variable": r"%ProgramFiles%\App\a.exe", "quote": 'C:\\Program Files\\"App"\\a.exe', "ampersand": r"C:\Program Files\A&B\a.exe",
        "semicolon": r"C:\Program Files\a;b\a.exe", "pipe": r"C:\Program Files\a|b\a.exe", "caret": r"C:\Program Files\a^b\a.exe",
        "dollar": r"C:\Program Files\$x\a.exe", "backtick": "C:\\Program Files\\`x\\a.exe", "wildcard": r"C:\Program Files\*\a.exe",
        "new line": "C:\\Program Files\\App\\a.exe\ncalc", "tab": "C:\\Program Files\\App\\a\t.exe", "NUL": "C:\\Program Files\\App\\a\x00.exe",
        "right-to-left override": "C:\\Program Files\\App\\a\u202eexe.txt",
        "zero-width space": "C:\\Program Files\\App\\a\u200b.exe",
        "too long": "C:\\Program Files\\" + "a" * 300 + ".exe",
        ".lnk": r"C:\Program Files\App\a.lnk", ".bat": r"C:\Program Files\App\a.bat", ".cmd": r"C:\Program Files\App\a.cmd",
        ".ps1": r"C:\Program Files\App\a.ps1", ".vbs": r"C:\Program Files\App\a.vbs", ".js": r"C:\Program Files\App\a.js",
        ".msi": r"C:\Program Files\App\a.msi", ".dll": r"C:\Program Files\App\a.dll", ".com": r"C:\Program Files\App\a.com",
        ".scr": r"C:\Program Files\App\a.scr", "no extension": r"C:\Program Files\App\a", "folder": r"C:\Program Files\App",
        "only .exe": r"C:\Program Files\App\.exe", "exe in the middle": r"C:\Program Files\App\a.exe.txt",
        "outside install folders": r"C:\Users\umer\Downloads\setup.exe", "System32": r"C:\Windows\System32\calc.exe",
        "temp": r"C:\Users\umer\AppData\Local\Temp\a.exe", "Roaming": r"C:\Users\umer\AppData\Roaming\Spotify\Spotify.exe",
        "root only": r"C:\Program Files", "root with slash": "C:\\Program Files\\",
        "folder prefix trick": r"C:\Program Files Evil\a.exe", "x86 prefix trick": r"C:\Program Files (x86)Evil\a.exe",
        "other drive": r"D:\Program Files\App\a.exe",
        "reserved name": r"C:\Program Files\App\con.exe", "reserved name com1": r"C:\Program Files\App\COM1.exe",
    }
    for label, t in bad.items():
        ok, why, canon = p.check_app_target(t, ROOTS)
        check(f"refused ({label})", not ok and canon is None and why != "")
    for exe in sorted(p.BLOCKED_TARGET_NAMES):
        ok, _, _ = p.check_app_target(rf"C:\Program Files\App\{exe}", ROOTS)
        check(f"blocked program refused even in Program Files: {exe}", not ok)
    check("blocked names are matched in any letter case", not p.check_app_target(r"C:\Program Files\App\PowerShell.EXE", ROOTS)[0]
          and not p.check_app_target(r"C:\Program Files\App\CMD.exe", ROOTS)[0])
    check("a program that merely CONTAINS a blocked name is fine", p.check_app_target(r"C:\Program Files\App\mycmd.exe", ROOTS)[0]
          and p.check_app_target(r"C:\Program Files\App\python-ide.exe", ROOTS)[0])
    check("shortcut with arguments is refused", not p.check_app_target(SPOTIFY, ROOTS, arguments="--evil")[0]
          and not p.check_app_target(SPOTIFY, ROOTS, arguments="/c calc")[0])
    check("shortcut with empty or blank arguments is fine", p.check_app_target(SPOTIFY, ROOTS, arguments="")[0]
          and p.check_app_target(SPOTIFY, ROOTS, arguments="   ")[0])
    check("arguments that are not text are refused", not p.check_app_target(SPOTIFY, ROOTS, arguments=None)[0])
    check("the Program Files root itself is not a program", not p.check_app_target(r"C:\Program Files\x", ROOTS)[0])

    section("N2. install-folder list (roots)")
    check("no roots -> nothing accepted", not p.check_app_target(SPOTIFY, ())[0] and not p.check_app_target(SPOTIFY, None)[0])
    check("a whole drive is not accepted as a root", not p.check_app_target(SPOTIFY, ("C:\\", "C:"))[0])
    check("a root with '..' is ignored", not p.check_app_target(SPOTIFY, (r"C:\Program Files\..\Program Files",))[0])
    check("a root with '/' is ignored", not p.check_app_target(SPOTIFY, ("C:/Program Files",))[0])
    check("roots are matched without caring about case or a trailing backslash", p.check_app_target(SPOTIFY, ("c:\\PROGRAM FILES\\",))[0])
    check("a bad root next to a good one does not break the good one", p.check_app_target(SPOTIFY, (None, 5, "x", r"C:\Program Files"))[0])
    check("default roots: Program Files + (x86)", p.default_app_roots({}) == ("c:\\program files", "c:\\program files (x86)"))
    check("default roots add LocalAppData\\Programs only for a normal user path",
          p.default_app_roots({"LOCALAPPDATA": r"C:\Users\umer\AppData\Local"})[-1] == r"c:\users\umer\appdata\local\programs")
    for weird in [r"C:\Temp", r"D:\evil", r"C:\Users\umer\AppData\Local\..\..", "", None, 5]:
        check(f"default roots ignore a strange LOCALAPPDATA: {weird!r}", p.default_app_roots({"LOCALAPPDATA": weird}) == ("c:\\program files", "c:\\program files (x86)"))
    check("an environment variable cannot move Program Files elsewhere", p.default_app_roots({"ProgramFiles": r"C:\Users\umer\Downloads"}) == ("c:\\program files", "c:\\program files (x86)"))
    check("SystemDrive D: is used when valid", p.default_app_roots({"SystemDrive": "D:"})[0] == "d:\\program files")
    check("a strange SystemDrive falls back to C:", p.default_app_roots({"SystemDrive": r"C:\evil"})[0] == "c:\\program files")


def test_security_of_the_file_itself():
    section("O. the module cannot run commands or call the AI")
    tree = ast.parse(Path(p.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    check("it only imports standard library modules", imported <= {"json", "os", "re", "shutil", "tempfile", "unicodedata", "collections", "datetime", "pathlib"}, str(imported))
    check("it imports no AI, web, process or system-call module", not imported & {
        "subprocess", "webbrowser", "brain", "google", "genai", "requests", "urllib", "http", "socket", "ctypes", "tools", "main", "importlib"})
    builtin_calls = set()  # eval(...), exec(...)  -> a plain name
    method_calls = set()   # os.system(...), re.compile(...)  -> name after a dot
    shell_true = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                builtin_calls.add(f.id)
            elif isinstance(f, ast.Attribute):
                method_calls.add(f.attr)
            shell_true |= any(k.arg == "shell" for k in node.keywords)
    for name in ["eval", "exec", "compile", "__import__", "open", "input", "getattr", "setattr", "globals", "locals"]:
        check(f"permissions.py never calls the built-in {name}()", name not in builtin_calls)
    for name in ["system", "startfile", "popen", "Popen", "run", "call", "check_output", "check_call", "spawn", "execv", "load_module"]:
        check(f"permissions.py never calls .{name}()", name not in method_calls)
    check("permissions.py never uses shell=...", not shell_true)
    check("the public API has no function that adds trust from text", not any(
        hasattr(p, n) for n in ["trust_from_text", "auto_trust", "approve_all", "trust_everything"]))


def test_other_files_untouched():
    section("P. other files are never touched")
    with tempfile.TemporaryDirectory() as d:
        mem = Path(d) / "sammi_memory.json"
        sett = Path(d) / "sammi_settings.json"
        mem.write_text('{"version": 1, "items": []}', encoding="utf-8")
        sett.write_text('{"version": 1, "settings": {"voice": "en-US-AriaNeural"}}', encoding="utf-8")
        before = (mem.read_bytes(), sett.read_bytes())
        store, _ = new_store(d)
        store.approve("open_installed_app:spotify", SPOTIFY)
        store.revoke("1")
        store.approve("open_installed_app:vlc", VLC)
        store.reset()
        check("sammi_memory.json and sammi_settings.json are byte-for-byte unchanged", (mem.read_bytes(), sett.read_bytes()) == before)
    check("default permissions file name is sammi_permissions.json", p.DEFAULT_PATH.name == "sammi_permissions.json")


def test_existing_tools_still_covered():
    section("Q. existing tools.py apps and sites keep working (compatibility)")
    try:
        import tools
    except ImportError as e:  # tools.py not next to this file
        print(f"  SKIP  tools.py not found next to this test ({e})")
        return
    with tempfile.TemporaryDirectory() as d:
        store, _ = new_store(d)
        for key in tools.APPS:
            r = store.classify(f"open_app:{key}")
            check(f"tools.APPS['{key}'] is TRUSTED, runs directly (same as before, no yes/no needed)", r.level == p.TRUSTED and r.run_directly)
        for key in tools.SITES:
            r = store.classify(f"open_site:{key}")
            check(f"tools.SITES['{key}'] is TRUSTED, runs directly", r.level == p.TRUSTED and r.run_directly)
        listed = {f"open_app:{k}" for k in tools.APPS} | {f"open_site:{k}" for k in tools.SITES}
        check("the developer list has no open_app/open_site entry that tools.py does not know",
              {i for i in p.DEV_TRUSTED if i.startswith(("open_app:", "open_site:"))} == listed)
        for action in [tools.match_action(t) for t in ["open chrome", "chorme kholo", "youtube kholo", "open calculator"]]:
            kind = action["kind"]
            r = store.classify(f"open_{kind}:{action['key']}")
            check(f"typo-matched action {action['key']!r} gets a decision from its own key", r.level == p.TRUSTED)


def test_uninstallers():
    section("N2. uninstallers are never accepted (unins*, uninst*, uninstall*), any letter case")
    folder = "C:\\Program Files\\Some App\\"
    blocked = ["unins000.exe", "unins001.exe", "unins.exe", "UNINS000.EXE", "Unins000.exe", "uninst.exe", "Uninst.exe",
               "uninstall.exe", "Uninstall.exe", "UNINSTALL.EXE", "UnInStAlL.eXe", "uninstaller.exe",
               "Uninstall_SomeApp.exe", "Uninstall SomeApp.exe", "uninstall-app.exe", "SomeApp-uninstall.exe",
               "SomeAppUninstaller.exe", "app_uninstall_tool.exe"]
    for n in blocked:
        ok, reason, canon = p.check_app_target(folder + n, ROOTS)
        check(f"uninstaller refused: {n}", (not ok) and canon is None and "uninstaller" in reason.lower(), reason)
    # the same names in the other accepted install folders, and in a nested folder
    for root_path in ["C:\\Program Files (x86)\\Tool\\", "C:\\Users\\umer\\AppData\\Local\\Programs\\Tool\\sub\\"]:
        ok, _, _ = p.check_app_target(root_path + "unins000.exe", ROOTS)
        check(f"unins000.exe refused in {root_path}", not ok)
    # real apps that merely look similar must still work
    fine = ["Spotify.exe", "Update.exe", "Union.exe", "Unity.exe", "UnityHub.exe", "Unison.exe", "Install.exe",
            "Setup.exe", "App.exe", "Code.exe", "Reinstall.exe".replace("Reinstall", "Remote"), "unit.exe", "Uno.exe"]
    for n in fine:
        ok, reason, _ = p.check_app_target(folder + n, ROOTS)
        check(f"ordinary app still accepted: {n}", ok, reason)
    # a folder called Uninstall is not the file; only the .exe name counts
    ok, _, _ = p.check_app_target("C:\\Program Files\\Uninstall Tools\\Tool.exe", ROOTS)
    check("a folder named 'Uninstall Tools' does not block Tool.exe (only the file name counts)", ok)
    # the decision layer: an uninstaller can never be approved or remembered
    store = p.PermissionStore(path=Path(tempfile.mkdtemp()) / "perm.json", allowed_roots=ROOTS)
    target = folder + "unins000.exe"
    r = store.classify("open_installed_app:someapp", target=target)
    check("classify refuses an uninstaller target (no ask, no run)", not r.run_directly and not r.ask_user and not r.can_remember, str(r))
    check("approve() refuses an uninstaller target and saves nothing",
          store.approve("open_installed_app:someapp", target=target)[0] is False)
    check("nothing was saved for the uninstaller", store.user_entries() == [])
    check("the prefix and word lists are lower-case (the check is case-insensitive)",
          all(x == x.lower() for x in p.UNINSTALLER_PREFIXES + p.UNINSTALLER_WORDS))


def main():
    try:  # a Windows pipe (| Select-Object) uses a narrow code page; a test NAME must never crash the run
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:  # noqa: BLE001
        pass
    for t in (test_action_ids, test_classification, test_user_trust, test_target_binding, test_refusals,
              test_sensitive_beats_trusted, test_persistence, test_developer_not_removable, test_broken_files,
              test_invalid_entries, test_failed_save, test_fail_safe, test_limit, test_target_validation, test_uninstallers,
              test_security_of_the_file_itself, test_other_files_untouched, test_existing_tools_still_covered):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME PERMISSION TESTS FAILED")
        raise SystemExit(1)
    print(f"All {passed} permission tests passed.")


if __name__ == "__main__":
    main()
