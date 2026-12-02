"""
action_log.py -- SAMMI's action history / audit log (Milestone 4, Step 2).

This file only RECORDS what happened. It runs nothing, opens nothing, and asks no one.
main.py writes durable TRUSTED/SENSITIVE intents before execution and PERMISSION intents before
permission changes, then records their outcomes here.

One entry per attempted action, saved in sammi_action_log.json (readable JSON):
    time               local time, "2026-11-05 11:30:00"
    action_id          like "open_app:chrome". A broken/unsafe id is stored only as "invalid"
                       (the raw text is never saved).
    level              TRUSTED / NEW_ACTION / SENSITIVE / DENIED / UNKNOWN  (from permissions.py)
    approval_requested did SAMMI ask Umer?  true / false
    approval_granted   true (yes) / false (no) / null (not asked, or no clear answer)
    result             PENDING / SUCCESS / FAILED / DENIED / CANCELLED
    error              short, cleaned reason (may be empty)

WHAT IS NEVER LOGGED
- There is NO field for what Umer typed or said, for Gemini's text, for message bodies, file
  contents, URLs, or file paths. The log cannot hold them because it has nowhere to put them.
- The only free text is "error". It is cleaned first (scrub_text): new lines and hidden
  characters removed, cut to 150 characters, and API keys, "password/token/otp/pin ..." values,
  long numbers (cards, OTPs, phone numbers), long token-like strings, e-mail addresses and the
  Windows user name in C:\\Users\\<name> are replaced. This cleaning is a best-effort pattern
  match. It cannot catch everything, so callers should pass short fixed messages, not raw text.

HONEST LOG
- record() refuses combinations that cannot be true, for example "SUCCESS" for a SENSITIVE action
  that Umer did not approve, or any run of a DENIED/UNKNOWN action. A wrong log is worse than a
  missing line, so the line is refused and the caller is told.

NO EDIT / NO DELETE
- Entries can only be appended: record() handles normal events and terminal outcomes, while
  begin_sensitive(), begin_trusted() and begin_permission_change() are the only public paths that can append PENDING. There is no function to edit,
  delete, clear or reset entries, and this module imports no AI code, so Gemini has no way to reach one.
  (The size limit below drops the OLDEST lines automatically; nothing else removes lines.)
  Umer can still delete the file himself in Explorer. The file is a normal local file and is NOT
  tamper-proof against someone with access to the laptop.

LOGGING AND ACTIONS
- record() never raises and never runs or repeats anything. If writing fails it returns
  (False, message). NEW_ACTION behavior remains post-execution logging with a warning.
- SENSITIVE actions call begin_sensitive() after fresh approval, and TRUSTED actions call
  begin_trusted(), before execution. Both write durable PENDING intents and bind terminal outcomes to
  their exact IDs. A failed intent write blocks execution; a failed outcome write leaves the intent
  unresolved. GRANT/REVOKE/RESET permission changes have their own PERMISSION events and invocation IDs.

SAFETY of the file (same pattern as permissions.py, settings.py and memory.py)
- missing file = empty log (nothing created until the first record)
- empty file = empty log
- invalid JSON / wrong shape / not UTF-8 / missing or unsupported schema version =
  moved to sammi_action_log.corrupt-<time>.json, start empty
- a file that cannot be READ right now (locked by another program) is never overwritten:
  record() refuses until it can be read, so old history is not lost
- a single bad entry = only that entry is ignored; a copy of the original file is kept as
  sammi_action_log.rejected-<time>.json before the next save
- atomic save: temp file in the same folder, fsync, then swap in. A failed save leaves the old
  file unchanged and removes the temp file.
- size limit: the newest MAX_ENTRIES (500) entries are kept
- all file access uses pathlib and UTF-8, so it behaves the same on Windows and Linux

This module needs only permissions.py (for the id check and the level names), so it can be tested
anywhere (test_action_log.py).
"""

import json
import os
import re
import shutil
import tempfile
import threading
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

import permissions as _perm

DEFAULT_PATH = Path(__file__).resolve().parent / "sammi_action_log.json"
FILE_VERSION = 4
MAX_ENTRIES = 500
MAX_ERROR_CHARS = 150
MAX_ERROR_INPUT = 2000  # longer text is cut BEFORE cleaning, so a huge message cannot slow things down

