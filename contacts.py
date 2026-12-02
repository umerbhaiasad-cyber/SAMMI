"""
contacts.py -- Dexter plan Phase C (2026-11-27): Umer's contacts book, on this laptop only.

"email my mom ..." / "WhatsApp Ali ..." need an address or a number. A spoken address or number can be misheard, and
the AI model must never invent one, so the ONLY source is this book: Umer TYPES each entry once
(/contacts add mom mom@example.com, /contacts add ali +92 300 1234567) and SAMMI looks the name up later.

Rules:
- The file sammi_contacts.json stays on this laptop. Addresses and numbers are never sent to Gemini, never spoken and
  never written to the action log; they are shown on screen only (in the Send preview and in /contacts).
- Changing the book (/contacts add, /contacts remove) is typed only. Spoken /contacts commands are refused by sammi_core.
- An email address must pass drafts.address_problem; a phone number must be international (+ country code, 8 to 15
  digits). A local number like 0300... is refused with a hint (SAMMI never guesses the country code).
- Names: 1 to 24 characters, letters, digits, spaces, dot, dash. "my mom", "mom's", "ammi" and "mother" find "mom".
Standard library only. Never raises on a damaged file: it starts empty and keeps the damaged file untouched.

HANDOFF 49 (2026-11-28, Umer's first live test):
- /contacts add keeps only the name out of a typed sentence ("/contacts add this is my mom email x@y.com" -> "mom")
  and always says the saved name plus how to fix it.
- /contacts rename <old> <new> (typed only) fixes a wrong name; it merges into an existing contact when nothing clashes.
- A misheard extra word does not break a lookup: "mom singhi" finds "mom" (only a known family word inside the name).
- correction_reply(): "no its my mom number" is answered here, locally and honestly (SAMMI cannot change contacts
  from chat; it names the exact /contacts rename command), instead of going to Gemini, which once said "I will
  remember that" although it can save nothing.
"""

import json
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path

import drafts

DEFAULT_PATH = Path(__file__).resolve().parent / "sammi_contacts.json"
FILE_VERSION = 1
MAX_CONTACTS = 50
MAX_NAME = 24
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9 .\-]{0,23}$")
_PHONE_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")

# Family words that mean the same person (both directions). Only used when the exact name is not in the book.
_SAME = (
    {"mom", "mother", "mum", "mama", "ammi", "ammy", "ami", "maa", "ma", "mommy", "mummy", "amma"},
    {"dad", "father", "papa", "abbu", "abu", "baba", "daddy", "pa", "abba"},
    {"brother", "bro", "bhai", "bhaijan", "bhaiya"},
    {"sister", "sis", "behen", "baji", "apa", "api"},
    {"wife", "biwi", "begum"},
    {"husband", "shohar"},
    {"grandma", "grandmother", "nani", "dadi"},
    {"grandpa", "grandfather", "nana", "dada"},
)

# Words that are never part of a contact name when they appear in a typed /contacts add sentence (HANDOFF 49).
_NOT_NAME = frozenset({
    "this", "that", "it", "its", "is", "was", "my", "the", "a", "an", "of", "for", "to", "here", "new", "no", "not",
    "number", "num", "phone", "mobile", "cell", "whatsapp", "email", "e-mail", "mail", "address", "id", "contact",
    "her", "his", "s"})

HELP = ("Use /contacts to see them, /contacts add <name> <email or +number> (for example /contacts add mom "
        "mom@example.com or /contacts add ali +92 300 1234567), /contacts rename <old name> <new name>, or "
        "/contacts remove <name>.")
MSG_VOICE_REFUSAL = "Contacts can only be added or changed by typing /contacts."
MSG_NONE = "Your contacts book is empty. Add someone with /contacts add <name> <email or +number>."
MSG_LISTED = "Your contacts are on the screen. They stay on this laptop."
MSG_BAD_NAME = "A contact name must be 1 to 24 letters or numbers (spaces, dots and dashes are fine)."
MSG_BAD_PHONE = ("That number needs the country code, like +92 300 1234567 (I never guess the country). "
                 "Nothing was saved.")
