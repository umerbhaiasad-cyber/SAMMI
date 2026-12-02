"""
drafts.py -- SAMMI's local email drafts (Milestone 7, Option A: local drafts + mail-app handoff).

This module only stores drafts on this laptop, checks them, parses the typed /draft commands, and builds the mailto:
link that main.py may hand to an email app after a fresh confirmation. There is no sending code, no network code and
no launching code in this file. (2026-11-26: sending ONE draft from Umer's Gmail is done by gmail_send.py, only after
Umer clicks Send / types yes on its preview -- see sammi_core.handle_draft_send.)

Commands (parsed here, run by main.py; typed only, except /drafts which may also be spoken):
  /drafts                                   list drafts (number, recipient, subject) on screen
  /draft  or  /draft help                   show the command list
  /draft new <address> | <subject> | <body> save a new draft (the first two | separate the three parts)
  /draft show N                             show draft N in full, on screen only
  /draft edit N to <address>                change one part of draft N; everything after the
  /draft edit N subject <text>              part name is the new value (it may contain any word,
  /draft edit N body <text>                 including 'to', 'subject', 'body' or '|')
  /draft delete N                           delete draft N (main.py asks for a typed yes)
  /draft open N                             hand draft N to the email app (main.py: SENSITIVE, asks every time)
  /draft send N                             send draft N from Umer's Gmail (main.py: SENSITIVE, asks every time)

Grammar (unambiguous): in "/draft new" the address ends at the FIRST "|" and the subject ends at the SECOND "|";
everything after the second "|" is the body, so the body may contain "|" and any command word, and a subject may
contain the word "body". A subject can never contain "|". "N" is the draft's own number (it never changes when other
drafts are deleted and is never reused).

Rules: one recipient (a plain address, no display name, no cc/bcc); subject at most 200 characters; body at most 1,500;
no line breaks or hidden control characters in any part; a subject or a body is required; the whole mailto: link must
stay within 2,000 characters. Nothing is ever cut short: a draft that breaks a rule is refused with a fixed message.

Storage: sammi_drafts.json next to the code (covered by .gitignore), at most 50 drafts, kept until deleted. Plain
text, NOT encrypted (like the notes). Writes are atomic (temp file + replace). A broken file is renamed to
sammi_drafts.corrupt-<time>.json and SAMMI starts with no drafts; a file that cannot be read or moved is never
overwritten (saving is then refused).

Privacy: messages returned by this module never contain a recipient, subject or body; they may be spoken (speech
goes to an online voice service) and may be written to logs.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Callable, NamedTuple, Optional

# Startup cost (M7 performance check): records are NamedTuples, not dataclasses, and hashlib / urllib.parse are
# imported only when a draft is checked, fingerprinted or handed off, so SAMMI's startup loads nothing extra for them.

DEFAULT_PATH = Path(__file__).resolve().parent / "sammi_drafts.json"
FILE_VERSION = 1
MAX_DRAFTS = 50
MAX_ADDRESS = 254
MAX_LOCAL_PART = 64
MAX_SUBJECT = 200
MAX_BODY = 1500
MAX_MAILTO = 2000
MAX_COMMAND = 4000  # a whole typed /draft command; longer input is refused before parsing
MAX_ID_DIGITS = 6
FIELDS = ("to", "subject", "body")
_FIELD_NAMES = {"to": "address", "subject": "subject", "body": "body"}

# ---- fixed messages (never contain draft content) --------------------------------------------
MSG_STORAGE_UNAVAILABLE = ("I cannot use the drafts file right now, so nothing was saved or changed. "
                           "Your existing file was left untouched.")
MSG_SAVE_FAILED = "I could not write the drafts file, so nothing was saved or changed."
MSG_FULL = f"You already have {MAX_DRAFTS} drafts, the most I keep. Delete one with /draft delete N first. Nothing was saved."
MSG_ONE_RECIPIENT = ("A draft can have only one recipient: one plain address like name@example.com, without commas, "
                     "semicolons, spaces or a display name. Nothing was saved.")
MSG_NO_ADDRESS = "A draft needs one email address, like name@example.com. Nothing was saved."
MSG_BAD_ADDRESS = "That does not look like a plain email address, like name@example.com. Nothing was saved."
MSG_ADDRESS_TOO_LONG = f"That email address is too long (the limit is {MAX_ADDRESS} characters). Nothing was saved."
MSG_EMPTY_DRAFT = "A draft needs a subject or a body. Nothing was saved."
MSG_NO_CHANGE = "That is already the value in this draft, so nothing changed."
MSG_COMMAND_TOO_LONG = f"That command is too long (the limit is {MAX_COMMAND} characters). Nothing was saved."
MSG_NEW_USAGE = ("To save a draft, type: /draft new address | subject | body. "
                 "Use the | sign twice, to separate the three parts. Nothing was saved.")
MSG_EDIT_USAGE = ("To change a draft, type: /draft edit N to address, /draft edit N subject text, "
                  "or /draft edit N body text.")
MSG_BAD_ID = "Please give the draft number, like /draft show 2. Type /drafts to see the numbers."
MSG_LIST_USAGE = "Type /drafts on its own to list your drafts."
MSG_UNKNOWN = "I did not understand that draft command, so I did nothing. Type /draft to see the commands."

HELP_LINES = (
    "  Draft commands (drafts stay on this laptop; SAMMI sends only after you click Send):",
    "    /drafts                                   list your drafts",
    "    /draft new address | subject | body       save a new draft",
    "    /draft show N                             show draft N",
    "    /draft edit N to address                  change the address",
    "    /draft edit N subject text                change the subject",
    "    /draft edit N body text                   change the body",
    "    /draft delete N                           delete draft N (asks first)",
    "    /draft open N                             open draft N in your email app (asks first; you press Send there)",
    "    /draft send N                             send draft N from your Gmail (shows it first; you click Send)",
    "  The address ends at the first | and the subject at the second |. The body may contain anything.",
)


def msg_saved(draft_id: int) -> str:
    return f"Draft {draft_id} saved."


def msg_updated(draft_id: int) -> str:
    return f"Draft {draft_id} updated."


def msg_deleted(draft_id: int) -> str:
    return f"Draft {draft_id} deleted."


def msg_no_such_draft(draft_id: int) -> str:
    return f"There is no draft number {draft_id}. Type /drafts to see your drafts."


# ---- validation ----------------------------------------------------------------------------
# Bidirectional-text controls can make a preview show something other than what is stored, so they are refused.
_BIDI_CONTROLS = frozenset("‎‏‪‫‬‭‮⁦⁧⁨⁩؜")
_BAD_CATEGORIES = frozenset({"Cc", "Cs", "Co", "Cn", "Zl", "Zp"})
_LOCAL_RE = re.compile(r"[A-Za-z0-9_+\-]+(?:\.[A-Za-z0-9_+\-]+)*", re.ASCII)
_DOMAIN_RE = re.compile(r"(?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", re.ASCII)
_MULTI_RECIPIENT_CHARS = frozenset(",;<>\"'()[]")


def _has_bad_character(value: str) -> bool:
    return any(ch in _BIDI_CONTROLS or unicodedata.category(ch) in _BAD_CATEGORIES for ch in value)


def address_problem(address: object) -> Optional[str]:
    """None if `address` is ONE plain email address that drafts accept, else a fixed reason."""
    if not isinstance(address, str) or not address:
        return MSG_NO_ADDRESS
    if any(ch.isspace() for ch in address) or address.count("@") > 1 or any(ch in _MULTI_RECIPIENT_CHARS for ch in address):
        return MSG_ONE_RECIPIENT
    if _has_bad_character(address):
        return MSG_BAD_ADDRESS
    if len(address) > MAX_ADDRESS:
        return MSG_ADDRESS_TOO_LONG
    local, sep, domain = address.partition("@")
    if not sep or len(local) > MAX_LOCAL_PART:
        return MSG_BAD_ADDRESS
    if not _LOCAL_RE.fullmatch(local) or not _DOMAIN_RE.fullmatch(domain):
        return MSG_BAD_ADDRESS
    return None


def text_problem(value: object, field: str, limit: int) -> Optional[str]:
    """None if `value` is acceptable single-line text for this field, else a fixed reason (no content)."""
    name = _FIELD_NAMES.get(field, field)
    if not isinstance(value, str):
        return f"The {name} is not text. Nothing was saved."
    if len(value) > limit:
        return f"The {name} is too long ({len(value)} characters; the limit is {limit}). Nothing was saved."
    if _has_bad_character(value):
        return (f"The {name} has a line break or a hidden control character, which drafts do not allow. "
                "Nothing was saved.")
    return None


def build_mailto(to: str, subject: str, body: str) -> str:
    """The mailto: link for one draft. Only the address, subject and body exist in it; every part is percent-encoded
    (UTF-8), so no part can add another header (cc, bcc, ...) or parameter. Call validate_fields() first."""
    from urllib.parse import quote  # not needed at SAMMI startup
    params = []
    if subject:
        params.append("subject=" + quote(subject, safe=""))
    if body:
        params.append("body=" + quote(body, safe=""))
    url = "mailto:" + quote(to, safe="@")
    return url + ("?" + "&".join(params) if params else "")


def validate_fields(to: object, subject: object, body: object) -> Optional[str]:
    """None if the three parts make an acceptable draft, else the first fixed reason."""
    problem = (address_problem(to) or text_problem(subject, "subject", MAX_SUBJECT)
               or text_problem(body, "body", MAX_BODY))
    if problem:
        return problem
    if not subject.strip() and not body.strip():
        return MSG_EMPTY_DRAFT
    if subject != subject.strip() or body != body.strip():
        return "A part of the draft starts or ends with spaces. Nothing was saved."
    length = len(build_mailto(to, subject, body))
    if length > MAX_MAILTO:
        return (f"This draft would be too long to hand to an email app ({length} characters in the email link; "
                f"the limit is {MAX_MAILTO}). Shorten the body. Nothing was saved.")
    return None


# ---- the draft and the store ------------------------------------------------------------------

class Draft(NamedTuple):
    id: int
    to: str
    subject: str
    body: str
    created: str
    updated: str

    def fingerprint(self) -> str:
        """A hash of exactly what would be handed off (number, address, subject, body)."""
        import hashlib  # only needed for a handoff
        raw = json.dumps([self.id, self.to, self.subject, self.body], ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def as_dict(self) -> dict:
        return {"id": self.id, "to": self.to, "subject": self.subject, "body": self.body,
                "created": self.created, "updated": self.updated}


class Result(NamedTuple):
    ok: bool
    message: str
    draft: Optional[Draft] = None


class DraftStore:
    """The drafts in sammi_drafts.json. Never raises on a bad file; refuses to overwrite a file it could not read."""

    def __init__(self, path: Optional[os.PathLike | str] = None, clock: Callable[[], datetime] = datetime.now):
        self.path = Path(path) if path else DEFAULT_PATH
        self.warning = ""
        self._clock = clock
        self._drafts: list[Draft] = []
        self._next_id = 1
        self._unavailable = False
        self._load()

    # ---- reading -------------------------------------------------------------------------
    def _load(self) -> None:
        try:
            if not self.path.exists():
                return
            raw = self.path.read_text(encoding="utf-8")
        except OSError:
            self._unavailable = True
            self.warning = "I could not read the drafts file. Drafts are not available until it can be read."
            return
        try:
            drafts, next_id = self._parse(raw)
        except (ValueError, TypeError, KeyError) as error:  # JSONDecodeError is a ValueError
            self._move_broken_file(error)
            return
        self._drafts, self._next_id = drafts, next_id

    @staticmethod
    def _parse(raw: str) -> tuple[list[Draft], int]:
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("version") != FILE_VERSION:
            raise ValueError("unsupported file format")
        entries, next_id = data["drafts"], data["next_id"]
        if not isinstance(entries, list) or type(next_id) is not int or next_id < 1:
            raise ValueError("wrong shape")
        if len(entries) > MAX_DRAFTS:
            raise ValueError("too many drafts")
        drafts, seen = [], set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("a draft has the wrong shape")
            draft_id = entry["id"]
            if type(draft_id) is not int or draft_id < 1 or draft_id >= 10 ** MAX_ID_DIGITS:
                raise ValueError("a draft has a bad number")
            if draft_id in seen:
                raise ValueError("two drafts have the same number")
            seen.add(draft_id)
            to, subject, body = entry["to"], entry["subject"], entry["body"]
            created, updated = entry["created"], entry["updated"]
            if not all(isinstance(x, str) for x in (created, updated)) or validate_fields(to, subject, body):
                raise ValueError("a draft breaks the draft rules")
            drafts.append(Draft(draft_id, to, subject, body, created, updated))
        highest = max(seen, default=0)
        return drafts, max(next_id, highest + 1)

    def _move_broken_file(self, error: Exception) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}{self.path.suffix}")
        try:
            os.replace(self.path, backup)
        except OSError:
            self._unavailable = True  # never overwrite a file we could neither read nor move away
            self.warning = (f"The drafts file was broken ({type(error).__name__}) and could not be moved away, so drafts "
                            "are not available. The file was left untouched.")
            return
        self.warning = f"The drafts file was broken ({type(error).__name__}). I kept it as {backup.name} and started with no drafts."

    # ---- writing -------------------------------------------------------------------------
    def _save(self, drafts: list[Draft], next_id: int) -> None:
        payload = json.dumps({"version": FILE_VERSION, "next_id": next_id, "drafts": [d.as_dict() for d in drafts]},
                             indent=2, ensure_ascii=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".sammi_drafts_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    def _commit(self, drafts: list[Draft], next_id: int) -> bool:
        """Save, then adopt the new state. On any write error the old state is kept and False is returned."""
        try:
            self._save(drafts, next_id)
        except OSError:
            return False
        self._drafts, self._next_id = drafts, next_id
        return True

    def _now(self) -> str:
        return self._clock().strftime("%Y-%m-%d %H:%M")

    # ---- public API ----------------------------------------------------------------------
    @property
    def available(self) -> bool:
        return not self._unavailable

    def list(self) -> tuple[Draft, ...]:
        return tuple(self._drafts)

    def ids(self) -> tuple[int, ...]:
        return tuple(d.id for d in self._drafts)

    def get(self, draft_id: int) -> Optional[Draft]:
        return next((d for d in self._drafts if d.id == draft_id), None)

    def create(self, to: str, subject: str, body: str) -> Result:
        if self._unavailable:
            return Result(False, MSG_STORAGE_UNAVAILABLE)
        problem = validate_fields(to, subject, body)
        if problem:
            return Result(False, problem)
        if len(self._drafts) >= MAX_DRAFTS:
            return Result(False, MSG_FULL)
        draft_id = self._next_id
        if self.get(draft_id) is not None or draft_id >= 10 ** MAX_ID_DIGITS:  # never overwrite an existing draft
            return Result(False, MSG_STORAGE_UNAVAILABLE)
        now = self._now()
        draft = Draft(draft_id, to, subject, body, now, now)
        if not self._commit(self._drafts + [draft], draft_id + 1):
            return Result(False, MSG_SAVE_FAILED)
        return Result(True, msg_saved(draft_id), draft)

    def edit(self, draft_id: int, field: str, value: str) -> Result:
        if self._unavailable:
            return Result(False, MSG_STORAGE_UNAVAILABLE)
        if field not in FIELDS:
            return Result(False, MSG_EDIT_USAGE)
        old = self.get(draft_id)
        if old is None:
            return Result(False, msg_no_such_draft(draft_id))
        parts = {"to": old.to, "subject": old.subject, "body": old.body, field: value}
        problem = validate_fields(parts["to"], parts["subject"], parts["body"])
        if problem:
            return Result(False, problem)
        if parts[field] == getattr(old, field):
            return Result(False, MSG_NO_CHANGE, old)
        new = Draft(old.id, parts["to"], parts["subject"], parts["body"], old.created, self._now())
        drafts = [new if d.id == draft_id else d for d in self._drafts]
        if not self._commit(drafts, self._next_id):
            return Result(False, MSG_SAVE_FAILED)
        return Result(True, msg_updated(draft_id), new)

    def delete(self, draft_id: int) -> Result:
        if self._unavailable:
            return Result(False, MSG_STORAGE_UNAVAILABLE)
        old = self.get(draft_id)
        if old is None:
            return Result(False, msg_no_such_draft(draft_id))
        if not self._commit([d for d in self._drafts if d.id != draft_id], self._next_id):
            return Result(False, MSG_SAVE_FAILED)
        return Result(True, msg_deleted(draft_id), old)


# ---- command parsing (pure) -------------------------------------------------------------------

class DraftCommand(NamedTuple):
    action: str  # "list", "help", "new", "show", "edit", "delete", "open", "send" or "error"
    draft_id: Optional[int] = None
    field: str = ""
    to: str = ""
    subject: str = ""
    body: str = ""
    value: str = ""
    error: str = ""


_HEAD_RE = re.compile(r"(\S+)\s*(.*)", re.DOTALL)
_ID_RE = re.compile(r"[0-9]{1,%d}" % MAX_ID_DIGITS, re.ASCII)


def is_draft_command(text: object) -> bool:
    """True when the first word CONTAINS /draft (/draft, /drafts, typos like /draftt, and junk in front such as a
    mis-decoded byte-order mark 'ï»¿/draft'): handled locally, never sent to Gemini. Anything that is not exactly
    /draft or /drafts is then refused locally by parse_draft_command (fail closed: draft text never leaves)."""
    if not isinstance(text, str):
        return False
    words = text.strip().split(None, 1)
    return bool(words) and "/draft" in words[0].lower()


def _parse_id(token: str) -> Optional[int]:
    token = token.strip()
    if not _ID_RE.fullmatch(token):
        return None
    value = int(token)
    return value if value >= 1 else None


def parse_draft_command(text: str) -> DraftCommand:
    """Turn a typed /draft... command into a DraftCommand. Pure; never raises; never guesses."""
    t = str(text or "").strip()
    if len(t) > MAX_COMMAND:
        return DraftCommand("error", error=MSG_COMMAND_TOO_LONG)
    match = _HEAD_RE.fullmatch(t)
    if not match:
        return DraftCommand("error", error=MSG_UNKNOWN)
    head, rest = match.group(1).lower(), match.group(2).strip()
    if head == "/drafts":
        return DraftCommand("list") if not rest else DraftCommand("error", error=MSG_LIST_USAGE)
    if head != "/draft":
        return DraftCommand("error", error=MSG_UNKNOWN)
    if not rest or rest.lower() == "help":
        return DraftCommand("help")
    sub_match = _HEAD_RE.fullmatch(rest)
    sub, arg = sub_match.group(1).lower(), sub_match.group(2)
    if sub == "new":
        parts = arg.split("|", 2)
        if len(parts) != 3:
            return DraftCommand("error", error=MSG_NEW_USAGE)
        return DraftCommand("new", to=parts[0].strip(), subject=parts[1].strip(), body=parts[2].strip())
    if sub in {"show", "delete", "open", "send"}:
        draft_id = _parse_id(arg)
        if draft_id is None:
            return DraftCommand("error", error=MSG_BAD_ID)
        return DraftCommand(sub, draft_id=draft_id)
    if sub == "edit":
        edit_match = re.fullmatch(r"(\S+)\s+(\S+)(?:\s+(.*))?", arg.strip(), re.DOTALL)
        if not edit_match:
            return DraftCommand("error", error=MSG_EDIT_USAGE)
        draft_id, field = _parse_id(edit_match.group(1)), edit_match.group(2).lower()
        if draft_id is None:
            return DraftCommand("error", error=MSG_BAD_ID)
        if field not in FIELDS:
            return DraftCommand("error", error=MSG_EDIT_USAGE)
        return DraftCommand("edit", draft_id=draft_id, field=field, value=(edit_match.group(3) or "").strip())
    return DraftCommand("error", error=MSG_UNKNOWN)


# ---- the Windows email-link handler (read only; nothing here changes Windows or opens anything) ----------------
# A mailto: link carries the full recipient, subject and body. It is handed off ONLY to a known desktop email app.
# A web browser (or any handler not listed here) is refused: the browser receives the whole draft on its command line,
# and a web-mail handler would put it into a web address (browser history, possibly synced, and the provider's logs).
# Umer changes the default email app himself in Windows Settings; SAMMI never changes it.
SAFE_MAIL_HANDLERS = frozenset({
    "Outlook.URL.mailto.15",                 # classic desktop Outlook (Microsoft 365 / Office 2013 and later)
    "Thunderbird.Url.mailto",                # Mozilla Thunderbird
    "AppXydk58wgm44se4b399k9zyd3gk3bc8ye",   # Windows Mail (Mail and Calendar app)
})
_BROWSER_HINTS = ("chromehtml", "msedgehtm", "bravehtml", "firefoxurl", "firefoxhtml", "opera", "vivaldi",
                  "ie.http", "appx90nv6nhay5n6a98fnetv7tpk64pp35es")
_MAILTO_USERCHOICE = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\mailto\UserChoice"
_PROGID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]{0,79}", re.ASCII)

MSG_HANDLER_UNKNOWN = ("I could not find which app Windows uses for email links, so I did not hand off the draft. "
                       "The draft is still saved.")


class HandlerCheck(NamedTuple):
    progid: str
    allowed: bool
    reason: str


def read_mailto_progid() -> str:
    """The ProgId Windows uses for mailto: links for this user ('' if unknown). Read only."""
    try:
        import winreg  # Windows only; imported here so the module still loads (and is testable) elsewhere
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _MAILTO_USERCHOICE) as key:
            value, _kind = winreg.QueryValueEx(key, "ProgId")
    except (ImportError, OSError):
        return ""
    return value if isinstance(value, str) else ""


def check_mail_handler(progid: object) -> HandlerCheck:
    """Allowed only for a listed desktop email app. A browser, an unlisted or an unreadable handler is refused."""
    if not isinstance(progid, str) or not _PROGID_RE.fullmatch(progid):
        return HandlerCheck("", False, MSG_HANDLER_UNKNOWN)
    if progid in SAFE_MAIL_HANDLERS:
        return HandlerCheck(progid, True, "")
    if any(hint in progid.lower() for hint in _BROWSER_HINTS):
        return HandlerCheck(progid, False, (
            f"Windows opens email links with a web browser ({progid}), not an email app, so I did not hand off the "
            "draft: the browser would receive the whole draft. The draft is still saved. To use this, set an email "
            "app as the default for email links in Windows Settings yourself."))
    return HandlerCheck(progid, False, (
        f"Windows opens email links with {progid}, which is not on my list of known email apps, so I did not hand "
        "off the draft. The draft is still saved."))