# ---- results -------------------------------------------------------------------------
RESULT_SUCCESS = "SUCCESS"
RESULT_FAILED = "FAILED"
RESULT_DENIED = "DENIED"
RESULT_CANCELLED = "CANCELLED"
RESULT_PENDING = "PENDING"  # durable write-ahead intent; trusted and sensitive paths use separate IDs
RESULTS = frozenset({RESULT_PENDING, RESULT_SUCCESS, RESULT_FAILED, RESULT_DENIED, RESULT_CANCELLED})
PERMISSION = "PERMISSION"
PERMISSION_EVENTS = frozenset({"GRANT", "REVOKE", "RESET"})
LEVELS = frozenset({_perm.TRUSTED, _perm.NEW_ACTION, _perm.SENSITIVE, _perm.DENIED, _perm.UNKNOWN, PERMISSION})

INVALID_ACTION = "invalid"
_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
_ENTRY_KEYS = ("time", "action_id", "level", "approval_requested", "approval_granted", "result", "error")
_INVOCATION_KEY = "invocation_id"
_TRUSTED_INTENT_KEY = "intent_id"
_EVENT_TYPE_KEY = "event_type"
_LEGACY_PENDING_KEY = "legacy_unbound"
_LEGACY_TRUSTED_OUTCOME_KEY = "legacy_trusted_unbound"

# ---- cleaning free text -------------------------------------------------------------
# Order matters: the Windows user name first, then keys and "word value" pairs, then long strings/numbers.
_SECRET_PATTERNS = [
    (re.compile(r"(?i)([a-z]:\\users\\)[^\\\s]+"), r"\1<user>"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "[key]"),
    (re.compile(r"\b(?:sk|pk|ghp|gho|ghs|xox[a-z])[-_][0-9A-Za-z_\-]{16,}"), "[key]"),
    (re.compile(r"(?i)\bbearer\s+[0-9a-z._~+/=\-]{8,}"), "bearer [hidden]"),
    (re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_ \-]?key|apikey|otp|pin|cvv)\b(?:\s+(?:is|was))?\s*[:=]?\s*\S+"), r"\1 [hidden]"),
    (re.compile(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+"), "[email]"),
    (re.compile(r"\b[A-Za-z0-9_\-]{32,}\b"), "[hidden]"),
    (re.compile(r"\b\d(?:[ \-]?\d){8,}\b"), "[number]"),
    (re.compile(r"\b\d{6,}\b"), "[number]"),
]


def scrub_text(value, limit=MAX_ERROR_CHARS):
    """Turn anything into a short, clean, single-line text without secrets. Never raises."""
    try:
        if value is None:
            return ""
        if isinstance(value, BaseException):
            text = f"{type(value).__name__}: {value}"
        elif isinstance(value, str):
            text = value
        else:
            text = str(value)
        text = text[:MAX_ERROR_INPUT]
        text = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in text)
        text = " ".join(text.split())
        for pattern, replacement in _SECRET_PATTERNS:
            text = pattern.sub(replacement, text)
        if len(text) > limit:
            text = text[: max(limit - 3, 0)].rstrip() + "..."
        return text
    except Exception:  # noqa: BLE001  cannot clean it -> say nothing about it
        return "(error text could not be read)"


# ---- what can be true ----------------------------------------------------------------

def _consistency_problem(level, result, requested, granted):
    """Return a short reason if this combination cannot be true, else None."""
    if not requested and granted is not None:
        return "an approval answer without a question"
    if result == RESULT_PENDING and not (
        (level == _perm.SENSITIVE and requested and granted is True)
        or (level == _perm.TRUSTED and not requested and granted is None)
        or (level == PERMISSION and not requested and granted is None)
    ):
        return "a pending intent requires an approved SENSITIVE or a non-prompted TRUSTED/PERMISSION event"
    if level in (_perm.DENIED, _perm.UNKNOWN):
        if result != RESULT_DENIED:
            return f"a {level} action never runs, so its result can only be DENIED"
        if requested:
            return f"a {level} action is never asked about"
    if level == _perm.TRUSTED and requested:
        return "a TRUSTED action is never asked about"
    if result == RESULT_CANCELLED and not requested:
        return "CANCELLED is only for a question Umer cancelled"
    if result in (RESULT_SUCCESS, RESULT_FAILED) and level in (_perm.NEW_ACTION, _perm.SENSITIVE):
        if not (requested and granted is True):
            return f"a {level} action cannot run without Umer's approval"
    return None