MSG_BAD_VALUE = "Please give an email address or a phone number with + and the country code. Nothing was saved."
MSG_FULL = f"You already have {MAX_CONTACTS} contacts, the most I keep. Remove one first. Nothing was saved."
MSG_SAVE_FAILED = "I could not save the contacts file, so nothing changed."
MSG_REMOVED = "I removed {name} from your contacts."
MSG_NO_SUCH = "{name} is not in your contacts."
MSG_SAVED = "Saved {name}'s {what} under the name \"{name}\". Wrong name? Type /contacts rename {name} <right name>."
MSG_RENAMED = "Done: \"{old}\" is now called \"{new}\"."
MSG_MERGED = "Done: \"{old}\" was added to \"{new}\". {new} now has {what}."
MSG_RENAME_CLASH = ("\"{new}\" already has a different {what}, so I changed nothing. Remove one first with "
                    "/contacts remove <name>.")
MSG_RENAME_HELP = "Type /contacts rename <old name> <new name>, for example /contacts rename ali mom."
MSG_CANNOT_CHANGE = "I can't change your contacts from chat; only a typed /contacts command can."
MSG_FIX_LAST = (MSG_CANNOT_CHANGE + " You saved that {what} under \"{last}\". To give it to {who}, type: "
                "/contacts rename {last} {who}")
MSG_FIX_GENERAL = (MSG_CANNOT_CHANGE + " Type /contacts to see them, /contacts rename <old name> {who} to fix a name, "
                   "or /contacts add {who} <email or +number>.")
LAST_SAVED_SECONDS = 30 * 60


def clean_name(text):
    """'mom' for 'My Mom', "mom's", ' MOM ' ; None if it is not a valid contact name."""
    if not isinstance(text, str):
        return None
    t = unicodedata.normalize("NFKC", text).lower().strip()
    t = re.sub(r"['’]s\b", "", t)
    t = " ".join(t.split())
    for prefix in ("my ", "the ", "to ", "for "):
        if t.startswith(prefix):
            t = t[len(prefix):]
    t = t.strip(" .,!?")
    return t if _NAME_RE.fullmatch(t or "") else None


def clean_phone(text):
    """'+923001234567' for '+92 300-123 4567'; None if it is not an international number."""
    if not isinstance(text, str):
        return None
    t = re.sub(r"[\s\-().]", "", text.strip())
    if t.startswith("00"):
        t = "+" + t[2:]
    return t if _PHONE_RE.fullmatch(t) else None


def looks_like_phone(text):
    return isinstance(text, str) and bool(re.fullmatch(r"[+0-9][0-9\s\-().]{5,24}", text.strip()))


def _family(name):
    for group in _SAME:
        if name in group:
            return group
    return {name}


def _is_family_word(word):
    return any(word in group for group in _SAME)


def family_word_in(name):
    """The ONE family word inside a longer spoken name ('mom singhi' -> 'mom'), else None (none, or two different)."""
    clean = clean_name(name)
    if clean is None or " " not in clean:
        return None
    found = {w for w in clean.split() if _is_family_word(w)}
    return found.pop() if len(found) == 1 else None


def display_name(spoken_name):
    """The name to use in a reply about a spoken name: the family word when there is one inside ('mom singhi' -> 'mom'),
    else the cleaned name, else ''."""
    return family_word_in(spoken_name) or clean_name(spoken_name) or ""


def name_from_sentence(text):
    """'mom' for a typed 'this is my mom email'; the plain cleaned name when nothing needs removing; None if no name is
    left."""
    clean = clean_name(text)
    if clean is not None and not any(w in _NOT_NAME for w in clean.split()):
        return clean
    if not isinstance(text, str) or len(text) > 80:
        return None
    t = re.sub(r"['’]s\b", "", unicodedata.normalize("NFKC", text).lower())
    kept = [w for w in t.replace(",", " ").split() if w not in _NOT_NAME]
    return clean_name(" ".join(kept)) if kept else None


_CORRECTION_RE = re.compile(
    r"(?:(?:no|nope|wrong|sorry|oh|actually|wait)[ ,]+)*"
    r"(?:it'?s|its|it is|that'?s|thats|that is|this is|this was|that was|it was)\s+"
    r"(?:not\s+[a-z][a-z .\-]{0,23}?(?:'s)?\s*,?\s*(?:but|it'?s)?\s*)?"
    r"(?P<my>my\s+)?(?P<who>[a-z][a-z .\-]{0,23}?)(?:'s|s)?\s+"
    r"(?:whatsapp\s+|phone\s+|mobile\s+|cell\s+|e-?mail\s+)?(?P<field>number|no|email|e-mail|mail|address|id)"
    r"(?:\s+not\s+[a-z][a-z .'\-]{0,24})?")


