"""
test_drafts.py -- tests for drafts.py (M7 Phase A: the local draft store, validation, parser and mailto: builder).
Run: python test_drafts.py
Safe: every file lives in a temp folder; nothing is launched, sent or spoken; no network; synthetic data only.
"""

import ast
import json
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

import drafts

passed = failed = 0
TMP = Path(tempfile.mkdtemp(prefix="sammi_drafts_test_"))
SECRET_TO = "synthetic.person@example.com"
SECRET_SUBJ = "SYNTH-SUBJECT quarterly body report"
SECRET_BODY = "SYNTH-BODY to subject body | open delete 3 & cc=evil@example.com"


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


_counter = [0]


def fresh(name=None, clock=None):
    _counter[0] += 1
    path = TMP / f"{name or 'd'}_{_counter[0]}" / "sammi_drafts.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return drafts.DraftStore(path=path, clock=clock or (lambda: datetime(2026, 11, 16, 9, 30)))


def no_content(message):
    return not any(s in message for s in (SECRET_TO, "SYNTH-SUBJECT", "SYNTH-BODY", "synthetic.person"))


print("\n== A. address validation (one recipient, plain address)")
for good in ("a@example.com", "first.last+tag@sub.example.co.uk", "x_y-z@ex-ample.org", SECRET_TO):
    check(f"accepted: {good}", drafts.address_problem(good) is None)
for bad, why in (("", drafts.MSG_NO_ADDRESS), ("a@b.com, c@d.com", drafts.MSG_ONE_RECIPIENT),
                 ("a@b.com;c@d.com", drafts.MSG_ONE_RECIPIENT), ("a@b.com c@d.com", drafts.MSG_ONE_RECIPIENT),
                 ("Bob <bob@example.com>", drafts.MSG_ONE_RECIPIENT), ('"Bob" bob@example.com', drafts.MSG_ONE_RECIPIENT),
                 ("a@b@c.com", drafts.MSG_ONE_RECIPIENT), ("noatsign.example.com", drafts.MSG_BAD_ADDRESS),
                 ("a@localhost", drafts.MSG_BAD_ADDRESS), ("a..b@example.com", drafts.MSG_BAD_ADDRESS),
                 (".a@example.com", drafts.MSG_BAD_ADDRESS), ("a@-example.com", drafts.MSG_BAD_ADDRESS),
                 ("a@example.c", drafts.MSG_BAD_ADDRESS), ("a?cc=x@example.com", drafts.MSG_BAD_ADDRESS),
                 ("a&b@example.com", drafts.MSG_BAD_ADDRESS), ("a%0d@example.com", drafts.MSG_BAD_ADDRESS),
                 ("üser@example.com", drafts.MSG_BAD_ADDRESS), ("a@exämple.com", drafts.MSG_BAD_ADDRESS),
                 ("a@example.com\r\nBcc: x@y.com", drafts.MSG_ONE_RECIPIENT), ("a@exa‮mple.com", drafts.MSG_BAD_ADDRESS),
                 ("x" * 65 + "@example.com", drafts.MSG_BAD_ADDRESS),
                 ("a@" + "b" * 250 + ".com", drafts.MSG_ADDRESS_TOO_LONG), (None, drafts.MSG_NO_ADDRESS), (42, drafts.MSG_NO_ADDRESS)):
    check(f"refused: {bad!r:.40}", drafts.address_problem(bad) == why, drafts.address_problem(bad))

print("\n== B. subject/body validation (limits, control characters, Unicode)")
check("subject of exactly 200 chars accepted", drafts.text_problem("s" * 200, "subject", drafts.MAX_SUBJECT) is None)
check("subject of 201 chars refused with the count, never cut", "201 characters" in (drafts.text_problem("s" * 201, "subject", 200) or ""))
check("body of exactly 1500 chars accepted", drafts.text_problem("b" * 1500, "body", drafts.MAX_BODY) is None)
check("body of 1501 chars refused", "1501 characters" in (drafts.text_problem("b" * 1501, "body", 1500) or ""))
for ch, label in (("\n", "LF"), ("\r", "CR"), ("\t", "TAB"), ("\x00", "NUL"), ("\x1b", "ESC"), ("\x7f", "DEL"),
                  (" ", "LINE SEPARATOR"), (" ", "PARAGRAPH SEPARATOR"), ("‮", "RLO bidi"),
                  ("⁦", "LRI bidi"), ("‏", "RLM"), ("\x85", "NEL")):
    check(f"{label} refused in subject and body", drafts.text_problem(f"a{ch}b", "subject", 200) and drafts.text_problem(f"a{ch}b", "body", 1500))