# ---- the log -----------------------------------------------------------------------

class ActionLog:
    def __init__(self, path=None, clock=None):
        self.path = Path(path) if path else DEFAULT_PATH
        self._clock = clock or datetime.now  # tests give a fake clock
        self.warning = ""  # set when the file had a problem (main.py shows it later)
        self._entries = []
        self._backup_before_save = False
        self._unreadable = False
        self._lock = threading.Lock()
        self._load()

    # ---- reading ---------------------------------------------------------------

    def _load(self):
        """Read the file. Never raises. Missing/empty = empty log, broken = moved away."""
        self._entries = []
        self._unreadable = False
        self.warning = ""
        if not self.path.exists():
            return
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as e:  # cannot read right now: change nothing, and do not overwrite it later
            self._unreadable = True
            self.warning = f"I could not read the action log ({scrub_text(e)}). I will not write to it until I can."
            return
        except ValueError as e:  # not valid UTF-8
            self._move_broken_file(e)
            return
        if not raw.strip():
            return
        try:
            data = json.loads(raw)
        except ValueError as e:
            self._move_broken_file(e)
            return
        if not isinstance(data, dict):
            self._move_broken_file("the file is not a JSON object")
            return
        version = data.get("version")
        if type(version) is not int or version not in (1, 2, 3, FILE_VERSION):
            self._move_broken_file("the action log has a missing or unsupported schema version")
            return
        entries = data.get("entries", [])
        if not isinstance(entries, list):
            self._move_broken_file("'entries' is not a list")
            return
        rejected = 0
        pending_by_invocation = {}
        seen_invocations = set()
        pending_by_trusted_intent = {}
        seen_trusted_intents = set()
        pending_by_permission_invocation = {}
        for raw_entry in entries:
            good = self._validate_entry(raw_entry, schema_version=version)
            if good is None:
                rejected += 1
                continue
            action_id = good["action_id"]
            invocation_id = good.get(_INVOCATION_KEY)
            intent_id = good.get(_TRUSTED_INTENT_KEY)
            if good["result"] == RESULT_PENDING and good["level"] == _perm.SENSITIVE:
                if invocation_id is None:
                    if good.get(_LEGACY_PENDING_KEY) is not True:
                        rejected += 1
                        continue
                elif invocation_id in seen_invocations:
                    rejected += 1
                    continue
                else:
                    seen_invocations.add(invocation_id)
                    pending_by_invocation[invocation_id] = action_id
            elif good["result"] == RESULT_PENDING and good["level"] == _perm.TRUSTED:
                if intent_id is None or intent_id in seen_trusted_intents:
                    rejected += 1
                    continue
                seen_trusted_intents.add(intent_id)
                pending_by_trusted_intent[intent_id] = action_id
            elif good["result"] == RESULT_PENDING and good["level"] == PERMISSION:
                if invocation_id in seen_invocations:
                    rejected += 1
                    continue
                seen_invocations.add(invocation_id)
                pending_by_permission_invocation[invocation_id] = (action_id, good[_EVENT_TYPE_KEY])
            elif good["level"] == _perm.SENSITIVE and good["result"] in (RESULT_SUCCESS, RESULT_FAILED):
                if invocation_id is None or pending_by_invocation.get(invocation_id) != action_id:
                    rejected += 1
                    continue
                del pending_by_invocation[invocation_id]
            elif good["level"] == _perm.TRUSTED and good["result"] in (RESULT_SUCCESS, RESULT_FAILED):
                if intent_id is None:
                    if version >= FILE_VERSION:
                        rejected += 1
                        continue
                elif pending_by_trusted_intent.get(intent_id) != action_id:
                    rejected += 1
                    continue
                else:
                    del pending_by_trusted_intent[intent_id]
            elif good["level"] == PERMISSION and good["result"] in (RESULT_SUCCESS, RESULT_FAILED):
                if pending_by_permission_invocation.get(invocation_id) != (action_id, good[_EVENT_TYPE_KEY]):
                    rejected += 1
                    continue
                del pending_by_permission_invocation[invocation_id]
            self._entries.append(good)
        if len(self._entries) > MAX_ENTRIES:
            self._entries = self._entries[-MAX_ENTRIES:]
        if rejected:
            self._backup_before_save = True
            self.warning = (
                f"{rejected} line(s) in the action log were not valid and were ignored. "
                "A copy of the original file is kept before anything is changed."
            )

    @staticmethod
    def _validate_entry(entry, schema_version=FILE_VERSION):
        """Return a clean entry (only the known keys), or None."""
        if not isinstance(entry, dict):
            return None
        if not set(_ENTRY_KEYS).issubset(entry):
            return None
        time_text = entry.get("time")
        if not isinstance(time_text, str) or not _TIME_RE.match(time_text):
            return None
        action_id = entry.get("action_id")
        if not isinstance(action_id, str) or not (
            action_id == INVALID_ACTION or _perm.normalize_action_id(action_id) == action_id
        ):
            return None
        level, result = entry.get("level"), entry.get("result")
        if level not in LEVELS or result not in RESULTS:
            return None
        requested, granted = entry.get("approval_requested"), entry.get("approval_granted")
        if not isinstance(requested, bool) or not (granted is None or isinstance(granted, bool)):
            return None
        error = entry.get("error", "")
        if not isinstance(error, str):
            return None
        if _consistency_problem(level, result, requested, granted) is not None:
            return None
        event_type = entry.get(_EVENT_TYPE_KEY)
        has_event_type = _EVENT_TYPE_KEY in entry
        if has_event_type and not (
            schema_version >= 4 and level == PERMISSION and isinstance(event_type, str)
            and event_type in PERMISSION_EVENTS
        ):
            return None
        if level == PERMISSION and not (
            has_event_type and isinstance(event_type, str) and event_type in PERMISSION_EVENTS
            and result in (RESULT_PENDING, RESULT_SUCCESS, RESULT_FAILED)
            and requested is False and granted is None
            and error == ""
        ):
            return None
        if level != PERMISSION and has_event_type:
            return None
        has_invocation_id = _INVOCATION_KEY in entry
        invocation_id = entry.get(_INVOCATION_KEY)
        if has_invocation_id and level not in (_perm.SENSITIVE, PERMISSION):
            return None
        if has_invocation_id and result not in (RESULT_PENDING, RESULT_SUCCESS, RESULT_FAILED):
            return None
        if has_invocation_id and invocation_id is None:
            return None
        if invocation_id is not None:
            if not isinstance(invocation_id, str):
                return None
            try:
                if uuid.UUID(hex=invocation_id).hex != invocation_id:
                    return None
            except (ValueError, AttributeError):
                return None
        has_intent_id = _TRUSTED_INTENT_KEY in entry
        intent_id = entry.get(_TRUSTED_INTENT_KEY)
        if has_intent_id and level != _perm.TRUSTED:
            return None
        if has_intent_id and result not in (RESULT_PENDING, RESULT_SUCCESS, RESULT_FAILED):
            return None
        if has_intent_id and intent_id is None:
            return None
        if intent_id is not None:
            if not isinstance(intent_id, str):
                return None
            try:
                if uuid.UUID(hex=intent_id).hex != intent_id:
                    return None
            except (ValueError, AttributeError):
                return None
        legacy_unbound = entry.get(_LEGACY_PENDING_KEY) is True
        if _LEGACY_PENDING_KEY in entry and not (
            legacy_unbound and level == _perm.SENSITIVE and result == RESULT_PENDING and invocation_id is None
        ):
            return None
        legacy_trusted_unbound = entry.get(_LEGACY_TRUSTED_OUTCOME_KEY) is True
        if _LEGACY_TRUSTED_OUTCOME_KEY in entry and not (
            legacy_trusted_unbound and level == _perm.TRUSTED and result in (RESULT_SUCCESS, RESULT_FAILED)
            and intent_id is None
        ):
            return None
        if level == _perm.SENSITIVE and result == RESULT_PENDING and invocation_id is None:
            # Only v1 predates invocation IDs. v2 already required them; v3's schema
            # bump added TRUSTED intent IDs and must not relax the v2 SENSITIVE rule.
            if not (schema_version == 1 or legacy_unbound):
                return None
            legacy_unbound = True
        if level == _perm.SENSITIVE and result in (RESULT_SUCCESS, RESULT_FAILED) and invocation_id is None:
            return None
        if level == _perm.TRUSTED and result == RESULT_PENDING and intent_id is None:
            return None
        if level == _perm.TRUSTED and result in (RESULT_SUCCESS, RESULT_FAILED) and intent_id is None:
            if schema_version < FILE_VERSION or legacy_trusted_unbound:
                legacy_trusted_unbound = True
            else:
                return None
        if level == PERMISSION and invocation_id is None:
            return None
        clean = {
            "time": time_text, "action_id": action_id, "level": level,
            "approval_requested": requested, "approval_granted": granted,
            "result": result, "error": scrub_text(error),
        }
        if invocation_id is not None:
            clean[_INVOCATION_KEY] = invocation_id
        if intent_id is not None:
            clean[_TRUSTED_INTENT_KEY] = intent_id
        if legacy_unbound:
            clean[_LEGACY_PENDING_KEY] = True
        if legacy_trusted_unbound:
            clean[_LEGACY_TRUSTED_OUTCOME_KEY] = True
        if has_event_type:
            clean[_EVENT_TYPE_KEY] = event_type
        return clean

    def _move_broken_file(self, error):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}{self.path.suffix}")
        n = 1
        while backup.exists():
            n += 1
            backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}-{n}{self.path.suffix}")
        try:
            os.replace(self.path, backup)
            where = f"I kept a copy as {backup.name}"
        except OSError:
            self._unreadable = True
            where = "I could not move it"
        self.warning = f"The action log was broken ({scrub_text(error)}). {where}. The log starts empty."

    # ---- writing ---------------------------------------------------------------

    def _save(self, entries):
        """Write atomically. Raises on failure (record() then changes nothing in memory)."""
        if self._backup_before_save and self.path.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            copy = self.path.with_name(f"{self.path.stem}.rejected-{stamp}{self.path.suffix}")
            n = 1
            while copy.exists():
                n += 1
                copy = self.path.with_name(f"{self.path.stem}.rejected-{stamp}-{n}{self.path.suffix}")
            shutil.copy2(self.path, copy)
        payload = json.dumps({"version": FILE_VERSION, "entries": entries}, indent=1, ensure_ascii=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".sammi_action_log_", suffix=".tmp")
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
        self._backup_before_save = False

    def _build_entry(self, action_id, level, result, approval_requested, approval_granted, error, invocation_id=None, intent_id=None, event_type=None):
        """Return (entry, None) or (None, reason)."""
        if level not in LEVELS:
            return None, "unknown permission level"
        if result not in RESULTS:
            return None, "unknown result"
        if not isinstance(approval_requested, bool):
            return None, "approval_requested must be true or false"
        if not (approval_granted is None or isinstance(approval_granted, bool)):
            return None, "approval_granted must be true, false or none"
        problem = _consistency_problem(level, result, approval_requested, approval_granted)
        if problem:
            return None, problem
        if level == PERMISSION:
            if event_type not in PERMISSION_EVENTS:
                return None, "permission event type is invalid"
            if result not in (RESULT_PENDING, RESULT_SUCCESS, RESULT_FAILED):
                return None, "permission events require PENDING, SUCCESS or FAILED"
            if approval_requested is not False or approval_granted is not None:
                return None, "permission events do not use approval fields"
            if error != "":
                return None, "permission events cannot contain free-text error details"
        elif event_type is not None:
            return None, "event_type is only valid for permission events"
        if invocation_id is not None and level not in (_perm.SENSITIVE, PERMISSION):
            return None, "invocation_id is only valid for SENSITIVE or PERMISSION entries"
        if invocation_id is not None and result not in (RESULT_PENDING, RESULT_SUCCESS, RESULT_FAILED):
            return None, "invocation_id is only valid for executed SENSITIVE entries"
        if intent_id is not None and level != _perm.TRUSTED:
            return None, "intent_id is only valid for TRUSTED entries"
        if intent_id is not None and result not in (RESULT_PENDING, RESULT_SUCCESS, RESULT_FAILED):
            return None, "intent_id is only valid for executed TRUSTED entries"
        if invocation_id is not None:
            try:
                if not isinstance(invocation_id, str) or uuid.UUID(hex=invocation_id).hex != invocation_id:
                    return None, "invocation_id must be a UUID"
            except (ValueError, AttributeError):
                return None, "invocation_id must be a UUID"
        if level == _perm.SENSITIVE and result == RESULT_PENDING and invocation_id is None:
            return None, "a sensitive PENDING entry requires an invocation_id"
        if level == _perm.TRUSTED and result == RESULT_PENDING and intent_id is None:
            return None, "a trusted PENDING entry requires an intent_id"
        if level == PERMISSION and invocation_id is None:
            return None, "a permission event requires an invocation_id"
        canon = _perm.normalize_action_id(action_id)
        entry = {
            "time": self._clock().strftime("%Y-%m-%d %H:%M:%S"),
            "action_id": canon if canon is not None else INVALID_ACTION,
            "level": level,
            "approval_requested": approval_requested,
            "approval_granted": approval_granted,
            "result": result,
            "error": scrub_text(error),
        }
        if invocation_id is not None:
            entry[_INVOCATION_KEY] = invocation_id
        if intent_id is not None:
            entry[_TRUSTED_INTENT_KEY] = intent_id
        if level == PERMISSION:
            entry[_EVENT_TYPE_KEY] = event_type
        return entry, None

    def begin_permission_change(self, event_type, action_id):
        """Durably record a permission-management intent. Never stores target paths or input text."""
        try:
            if event_type not in PERMISSION_EVENTS:
                return False, "I could not prepare that permission audit event.", None
            canon = _perm.normalize_action_id(action_id)
            if canon is None:
                return False, "I could not prepare that permission audit event.", None
            invocation_id = uuid.uuid4().hex
            ok, message = self._append(
                canon, PERMISSION, RESULT_PENDING, False, None, "",
                allow_pending=True, invocation_id=invocation_id, event_type=event_type,
            )
            return ok, message, invocation_id if ok else None
        except Exception:  # noqa: BLE001  permission callers decide fail-open/closed by operation
            return False, "I could not prepare that permission audit event.", None

    def finish_permission_change(self, event_type, action_id, result, invocation_id):
        """Record the outcome for exactly one permission-change intent."""
        return self.record(
            action_id, PERMISSION, result, False, None, "", invocation_id=invocation_id,
            event_type=event_type,
        )

    def begin_sensitive(self, action_id):
        """Durably write an approved SENSITIVE intent before its action can run.

        Returns (ok, message, invocation_id). A PENDING entry is retained if the process stops before the
        caller records the final outcome, so an interrupted action is visible as unresolved.
        """
        try:
            canon = _perm.normalize_action_id(action_id)
            if canon is None or _perm.decide(canon).level != _perm.SENSITIVE:
                return False, "I could not write a sensitive-action intent for that action.", None
            invocation_id = uuid.uuid4().hex
            ok, message = self._append(
                canon, _perm.SENSITIVE, RESULT_PENDING,
                approval_requested=True, approval_granted=True, error="",
                allow_pending=True, invocation_id=invocation_id,
            )
            return ok, message, invocation_id if ok else None
        except Exception:  # noqa: BLE001  inability to prepare intent must fail closed
            return False, "I could not write the sensitive-action intent. The action must not run.", None

    def begin_trusted(self, action_id):
        """Durably write a TRUSTED action intent before its callback can run."""
        try:
            canon = _perm.normalize_action_id(action_id)
            if canon is None:
                return False, "I could not write a trusted-action intent for that action.", None
            intent_id = uuid.uuid4().hex
            ok, message = self._append(
                canon, _perm.TRUSTED, RESULT_PENDING,
                approval_requested=False, approval_granted=None, error="",
                allow_pending=True, intent_id=intent_id,
            )
            return ok, message, intent_id if ok else None
        except Exception:  # noqa: BLE001  inability to prepare intent must fail closed
            return False, "I could not write the trusted-action intent. The action must not run.", None

    def record(self, action_id, level, result, approval_requested=False, approval_granted=None, error="", invocation_id=None, intent_id=None, event_type=None):
        """Append ONE line to the log. Returns (ok, message). Never raises or runs anything.

        For NEW_ACTION events, call after the action/refusal. For TRUSTED/SENSITIVE execution, first
        require the matching begin_* intent call to succeed, then append the terminal outcome here.
        If ok is False, show the warning and never repeat the action."""
        if result == RESULT_PENDING:
            return False, "PENDING intents can only be written by begin_sensitive(), begin_trusted() or begin_permission_change(). The action was not repeated."
        return self._append(
            action_id, level, result, approval_requested, approval_granted, error,
            allow_pending=False, invocation_id=invocation_id, intent_id=intent_id, event_type=event_type,
        )

    def _has_unresolved_pending(self, action_id, invocation_id):
        """Whether this exact invocation has a durable intent and no terminal outcome."""
        found = False
        for entry in self._entries:
            if entry["action_id"] != action_id or entry["level"] != _perm.SENSITIVE or entry.get(_INVOCATION_KEY) != invocation_id:
                continue
            if entry["result"] == RESULT_PENDING:
                found = True
            elif entry["result"] in (RESULT_SUCCESS, RESULT_FAILED):
                return False
        return found

    def _has_unresolved_trusted_intent(self, action_id, intent_id):
        """Whether this exact TRUSTED execution has a durable intent and no outcome."""
        found = False
        for entry in self._entries:
            if entry["action_id"] != action_id or entry["level"] != _perm.TRUSTED or entry.get(_TRUSTED_INTENT_KEY) != intent_id:
                continue
            if entry["result"] == RESULT_PENDING:
                found = True
            elif entry["result"] in (RESULT_SUCCESS, RESULT_FAILED):
                return False
        return found

    def _has_unresolved_permission_change(self, action_id, event_type, invocation_id):
        """Whether this exact permission-change invocation has a durable PENDING intent."""
        found = False
        for entry in self._entries:
            if (entry["action_id"] != action_id or entry["level"] != PERMISSION
                    or entry.get(_EVENT_TYPE_KEY) != event_type or entry.get(_INVOCATION_KEY) != invocation_id):
                continue
            if entry["result"] == RESULT_PENDING:
                found = True
            elif entry["result"] in (RESULT_SUCCESS, RESULT_FAILED):
                return False
        return found

    def _append(self, action_id, level, result, approval_requested, approval_granted, error, *, allow_pending, invocation_id=None, intent_id=None, event_type=None):
        """Validate and durably append an entry; only begin_* methods may pass PENDING."""
        try:
            with self._lock:
                if self._unreadable:  # retry read, but never overwrite an unquarantined file
                    self._load()
                    if self._unreadable:
                        return False, "I could not write the action log because I cannot read the old one. The action was not repeated."
                if result == RESULT_PENDING and not allow_pending:
                    return False, "PENDING intents can only be written by begin_sensitive(), begin_trusted() or begin_permission_change(). The action was not repeated."
                entry, problem = self._build_entry(action_id, level, result, approval_requested, approval_granted, error, invocation_id, intent_id, event_type)
                if problem:
                    return False, f"I did not write that log line ({problem}). The action was not repeated."
                if result == RESULT_PENDING and entry.get(_INVOCATION_KEY) is not None and any(
                    e.get(_INVOCATION_KEY) == entry.get(_INVOCATION_KEY) for e in self._entries
                ):
                    return False, "That invocation_id was already used. The action was not repeated."
                if result == RESULT_PENDING and entry.get(_TRUSTED_INTENT_KEY) is not None and any(
                    e.get(_TRUSTED_INTENT_KEY) == entry.get(_TRUSTED_INTENT_KEY) for e in self._entries
                ):
                    return False, "That trusted intent_id was already used. The action was not repeated."
                if (
                    entry["level"] == _perm.SENSITIVE
                    and entry["result"] in (RESULT_SUCCESS, RESULT_FAILED)
                    and (entry.get(_INVOCATION_KEY) is None or not self._has_unresolved_pending(entry["action_id"], entry[_INVOCATION_KEY]))
                ):
                    return False, "A SENSITIVE outcome requires a matching earlier PENDING intent. The action was not repeated."
                if (
                    entry["level"] == _perm.TRUSTED
                    and entry["result"] in (RESULT_SUCCESS, RESULT_FAILED)
                    and (entry.get(_TRUSTED_INTENT_KEY) is None or not self._has_unresolved_trusted_intent(entry["action_id"], entry[_TRUSTED_INTENT_KEY]))
                ):
                    return False, "A TRUSTED outcome requires a matching earlier PENDING intent. The action was not repeated."
                if (
                    entry["level"] == PERMISSION
                    and entry["result"] in (RESULT_SUCCESS, RESULT_FAILED)
                    and (entry.get(_INVOCATION_KEY) is None or not self._has_unresolved_permission_change(
                        entry["action_id"], entry[_EVENT_TYPE_KEY], entry[_INVOCATION_KEY]
                    ))
                ):
                    return False, "A permission-change outcome requires its matching PENDING intent. The action was not repeated."
                new_list = (self._entries + [entry])[-MAX_ENTRIES:]
                try:
                    self._save(new_list)
                except Exception as e:  # noqa: BLE001
                    return False, f"I could not write the action log ({scrub_text(e)}). The action was not repeated."
                self._entries = new_list
                return True, ""
        except Exception:  # noqa: BLE001  logging must never crash SAMMI
            return False, "I could not write the action log. The action was not repeated."

    # ---- looking (read only) ---------------------------------------------------

    def entries(self):
        """A copy of all entries, oldest first."""
        with self._lock:
            return [dict(e) for e in self._entries]

    def unresolved_pending(self):
        """Return durable sensitive intents that have no matching terminal result."""
        with self._lock:
            resolved = {e[_INVOCATION_KEY] for e in self._entries
                        if e["level"] == _perm.SENSITIVE and e["result"] in (RESULT_SUCCESS, RESULT_FAILED)
                        and e.get(_INVOCATION_KEY) is not None}
            return [dict(e) for e in self._entries
                    if e["level"] == _perm.SENSITIVE and e["result"] == RESULT_PENDING
                    and (e.get(_INVOCATION_KEY) is None or e.get(_INVOCATION_KEY) not in resolved)]

    def unresolved_intents(self):
        """Return TRUSTED, SENSITIVE and permission-change intents without an outcome."""
        with self._lock:
            resolved_sensitive = {
                (e["action_id"], e.get(_INVOCATION_KEY)) for e in self._entries
                if e["level"] == _perm.SENSITIVE and e["result"] in (RESULT_SUCCESS, RESULT_FAILED)
                and e.get(_INVOCATION_KEY) is not None
            }
            resolved_trusted = {
                (e["action_id"], e.get(_TRUSTED_INTENT_KEY)) for e in self._entries
                if e["level"] == _perm.TRUSTED and e["result"] in (RESULT_SUCCESS, RESULT_FAILED)
                and e.get(_TRUSTED_INTENT_KEY) is not None
            }
            resolved_permission = {
                (e["action_id"], e.get(_EVENT_TYPE_KEY), e.get(_INVOCATION_KEY)) for e in self._entries
                if e["level"] == PERMISSION and e["result"] in (RESULT_SUCCESS, RESULT_FAILED)
                and e.get(_INVOCATION_KEY) is not None
            }
            return [dict(e) for e in self._entries if e["result"] == RESULT_PENDING and (
                (e["level"] == _perm.SENSITIVE and (e["action_id"], e.get(_INVOCATION_KEY)) not in resolved_sensitive)
                or (e["level"] == _perm.TRUSTED and (e["action_id"], e.get(_TRUSTED_INTENT_KEY)) not in resolved_trusted)
                or (e["level"] == PERMISSION and (e["action_id"], e.get(_EVENT_TYPE_KEY), e.get(_INVOCATION_KEY)) not in resolved_permission)
            )]

    def recent(self, count=10):
        """The newest `count` entries, newest first (copies). Bad numbers give the default 10."""
        try:
            n = int(count)
        except (TypeError, ValueError):
            n = 10
        n = max(1, min(n, MAX_ENTRIES))
        with self._lock:
            return [dict(e) for e in reversed(self._entries[-n:])]

    def summary(self):
        """How many entries per result, for example {'SUCCESS': 3, 'DENIED': 1, ...}."""
        with self._lock:
            counts = {r: 0 for r in sorted(RESULTS)}
            for e in self._entries:
                counts[e["result"]] += 1
            return counts

    @staticmethod
    def format_entry(entry):
        """One readable line for the screen."""
        try:
            if not entry["approval_requested"]:
                approval = "no question"
            elif entry["approval_granted"] is True:
                approval = "asked, you said yes"
            elif entry["approval_granted"] is False:
                approval = "asked, you said no"
            else:
                approval = "asked, no clear answer"
            line = f"{entry['time']} | {entry['result']:<9} | {entry['action_id']} | {entry['level']} | {approval}"
            if entry.get(_EVENT_TYPE_KEY):
                line += f" | {entry[_EVENT_TYPE_KEY]}"
            if entry.get("error"):
                line += f" | {entry['error']}"
            return line
        except Exception:  # noqa: BLE001
            return "(unreadable log line)"
