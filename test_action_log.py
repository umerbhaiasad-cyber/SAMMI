"""
test_action_log.py -- tests action_log.py (Milestone 4, Step 2).

No internet, no Gemini, no apps opened. Everything uses temporary folders, so your real
sammi_action_log.json, sammi_permissions.json, sammi_memory.json and sammi_settings.json are never touched.
Failures (locked file, full disk ...) are simulated with mocks, so this runs the same on Linux and Windows.

Run:  python test_action_log.py
"""

import ast
import inspect
import json
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from unittest import mock

import action_log as al
import permissions as perm

passed = 0
failed = 0

ROOTS = (r"C:\Program Files", r"C:\Program Files (x86)")
SPOTIFY = r"C:\Program Files\Spotify\Spotify.exe"
FIXED_TIME = datetime(2026, 11, 5, 11, 30, 0)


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


def new_log(folder, content=None):
    path = Path(folder) / "sammi_action_log.json"
    if content is not None:
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return al.ActionLog(path, clock=lambda: FIXED_TIME), path


def rec(log, action="open_app:chrome", level="TRUSTED", result="SUCCESS", requested=False, granted=None, error=""):
    if level == "TRUSTED" and result in ("SUCCESS", "FAILED") and not requested and granted is None:
        ok, message, intent_id = log.begin_trusted(action)
        if not ok:
            return ok, message
        return log.record(action, level, result, requested, granted, error, intent_id=intent_id)
    return log.record(action, level, result, requested, granted, error)


def entry(**over):
    e = {"time": "2026-11-05 11:30:00", "action_id": "open_app:chrome", "level": "TRUSTED",
         "approval_requested": False, "approval_granted": None, "result": "SUCCESS", "error": ""}
    e.update(over)
    return e


def on_disk(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))["entries"]


def test_basics():
    section("A. recording")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        check("missing file: empty log, no warning, nothing created", log.entries() == [] and log.warning == "" and not path.exists())
        ok, msg = rec(log)
        check("a durable intent and its SUCCESS line are written", ok and msg == "" and len(on_disk(path)) == 2)
        data = json.loads(path.read_text(encoding="utf-8"))
        intent, e = data["entries"]
        check("file has a version", data["version"] == 4)
        check("trusted terminal binds to its intent ID", intent["result"] == "PENDING" and intent["intent_id"] == e["intent_id"])
        check("a terminal line has exactly the known fields", set(e) == set(al._ENTRY_KEYS) | {"intent_id"})
        check("time comes from the clock, local format", e["time"] == "2026-11-05 11:30:00")
        check("fields are right", e["action_id"] == "open_app:chrome" and e["level"] == "TRUSTED"
              and e["approval_requested"] is False and e["approval_granted"] is None and e["result"] == "SUCCESS" and e["error"] == "")
        check("FAILED is logged with its reason", rec(log, result="FAILED", error="Windows gave an error")[0]
              and on_disk(path)[-1]["result"] == "FAILED" and on_disk(path)[-1]["error"] == "Windows gave an error")
        check("DENIED is logged", rec(log, action="run_shell:calc", level="DENIED", result="DENIED")[0] and on_disk(path)[-1]["result"] == "DENIED")
        check("CANCELLED is logged", rec(log, action="open_installed_app:spotify", level="NEW_ACTION", result="CANCELLED", requested=True)[0]
              and on_disk(path)[-1]["result"] == "CANCELLED" and on_disk(path)[-1]["approval_granted"] is None)
        check("approved new action is logged with the yes", rec(log, action="open_installed_app:spotify", level="NEW_ACTION", requested=True, granted=True)[0]
              and on_disk(path)[-1]["approval_requested"] is True and on_disk(path)[-1]["approval_granted"] is True)
        check("a 'no' is logged as DENIED with granted=false", rec(log, action="delete_file:x", level="SENSITIVE", result="DENIED", requested=True, granted=False)[0]
              and on_disk(path)[-1]["approval_granted"] is False)
        check("lines are in order, oldest first", [x["result"] for x in on_disk(path)] == ["PENDING", "SUCCESS", "PENDING", "FAILED", "DENIED", "CANCELLED", "SUCCESS", "DENIED"])
        check("no temp files left", [x.name for x in Path(d).iterdir()] == ["sammi_action_log.json"])
        check("the default file name is sammi_action_log.json", al.DEFAULT_PATH.name == "sammi_action_log.json")


def test_write_ahead_sensitive():
    section("A2. sensitive actions require a durable intent before execution")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        ok, msg = log.record("sim_delete:demo", "SENSITIVE", "SUCCESS", True, True)
        check("a sensitive terminal outcome without PENDING is refused", not ok and not path.exists() and "PENDING" in msg, msg)
        ok, msg = log.record("sim_delete:demo", "SENSITIVE", "PENDING", True, True)
        check("callers cannot write PENDING through record()", not ok and not path.exists() and "begin_sensitive" in msg, msg)

    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        launched = []
        ok, msg, invocation_id = log.begin_sensitive("sim_delete:demo")
        unresolved = al.ActionLog(path, clock=lambda: FIXED_TIME)
        check("an unresolved intent survives a process restart",
              [r["result"] for r in unresolved.entries()] == ["PENDING"])
        mismatch, _ = log.record("sim_delete:other", "SENSITIVE", "SUCCESS", True, True, invocation_id=invocation_id)
        check("a different action_id cannot consume the PENDING intent",
              not mismatch and [r["result"] for r in log.entries()] == ["PENDING"])
        if ok:
            launched.append("simulated")  # stand-in action runs only after the intent is durable
            finished, finish_msg = log.record(
                "sim_delete:demo", "SENSITIVE", "SUCCESS", True, True, invocation_id=invocation_id,
            )
        else:
            finished, finish_msg = False, "not launched"
        rows = on_disk(path)
        check("intent is written before the fake action and outcome", ok and launched == ["simulated"]
              and finished and [r["result"] for r in rows] == ["PENDING", "SUCCESS"], (msg, finish_msg, rows))
        check("pending intent is bound to an approved sensitive action", rows[0]["level"] == "SENSITIVE"
              and rows[0]["approval_requested"] is True and rows[0]["approval_granted"] is True
              and rows[0]["invocation_id"] == invocation_id == rows[1]["invocation_id"])
        loaded = al.ActionLog(path, clock=lambda: FIXED_TIME)
        check("a process restart retains the matching PENDING and terminal outcome",
              [e["result"] for e in loaded.entries()] == ["PENDING", "SUCCESS"])

    with tempfile.TemporaryDirectory() as d:
        log, _path = new_log(d)
        old_ok, _, old_id = log.begin_sensitive("sim_delete:demo")
        new_ok, _, new_id = log.begin_sensitive("sim_delete:demo")
        check("each sensitive invocation receives a different ID", old_ok and new_ok and old_id != new_id)
        stale_ok, _ = log.record("sim_delete:demo", "SENSITIVE", "SUCCESS", True, True, invocation_id=old_id)
        pending = log.unresolved_pending()
        check("a stale invocation result cannot consume the later invocation's PENDING",
              stale_ok and len(pending) == 1 and pending[0]["invocation_id"] == new_id)
        closed, _ = log.record("sim_delete:demo", "SENSITIVE", "FAILED", True, True, invocation_id=new_id)
        check("later invocation closes only with its own ID", closed and not log.unresolved_pending())

    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        launched = []
        with mock.patch.object(log, "_save", side_effect=OSError("disk full")):
            ok, msg, _invocation_id = log.begin_sensitive("sim_delete:demo")
        if ok:
            launched.append("simulated")
        check("failed intent write returns failure before execution", not ok and not launched and not path.exists(), msg)

    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        for action_id in ("open_app:chrome", "run_shell:cmd", "not-an-action"):
            ok, _, _ = log.begin_sensitive(action_id)
            check(f"intent refuses non-sensitive or invalid id: {action_id}", not ok)
        check("refused intents create no log file", not path.exists())