for txt in ("Kal milte hain, theek hai?", "آپ کیسے ہیں", "Grüße — 你好 — 🙂", "50% off & more = ok?", "family 👨‍👩‍👧 emoji (ZWJ)"):
    check(f"Unicode/punctuation accepted: {txt[:20]}", drafts.text_problem(txt, "body", 1500) is None)
check("non-text subject refused", drafts.text_problem(5, "subject", 200) is not None)

print("\n== C. validate_fields: whole-draft rules")
check("ordinary draft accepted", drafts.validate_fields(SECRET_TO, SECRET_SUBJ, SECRET_BODY) is None)
check("empty subject with a body accepted", drafts.validate_fields(SECRET_TO, "", "hello") is None)
check("subject with an empty body accepted", drafts.validate_fields(SECRET_TO, "hello", "") is None)
check("empty subject AND body refused", drafts.validate_fields(SECRET_TO, "", "") == drafts.MSG_EMPTY_DRAFT)
check("whitespace-only subject and body refused", drafts.validate_fields(SECRET_TO, "   ", " ") == drafts.MSG_EMPTY_DRAFT)
check("leading/trailing spaces refused (the parser strips them)", drafts.validate_fields(SECRET_TO, " a", "b") is not None)
urdu = "آ" * 400  # each letter becomes 2 UTF-8 bytes -> 6 characters in the link (2,400 > 2,000)
problem = drafts.validate_fields(SECRET_TO, "s", urdu)
check("a body within 1500 chars whose link exceeds 2000 chars is refused (never truncated)",
      problem is not None and "email link" in problem and str(drafts.MAX_MAILTO) in problem, problem)
check("the link-length refusal names counts only, no content", no_content(problem or ""))
_target = drafts.MAX_MAILTO - len(drafts.build_mailto(SECRET_TO, "s", "")) - len("&body=")
body_ok = "é" * 120 + "b" * (_target - 6 * 120)  # 'é' -> %C3%A9 (6 chars); stays under the 1,500-character body limit
check("(setup) the 2000-character body is itself within 1,500 characters", len(body_ok) <= drafts.MAX_BODY, len(body_ok))
check("a link of exactly 2000 characters is accepted", len(drafts.build_mailto(SECRET_TO, "s", body_ok)) == 2000
      and drafts.validate_fields(SECRET_TO, "s", body_ok) is None, len(drafts.build_mailto(SECRET_TO, "s", body_ok)))
check("...and 2001 characters is refused", drafts.validate_fields(SECRET_TO, "s", body_ok + "b") is not None)

print("\n== D. mailto: builder (no header or parameter injection)")
url = drafts.build_mailto(SECRET_TO, SECRET_SUBJ, SECRET_BODY)
check("starts with mailto:<address>?", url.startswith(f"mailto:{SECRET_TO}?"), url)
query = url.split("?", 1)[1]
check("exactly two parameters: subject and body", [p.split("=", 1)[0] for p in query.split("&")] == ["subject", "body"], query)
check("'& cc=' inside the body is encoded (%26, %3D), so no cc parameter exists", "cc=" not in query and "&cc" not in query
      and "%26%20cc%3D" in query, query)
inj = drafts.build_mailto("a@b.co", "x&cc=evil@example.com&bcc=e2@example.com", "y")
check("'&cc=...&bcc=...' in the subject cannot create cc/bcc parameters",
      [p.split("=", 1)[0] for p in inj.split("?", 1)[1].split("&")] == ["subject", "body"], inj)