def correction_reply(text, book):
    """A local, honest answer to 'no its my mom number' / "that's my mom's email" (a correction of a contact said in
    chat), or None when the text is not such a sentence. Nothing is changed here."""
    t = " ".join(unicodedata.normalize("NFKC", str(text or "")).lower().replace("’", "'").split()).strip(" .!?")
    if not t or len(t) > 120 or t.startswith("/"):
        return None
    m = _CORRECTION_RE.fullmatch(t)
    if not m:
        return None
    who = display_name(m.group("who"))
    if not who or who in _NOT_NAME:
        return None
    known = set(book.names()) if book is not None else set()
    if not (m.group("my") or _is_family_word(who) or who in known):  # "it's a good number" is not about a contact
        return None
    field = "email" if m.group("field") in ("email", "e-mail", "mail", "address", "id") else "phone"
    last = book.recent_save() if book is not None else None
    if last and last[1] == field and last[0] != who and last[0] not in _family(who):
        return MSG_FIX_LAST.format(what="email address" if field == "email" else "number", last=last[0], who=who)
    return MSG_FIX_GENERAL.format(who=who)


class ContactBook:
    """{name: {"email": str?, "phone": str?}} in sammi_contacts.json. `warning` explains a damaged file."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DEFAULT_PATH
        self.warning = ""
        self._items = {}
        self._last_save = None  # (name, field, monotonic time) of the last /contacts add in this run, memory only
        self._load()

    # ---- file ---------------------------------------------------------------------------------------------------
    def _load(self):
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("contacts") if isinstance(raw, dict) and raw.get("version") == FILE_VERSION else None
            if not isinstance(items, dict) or len(items) > MAX_CONTACTS:
                raise ValueError("shape")
            clean = {}
            for name, entry in items.items():
                if clean_name(name) != name or not isinstance(entry, dict):
                    raise ValueError("name")
                email, phone = entry.get("email"), entry.get("phone")
                if email is not None and drafts.address_problem(email) is not None:
                    raise ValueError("email")
                if phone is not None and clean_phone(phone) != phone:
                    raise ValueError("phone")
                if email is None and phone is None:
                    raise ValueError("empty")
                clean[name] = {k: v for k, v in (("email", email), ("phone", phone)) if v is not None}
            self._items = clean
        except (OSError, ValueError, TypeError, AttributeError):
            self._items = {}
            self.warning = ("The contacts file is damaged, so I started with an empty book. The file was left "
                            "untouched; fix or delete sammi_contacts.json.")
            self._damaged = True

    def _save(self):
        if getattr(self, "_damaged", False):
            return False  # never overwrite a damaged file Umer may want to repair
        data = json.dumps({"version": FILE_VERSION, "contacts": self._items}, indent=2, sort_keys=True)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".contacts_", dir=str(self.path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(data)
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False

    # ---- reading ------------------------------------------------------------------------------------------------
    def names(self):
        return sorted(self._items)

    def find(self, spoken_name):
        """(name, entry) for 'mom' / 'my mother' / 'ammi', or (None, None)."""
        name = clean_name(spoken_name)
        if name is None:
            return None, None
        for key in (name, family_word_in(name)):  # HANDOFF 49: "mom singhi" (misheard extra word) -> "mom"
            if key is None:
                continue
            if key in self._items:
                return key, dict(self._items[key])
            hits = [n for n in self._items if n in _family(key)]
            if len(hits) == 1:
                return hits[0], dict(self._items[hits[0]])
        return None, None

    def recent_save(self, clock=None):
        """(name, field) of the last /contacts add in the last LAST_SAVED_SECONDS (this run only), else None."""
        if self._last_save is None:
            return None
        name, field, at = self._last_save
        if (clock or time.monotonic)() - at > LAST_SAVED_SECONDS or name not in self._items:
            return None
        return name, field

    def email_for(self, spoken_name):
        name, entry = self.find(spoken_name)
        return (name, entry.get("email")) if entry else (None, None)

    def phone_for(self, spoken_name):
        name, entry = self.find(spoken_name)
        return (name, entry.get("phone")) if entry else (None, None)

    # ---- changing (typed only; sammi_core refuses spoken /contacts) ----------------------------------------------
    def add(self, name_text, value):
        """(ok, message). Adds or updates the email OR the phone of one contact."""
        name = name_from_sentence(name_text)
        if name is None:
            return False, MSG_BAD_NAME
        value = str(value or "").strip()
        if "@" in value:
            problem = drafts.address_problem(value)
            if problem:
                return False, problem
            field, clean = "email", value
        elif looks_like_phone(value):
            clean = clean_phone(value)
            if clean is None:
                return False, MSG_BAD_PHONE
            field = "phone"
        else:
            return False, MSG_BAD_VALUE
        if name not in self._items and len(self._items) >= MAX_CONTACTS:
            return False, MSG_FULL
        before = dict(self._items.get(name, {}))
        self._items.setdefault(name, {})[field] = clean
        if not self._save():
            if before:
                self._items[name] = before
            else:
                self._items.pop(name, None)
            return False, MSG_SAVE_FAILED
        what = "email address" if field == "email" else "WhatsApp number"
        self._last_save = (name, field, time.monotonic())
        return True, MSG_SAVED.format(name=name, what=what)

    def rename(self, old_text, new_text):
        """(ok, message). Typed only. Merges into an existing contact when no field clashes."""
        old, new = clean_name(old_text), name_from_sentence(new_text)
        if old is None or old not in self._items:
            return False, MSG_NO_SUCH.format(name=old or "That name")
        if new is None:
            return False, MSG_BAD_NAME
        if new == old:
            return True, MSG_RENAMED.format(old=old, new=new)
        moving, target = dict(self._items[old]), dict(self._items.get(new, {}))
        for field in ("email", "phone"):
            if field in moving and field in target and moving[field] != target[field]:
                return False, MSG_RENAME_CLASH.format(new=new, what="email address" if field == "email" else "number")
        before = dict(self._items)
        merged = new in self._items
        self._items[new] = {**target, **moving}
        del self._items[old]
        if not self._save():
            self._items = before
            return False, MSG_SAVE_FAILED
        if self._last_save is not None and self._last_save[0] == old:
            self._last_save = (new,) + self._last_save[1:]
        if merged:
            have = " and ".join(w for f, w in (("email", "an email address"), ("phone", "a WhatsApp number"))
                                if f in self._items[new])
            return True, MSG_MERGED.format(old=old, new=new, what=have)
        return True, MSG_RENAMED.format(old=old, new=new)

    def remove(self, name_text):
        name = clean_name(name_text)
        if name is None or name not in self._items:
            return False, MSG_NO_SUCH.format(name=name or "That name")
        before = self._items.pop(name)
        if not self._save():
            self._items[name] = before
            return False, MSG_SAVE_FAILED
        return True, MSG_REMOVED.format(name=name)

    def lines(self):
        """Screen-only lines for /contacts."""
        out = [f"  Your contacts ({len(self._items)} of {MAX_CONTACTS}; they stay on this laptop):"]
        for name in self.names():
            e = self._items[name]
            parts = [p for p in (e.get("email"), e.get("phone")) if p]
            out.append(f"    {name}: " + " | ".join(parts))
        return out


def handle_command(text, from_voice, book):
    """/contacts [add <name> <value> | remove <name>]. Returns (message_to_say, screen_lines)."""
    if from_voice:
        return MSG_VOICE_REFUSAL, []
    parts = str(text or "").split()
    if len(parts) == 1:
        return (MSG_LISTED, book.lines()) if book.names() else (MSG_NONE, [])
    sub = parts[1].lower()
    if sub == "add" and len(parts) >= 4:
        value_start = len(parts) - 1
        # a phone number may be typed with spaces: take the longest tail that looks like one
        for i in range(2 + 1, len(parts)):
            tail = " ".join(parts[i:])
            if "@" not in tail and looks_like_phone(tail):
                value_start = i
                break
        name, value = " ".join(parts[2:value_start]), " ".join(parts[value_start:])
        ok, message = book.add(name, value)
        return message, []
    if sub == "remove" and len(parts) >= 3:
        _ok, message = book.remove(" ".join(parts[2:]))
        return message, []
    if sub == "rename":
        pair = _rename_pair(parts[2:], book)
        if pair is None:
            return MSG_RENAME_HELP, []
        _ok, message = book.rename(*pair)
        return message, []
    return HELP, []


def _rename_pair(words, book):
    """(old, new) from 'ali mom', 'ali to mom', 'this is my mom email to mom' or 'this is my mom email mom'."""
    words = [w for w in words if w]
    if len(words) < 2:
        return None
    lowered = [w.lower() for w in words]
    if "to" in lowered[1:-1]:
        i = len(lowered) - 1 - lowered[::-1].index("to")
        return " ".join(words[:i]), " ".join(words[i + 1:])
    known = set(book.names())
    for i in range(len(words) - 1, 0, -1):  # the longest start that is an existing name
        if clean_name(" ".join(words[:i])) in known:
            return " ".join(words[:i]), " ".join(words[i:])
    return (words[0], " ".join(words[1:])) if len(words) == 2 else None
