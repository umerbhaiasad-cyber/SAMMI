"""
reminders.py -- Dexter plan Phase G (2026-11-27): reminders and timers, saved on this laptop (sammi_reminders.json).

  "remind me at 9 to study", "remind me in 20 minutes to call mom", "remind me tomorrow at 8 am to pay the bill",
  "set a timer for 10 minutes", "timer 5 minutes"  ->  parse() -> (due datetime, label)
When one is due, SAMMI speaks it ("Reminder: study.") and shows it on screen (and the desktop app shows a Windows
notification). Saved reminders survive a restart; one that came due while SAMMI was off is said once at the next start
("While I was off: ..."). Labels are Umer's own words, kept on the laptop only (never sent to Gemini by this module).
Limits: at most 30 waiting reminders, at most 7 days ahead, labels at most 80 characters.
"""

import datetime
import json
import os
import re
import tempfile
import threading
import unicodedata
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "sammi_reminders.json"
FILE_VERSION = 1
MAX_REMINDERS = 30
MAX_DAYS = 7
MAX_LABEL = 80
TIME_FMT = "%Y-%m-%dT%H:%M:%S"

MSG_SET = "Okay, I'll remind you {when}."
MSG_TIMER = "Timer set for {n}."
MSG_FULL = f"You already have {MAX_REMINDERS} reminders waiting. Remove one with /reminders remove N first."
MSG_TOO_FAR = f"I can only set reminders up to {MAX_DAYS} days ahead."
MSG_PAST = "That time has already passed today. Say tomorrow if you mean tomorrow."
MSG_NONE = "You have no reminders."
MSG_LISTED = "Your reminders are on the screen."
MSG_SAVE_FAILED = "I could not save the reminder, so it was not set."
HELP = "Use /reminders to see them, /reminders remove N, or /reminders clear."

_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
              "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
              "forty five": 45, "fifty": 50, "sixty": 60, "a": 1, "an": 1, "half an": 30, "half a": 30}


def clean_label(text):
    if not isinstance(text, str):
        return ""
    t = " ".join(unicodedata.normalize("NFKC", text).split()).strip(" .,!?")
    t = "".join(ch for ch in t if unicodedata.category(ch)[0] != "C")
    return t[:MAX_LABEL]


def _number(word):
    word = word.strip()
    if word.isdigit():
        return int(word)
    return _NUM_WORDS.get(word)


def _unit_minutes(unit):
    unit = unit.rstrip("s")
    return {"second": 1 / 60, "sec": 1 / 60, "minute": 1, "min": 1, "hour": 60, "hr": 60, "ghanta": 60,
            "ghante": 60, "minat": 1}.get(unit)


_LEAD = r"(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)[\s,]*)?(?:please\s+|can you\s+|could you\s+)?"
_NUM = r"(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty five|forty|" \
       r"fifty|sixty|an?|half an?)"
_UNIT = r"(seconds?|secs?|minutes?|mins?|hours?|hrs?|ghant[ae]|minat)"


def _clock(hour, minute, ampm, now, day):
    hour, minute = int(hour), int(minute or 0)
    if not (0 <= minute <= 59):
        return None
    if ampm:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if ampm.startswith("p") else 0)
    elif not 0 <= hour <= 23:
        return None
    base = now + datetime.timedelta(days=1 if day == "tomorrow" else 0)
    due = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if not ampm and day != "tomorrow" and due <= now and hour < 12:
        due += datetime.timedelta(hours=12)  # "at 9" said at 10 AM means 9 PM
    return due


def parse(text, now):
    """(due, label, kind) for a clear reminder / timer sentence, else None. kind: 'reminder' | 'timer'.
    A time that already passed today gives (None, MSG_PAST, 'error')."""
    t = " ".join(re.sub(r"[^\w\s:']", " ", str(text or "").lower()).split())
    if not t or len(t.split()) > 25:
        return None
    m = re.fullmatch(_LEAD + r"(?:set (?:a |an )?)?timer(?: for)? " + _NUM + " " + _UNIT + r"(?: please)?", t) or \
        re.fullmatch(_LEAD + r"(?:set (?:a |an )?)?" + _NUM + " " + _UNIT + r" timer(?: please)?", t)
    if m:
        n, unit = _number(m.group(1)), _unit_minutes(m.group(2))
        if n is None or unit is None or n * unit > MAX_DAYS * 1440:
            return None
        return now + datetime.timedelta(minutes=n * unit), f"{n} {m.group(2)} timer", "timer"
    m = re.fullmatch(_LEAD + r"remind me in " + _NUM + " " + _UNIT + r" (?:to |that |about )?(.+)", t) or \
        re.fullmatch(_LEAD + r"remind me (?:to |about )(.+?) in " + _NUM + " " + _UNIT, t)
    if m:
        g = m.groups()
        if re.fullmatch(_LEAD + r"remind me in .*", t):
            n, unit, label = _number(g[0]), _unit_minutes(g[1]), g[2]
        else:
            label, n, unit = g[0], _number(g[1]), _unit_minutes(g[2])
        if n is None or unit is None or n * unit > MAX_DAYS * 1440 or not clean_label(label):
            return None
        return now + datetime.timedelta(minutes=n * unit), clean_label(label), "reminder"
    m = re.fullmatch(_LEAD + r"remind me (?:(today|tomorrow) )?at (\d{1,2})(?::(\d{2}))? ?(am|pm|a m|p m)?(?: (today|tomorrow))?"
                     r" (?:to |that |about )?(.+)", t) or \
        re.fullmatch(_LEAD + r"remind me (?:to |about )(.+?) (?:(today|tomorrow) )?at (\d{1,2})(?::(\d{2}))? ?(am|pm|a m|p m)?"
                     r"(?: (today|tomorrow))?", t)
    if m:
        g = m.groups()
        if re.fullmatch(_LEAD + r"remind me (?:(?:today|tomorrow) )?at .*", t):
            day, hour, minute, ampm, day2, label = g
        else:
            label, day, hour, minute, ampm, day2 = g
        day = day or day2
        ampm = (ampm or "").replace(" ", "")
        due = _clock(hour, minute, ampm, now, day)
        if due is None or not clean_label(label):
            return None
        if due <= now:
            return None, MSG_PAST, "error"
        return due, clean_label(label), "reminder"
    return None