check("'|' and spaces are percent-encoded (%7C, %20); no '+' for spaces", "%7C" in query and "%20" in query and "+" not in query)
check("decoding gives back exactly the subject and body", unquote(query.split("&")[0][8:]) == SECRET_SUBJ and unquote(query.split("&")[1][5:]) == SECRET_BODY)
check("Unicode is UTF-8 percent-encoded", drafts.build_mailto("a@b.co", "", "آ") == "mailto:a@b.co?body=%D8%A2")
check("no subject -> only body; no body -> only subject; never an empty parameter",
      drafts.build_mailto("a@b.co", "", "x") == "mailto:a@b.co?body=x" and drafts.build_mailto("a@b.co", "x", "") == "mailto:a@b.co?subject=x")
check("a subject containing '?', '#', '%0A' stays encoded", drafts.build_mailto("a@b.co", "a?b#c%0Ad", "") == "mailto:a@b.co?subject=a%3Fb%23c%250Ad")

print("\n== E. store: create / list / get / edit / delete / persistence")
s = fresh("basic")
check("missing file -> empty store, no warning, available", s.list() == () and s.warning == "" and s.available)
check("a missing file is not created just by loading", not s.path.exists())
r = s.create(SECRET_TO, SECRET_SUBJ, SECRET_BODY)
check("create -> ok, 'Draft 1 saved.', draft 1", r.ok and r.message == "Draft 1 saved." and r.draft.id == 1, r)
check("create message has no content", no_content(r.message))
check("file written; temp files cleaned up", s.path.exists() and not list(s.path.parent.glob(".sammi_drafts_*.tmp")))
data = json.loads(s.path.read_text(encoding="utf-8"))
check("file format: version 1, next_id 2, one draft with all fields", data["version"] == 1 and data["next_id"] == 2
      and data["drafts"][0] == {"id": 1, "to": SECRET_TO, "subject": SECRET_SUBJ, "body": SECRET_BODY,
                                "created": "2026-11-16 09:30", "updated": "2026-11-16 09:30"}, data)
r2 = s.create("b@example.com", "second", "")
check("second draft is number 2", r2.ok and r2.draft.id == 2)
check("get(1) returns draft 1; get(99) returns None", s.get(1).subject == SECRET_SUBJ and s.get(99) is None)
again = drafts.DraftStore(path=s.path)
check("restart: drafts survive with the same numbers and text", [d.as_dict() for d in again.list()] == [d.as_dict() for d in s.list()])
r = s.edit(1, "subject", "new subject with body word")
check("edit subject -> 'Draft 1 updated.'; other parts unchanged", r.ok and r.message == "Draft 1 updated." and s.get(1).body == SECRET_BODY
      and s.get(1).subject == "new subject with body word")
check("edit keeps 'created', changes 'updated'", s.get(1).created == "2026-11-16 09:30")
check("edit 'to' validated: two recipients refused, draft unchanged",
      s.edit(1, "to", "a@b.com,c@d.com").message == drafts.MSG_ONE_RECIPIENT and s.get(1).to == SECRET_TO)
check("edit body over the limit refused, draft unchanged", not s.edit(1, "body", "x" * 1501).ok and s.get(1).body == SECRET_BODY)
check("edit that would empty both subject and body is refused",
      s.edit(2, "subject", "").message == drafts.MSG_EMPTY_DRAFT and s.get(2).subject == "second")
check("edit to the same value -> 'nothing changed', not saved", s.edit(2, "subject", "second").message == drafts.MSG_NO_CHANGE)
check("edit unknown field refused", s.edit(1, "cc", "x@y.com").message == drafts.MSG_EDIT_USAGE)
check("edit nonexistent draft -> fixed 'no draft number 9'", s.edit(9, "body", "x").message == drafts.msg_no_such_draft(9))
r = s.delete(1)
check("delete 1 -> 'Draft 1 deleted.'; draft 2 keeps its number", r.ok and r.message == "Draft 1 deleted." and s.ids() == (2,))
check("delete nonexistent -> fixed message, nothing changed", s.delete(1).message == drafts.msg_no_such_draft(1) and s.ids() == (2,))
r = s.create("c@example.com", "third", "")
check("numbers are never reused after a delete (next is 3, not 1)", r.draft.id == 3, r)
check("restart after delete: numbers still 2 and 3, next_id 4",
      drafts.DraftStore(path=s.path).ids() == (2, 3) and json.loads(s.path.read_text(encoding="utf-8"))["next_id"] == 4)
