"""
test_screenshot_permission.py -- Milestone 5.2 Phase B: the switch-on/switch-off screenshot permission in permissions.py.

Run:  python test_screenshot_permission.py
Pure logic and temporary files only. Checks that the new FEATURE_GRANTS rule is narrow and that everything that
existed before (SENSITIVE, DEV_TRUSTED, installed apps, approve/revoke/reset) behaves exactly as before.
"""

import json
import tempfile
from pathlib import Path
from unittest import mock

import permissions as p

SHOT = "take_screenshot:screen"
ROOTS = (r"C:\Program Files", r"C:\Program Files (x86)")
SPOTIFY = r"C:\Program Files\Spotify\Spotify.exe"

passed = 0
failed = 0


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


def store_in(folder, content=None):
    path = Path(folder) / "sammi_permissions.json"
    if content is not None:
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return p.PermissionStore(path, allowed_roots=ROOTS), path


def shot_entry(**changes):
    e = {"action_id": SHOT, "approved_at": "2026-11-10 23:00:00", "source": "user", "target": None}
    e.update(changes)
    return e


def test_decisions():
    section("A. decisions")
    off = p.decide(SHOT)
    check("default: take_screenshot:screen is DENIED without a question", off.level == p.DENIED and not off.ask_user and not off.run_directly)
    check("the denial says how to switch it on", "/screenshot on" in off.reason)
    on = p.decide(SHOT, {SHOT: None})
    check("switched on: TRUSTED, runs directly, never asks", on.level == p.TRUSTED and on.run_directly and not on.ask_user)
    for other in ["take_screenshot:window", "take_screenshot:anything", "take_screenshots:screen"]:
        check(f"{other} is UNKNOWN even with a screenshot grant", p.decide(other, {SHOT: None}).level == p.UNKNOWN)
    check("upper case id gets the same decision", p.decide("TAKE_SCREENSHOT:Screen", {SHOT: None}).level == p.TRUSTED)
    check("not added to SENSITIVE_KINDS or DEV_TRUSTED", "take_screenshot" not in p.SENSITIVE_KINDS and SHOT not in p.DEV_TRUSTED
          and not any(i.startswith("take_screenshot") for i in p.DEV_TRUSTED))
    check("FEATURE_GRANTS holds exactly the screenshot id", p.FEATURE_GRANTS == {SHOT})
    for k in sorted(p.SENSITIVE_KINDS):
        check(f"SENSITIVE '{k}' still asks every time, even when screenshots are on",
              p.decide(f"{k}:x", {SHOT: None}).level == p.SENSITIVE and p.decide(f"{k}:x", {SHOT: None}).ask_user)
    check("a 'user grant' for a sensitive id cannot make it trusted", p.decide("sim_delete:x", {"sim_delete:x": None}).level == p.SENSITIVE)
    check("developer trusted actions unchanged", all(p.decide(i).level == p.TRUSTED for i in p.DEV_TRUSTED))
    for k in sorted(p.DENIED_KINDS):
        check(f"DENIED '{k}' still denied", p.decide(f"{k}:x", {SHOT: None}).level == p.DENIED)
    check("installed apps unchanged: new app is NEW_ACTION", p.decide("open_installed_app:spotify", {}, SPOTIFY, ROOTS).level == p.NEW_ACTION)
    check("installed apps unchanged: without target UNKNOWN", p.decide("open_installed_app:spotify").level == p.UNKNOWN)


def test_store_switching():
    section("B. switching on and off, persistence")
    with tempfile.TemporaryDirectory() as d:
        store, path = store_in(d)
        check("new store: off, nothing saved", not store.feature_enabled(SHOT) and store.classify(SHOT).level == p.DENIED and not path.exists())
        ok, msg = store.enable_feature(SHOT)
        data = json.loads(path.read_text(encoding="utf-8"))
        check("enable_feature: on and saved", ok and store.feature_enabled(SHOT) and store.classify(SHOT).level == p.TRUSTED)
        check("saved as one entry with source user and target null; schema version still 1",
              data["version"] == 1 and len(data["trusted_actions"]) == 1 and data["trusted_actions"][0]["action_id"] == SHOT
              and data["trusted_actions"][0]["source"] == "user" and data["trusted_actions"][0]["target"] is None)
        again = p.PermissionStore(path, allowed_roots=ROOTS)
        check("after a restart it is still on", again.feature_enabled(SHOT) and again.classify(SHOT).level == p.TRUSTED and again.warning == "")
        check("enabling twice keeps one entry", again.enable_feature(SHOT)[0] and len(again.user_entries()) == 1)
        check("listed in user_entries (shown by /trusted)", [e["action_id"] for e in again.user_entries()] == [SHOT])
        ok, msg = again.disable_feature(SHOT)
        check("disable_feature: off immediately and saved", ok and not again.feature_enabled(SHOT) and again.classify(SHOT).level == p.DENIED)
        third = p.PermissionStore(path, allowed_roots=ROOTS)
        check("after a restart it is still off", not third.feature_enabled(SHOT) and third.classify(SHOT).level == p.DENIED)
        check("switching off when already off: says so, nothing to save", third.disable_feature(SHOT) == (True, "It is already off."))
    with tempfile.TemporaryDirectory() as d:
        store, path = store_in(d)
        store.enable_feature(SHOT)
        with mock.patch.object(store, "_save", side_effect=OSError("disk full")):
            ok, msg = store.disable_feature(SHOT)
        check("off but the save fails: OFF in this session at once", not ok and not store.feature_enabled(SHOT) and store.classify(SHOT).level == p.DENIED)
        check("...with a clear warning that it may come back after a restart", "may be on again after SAMMI restarts" in msg)
        restarted = p.PermissionStore(path, allowed_roots=ROOTS)
        check("...accepted limitation: after a restart the old saved 'on' is loaded again", restarted.feature_enabled(SHOT))
        check("...and switching off again then works", restarted.disable_feature(SHOT)[0] and not p.PermissionStore(path, allowed_roots=ROOTS).feature_enabled(SHOT))
    with tempfile.TemporaryDirectory() as d:
        store, path = store_in(d)
        with mock.patch.object(store, "_save", side_effect=OSError("disk full")):
            ok, msg = store.enable_feature(SHOT)
        check("on but the save fails: stays OFF, nothing granted", not ok and not store.feature_enabled(SHOT) and "still off" in msg and not path.exists())
    with tempfile.TemporaryDirectory() as d:
        store, _ = store_in(d)
        for bad in ["open_app:chrome", "sim_delete:x", "take_screenshot:window", "open_installed_app:spotify", None, "garbage"]:
            check(f"enable_feature refuses {bad!r}", store.enable_feature(bad)[0] is False and store.user_entries() == [])
            check(f"disable_feature refuses {bad!r}", store.disable_feature(bad)[0] is False)
        check("approve() cannot be used to switch screenshots on (old path unchanged)", store.approve(SHOT)[0] is False and not store.feature_enabled(SHOT))


