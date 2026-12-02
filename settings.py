"""
settings.py -- SAMMI's persistent settings (Milestone 3).

Today it remembers ONE thing: the voice you picked with /voice 1|2|3, so it is still
there after you close and start SAMMI again.

Where it lives: sammi_settings.json, next to the code, on your laptop only. It is plain,
readable JSON, so you can also open it in Notepad:

    {
      "version": 1,
      "settings": {
        "voice": "en-US-AriaNeural"
      }
    }

This file is separate from sammi_memory.json. This module never touches the memory file.

HOW TO ADD A NEW SETTING LATER (for example speech rate):
  1. Add one entry to SCHEMA below: its default value and a check function.
  2. Use  store.get("rate")  and  store.set("rate", value).
  Nothing else in this file changes.

SAFETY:
- A missing file or an empty file is fine: SAMMI uses the defaults.
- A broken file (invalid JSON, wrong shape) is renamed to sammi_settings.corrupt-<time>.json
  (nothing is lost) and SAMMI uses the defaults.
- One bad value (for example an unknown voice) only resets THAT setting to its default.
  The file itself is not touched until you change a setting.
- A setting is written only when you change it. Only names listed in SCHEMA are ever written,
  so an API key or any other secret can never end up in this file.
- Saving is "atomic": a temp file is written first, then swapped in, so a crash in the middle
  cannot leave a half-written file. If saving fails, the old file stays exactly as it was.
- Nothing in here raises into SAMMI: problems come back as a warning text or (ok, message).

This module needs no other SAMMI module, so it can be tested anywhere (test_settings.py).
"""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "sammi_settings.json"
FILE_VERSION = 1

# Same as voice.DEFAULT_VOICE_EN. (Copied here so this module needs no other module.)
DEFAULT_VOICE = "en-GB-SoniaNeural"


def _check_text_choice(value, choices):
    """A non-empty text. If `choices` is given, the value must be one of them."""
    if not isinstance(value, str) or not value:
        return False
    return choices is None or value in choices


# Every setting SAMMI knows: its default and how to check a value.
# check(value, choices) -> True if the value is acceptable. `choices` comes from the
# `allowed` argument of SettingsStore (for "voice": the names in voice.VOICE_CHOICES).
def _fixed_choice(choices):
    """Check for settings with a fixed list of values (independent of `allowed`)."""
    return lambda value, _allowed=None: isinstance(value, str) and value in choices


# Privacy settings (remediation 2026-11-14, see privacy_context.py). Defaults send NO personal context to Gemini.
PRIVACY_PROFILE_CHOICES = ("off", "on")
PRIVACY_MEMORY_CHOICES = ("off", "relevant")
HISTORY_TURN_CHOICES = tuple(str(n) for n in range(0, 21))

SCHEMA = {
    "voice": {"default": DEFAULT_VOICE, "check": _check_text_choice},
    "privacy_profile": {"default": "off", "check": _fixed_choice(PRIVACY_PROFILE_CHOICES)},
    "privacy_memory": {"default": "off", "check": _fixed_choice(PRIVACY_MEMORY_CHOICES)},
    "history_turns": {"default": "6", "check": _fixed_choice(HISTORY_TURN_CHOICES)},
}


class SettingsStore:
    def __init__(self, path=None, allowed=None):
        # allowed: {"voice": ["en-GB-SoniaNeural", ...]} -- lists the values that are valid.
        self.path = Path(path) if path else DEFAULT_PATH
        self.allowed = dict(allowed or {})
        self.warning = ""  # set when something was wrong with the file (shown by main.py)
        self.values = {key: spec["default"] for key, spec in SCHEMA.items()}
        self._disk = {}  # what is really stored in the file on disk (only settings the user chose)
        self._load()

    # ---- reading ---------------------------------------------------------------

    def _load(self):
        """Read the file. Never raises. Missing/empty file = defaults, broken file = moved away."""
        if not self.path.exists():
            return
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as e:  # cannot read it right now: do not move or change anything
            self.warning = f"I could not read the settings file ({e}). Using the default settings."
            return
        except ValueError as e:  # not valid UTF-8 text
            self._move_broken_file(e)
            return

        if not raw.strip():  # empty file: nothing to lose, just use the defaults
            return
        try:
            data = json.loads(raw)
        except ValueError as e:  # JSONDecodeError is a ValueError
            self._move_broken_file(e)
            return

        if not isinstance(data, dict):
            self._move_broken_file("the file is not a JSON object")
            return
        stored = data.get("settings", {})
        if not isinstance(stored, dict):
            self._move_broken_file("'settings' is not an object")
            return

        problems = []
        for key, spec in SCHEMA.items():
            if key not in stored:
                continue  # missing setting: the default stays
            value = stored[key]
            if spec["check"](value, self.allowed.get(key)):
                self.values[key] = value
                self._disk[key] = value
            else:
                problems.append(f"'{key}' has a value I do not accept ({value!r})")
        if problems:
            self.warning = (
                "; ".join(problems)
                + ". I use the default for that setting. The file is unchanged until you change a setting."
            )

    def _move_broken_file(self, error):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}{self.path.suffix}")
        n = 1
        while backup.exists():  # two broken files in the same second: do not overwrite the first
            n += 1
            backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}-{n}{self.path.suffix}")
        try:
            os.replace(self.path, backup)
            where = f"I kept a copy as {backup.name}"
        except OSError:
            where = "I could not move it"
        self.warning = (
            f"The settings file was broken ({error}). {where}, and I use the default settings."
        )

    # ---- using -----------------------------------------------------------------

    def get(self, key):
        """Current value of a setting (the default if it was never saved)."""
        return self.values[key]

    def is_saved(self, key) -> bool:
        """True if the user's choice for this setting is really stored in the file."""
        return key in self._disk

    # ---- writing ---------------------------------------------------------------

    def _save(self, to_write):
        """Write atomically (temp file first, then swap it in). `to_write` is the dict of settings to store."""
        payload = json.dumps(
            {"version": FILE_VERSION, "settings": {k: to_write[k] for k in sorted(to_write)}},
            indent=2,
            ensure_ascii=False,
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".sammi_settings_", suffix=".tmp")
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

    def set(self, key, value):
        """Change a setting and save it. Returns (ok, message). Never raises.

        - Nothing is written if the value is the same as the one already saved.
        - If saving fails, the file on disk stays as it was. The new value still works
          until SAMMI is closed (ok is False, the message says what happened)."""
        spec = SCHEMA.get(key)
        if spec is None:
            return False, f"I do not have a setting called '{key}'."
        if not spec["check"](value, self.allowed.get(key)):
            return False, f"'{value}' is not an accepted value for '{key}'."
        if self._disk.get(key) == value:  # already in the file: do not rewrite it
            self.values[key] = value
            return True, "That setting was already saved."
        self.values[key] = value
        new_disk = {**self._disk, key: value}
        try:
            self._save(new_disk)
        except Exception as e:  # noqa: BLE001  any problem: SAMMI must keep running
            return False, f"I could not save the setting ({e}). It works until you close SAMMI."
        self._disk = new_disk
        return True, "Saved."