check("delete never auto-runs: a draft stays until deleted", s.get(2) is not None)

print("\n== F. the 50-draft limit")
s = fresh("limit")
for i in range(50):
    s.create(f"p{i}@example.com", f"s{i}", "")
check("exactly 50 drafts can be saved", len(s.list()) == 50 and s.ids()[-1] == 50)
before = s.path.read_bytes()
r = s.create("x@example.com", "51st", "")
check("draft 51 refused with the fixed 'full' message; file unchanged", not r.ok and r.message == drafts.MSG_FULL and s.path.read_bytes() == before)
s.delete(10)
check("after deleting one, a new draft fits (number 51)", s.create("x@example.com", "51st", "").draft.id == 51)

print("\n== G. damaged, unreadable and failed storage")
s = fresh("corrupt")
s.path.write_text("{not json", encoding="utf-8")
s2 = drafts.DraftStore(path=s.path)
backups = list(s.path.parent.glob("sammi_drafts.corrupt-*.json"))
check("invalid JSON -> moved to sammi_drafts.corrupt-<time>.json, start empty, warning", s2.list() == () and len(backups) == 1
      and "broken" in s2.warning and backups[0].read_text(encoding="utf-8") == "{not json", s2.warning)
check("...the store is usable again afterwards", s2.create("a@example.com", "x", "").ok)
for label, payload in (
        ("duplicate ids", {"version": 1, "next_id": 3, "drafts": [
            {"id": 1, "to": "a@b.co", "subject": "x", "body": "", "created": "", "updated": ""},
            {"id": 1, "to": "c@d.co", "subject": "y", "body": "", "created": "", "updated": ""}]}),
        ("wrong version", {"version": 2, "next_id": 1, "drafts": []}),
        ("missing next_id", {"version": 1, "drafts": []}),
        ("bool id", {"version": 1, "next_id": 2, "drafts": [{"id": True, "to": "a@b.co", "subject": "x", "body": "", "created": "", "updated": ""}]}),
        ("entry breaks the rules (newline)", {"version": 1, "next_id": 2, "drafts": [{"id": 1, "to": "a@b.co", "subject": "x\ny", "body": "", "created": "", "updated": ""}]}),
        ("entry with two recipients", {"version": 1, "next_id": 2, "drafts": [{"id": 1, "to": "a@b.co,c@d.co", "subject": "x", "body": "", "created": "", "updated": ""}]}),
        ("51 drafts", {"version": 1, "next_id": 52, "drafts": [{"id": i, "to": "a@b.co", "subject": "x", "body": "", "created": "", "updated": ""} for i in range(1, 52)]}),
        ("a list instead of an object", [])):
    s = fresh("bad")
    s.path.write_text(json.dumps(payload), encoding="utf-8")
    s2 = drafts.DraftStore(path=s.path)
    check(f"{label} -> treated as broken: moved away, empty, warned (never guessed)",
          s2.list() == () and "broken" in s2.warning and not s.path.exists(), s2.warning)
s = fresh("nextid")
s.path.write_text(json.dumps({"version": 1, "next_id": 1, "drafts": [
    {"id": 7, "to": "a@b.co", "subject": "x", "body": "", "created": "", "updated": ""}]}), encoding="utf-8")
s2 = drafts.DraftStore(path=s.path)
check("a too-low next_id is raised above the highest number (no duplicate id possible)", s2.create("b@c.co", "y", "").draft.id == 8)

s = fresh("unreadable")
s.path.write_text(json.dumps({"version": 1, "next_id": 1, "drafts": []}), encoding="utf-8")
with mock.patch.object(Path, "read_text", side_effect=PermissionError("locked")):
    s2 = drafts.DraftStore(path=s.path)