def test_write_ahead_trusted():
    section("A3. TRUSTED actions require their own durable intent")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        ok, message = log.record("open_app:chrome", "TRUSTED", "SUCCESS")
        check("unbound TRUSTED terminal outcome is rejected", not ok and not path.exists() and "PENDING" in message, message)
        ok, message, intent_id = log.begin_trusted("open_app:chrome")
        rows_before_callback = on_disk(path)
        check("begin_trusted durably writes an ID-bound intent", ok and rows_before_callback[0]["result"] == "PENDING"
              and rows_before_callback[0]["intent_id"] == intent_id and "invocation_id" not in rows_before_callback[0], (message, rows_before_callback))
        mismatch, _ = log.record("open_site:google", "TRUSTED", "SUCCESS", intent_id=intent_id)
        check("a different action cannot consume the trusted intent", not mismatch and len(log.entries()) == 1)
        finished, finish_message = log.record("open_app:chrome", "TRUSTED", "SUCCESS", intent_id=intent_id)
        rows = on_disk(path)
        check("SUCCESS binds to the exact TRUSTED intent", finished and rows[0]["intent_id"] == rows[1]["intent_id"] == intent_id,
              (finish_message, rows))
        reloaded = al.ActionLog(path, clock=lambda: FIXED_TIME)
        check("the bound trusted pair survives restart without an unresolved intent",
              [e["result"] for e in reloaded.entries()] == ["PENDING", "SUCCESS"] and not reloaded.unresolved_intents())