def test_loading_and_corruption():
    section("C. loading, corruption and invalid entries fail closed")
    with tempfile.TemporaryDirectory() as d:
        store, _ = store_in(d, "{ not json")
        check("broken file: screenshots off, file moved aside", not store.feature_enabled(SHOT) and "broken" in store.warning)
        check("...and switching on afterwards works", store.enable_feature(SHOT)[0])
    with tempfile.TemporaryDirectory() as d:
        store, _ = store_in(d, {"version": 2, "trusted_actions": [shot_entry()]})
        check("unsupported schema version: off", not store.feature_enabled(SHOT))
    for label, entry in [("target is a path", shot_entry(target=SPOTIFY.lower())), ("target is empty text", shot_entry(target="")),
                         ("source is not user", shot_entry(source="developer")), ("no approved_at", {k: v for k, v in shot_entry().items() if k != "approved_at"}),
                         ("approved_at too long", shot_entry(approved_at="x" * 41)), ("approved_at not text", shot_entry(approved_at=5)),
                         ("upper-case id in the file", shot_entry(action_id="TAKE_SCREENSHOT:screen")),
                         ("other screenshot name", shot_entry(action_id="take_screenshot:window"))]:
        with tempfile.TemporaryDirectory() as d:
            store, _ = store_in(d, {"version": 1, "trusted_actions": [entry]})
            check(f"invalid entry ({label}): rejected, screenshots off, warning", not store.feature_enabled(SHOT) and store.user_entries() == [] and "not valid" in store.warning)
    with tempfile.TemporaryDirectory() as d:
        store, _ = store_in(d, {"version": 1, "trusted_actions": [{k: v for k, v in shot_entry().items() if k != "target"}]})
        check("entry without a target key counts as target null: on", store.feature_enabled(SHOT))
    with tempfile.TemporaryDirectory() as d:
        store, _ = store_in(d, {"version": 1, "trusted_actions": [{"action_id": "open_installed_app:vlc", "approved_at": "x", "source": "user", "target": None}]})
        check("target null is still rejected for an installed app (only the feature id may have it)", store.user_entries() == [])
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_permissions.json"
        path.write_text(json.dumps({"version": 1, "trusted_actions": [shot_entry()]}), encoding="utf-8")
        with mock.patch.object(Path, "read_text", side_effect=OSError("locked")):
            store = p.PermissionStore(path, allowed_roots=ROOTS)
        check("unreadable file: off, and switching on is refused", not store.feature_enabled(SHOT) and store.enable_feature(SHOT)[0] is False)


def test_existing_management():
    section("D. existing revoke and reset also switch screenshots off")
    with tempfile.TemporaryDirectory() as d:
        store, path = store_in(d)
        store.enable_feature(SHOT)
        ok, msg = store.revoke(1)
        check("/untrust 1 (revoke) removes the screenshot grant", ok and not store.feature_enabled(SHOT) and SHOT in msg)
        check("...persisted", not p.PermissionStore(path, allowed_roots=ROOTS).feature_enabled(SHOT))
    with tempfile.TemporaryDirectory() as d:
        store, path = store_in(d)
        store.enable_feature(SHOT)
        ok, msg = store.reset()
        check("/permission-reset removes it too", ok and not store.feature_enabled(SHOT) and not p.PermissionStore(path, allowed_roots=ROOTS).feature_enabled(SHOT))
    with tempfile.TemporaryDirectory() as d:
        store, path = store_in(d)
        store.enable_feature(SHOT)
        added, _ = store.approve("open_installed_app:spotify", SPOTIFY)
        reloaded = p.PermissionStore(path, allowed_roots=ROOTS)
        check("installed-app approval and screenshot grant live side by side and both survive a restart",
              added and reloaded.feature_enabled(SHOT) and "open_installed_app:spotify" in reloaded.user_trusted_ids())
        check("the installed app is still checked against its exact target", reloaded.classify("open_installed_app:spotify", SPOTIFY).level == p.TRUSTED
              and reloaded.classify("open_installed_app:spotify", r"C:\Program Files\Other\Spotify.exe").level == p.NEW_ACTION)


def main():
    for t in (test_decisions, test_store_switching, test_loading_and_corruption, test_existing_management):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        raise SystemExit(1)
    print(f"All {passed} screenshot permission tests passed.")


if __name__ == "__main__":
    main()