before = s.path.read_bytes()
check("unreadable file -> not available, warned", not s2.available and "could not read" in s2.warning)
check("...create/edit/delete refused with the fixed message and the file is untouched",
      s2.create("a@b.co", "x", "").message == drafts.MSG_STORAGE_UNAVAILABLE and s2.edit(1, "body", "x").message == drafts.MSG_STORAGE_UNAVAILABLE
      and s2.delete(1).message == drafts.MSG_STORAGE_UNAVAILABLE and s.path.read_bytes() == before)

s = fresh("cannotmove")
s.path.write_text("garbage", encoding="utf-8")
with mock.patch.object(drafts.os, "replace", side_effect=PermissionError("in use")):
    s2 = drafts.DraftStore(path=s.path)
check("broken file that cannot be moved -> not available, file untouched, never overwritten",
      not s2.available and s.path.read_text(encoding="utf-8") == "garbage" and s2.create("a@b.co", "x", "").message == drafts.MSG_STORAGE_UNAVAILABLE)

s = fresh("savefail")
s.create("a@example.com", "kept", "")
before = s.path.read_bytes()
with mock.patch.object(drafts.os, "replace", side_effect=OSError("disk full")):
    r = s.create("b@example.com", "lost", "")
check("failed write on create -> fixed message, memory state and file unchanged, temp file removed",
      not r.ok and r.message == drafts.MSG_SAVE_FAILED and s.ids() == (1,) and s.path.read_bytes() == before
      and not list(s.path.parent.glob(".sammi_drafts_*.tmp")))
check("...and the next create still gets number 2 (no gap from the failure)", s.create("b@example.com", "ok", "").draft.id == 2)
with mock.patch.object(drafts.os, "replace", side_effect=OSError("disk full")):
    r_edit, r_del = s.edit(1, "subject", "changed"), s.delete(1)
check("failed write on edit/delete -> nothing changed in memory", r_edit.message == drafts.MSG_SAVE_FAILED
      and r_del.message == drafts.MSG_SAVE_FAILED and s.get(1).subject == "kept")
with mock.patch.object(drafts.os, "fsync", side_effect=OSError("io error")):
    r = s.create("c@example.com", "x", "")
check("failure while writing the temp file (fsync) -> refused, temp removed, state unchanged",
      not r.ok and s.ids() == (1, 2) and not list(s.path.parent.glob(".sammi_drafts_*.tmp")))
interrupted = False
with mock.patch.object(drafts.os, "replace", side_effect=KeyboardInterrupt):
    try:
        s.create("d@example.com", "x", "")
    except KeyboardInterrupt:
        interrupted = True
check("interrupted save (Ctrl+C) is not swallowed; old file intact; temp removed; state unchanged",
      interrupted and drafts.DraftStore(path=s.path).ids() == (1, 2) and s.ids() == (1, 2)
      and not list(s.path.parent.glob(".sammi_drafts_*.tmp")))

print("\n== H. messages never contain draft content")
s = fresh("privacy")
msgs = [s.create(SECRET_TO, SECRET_SUBJ, SECRET_BODY).message, s.edit(1, "body", SECRET_BODY + " more").message,
        s.edit(1, "subject", SECRET_SUBJ + "x" * 300).message, s.edit(1, "to", SECRET_TO + ",b@c.co").message,
        s.edit(1, "body", "SYNTH-BODY\nnext").message, s.delete(1).message, s.delete(1).message]
check("every store message is free of address, subject and body", all(no_content(m) for m in msgs), msgs)
check("the drafts file is excluded from git by the existing pattern", "sammi_*.json" in (Path(drafts.__file__).parent / ".gitignore").read_text(encoding="utf-8"))

print("\n== I. command parser (unambiguous grammar)")
P = drafts.parse_draft_command
c = P("/draft new a@example.com | Status of the body shop | The body is ready | see subject | to: me")
check("subject containing 'body' and a body containing 'subject', 'to' and '|' parse exactly",
      (c.action, c.to, c.subject, c.body) == ("new", "a@example.com", "Status of the body shop", "The body is ready | see subject | to: me"), c)