def test_permission_change_events():
    section("A4. permission changes have their own invocation-bound audit events")
    operations = (("GRANT", "open_installed_app:spotify"),
                  ("REVOKE", "open_installed_app:spotify"),
                  ("RESET", "permission_reset:all"))
    issued = set()
    for operation, action_id in operations:
        with tempfile.TemporaryDirectory() as d:
            log, path = new_log(d)
            ok, _message, invocation_id = log.begin_permission_change(operation, action_id)
            rows = log.entries()
            check(f"{operation} begins with durable PERMISSION PENDING and unique ID",
                  ok and rows[0]["level"] == "PERMISSION" and rows[0]["result"] == "PENDING"
                  and rows[0]["event_type"] == operation and rows[0]["invocation_id"] == invocation_id
                  and invocation_id not in issued, rows)
            issued.add(invocation_id)
            mismatch, _ = log.finish_permission_change(
                "RESET" if operation != "RESET" else "GRANT", action_id,
                al.RESULT_SUCCESS, invocation_id,
            )
            check(f"{operation} refuses a terminal result for a different operation", not mismatch)
            finished, _ = log.finish_permission_change(operation, action_id, al.RESULT_SUCCESS, invocation_id)
            duplicate, _ = log.finish_permission_change(operation, action_id, al.RESULT_FAILED, invocation_id)
            check(f"{operation} rejects a second terminal outcome for one invocation",
                  not duplicate and [e["result"] for e in log.entries()] == ["PENDING", "SUCCESS"])
            reloaded = al.ActionLog(path, clock=lambda: FIXED_TIME)
            check(f"{operation} terminal outcome binds and resolves exact intent",
                  finished and [e["result"] for e in reloaded.entries()] == ["PENDING", "SUCCESS"]
                  and all(e["invocation_id"] == invocation_id for e in reloaded.entries())
                  and not reloaded.unresolved_intents(), reloaded.entries())

    token = "12345678123456781234567812345678"
    for mismatch, terminal_action, terminal_type in (
        ("action_id", "open_installed_app:vlc", "GRANT"),
        ("event_type", "open_installed_app:spotify", "RESET"),
    ):
        with tempfile.TemporaryDirectory() as d:
            pending = {"time": FIXED_TIME.strftime("%Y-%m-%d %H:%M:%S"),
                       "action_id": "open_installed_app:spotify", "level": al.PERMISSION,
                       "approval_requested": False, "approval_granted": None, "result": "PENDING",
                       "error": "", "event_type": "GRANT", "invocation_id": token}
            terminal = dict(pending, action_id=terminal_action, event_type=terminal_type, result="SUCCESS")
            log, _path = new_log(d, {"version": 4, "entries": [pending, terminal]})
            check(f"loader rejects permission outcome with wrong {mismatch}",
                  [e["result"] for e in log.entries()] == ["PENDING"]
                  and len(log.unresolved_intents()) == 1 and "not valid" in log.warning, log.entries())

    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        ok, _ = log.record("open_installed_app:spotify", al.PERMISSION, al.RESULT_SUCCESS,
                           invocation_id="12345678123456781234567812345678", event_type="GRANT")
        check("permission terminal outcome without PENDING is rejected", not ok and not path.exists())
        for op, bad_action in (("UNKNOWN", "open_installed_app:spotify"),
                               ("GRANT", "not-an-action-id")):
            ok, _message, invocation_id = log.begin_permission_change(op, bad_action)
            check(f"invalid permission event is refused: {op}", not ok and invocation_id is None)

    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        with mock.patch.object(log, "_save", side_effect=OSError("private path or secret")):
            ok, _message, invocation_id = log.begin_permission_change("GRANT", "open_installed_app:spotify")
        check("failed permission intent write is reported without exception details",
              not ok and invocation_id is None and not path.exists())

    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        ok, _message, invocation_id = log.begin_permission_change("REVOKE", "open_installed_app:spotify")
        with mock.patch.object(log, "_save", side_effect=OSError("C:\\Users\\private\\secret")):
            done, _message = log.finish_permission_change("REVOKE", "open_installed_app:spotify",
                                                           al.RESULT_SUCCESS, invocation_id)
        reloaded = al.ActionLog(path, clock=lambda: FIXED_TIME)
        check("failed permission outcome write leaves unresolved PENDING only",
              ok and not done and len(reloaded.entries()) == 1
              and reloaded.entries()[0]["result"] == "PENDING"
              and len(reloaded.unresolved_intents()) == 1
              and "private" not in path.read_text(encoding="utf-8"), reloaded.entries())

    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        ok, _message, invocation_id = log.begin_permission_change("GRANT", "open_installed_app:spotify")
        before = path.read_bytes()
        # The public outcome helper intentionally has no free-text parameter; exercise the lower
        # logger validation boundary directly to ensure a caller cannot inject error details.
        rejected, _message = log.record(
            "open_installed_app:spotify", al.PERMISSION, al.RESULT_FAILED,
            error="C:\\Users\\private\\password=hunter2", invocation_id=invocation_id,
            event_type="GRANT",
        )
        check("PERMISSION event rejects free-text path/secret details", ok and not rejected
              and path.read_bytes() == before and "hunter2" not in path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as d:
        row = {"time": FIXED_TIME.strftime("%Y-%m-%d %H:%M:%S"), "action_id": "open_installed_app:spotify",
               "level": al.PERMISSION, "approval_requested": False, "approval_granted": None,
               "result": "PENDING", "error": "C:\\Users\\private\\secret", "event_type": "REVOKE",
               "invocation_id": "12345678123456781234567812345678"}
        log, _path = new_log(d, {"version": 4, "entries": [row]})
        check("loader rejects PERMISSION event containing free-text error", log.entries() == [] and "not valid" in log.warning)

    with tempfile.TemporaryDirectory() as d:
        row = {"time": FIXED_TIME.strftime("%Y-%m-%d %H:%M:%S"), "action_id": "open_installed_app:spotify",
               "level": "PERMISSION", "approval_requested": False, "approval_granted": None,
               "result": "PENDING", "error": "", "event_type": "GRANT",
               "invocation_id": "12345678123456781234567812345678"}
        log, _path = new_log(d, {"version": 3, "entries": [row]})
        check("schema v3 cannot load v4 permission events", log.entries() == [] and "not valid" in log.warning)

    with tempfile.TemporaryDirectory() as d:
        log, _path = new_log(d)
        ok, _message, invocation_id = log.begin_permission_change("RESET", "permission_reset:all")
        display = al.ActionLog.format_entry(log.entries()[0]) if ok else ""
        check("human-readable audit entry identifies permission operation", "PERMISSION" in display and "RESET" in display)


def test_field_checks():
    section("B. fields are checked and cleaned")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        for raw in ["", None, 5, "x; calc", "open_app:../x", "open_app:a\nb", "garbage password=hunter2", "delete everything my pin is 4321", ["open_app:chrome"]]:
            ok, _ = rec(log, action=raw, level="UNKNOWN", result="DENIED")
            check(f"unsafe/broken action id is stored only as 'invalid': {raw!r}", ok and on_disk(path)[-1]["action_id"] == "invalid")
        text = path.read_text(encoding="utf-8")
        check("the raw text of broken ids is NOT in the file", "hunter2" not in text and "4321" not in text and "calc" not in text and "everything" not in text)
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        rec(log, action="OPEN_APP:Chrome")
        check("a good id is stored in clean form", on_disk(path)[-1]["action_id"] == "open_app:chrome")
        before = path.read_bytes()
        for lv in ["BANANA", "trusted", "", None, 5, [], {}]:
            ok, msg = rec(log, level=lv)
            check(f"unknown level refused: {lv!r}", not ok and "not repeated" in msg)
        for rs in ["OK", "success", "", None, 5, []]:
            ok, _ = rec(log, result=rs)
            check(f"unknown result refused: {rs!r}", not ok)
        for rq in [1, 0, "yes", None, []]:
            ok, _ = rec(log, level="NEW_ACTION", requested=rq, granted=True)
            check(f"approval_requested must be a real true/false: {rq!r}", not ok)
        for gr in ["yes", 1, 0, [], "None"]:
            ok, _ = rec(log, level="SENSITIVE", requested=True, granted=gr)
            check(f"approval_granted must be true/false/none: {gr!r}", not ok)
        check("refused lines wrote nothing", path.read_bytes() == before)
    params = list(inspect.signature(al.ActionLog.record).parameters)
    check("record() has no place for what Umer typed, Gemini's text, messages, paths or URLs",
          params == ["self", "action_id", "level", "result", "approval_requested", "approval_granted", "error", "invocation_id", "intent_id", "event_type"], str(params))


def test_consistency():
    section("C. the log never says something that cannot be true")
    L = "TRUSTED NEW_ACTION SENSITIVE DENIED UNKNOWN".split()
    cases = [
        # level, result, requested, granted, allowed
        ("SENSITIVE", "SUCCESS", True, True, False),
        ("SENSITIVE", "PENDING", True, True, False),
        ("NEW_ACTION", "PENDING", True, True, False),
        ("SENSITIVE", "PENDING", True, False, False),
        ("SENSITIVE", "FAILED", True, True, False),
        ("SENSITIVE", "SUCCESS", True, False, False),
        ("SENSITIVE", "SUCCESS", True, None, False),
        ("SENSITIVE", "SUCCESS", False, None, False),
        ("SENSITIVE", "FAILED", True, False, False),
        ("SENSITIVE", "DENIED", True, False, True),
        ("SENSITIVE", "DENIED", False, None, True),
        ("SENSITIVE", "CANCELLED", True, None, True),
        ("NEW_ACTION", "SUCCESS", True, True, True),
        ("NEW_ACTION", "SUCCESS", False, None, False),
        ("NEW_ACTION", "SUCCESS", True, False, False),
        ("NEW_ACTION", "DENIED", True, False, True),
        ("DENIED", "DENIED", False, None, True),
        ("DENIED", "SUCCESS", False, None, False),
        ("DENIED", "FAILED", False, None, False),
        ("DENIED", "CANCELLED", True, None, False),
        ("DENIED", "DENIED", True, False, False),
        ("UNKNOWN", "DENIED", False, None, True),
        ("UNKNOWN", "SUCCESS", False, None, False),
        ("UNKNOWN", "FAILED", False, None, False),
        ("TRUSTED", "SUCCESS", False, None, True),
        ("TRUSTED", "FAILED", False, None, True),
        ("TRUSTED", "DENIED", False, None, True),
        ("TRUSTED", "SUCCESS", True, True, False),
        ("TRUSTED", "CANCELLED", False, None, False),
        ("TRUSTED", "SUCCESS", False, True, False),
        ("TRUSTED", "SUCCESS", False, False, False),
    ]
    assert all(c[0] in L for c in cases)
    for level, result, rq, gr, allowed in cases:
        with tempfile.TemporaryDirectory() as d:
            log, path = new_log(d)
            ok, msg = rec(log, level=level, result=result, requested=rq, granted=gr)
            label = f"{level} / {result} / asked={rq} / answer={gr}"
            if allowed:
                expected_lines = 2 if level == "TRUSTED" and result in ("SUCCESS", "FAILED") else 1
                check(f"allowed: {label}", ok and len(on_disk(path)) == expected_lines)
            else:
                check(f"refused: {label}", not ok and not path.exists() and "not repeated" in msg)


def test_scrubbing():
    section("D. secrets and personal details are cleaned out of the error text")
    s = al.scrub_text
    secrets = {
        "Google API key": ("request failed AIzaSyA1234567890abcdefghijklmnopqrstuv now", "AIzaSy"),
        "sk- key": ("bad key sk-abcdefghijklmnopqrstuvwxyz123456", "abcdefghijklmnop"),
        "github token": ("ghp_abcdefghijklmnopqrstuvwxyz1234567890", "abcdefghijklmnop"),
        "bearer": ("Authorization: Bearer abc.def-ghi_jklmnop0123", "abc.def"),
        "password=": ("login failed password=hunter2", "hunter2"),
        "password is": ("the password is hunter2", "hunter2"),
        "pin is": ("my pin is 4321", "4321"),
        "otp": ("OTP 123456 was wrong", "123456"),
        "short otp": ("otp: 987", "987"),
        "token:": ("token: abcd1234", "abcd1234"),
        "api key": ("api key: xyz789", "xyz789"),
        "api_key=": ("api_key=abc123def", "abc123def"),
        "secret": ("secret=topsecretvalue", "topsecretvalue"),
        "card number spaces": ("card 4111 1111 1111 1111 declined", "4111"),
        "card number dashes": ("card 4111-1111-1111-1111", "4111"),
        "long number": ("account 12345678901234", "12345678901234"),
        "6-digit number": ("code 123456", "123456"),
        "phone number": ("call +92 300 1234567", "1234567"),
        "long token-like string": ("session A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8 expired", "A1b2C3d4E5"),
        "email": ("sent to umer@example.com failed", "umer@example.com"),
        "windows user name": (r"cannot open C:\Users\Umer\Documents\SAMMI\x.exe", "Umer"),
        "lower-case user path": (r"c:\users\someone\appdata\local\x", "someone"),
    }
    for label, (text, secret) in secrets.items():
        out = s(text)
        check(f"removed: {label}", secret not in out and out != "", out)
    check("the user name is replaced by <user>, the rest of the path stays", s(r"C:\Users\Umer\Documents\x") == r"C:\Users\<user>\Documents\x")
    fine = ["Windows gave an error", "Chrome was not found or did not open", "date 2026-11-05 ok", "error 404", "timeout after 30 s", "Opening apps only works on Windows for now."]
    for text in fine:
        check(f"normal messages stay readable: {text!r}", s(text) == text)
    check("new lines, tabs, NUL become one clean line", s("a\nb\tc\x00d\r\ne") == "a b c d e")
    check("hidden direction/zero-width characters are removed", s("x\u202eyz\u200b w") == "x yz w")
    long = s("word " * 200)
    check("long text is cut to 150 characters and ends with ...", len(long) <= 150 and long.endswith("..."))
    check("None -> empty", s(None) == "")
    check("a number is turned into text", s(5) == "5")
    check("an exception shows its type and message", s(ValueError("boom")) == "ValueError: boom")
    check("secrets inside an exception are cleaned too", "abc123" not in s(OSError("token=abc123")))

    class Bad:
        def __str__(self):
            raise RuntimeError("no text")

    check("an object that cannot become text does not crash", s(Bad()) == "(error text could not be read)")
    class BadError(Exception):
        def __str__(self):
            raise RuntimeError("no text")

    check("an exception whose message cannot be read does not crash", s(BadError()) == "(error text could not be read)")
    start = time.time()
    s("A" * 5_000_000)
    s("1 " * 2_000_000)
    check("a huge message is cleaned fast (cut before cleaning)", time.time() - start < 1.0, f"{time.time() - start:.2f}s")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        rec(log, result="FAILED", error="password=hunter2 and AIzaSyA1234567890abcdefghijklmnopqrstuv for umer@example.com in C:\\Users\\Umer\\x")
        text = path.read_text(encoding="utf-8")
        check("none of those secrets reach the file", all(x not in text for x in ["hunter2", "AIzaSy", "umer@example.com", "Umer"]))


def test_retention():
    section("E. size limit (oldest lines are dropped)")
    check("the default limit is 500", al.MAX_ENTRIES == 500)
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        with mock.patch.object(al, "MAX_ENTRIES", 5):
            for i in range(1, 9):
                rec(log, level="NEW_ACTION", result="FAILED", requested=True, granted=True, error=f"n{i}")
            check("only the newest 5 are kept, in order", [e["error"] for e in on_disk(path)] == ["n4", "n5", "n6", "n7", "n8"])
            check("the memory copy matches the file", [e["error"] for e in log.entries()] == ["n4", "n5", "n6", "n7", "n8"])
    with tempfile.TemporaryDirectory() as d:
        entries = [entry(result="FAILED", error=f"n{i}") for i in range(1, 9)]
        with mock.patch.object(al, "MAX_ENTRIES", 5):
            log, path = new_log(d, {"version": 1, "entries": entries})
            check("an oversized file keeps the newest 5 when loaded, without a warning", [e["error"] for e in log.entries()] == ["n4", "n5", "n6", "n7", "n8"] and log.warning == "")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        for i in range(520):
            log._entries.append(entry(error=f"x{i}"))  # fast fill, same list the real code uses
        ok, _ = rec(log, error="last")
        check("with the real limit, 500 lines stay and the newest is last", ok and len(on_disk(path)) == 500 and on_disk(path)[-1]["error"] == "last")


def test_persistence():
    section("F. the log survives a restart")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        rec(log, error="one", result="FAILED")
        rec(log, action="run_shell:x", level="DENIED", result="DENIED")
        rec(log, error="three", result="FAILED")
        log2, _ = new_log(d)
        check("same events, same order after a restart", [e["result"] for e in log2.entries()] == ["PENDING", "FAILED", "DENIED", "PENDING", "FAILED"] and log2.warning == "")
        rec(log2, error="four", result="FAILED")
        terminal_errors = [e["error"] for e in on_disk(path) if e["result"] in ("SUCCESS", "FAILED", "DENIED")]
        check("new terminal outcomes are added after the old ones", terminal_errors == ["one", "", "three", "four"])
        check("recent() shows the newest first", [e["result"] for e in log2.recent(1)] == ["FAILED"])


def test_broken_files():
    section("G. broken files")
    cases = {
        "not JSON": "this is not json {{{",
        "a list": "[1, 2]",
        "entries is not a list": '{"version": 1, "entries": "oops"}',
        "missing schema version": '{"entries": []}',
        "unsupported schema version": '{"version": 5, "entries": []}',
        "boolean schema version": '{"version": true, "entries": []}',
    }
    for label, content in cases.items():
        with tempfile.TemporaryDirectory() as d:
            log, path = new_log(d, content)
            backups = [x for x in Path(d).iterdir() if ".corrupt-" in x.name]
            check(f"{label}: empty log, warning, copy kept", log.entries() == [] and log.warning != ""
                  and len(backups) == 1 and backups[0].read_text(encoding="utf-8") == content)
            ok, _ = rec(log)
            check(f"{label}: can write again afterwards", ok and len(on_disk(path)) == 2)
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d, "")
        check("empty file: no warning, nothing moved", log.warning == "" and log.entries() == [] and [x.name for x in Path(d).iterdir()] == ["sammi_action_log.json"])
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d, '{"version": 1}')
        check("a file without 'entries' is just empty", log.warning == "" and log.entries() == [])
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_action_log.json"
        path.write_bytes(b"\xff\xfe\x00bad bytes \x80\x81")
        log = al.ActionLog(path)
        check("not UTF-8: handled, warning, copy kept", log.entries() == [] and log.warning != "" and any(".corrupt-" in x.name for x in Path(d).iterdir()))
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_action_log.json"
        path.write_text("{{ broken", encoding="utf-8")
        (Path(d) / "sammi_action_log.corrupt-X.json").write_text("older", encoding="utf-8")
        al.ActionLog(path)
        check("an older backup is not overwritten", (Path(d) / "sammi_action_log.corrupt-X.json").read_text(encoding="utf-8") == "older")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_action_log.json"
        content = '{"version": 5, "entries": []}'
        path.write_text(content, encoding="utf-8")
        before = path.read_bytes()
        with mock.patch("action_log.os.replace", side_effect=PermissionError("locked")):
            log = al.ActionLog(path)
            ok, _ = rec(log)
        check("unsupported schema is not overwritten when quarantine fails",
              not ok and path.read_bytes() == before and log.entries() == [])