def when_words(due, now):
    hm = due.strftime("%I:%M %p").lstrip("0")
    if due.date() == now.date():
        delta = due - now
        if delta <= datetime.timedelta(minutes=90):
            mins = max(1, round(delta.total_seconds() / 60))
            return f"in {mins} minute{'s' if mins != 1 else ''}"
        return f"at {hm}"
    if due.date() == (now + datetime.timedelta(days=1)).date():
        return f"tomorrow at {hm}"
    return f"on {due.strftime('%A')} at {hm}"


class ReminderBook:
    """Waiting reminders [{"id", "due", "label", "kind"}], thread-safe (the announcer thread reads it)."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DEFAULT_PATH
        self.warning = ""
        self._lock = threading.RLock()
        self._items = []
        self._damaged = False
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                items = raw.get("reminders") if isinstance(raw, dict) and raw.get("version") == FILE_VERSION else None
                if not isinstance(items, list) or len(items) > MAX_REMINDERS:
                    raise ValueError("shape")
                for it in items:
                    if (not isinstance(it, dict) or type(it.get("id")) is not int or it.get("kind") not in ("reminder", "timer")
                            or clean_label(it.get("label")) != it.get("label") or not it.get("label")):
                        raise ValueError("item")
                    datetime.datetime.strptime(it["due"], TIME_FMT)
                self._items = items
            except (OSError, ValueError, TypeError, KeyError):
                self._damaged = True
                self.warning = "The reminders file is damaged, so I started with no reminders. It was left untouched."

    def _save(self):
        if self._damaged:
            return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".reminders_", dir=str(self.path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": FILE_VERSION, "reminders": self._items}, f, indent=2)
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False

    def add(self, due, label, kind, now):
        with self._lock:
            if len(self._items) >= MAX_REMINDERS:
                return False, MSG_FULL
            if due - now > datetime.timedelta(days=MAX_DAYS):
                return False, MSG_TOO_FAR
            new_id = max([it["id"] for it in self._items] + [0]) + 1
            self._items.append({"id": new_id, "due": due.strftime(TIME_FMT), "label": clean_label(label), "kind": kind})
            self._items.sort(key=lambda it: it["due"])
            if not self._save():
                self._items = [it for it in self._items if it["id"] != new_id]
                return False, MSG_SAVE_FAILED
        if kind == "timer":
            return True, MSG_TIMER.format(n=label.replace(" timer", ""))
        return True, MSG_SET.format(when=when_words(due, now))

    def take_due(self, now):
        """Remove and return the reminders that are due now (oldest first)."""
        with self._lock:
            stamp = now.strftime(TIME_FMT)
            due = [it for it in self._items if it["due"] <= stamp]
            if not due:
                return []
            keep = [it for it in self._items if it["due"] > stamp]
            before, self._items = self._items, keep
            if not self._save():
                self._items = before
                return []
            return due

    def items(self):
        with self._lock:
            return [dict(it) for it in self._items]

    def remove(self, number):
        with self._lock:
            items = self.items()
            if not 1 <= number <= len(items):
                return False, f"There is no reminder number {number}."
            gone = items[number - 1]
            before = self._items
            self._items = [it for it in self._items if it["id"] != gone["id"]]
            if not self._save():
                self._items = before
                return False, MSG_SAVE_FAILED
            return True, "Okay, that reminder is removed."

    def clear(self):
        with self._lock:
            before, self._items = self._items, []
            if not self._save():
                self._items = before
                return False, MSG_SAVE_FAILED
            return True, "All reminders are removed."

    def today_labels(self, now):
        with self._lock:
            day = now.strftime("%Y-%m-%d")
            return [f"{it['label']} at {datetime.datetime.strptime(it['due'], TIME_FMT).strftime('%I:%M %p').lstrip('0')}"
                    for it in self._items if it["due"].startswith(day) and it["kind"] == "reminder"]

    def lines(self, now):
        out = [f"  Your reminders ({len(self._items)} of {MAX_REMINDERS}; they stay on this laptop):"]
        for i, it in enumerate(self.items(), start=1):
            due = datetime.datetime.strptime(it["due"], TIME_FMT)
            out.append(f"    {i}. {when_words(due, now)}: {it['label']}")
        return out


def spoken_due(item, late=False):
    label = item["label"]
    if item["kind"] == "timer":
        return "Time's up! Your timer is done." if not late else f"While I was off, your {label} ended."
    return f"Reminder: {label}." if not late else f"While I was off, you had a reminder: {label}."


def handle_command(text, book, now):
    """/reminders [remove N | clear]. (message, lines). Allowed by voice too (it only shows or removes)."""
    parts = str(text or "").split()
    if len(parts) == 1:
        return (MSG_LISTED, book.lines(now)) if book.items() else (MSG_NONE, [])
    if parts[1].lower() == "remove" and len(parts) == 3 and parts[2].isdigit():
        return book.remove(int(parts[2]))[1], []
    if parts[1].lower() == "clear" and len(parts) == 2:
        return book.clear()[1], []
    return HELP, []