c = P("   /DRAFT   NEW   a@b.co   |   hi   |   there   ")
check("case and extra whitespace: trimmed parts", (c.action, c.to, c.subject, c.body) == ("new", "a@b.co", "hi", "there"), c)
c = P("/draft new a@b.co | | body only")
check("empty subject part is allowed by the parser (the store decides)", (c.subject, c.body) == ("", "body only"))
check("only one '|' -> usage error, nothing guessed", P("/draft new a@b.co | subject only").error == drafts.MSG_NEW_USAGE)
check("no '|' at all (keyword style) -> usage error", P("/draft new to a@b.co subject x body y").error == drafts.MSG_NEW_USAGE)
check("'/draft new' with nothing -> usage error", P("/draft new").action == "error")
check("/drafts -> list; '/drafts extra' -> error", P("/drafts").action == "list" and P("/drafts 2").error == drafts.MSG_LIST_USAGE)
check("/draft and /draft help -> help", P("/draft").action == "help" and P("/draft help").action == "help")
for sub in ("show", "delete", "open"):
    c = P(f"/draft {sub} 12")
    check(f"/draft {sub} 12 -> {sub}, id 12", (c.action, c.draft_id) == (sub, 12))
    for bad in ("", "x", "0", "-1", "1.5", "1 2", "١", "1234567", "3; open 4", "²"):
        check(f"/draft {sub} {bad!r} -> bad id error", P(f"/draft {sub} {bad}").error == drafts.MSG_BAD_ID, P(f"/draft {sub} {bad}"))
c = P("/draft edit 3 subject  to body subject | x ")
check("edit: everything after the part name is the value (may contain to/body/subject/|)",
      (c.action, c.draft_id, c.field, c.value) == ("edit", 3, "subject", "to body subject | x"), c)
c = P("/draft edit 3 TO a@b.co")
check("edit field name is case-insensitive", (c.field, c.value) == ("to", "a@b.co"))
check("edit with an empty value parses (the store validates it)", P("/draft edit 3 body").value == "" and P("/draft edit 3 body").action == "edit")
check("edit with unknown field -> usage", P("/draft edit 3 cc a@b.co").error == drafts.MSG_EDIT_USAGE)
check("edit with no field -> usage", P("/draft edit 3").error == drafts.MSG_EDIT_USAGE)
check("edit with bad id -> bad id", P("/draft edit x body y").error == drafts.MSG_BAD_ID)
check("unknown sub-command -> fixed error", P("/draft forward 2").error == drafts.MSG_UNKNOWN and P("/draft list").error == drafts.MSG_UNKNOWN)
# 2026-11-26: /draft send N (Gmail; sammi_core shows the draft and asks every time)
check("/draft send N -> send with that number; a bad number -> bad id",
      P("/draft send 2") == drafts.DraftCommand("send", draft_id=2) and P("/draft send x").error == drafts.MSG_BAD_ID
      and P("/draft send").error == drafts.MSG_BAD_ID)
check("typo /draftt -> fixed error (still local)", P("/draftt new x").error == drafts.MSG_UNKNOWN)
check("an over-long command is refused before parsing", P("/draft new a@b.co | s | " + "x" * 5000).error == drafts.MSG_COMMAND_TOO_LONG)
check("parser errors contain no content", all(no_content(P(t).error) for t in (f"/draft new {SECRET_TO} {SECRET_SUBJ}", f"/draft edit x {SECRET_BODY}")))
check("is_draft_command: /draft..., /drafts, /DRAFTS, /draftt are local", all(drafts.is_draft_command(t) for t in ("/draft", "/drafts", " /DRAFTS ", "/draftt x", "/draft new a")))
check("is_draft_command: other text is not", not any(drafts.is_draft_command(t) for t in ("draft an email to bob", "/forget 1", "", "my /draft", None, 5)))
mojibake = "ï»¿/draft new a@b.co | s | b"  # a UTF-8 BOM read as cp1252 (Phase D finding with piped input)
check("Phase D regression: a mis-decoded BOM in front of /draft is still a draft command (kept local)",
      drafts.is_draft_command(mojibake) and drafts.is_draft_command("ï»¿/drafts") and drafts.is_draft_command("x/draft"))