def test_invalid_entries():
    section("H. invalid lines are ignored when loading")
    good = entry()
    bad = [
        entry(time="yesterday"), entry(time=5), entry(time="2026-11-05"), entry(time="2026-11-05T11:30:00"),
        entry(action_id="open_app:CHROME"), entry(action_id="x; calc"), entry(action_id=None), entry(action_id=5),
        entry(level="BANANA"), entry(level=None), entry(result="success"), entry(result="OK"),
        entry(approval_requested="yes"), entry(approval_requested=1), entry(approval_granted="yes"), entry(approval_granted=0),
        entry(error=5), entry(error=["x"]),
        entry(level="DENIED", result="SUCCESS"),                                                   # cannot be true
        entry(level="SENSITIVE", result="SUCCESS", approval_requested=True, approval_granted=False),
        entry(level="TRUSTED", approval_requested=False, approval_granted=True),
        {"time": "2026-11-05 11:30:00"}, "just text", 5, None, [],
    ]
    with tempfile.TemporaryDirectory() as d:
        content = json.dumps({"version": 1, "entries": [good] + bad})
        log, path = new_log(d, content)
        check("only the valid line is kept and marked as legacy history",
              log.entries() == [dict(good, legacy_trusted_unbound=True)], str(len(log.entries())))
        check("a warning says lines were ignored", "not valid" in log.warning)
        check("the file is not changed just by loading", path.read_text(encoding="utf-8") == content)
        rec(log, error="new", result="FAILED")
        copies = [x for x in Path(d).iterdir() if ".rejected-" in x.name]
        check("before the first save, the original file is copied", len(copies) == 1 and copies[0].read_text(encoding="utf-8") == content)
        check("the saved file has only valid lines", len(on_disk(path)) == 3)
    with tempfile.TemporaryDirectory() as d:
        log, _ = new_log(d, {"version": 1, "entries": [dict(entry(), extra_field="SECRET-STUFF", message="hello there")]})
        check("unknown extra fields are dropped", log.entries() == [dict(entry(), legacy_trusted_unbound=True)])
    with tempfile.TemporaryDirectory() as d:
        log, _ = new_log(d, {"version": 1, "entries": [entry(error="password=hunter2 failed", result="FAILED")]})
        check("a secret in an old/hand-edited line is cleaned when loaded", "hunter2" not in log.entries()[0]["error"])
    with tempfile.TemporaryDirectory() as d:
        log, _ = new_log(d, {"version": 1, "entries": [entry(error="a"), entry(error="a")]})
        check("two identical lines are two events (nothing is merged)", len(log.entries()) == 2)


