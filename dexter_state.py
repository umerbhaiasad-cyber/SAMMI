"""
dexter_state.py -- Dexter plan (2026-11-27): Umer's Dexter settings in ONE small file on this laptop
(sammi_dexter.json). Defaults follow Umer's decisions D1-D7 (2026-11-27, "tumhare mashware theek hain"):
  style  = "mixed"   (D1: "sir" in greetings, friendly in chat; "sir" / "bro" also possible)
  brief  = True      (D2: a short morning brief once a day when SAMMI starts)
  tips   = True      (D6: proactive tips, at most one every 10 minutes)
  city   = None      (weather: Umer types /city <name> once; only the city name / its coordinates go to Open-Meteo)
  routines = {}      (Phase D: "open my study setup" = several apps / sites / folders, typed once with /routine add)
  chat_mode = False  (Phase H: True = type only, SAMMI does not listen or speak)
Never raises: a damaged file gives the defaults (the damaged file is left untouched and never overwritten).
"""

import json
import os
import re
import tempfile
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "sammi_dexter.json"
FILE_VERSION = 1
STYLES = ("mixed", "sir", "bro")
MAX_ROUTINES = 10
MAX_ROUTINE_STEPS = 6
_ROUTINE_NAME = re.compile(r"^[a-z0-9][a-z0-9 \-]{0,23}$")
_STEP = re.compile(r"^(app|site|folder|store|installed):[a-z0-9][a-z0-9 ._+\-]{0,63}$")

DEFAULTS = {"style": "mixed", "brief": True, "tips": True, "city": None, "lat": None, "lon": None, "country": None,
            "last_brief": None, "routines": {}, "chat_mode": False}


def _valid(key, value):
    if key == "style":
        return value in STYLES
    if key in ("brief", "tips", "chat_mode"):
        return type(value) is bool
    if key == "city":
        return value is None or (isinstance(value, str) and 0 < len(value) <= 60 and value.isprintable())
    if key in ("lat", "lon"):
        return value is None or (isinstance(value, (int, float)) and not isinstance(value, bool) and -180 <= value <= 180)
    if key == "country":
        return value is None or (isinstance(value, str) and re.fullmatch(r"[A-Z]{2}", value) is not None)
    if key == "last_brief":
        return value is None or (isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is not None)
    if key == "routines":
        return (isinstance(value, dict) and len(value) <= MAX_ROUTINES and all(
            isinstance(n, str) and _ROUTINE_NAME.fullmatch(n) and isinstance(steps, list)
            and 1 <= len(steps) <= MAX_ROUTINE_STEPS and all(isinstance(s, str) and _STEP.fullmatch(s) for s in steps)
            for n, steps in value.items()))
    return False


REAL_PATH = DEFAULT_PATH


class DexterState:
    def __init__(self, path=None, memory_only=False):
        self.path = Path(path) if path is not None else DEFAULT_PATH
        self.warning = ""
        self._damaged = False
        self._memory_only = bool(memory_only)  # read the file, never write it (programs other than the real app)
        self._data = json.loads(json.dumps(DEFAULTS))
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict) or raw.get("version") != FILE_VERSION or not isinstance(raw.get("settings"), dict):
                    raise ValueError("shape")
                for key, value in raw["settings"].items():
                    if key in DEFAULTS and _valid(key, value):
                        self._data[key] = value
            except (OSError, ValueError, TypeError):
                self._damaged = True
                self.warning = "The Dexter settings file is damaged, so I use the normal settings. It was left untouched."

    def get(self, key):
        value = self._data.get(key, DEFAULTS.get(key))
        return json.loads(json.dumps(value)) if isinstance(value, (dict, list)) else value

    def set(self, key, value):
        """(ok, note). Saves at once (atomic replace)."""
        if key not in DEFAULTS or not _valid(key, value):
            return False, "That setting value is not allowed."
        if self._damaged:
            return False, "The Dexter settings file is damaged, so I did not change it."
        before = self._data.get(key)
        self._data[key] = value
        if self._memory_only:
            return True, "saved for this run only"
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".dexter_", dir=str(self.path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": FILE_VERSION, "settings": self._data}, f, indent=2, sort_keys=True)
            os.replace(tmp, self.path)
        except OSError:
            self._data[key] = before
            return False, "I could not save the setting."
        return True, "saved"