check("...and it is refused by the parser instead of being guessed", P(mojibake).error == drafts.MSG_UNKNOWN
      and P("ï»¿/drafts").error == drafts.MSG_UNKNOWN)

print("\n== J. email-link handler check (read only)")
H = drafts.check_mail_handler
check("ChromeHTML (this laptop today) -> refused as a browser, named, draft kept", not H("ChromeHTML").allowed
      and "web browser (ChromeHTML)" in H("ChromeHTML").reason and "still saved" in H("ChromeHTML").reason)
for prog in ("MSEdgeHTM", "BraveHTML", "FirefoxURL-308046B0AF4A39CB", "AppX90nv6nhay5n6a98fnetv7tpk64pp35es"):
    check(f"browser {prog} refused", not H(prog).allowed and "web browser" in H(prog).reason)
for prog in sorted(drafts.SAFE_MAIL_HANDLERS):
    check(f"desktop email app {prog} allowed", H(prog).allowed and H(prog).progid == prog)
check("unlisted handler refused and named", not H("SomeApp.mailto").allowed and "SomeApp.mailto" in H("SomeApp.mailto").reason)
check("empty / weird / non-text handler refused as unknown", all(H(x).reason == drafts.MSG_HANDLER_UNKNOWN and not H(x).allowed
                                                               for x in ("", None, "Chrome HTML", "x" * 81, "a\nb", 5)))
check("matching is exact: a lower-case copy of an allowed id is not allowed", not H("outlook.url.mailto.15").allowed)
fake_reg = types.ModuleType("winreg")
fake_reg.HKEY_CURRENT_USER = "HKCU"
opened = []


class _Key:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


fake_reg.OpenKey = lambda root, path: opened.append((root, path)) or _Key()
fake_reg.QueryValueEx = lambda key, name: ("Thunderbird.Url.mailto", 1)
with mock.patch.dict(sys.modules, {"winreg": fake_reg}):
    got = drafts.read_mailto_progid()
check("read_mailto_progid reads HKCU ...\\mailto\\UserChoice ProgId (read only)", got == "Thunderbird.Url.mailto"
      and opened == [("HKCU", drafts._MAILTO_USERCHOICE)], (got, opened))
fake_reg.OpenKey = lambda root, path: (_ for _ in ()).throw(FileNotFoundError())
with mock.patch.dict(sys.modules, {"winreg": fake_reg}):
    check("missing registry key -> '' (refused later as unknown)", drafts.read_mailto_progid() == "")
check("fake winreg exposes no write call that drafts.py could use", not any(n in drafts.__dict__ for n in ("SetValueEx", "SetValue")))

print("\n== K. static safety of drafts.py (no sending, launching, network or registry writes)")
tree = ast.parse(Path(drafts.__file__).read_text(encoding="utf-8"))
names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
imports = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
           for a in (n.names if isinstance(n, ast.Import) else [types.SimpleNamespace(name=n.module or "")])}
forbidden_names = {"startfile", "system", "Popen", "run", "call", "urlopen", "SetValueEx", "SetValue", "CreateKey", "DeleteKey",
                   "DeleteValue", "sendmail", "send_message", "connect", "open_new", "ShellExecute"}
check("no launching / sending / registry-write names are used", not (names & forbidden_names), names & forbidden_names)
check("imports only standard-library modules needed for local work",
      imports <= {"__future__", "hashlib", "json", "os", "re", "tempfile", "unicodedata", "dataclasses", "datetime", "pathlib",
                  "typing", "urllib", "winreg"}, imports)
check("no smtplib / socket / subprocess / webbrowser / requests / google imports",
      not imports & {"smtplib", "socket", "subprocess", "webbrowser", "requests", "google", "http", "ssl"})
check("drafts.py does not import any other SAMMI module (isolated)", not imports & {"main", "brain", "permissions", "action_log", "mic", "voice", "tools"})

shutil.rmtree(str(TMP), ignore_errors=True)
print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} drafts tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