def test_invocation_schema_and_pairing():
    section("H2. schema versions require invocation-bound sensitive outcomes")
    token = "12345678123456781234567812345678"
    base = {"time": "2026-11-05 11:30:00", "action_id": "sim_delete:demo", "level": "SENSITIVE",
            "approval_requested": True, "approval_granted": True, "error": ""}

    def sensitive(result, invocation=token, **extra):
        row = dict(base, result=result)
        if invocation is not ...:
            row["invocation_id"] = invocation
        row.update(extra)
        return row

    with tempfile.TemporaryDirectory() as d:
        rows = [
            sensitive("PENDING"), sensitive("SUCCESS"),
            sensitive("PENDING", "abcdefabcdefabcdefabcdefabcdefab"),
            sensitive("FAILED", "abcdefabcdefabcdefabcdefabcdefab"),
            sensitive("SUCCESS", "ffffffffffffffffffffffffffffffff"),
            sensitive("FAILED", invocation=None),
            sensitive("SUCCESS", invocation=...),
            sensitive("PENDING", invocation=...),
        ]
        log, _ = new_log(d, {"version": 1, "entries": rows})
        kept = log.entries()
        check("v1 keeps only exact ID-matched PENDING/outcome pairs",
              [(e["result"], e.get("invocation_id")) for e in kept]
              == [("PENDING", token), ("SUCCESS", token), ("PENDING", "abcdefabcdefabcdefabcdefabcdefab"),
                  ("FAILED", "abcdefabcdefabcdefabcdefabcdefab"), ("PENDING", None)])
        check("v1 PENDING without an ID remains unresolved and cannot authorize an outcome",
              len(log.unresolved_pending()) == 1 and log.unresolved_pending()[0].get("legacy_unbound") is True)
        check("v1 unmatched, duplicate, and missing/null-ID outcomes are rejected", "not valid" in log.warning)

    with tempfile.TemporaryDirectory() as d:
        rows = [sensitive("PENDING"), sensitive("SUCCESS"), sensitive("SUCCESS"),
                sensitive("PENDING", invocation=None), sensitive("PENDING", invocation=...),
                sensitive("FAILED", invocation=None), sensitive("FAILED", invocation=...)]
        log, _ = new_log(d, {"version": 2, "entries": rows})
        check("v2 rejects duplicate and unpaired outcomes plus PENDING without an ID",
              [e["result"] for e in log.entries()] == ["PENDING", "SUCCESS"] and "not valid" in log.warning)

    with tempfile.TemporaryDirectory() as d:
        trusted = dict(entry(), invocation_id=None)
        trusted["action_id"] = "open_app:chrome"
        trusted_with_id = dict(entry(), invocation_id=token)
        trusted_with_id["action_id"] = "open_app:chrome"
        log, _ = new_log(d, {"version": 2, "entries": [trusted, trusted_with_id]})
        check("v2 rejects even a null invocation_id on a non-SENSITIVE entry",
              log.entries() == [] and "not valid" in log.warning)

    with tempfile.TemporaryDirectory() as d:
        legacy_pending = dict(base, result="PENDING")
        log, path = new_log(d, {"version": 1, "entries": [legacy_pending]})
        check("legacy v1 PENDING without an ID remains unresolved", len(log.unresolved_pending()) == 1)
        rec(log, error="migration save")
        restarted = al.ActionLog(path, clock=lambda: FIXED_TIME)
        check("legacy unresolved intent survives v2 migration", len(restarted.unresolved_pending()) == 1)


def test_reject_trusted_invocation_id_on_write():
    section("H3. reject invocation IDs on TRUSTED writes")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        ok, message = log.record(
            "open_app:chrome", "TRUSTED", "SUCCESS", invocation_id="12345678123456781234567812345678",
        )
        check("TRUSTED SUCCESS with invocation_id is rejected without writing",
              not ok and log.entries() == [] and not path.exists() and "SENSITIVE" in message, message)


def test_reject_duplicate_pending_invocation_id_on_load():
    section("H4. reject duplicate PENDING invocation IDs while loading")
    pending = {
        "time": "2026-11-05 11:30:00", "action_id": "sim_delete:demo", "level": "SENSITIVE",
        "approval_requested": True, "approval_granted": True, "result": "PENDING", "error": "",
        "invocation_id": "12345678123456781234567812345678",
    }
    with tempfile.TemporaryDirectory() as d:
        log, _path = new_log(d, {"version": 2, "entries": [pending, dict(pending)]})
        check("duplicate PENDING ID is ignored and reported while first intent stays unresolved",
              len(log.entries()) == 1 and log.entries()[0]["result"] == "PENDING"
              and len(log.unresolved_pending()) == 1 and "1 line(s)" in log.warning, log.warning)


def test_failed_save():
    section("I. a failed write never crashes and never repeats anything")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        with mock.patch("action_log.os.replace", side_effect=OSError("disk locked")):
            ok, msg = rec(log)
        check("record returns not-ok and says the action was not repeated", not ok and "not repeated" in msg and "could not write" in msg)
        check("nothing was added in memory, no file, no temp file", log.entries() == [] and list(Path(d).iterdir()) == [])
        ok, _ = rec(log, error="after")
        check("the next record works again (recovers by itself)", ok and on_disk(path)[-1]["error"] == "after")
        before = path.read_bytes()
        with mock.patch("action_log.os.replace", side_effect=PermissionError("antivirus has the file open")):
            ok, msg = rec(log, error="lost")
        check("a failed write keeps the old file exactly as it was", not ok and path.read_bytes() == before and len(log.entries()) == 2)
        check("no temp files left", [x.name for x in Path(d).iterdir()] == ["sammi_action_log.json"])
        with mock.patch("action_log.os.fsync", side_effect=OSError("disk full")):
            ok, _ = rec(log, error="lost2")
        check("a failure while flushing: not ok, no temp file, old file intact", not ok and path.read_bytes() == before and [x.name for x in Path(d).iterdir()] == ["sammi_action_log.json"])
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        with mock.patch("action_log.tempfile.mkstemp", side_effect=PermissionError("read-only folder")):
            ok, _ = rec(log)
        check("cannot create the temp file: not ok, no crash", not ok and not path.exists())
    with tempfile.TemporaryDirectory() as d:
        blocker = Path(d) / "afile"
        blocker.write_text("x", encoding="utf-8")
        log = al.ActionLog(blocker / "sammi_action_log.json")
        ok, msg = rec(log)
        check("the folder cannot be created (a file is in the way): not ok, no crash", not ok and "not repeated" in msg)
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        with mock.patch("action_log.json.dumps", side_effect=RuntimeError("boom")):
            ok, _ = rec(log)
        check("an error while making the file text: not ok, no crash", not ok and not path.exists())
    section("I2. the caller's contract: a log problem never repeats an action")
    runs = []

    def run_once():
        runs.append(1)
        return True

    with tempfile.TemporaryDirectory() as d:
        log, _ = new_log(d)
        with mock.patch("action_log.os.replace", side_effect=OSError("disk locked")):
            if run_once():
                ok, msg = rec(log)
        check("the action ran exactly once even though logging failed", len(runs) == 1 and not ok)


def test_unreadable_file():
    section("J. a file that cannot be read is never overwritten")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        rec(log, error="old1", result="FAILED")
        rec(log, error="old2", result="FAILED")
        before = path.read_bytes()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("locked")):
            log2 = al.ActionLog(path, clock=lambda: FIXED_TIME)
            check("unreadable: warning, nothing loaded, file not moved", log2.entries() == [] and "could not read" in log2.warning and path.exists())
            ok, msg = rec(log2, error="new")
            check("record refuses while the old file cannot be read", not ok and "not repeated" in msg)
        check("the old history is untouched", path.read_bytes() == before and [x.name for x in Path(d).iterdir()] == ["sammi_action_log.json"])
        ok, _ = rec(log2, error="new")
        terminal_errors = [e["error"] for e in on_disk(path) if e["result"] in ("SUCCESS", "FAILED", "DENIED")]
        check("once the file can be read again, record works and keeps ALL old outcomes",
              ok and terminal_errors == ["old1", "old2", "new"])


def test_never_raises():
    section("K. record() never raises")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)

        class Weird:
            def __hash__(self):
                raise RuntimeError("no hash")

            def __str__(self):
                raise RuntimeError("no text")

        for label, kwargs in {
            "unhashable level": dict(level=[]),
            "weird level object": dict(level=Weird()),
            "weird result object": dict(result=Weird()),
            "weird action id": dict(action=Weird()),
            "weird error": dict(error=Weird()),
            "huge error": dict(error="x" * 10_000_000),
            "all None": dict(action=None, level=None, result=None, requested=None, granted=None, error=None),
        }.items():
            try:
                out = rec(log, **kwargs)
                raised = False
            except Exception as e:  # noqa: BLE001
                out, raised = None, e
            check(f"no exception: {label}", not raised and isinstance(out, tuple) and len(out) == 2, str(raised))
        with mock.patch.object(al, "scrub_text", side_effect=RuntimeError("boom")):
            ok, msg = rec(log)
        check("a bug inside the cleaning step: not ok, no crash", not ok and "not repeated" in msg)
        with mock.patch.object(al._perm, "normalize_action_id", side_effect=RuntimeError("boom")):
            ok, _ = rec(log)
        check("a bug inside the id check: not ok, no crash", not ok)
        ok, _ = rec(log, error="still fine")
        check("the log still works after those errors (the lock was released)", ok and on_disk(path)[-1]["error"] == "still fine")
        check("format_entry never raises on broken input", all(isinstance(al.ActionLog.format_entry(x), str) for x in [None, {}, 5, {"time": 1}]))


def test_reading():
    section("L. looking at the log (read only)")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        for i in range(12):
            rec(log, error=f"e{i}", result="FAILED")
        rec(log, action="run_shell:x", level="DENIED", result="DENIED")
        check("recent() default is 10, newest first", len(log.recent()) == 10 and log.recent()[0]["result"] == "DENIED")
        check("recent(3) gives 3", len(log.recent(3)) == 3)
        for n in ["x", None, 0, -5, 2.7, "3", 10 ** 9, [], float("nan")]:
            try:
                out = log.recent(n)
                ok = isinstance(out, list) and 1 <= len(out) <= 25
            except Exception:  # noqa: BLE001
                ok = False
            check(f"recent({n!r}) is safe", ok)
        copy = log.recent(1)[0]
        copy["result"] = "SUCCESS"
        log.entries()[0]["result"] = "SUCCESS"
        check("changing a returned copy does not change the log", log.recent(1)[0]["result"] == "DENIED" and log.entries()[0]["result"] == "PENDING")
        check("summary counts every result", log.summary() == {"CANCELLED": 0, "DENIED": 1, "FAILED": 12, "PENDING": 12, "SUCCESS": 0})
        fmt = al.ActionLog.format_entry
        check("format: no question", "no question" in fmt(entry()) and "SUCCESS" in fmt(entry()) and "open_app:chrome" in fmt(entry()))
        check("format: yes", "you said yes" in fmt(entry(level="SENSITIVE", approval_requested=True, approval_granted=True)))
        check("format: no", "you said no" in fmt(entry(level="SENSITIVE", result="DENIED", approval_requested=True, approval_granted=False)))
        check("format: no clear answer", "no clear answer" in fmt(entry(level="SENSITIVE", result="CANCELLED", approval_requested=True)))
        check("format: shows the error", fmt(entry(result="FAILED", error="Windows gave an error")).endswith("| Windows gave an error"))
        check("an empty log gives an empty summary and recent()", al.ActionLog(Path(d) / "nothing.json").recent() == [])


def test_no_edit_delete():
    section("M. no way to edit or delete, and no way to reach the AI")
    forbidden = ["delete", "remove", "edit", "update", "clear", "reset", "purge", "erase", "truncate", "overwrite",
                 "pop", "set_entries", "replace_entries", "revoke", "approve", "trust"]
    names = [n for n in dir(al.ActionLog) + dir(al) if not n.startswith("_")]
    for word in forbidden:
        check(f"no public function with '{word}' in its name", not [n for n in names if word in n.lower() and n not in ("replace", "begin_trusted")], str([n for n in names if word in n.lower()]))
    tree = ast.parse(Path(al.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    check("it only imports standard library modules and permissions", imported <= {"json", "os", "re", "shutil", "tempfile", "threading", "unicodedata", "uuid", "datetime", "pathlib", "permissions"}, str(imported))
    check("it imports no AI, web, process or system-call module", not imported & {
        "subprocess", "webbrowser", "brain", "google", "genai", "requests", "urllib", "http", "socket", "ctypes", "tools", "main", "importlib"})
    builtin_calls, method_calls, shell = set(), set(), False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                builtin_calls.add(f.id)
            elif isinstance(f, ast.Attribute):
                method_calls.add(f.attr)
            shell |= any(k.arg == "shell" for k in node.keywords)
    for name in ["eval", "exec", "compile", "__import__", "open", "input", "globals", "locals"]:
        check(f"action_log.py never calls the built-in {name}()", name not in builtin_calls)
    for name in ["system", "startfile", "popen", "Popen", "run", "call", "check_output", "check_call", "spawn", "execv", "unlink", "rmtree", "rmdir", "truncate"]:
        check(f"action_log.py never calls .{name}()", name not in method_calls)
    check("action_log.py never uses shell=...", not shell)
    removers = [n for n in method_calls if n in ("remove", "unlink")]
    check("the only file it removes is its own temp file (one os.remove, in the failed-save cleanup)", removers == ["remove"])
    source = Path(al.__file__).read_text(encoding="utf-8")
    check("exactly one os.remove call exists", source.count("os.remove(") == 1)


def test_other_files_untouched():
    section("N. other files are never touched")
    with tempfile.TemporaryDirectory() as d:
        files = {
            "sammi_memory.json": '{"version": 1, "items": []}',
            "sammi_settings.json": '{"version": 1, "settings": {"voice": "en-US-AriaNeural"}}',
            "sammi_permissions.json": '{"version": 1, "trusted_actions": []}',
        }
        for name, text in files.items():
            (Path(d) / name).write_text(text, encoding="utf-8")
        before = {n: (Path(d) / n).read_bytes() for n in files}
        log, _ = new_log(d)
        for i in range(5):
            rec(log, error=f"e{i}", result="FAILED")
        with mock.patch("action_log.os.replace", side_effect=OSError("x")):
            rec(log)
        check("memory, settings and permissions files are byte-for-byte unchanged", all((Path(d) / n).read_bytes() == before[n] for n in files))


def test_threads():
    section("O. several threads writing at once")
    with tempfile.TemporaryDirectory() as d:
        log, path = new_log(d)
        results = []

        def work(t):
            for i in range(15):
                results.append(rec(log, error=f"t{t}-{i}", result="FAILED")[0])

        threads = [threading.Thread(target=work, args=(t,)) for t in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        lines = on_disk(path)
        check("all 120 writes succeeded", len(results) == 120 and all(results))
        terminal = [e for e in lines if e["result"] == "FAILED"]
        check("120 different terminal outcomes in the file, none lost or doubled",
              len(lines) == 240 and len(terminal) == 120 and len({e["error"] for e in terminal}) == 120)
        check("the file is valid JSON and no temp files are left", [x.name for x in Path(d).iterdir()] == ["sammi_action_log.json"])


def test_with_permissions():
    section("P. together with permissions.py (the way main.py will use them, Step 4)")
    with tempfile.TemporaryDirectory() as d:
        store = perm.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log, path = new_log(d)

        def handle(action_id, target=None, answer=None):
            """A tiny stand-in for main.py: decide, ask (answer is Umer's reply), run, log once."""
            dec = store.classify(action_id, target)
            aid = action_id
            if dec.level in (perm.DENIED, perm.UNKNOWN):
                return log.record(aid, dec.level, "DENIED")
            if dec.ask_user:
                if answer is None:
                    return log.record(aid, dec.level, "CANCELLED", True, None)
                if answer is False:
                    return log.record(aid, dec.level, "DENIED", True, False)
                if dec.can_remember:
                    store.approve(action_id, target)
                if dec.level == perm.SENSITIVE:
                    ok, _, invocation_id = log.begin_sensitive(aid)
                    if not ok:
                        return False, "pending write failed"
                    return log.record(aid, dec.level, "SUCCESS", True, True, invocation_id=invocation_id)
                return log.record(aid, dec.level, "SUCCESS", True, True)
            if dec.level == perm.TRUSTED:
                ok, _, intent_id = log.begin_trusted(aid)
                if not ok:
                    return False, "trusted intent write failed"
                return log.record(aid, dec.level, "SUCCESS", intent_id=intent_id)
            return log.record(aid, dec.level, "SUCCESS")

        check("trusted Chrome: logged", handle("open_app:chrome")[0])
        check("new Spotify, Umer says yes: logged with the yes", handle("open_installed_app:spotify", SPOTIFY, True)[0])
        check("Spotify again: now TRUSTED, no question, logged", handle("open_installed_app:spotify", SPOTIFY)[0])
        check("sensitive action, yes: logged", handle("sim_delete:test.txt", None, True)[0])
        check("the same sensitive action again asks again, logged with a new question", handle("sim_delete:test.txt", None, True)[0])
        check("sensitive action, no: logged as DENIED", handle("delete_file:report.pdf", None, False)[0])
        check("sensitive action, cancelled: logged as CANCELLED", handle("send_message:ali", None, None)[0])
        check("shell command: DENIED, logged", handle("run_shell:calc")[0])
        check("a Spotify at a different place is asked about again", handle("open_installed_app:spotify", r"C:\Program Files\Evil\Spotify.exe", None)[0])
        check("text from Gemini that is not a valid action: logged as 'invalid'",
              handle("delete everything; password=hunter2")[0] and on_disk(path)[-1]["action_id"] == "invalid")
        lines = on_disk(path)
        check("the 10-step story includes both PENDING intents in order",
              [(e["action_id"], e["level"], e["result"]) for e in lines] == [
                  ("open_app:chrome", "TRUSTED", "PENDING"),
                  ("open_app:chrome", "TRUSTED", "SUCCESS"),
                  ("open_installed_app:spotify", "NEW_ACTION", "SUCCESS"),
                  ("open_installed_app:spotify", "TRUSTED", "PENDING"),
                  ("open_installed_app:spotify", "TRUSTED", "SUCCESS"),
                  ("sim_delete:test.txt", "SENSITIVE", "PENDING"),
                  ("sim_delete:test.txt", "SENSITIVE", "SUCCESS"),
                  ("sim_delete:test.txt", "SENSITIVE", "PENDING"),
                  ("sim_delete:test.txt", "SENSITIVE", "SUCCESS"),
                  ("delete_file:report.pdf", "SENSITIVE", "DENIED"),
                  ("send_message:ali", "SENSITIVE", "CANCELLED"),
                  ("run_shell:calc", "DENIED", "DENIED"),
                  ("open_installed_app:spotify", "NEW_ACTION", "CANCELLED"),
                  ("invalid", "UNKNOWN", "DENIED"),
              ])
        sens = [e for e in lines if e["action_id"] == "sim_delete:test.txt"]
        check("each sensitive intent and outcome records the fresh approval",
              len(sens) == 4 and all(e["approval_requested"] and e["approval_granted"] for e in sens))
        check("only the Spotify approval was saved in the permissions file", store.user_trusted_ids() == frozenset({"open_installed_app:spotify"}))
        text = path.read_text(encoding="utf-8").lower()
        check("the log has no file paths, no program paths, no secrets", "program files" not in text and "hunter2" not in text and "spotify.exe" not in text and "c:" not in text)
        check("summary adds up", sum(log.summary().values()) == len(lines))
        check("logging did not touch the permissions file", json.loads((Path(d) / "sammi_permissions.json").read_text(encoding="utf-8"))["trusted_actions"][0]["action_id"] == "open_installed_app:spotify")


def main():
    for t in (test_basics, test_write_ahead_sensitive, test_write_ahead_trusted, test_permission_change_events, test_field_checks, test_consistency, test_scrubbing, test_retention, test_persistence,
              test_broken_files, test_invalid_entries, test_invocation_schema_and_pairing,
              test_reject_trusted_invocation_id_on_write, test_reject_duplicate_pending_invocation_id_on_load,
              test_failed_save, test_unreadable_file, test_never_raises,
              test_reading, test_no_edit_delete, test_other_files_untouched, test_threads, test_with_permissions):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME ACTION LOG TESTS FAILED")
        raise SystemExit(1)
    print(f"All {passed} action log tests passed.")


if __name__ == "__main__":
    main()
