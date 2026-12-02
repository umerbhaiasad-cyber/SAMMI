"""
test_settings.py -- tests for settings.py (Milestone 3).

Run:  python test_settings.py

Every test uses its own temporary folder. Your real sammi_settings.json and
sammi_memory.json are never opened, changed or created by this file.
Nothing is spoken and no internet or Gemini is used.
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

import settings
from settings import SettingsStore

ALLOWED = {"voice": ["en-GB-SoniaNeural", "en-US-AriaNeural", "en-US-JennyNeural"]}
SONIA, ARIA, JENNY = ALLOWED["voice"]

passed = 0
failed = 0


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


def store_at(folder, allowed=ALLOWED):
    return SettingsStore(Path(folder) / "sammi_settings.json", allowed=allowed)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def leftovers(folder):
    """Names of temp files left in the folder (there must be none)."""
    return [p.name for p in Path(folder).iterdir() if p.name.endswith(".tmp")]


def backups(folder):
    return sorted(p.name for p in Path(folder).iterdir() if ".corrupt-" in p.name)


# Remember what the code folder looks like, to prove the tests do not create the real file.
REAL_PATH = settings.DEFAULT_PATH
REAL_EXISTED_BEFORE = REAL_PATH.exists()
REAL_BYTES_BEFORE = REAL_PATH.read_bytes() if REAL_EXISTED_BEFORE else None


def test_defaults():
    section("1. Default settings")
    with tempfile.TemporaryDirectory() as d:
        s = store_at(d)
        check("default voice is Sonia", s.get("voice") == "en-GB-SoniaNeural", s.get("voice"))
        check("default matches settings.DEFAULT_VOICE", s.get("voice") == settings.DEFAULT_VOICE)
        check("default is not 'saved'", s.is_saved("voice") is False)
        check("no warning", s.warning == "", s.warning)
        check("schema has the voice setting", "voice" in settings.SCHEMA)
    try:
        import voice  # only a name check; nothing is spoken
        check("DEFAULT_VOICE equals voice.DEFAULT_VOICE_EN", settings.DEFAULT_VOICE == voice.DEFAULT_VOICE_EN)
        check("all 3 voice names in voice.VOICE_CHOICES are accepted",
              all(settings.SCHEMA["voice"]["check"](n, [x for x, _ in voice.VOICE_CHOICES])
                  for n, _ in voice.VOICE_CHOICES))
    except Exception as e:  # noqa: BLE001
        print(f"  (skipped voice.py cross-check: {e})")


def test_save():
    section("2. Save settings")
    with tempfile.TemporaryDirectory() as d:
        s = store_at(d)
        path = Path(d) / "sammi_settings.json"
        check("file does not exist before a change", not path.exists())
        ok, msg = s.set("voice", ARIA)
        check("set returns ok", ok is True, msg)
        check("file was created", path.exists())
        data = read_json(path)
        check("file has version 1", data.get("version") == 1, data)
        check("file stores the voice", data.get("settings") == {"voice": ARIA}, data)
        check("value is now Aria", s.get("voice") == ARIA)
        check("voice is marked saved", s.is_saved("voice") is True)
        check("no temp files left", leftovers(d) == [], leftovers(d))
        check("file is readable text (utf-8, indented)", "\n" in path.read_text(encoding="utf-8"))


def test_load():
    section("3. Load settings")
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "sammi_settings.json").write_text(
            json.dumps({"version": 1, "settings": {"voice": JENNY}}), encoding="utf-8")
        s = store_at(d)
        check("loads Jenny from the file", s.get("voice") == JENNY, s.get("voice"))
        check("is_saved is True", s.is_saved("voice") is True)
        check("no warning", s.warning == "", s.warning)


def test_restart():
    section("4. Voice persistence after a simulated restart")
    with tempfile.TemporaryDirectory() as d:
        first_run = store_at(d)
        first_run.set("voice", ARIA)
        del first_run  # "close SAMMI"
        second_run = store_at(d)  # "start SAMMI again"
        check("voice is Aria after restart", second_run.get("voice") == ARIA)
        second_run.set("voice", JENNY)
        third_run = store_at(d)
        check("voice is Jenny after a second change and restart", third_run.get("voice") == JENNY)
        third_run.set("voice", SONIA)
        fourth_run = store_at(d)
        check("choosing Sonia (the default) is also remembered",
              fourth_run.get("voice") == SONIA and fourth_run.is_saved("voice"))

        path = Path(d) / "sammi_settings.json"
        before = path.read_bytes()
        mtime_before = path.stat().st_mtime_ns
        ok, _ = fourth_run.set("voice", SONIA)
        check("setting the same saved value again is ok", ok is True)
        check("...and does not rewrite the file",
              path.read_bytes() == before and path.stat().st_mtime_ns == mtime_before)


def test_missing_file():
    section("5. Missing settings file")
    with tempfile.TemporaryDirectory() as d:
        s = store_at(d)
        check("defaults are used", s.get("voice") == SONIA)
        check("no warning for a missing file", s.warning == "", s.warning)
        check("starting does not create the file", not (Path(d) / "sammi_settings.json").exists())
        check("no backup files", backups(d) == [])


def test_empty_file():
    section("6. Empty settings file")
    for label, content in (("0 bytes", ""), ("only spaces and newlines", "  \n\n \t ")):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sammi_settings.json"
            path.write_text(content, encoding="utf-8")
            s = store_at(d)
            check(f"[{label}] defaults are used", s.get("voice") == SONIA)
            check(f"[{label}] SAMMI does not crash and has no backup", backups(d) == [], backups(d))
            check(f"[{label}] file is left alone", path.read_text(encoding="utf-8") == content)
            ok, _ = s.set("voice", ARIA)
            check(f"[{label}] a later change still saves", ok and read_json(path)["settings"]["voice"] == ARIA)


def test_invalid_json():
    section("7. Invalid JSON")
    cases = {
        "garbage text": "this is not json {{{",
        "cut in the middle": '{"version": 1, "settings": {"voice": "en-US-Ar',
        "top level is a list": '["en-US-AriaNeural"]',
        "top level is a number": "42",
        "'settings' is a list": '{"version": 1, "settings": ["x"]}',
        "'settings' is text": '{"version": 1, "settings": "Aria"}',
    }
    for label, content in cases.items():
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sammi_settings.json"
            path.write_text(content, encoding="utf-8")
            s = store_at(d)
            check(f"[{label}] defaults are used", s.get("voice") == SONIA)
            check(f"[{label}] warning is set", "broken" in s.warning, s.warning)
            b = backups(d)
            check(f"[{label}] one backup exists", len(b) == 1, b)
            check(f"[{label}] backup has the original content",
                  bool(b) and (Path(d) / b[0]).read_text(encoding="utf-8") == content)
            check(f"[{label}] a new change saves a fresh valid file",
                  s.set("voice", JENNY)[0] and read_json(path)["settings"]["voice"] == JENNY)

    with tempfile.TemporaryDirectory() as d:  # bytes that are not text at all
        path = Path(d) / "sammi_settings.json"
        raw = b"\xff\xfe\x00\x80\x81binary"
        path.write_bytes(raw)
        s = store_at(d)
        b = backups(d)
        check("[binary file] defaults used and backed up",
              s.get("voice") == SONIA and len(b) == 1 and (Path(d) / b[0]).read_bytes() == raw, b)

    with tempfile.TemporaryDirectory() as d:  # two broken files in a row never overwrite a backup
        path = Path(d) / "sammi_settings.json"
        path.write_text("broken one", encoding="utf-8")
        store_at(d)
        path.write_text("broken two", encoding="utf-8")
        store_at(d)
        b = backups(d)
        texts = sorted((Path(d) / n).read_text(encoding="utf-8") for n in b)
        check("two broken files give two different backups", len(b) == 2 and texts == ["broken one", "broken two"], b)


def test_unknown_voice():
    section("8. Unknown voice")
    bad_values = ["en-XX-FakeNeural", "", " en-US-AriaNeural", "en-us-arianeural", 123, None, True, ["en-US-AriaNeural"]]
    for value in bad_values:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sammi_settings.json"
            text = json.dumps({"version": 1, "settings": {"voice": value}})
            path.write_text(text, encoding="utf-8")
            s = store_at(d)
            check(f"voice={value!r}: falls back to Sonia", s.get("voice") == SONIA, s.get("voice"))
            check(f"voice={value!r}: warning is set", "voice" in s.warning, s.warning)
            check(f"voice={value!r}: file unchanged, no backup",
                  path.read_text(encoding="utf-8") == text and backups(d) == [])
            check(f"voice={value!r}: not marked saved", s.is_saved("voice") is False)
    with tempfile.TemporaryDirectory() as d:
        s = store_at(d)
        ok, msg = s.set("voice", "en-XX-FakeNeural")
        check("set() refuses an unknown voice", ok is False, msg)
        check("...and the voice does not change", s.get("voice") == SONIA)
        check("...and nothing is written", not (Path(d) / "sammi_settings.json").exists())
    with tempfile.TemporaryDirectory() as d:  # without a list of allowed names, any non-empty text is fine
        s = store_at(d, allowed=None)
        check("without 'allowed' a text voice is accepted", s.set("voice", "en-GB-RyanNeural")[0] is True)
        check("without 'allowed' an empty voice is refused", s.set("voice", "")[0] is False)


def test_missing_setting():
    section("9. Missing setting")
    for label, content in (
        ("settings object is empty", '{"version": 1, "settings": {}}'),
        ("no 'settings' key", '{"version": 1}'),
        ("empty object", "{}"),
    ):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sammi_settings.json"
            path.write_text(content, encoding="utf-8")
            s = store_at(d)
            check(f"[{label}] default voice", s.get("voice") == SONIA)
            check(f"[{label}] no warning, no backup, file untouched",
                  s.warning == "" and backups(d) == [] and path.read_text(encoding="utf-8") == content,
                  (s.warning, backups(d)))
            check(f"[{label}] not marked saved", s.is_saved("voice") is False)
    with tempfile.TemporaryDirectory() as d:
        try:
            s = store_at(d)
            s.get("rate")
            check("asking for an unknown setting name raises KeyError (a coding mistake, not a file problem)", False)
        except KeyError:
            check("asking for an unknown setting name raises KeyError (a coding mistake, not a file problem)", True)
        ok, msg = s.set("rate", 5)
        check("set() on an unknown setting name returns (False, message)", ok is False and "rate" in msg, msg)


def test_unexpected_values():
    section("10. Unexpected values and secrets")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_settings.json"
        path.write_text(json.dumps({
            "version": 99,
            "settings": {"voice": ARIA, "gemini_api_key": "SECRET-IN-FILE", "something_new": [1, 2, 3]},
            "extra_top_level": {"a": 1},
        }), encoding="utf-8")
        s = store_at(d)
        check("known voice still loads next to unknown keys", s.get("voice") == ARIA)
        check("unknown keys are ignored without a warning", s.warning == "", s.warning)
        s.set("voice", JENNY)
        text = path.read_text(encoding="utf-8")
        check("after a save only schema settings are written", read_json(path)["settings"] == {"voice": JENNY}, text)
        check("a secret that was in the file is not copied on save", "SECRET-IN-FILE" not in text)
    with tempfile.TemporaryDirectory() as d:
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "SECRET-FROM-ENV-123"}):
            s = store_at(d)
            s.set("voice", ARIA)
            text = (Path(d) / "sammi_settings.json").read_text(encoding="utf-8")
            check("the API key from the environment is never in the settings file", "SECRET-FROM-ENV-123" not in text)
            check("the file has no 'key' or 'api' text at all", "key" not in text.lower() and "api" not in text.lower(), text)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_settings.json"
        path.write_text(json.dumps({"version": 1, "settings": {"voice": {"a": 1}}}), encoding="utf-8")
        s = store_at(d)
        check("a voice that is an object falls back to the default", s.get("voice") == SONIA and "voice" in s.warning)
    with tempfile.TemporaryDirectory() as d:  # a folder where the file should be: cannot read, must not crash
        (Path(d) / "sammi_settings.json").mkdir()
        s = store_at(d)
        check("a folder instead of a file does not crash", s.get("voice") == SONIA and s.warning != "", s.warning)


def test_atomic_save():
    section("11. Atomic save behavior")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_settings.json"
        s = store_at(d)
        s.set("voice", ARIA)
        seen = {}
        real_replace = os.replace

        def spy(src, dst, *a, **k):
            seen["src"], seen["dst"] = Path(src), Path(dst)
            seen["tmp_text"] = Path(src).read_text(encoding="utf-8")  # the new content is already complete here
            seen["old_text_at_swap"] = Path(dst).read_text(encoding="utf-8")  # the old file is still intact
            return real_replace(src, dst, *a, **k)

        with mock.patch("settings.os.replace", side_effect=spy):
            s.set("voice", JENNY)
        check("the new content is written to a temp file first", seen.get("src") != seen.get("dst") and seen.get("src") is not None)
        check("the temp file is in the same folder (so the swap is atomic)", seen["src"].parent == path.parent)
        check("the temp file already held the full new JSON", json.loads(seen["tmp_text"])["settings"]["voice"] == JENNY)
        check("the old file was still intact right before the swap",
              json.loads(seen["old_text_at_swap"])["settings"]["voice"] == ARIA)
        check("after the swap the file has the new value", read_json(path)["settings"]["voice"] == JENNY)
        check("no temp file is left behind", leftovers(d) == [], leftovers(d))
        check("the swapped-in file is complete valid JSON", isinstance(read_json(path), dict))


def test_failed_save():
    section("12. Existing settings stay safe after a failed save")
    failures = {
        "the swap (os.replace) fails": ("settings.os.replace", OSError("disk is locked")),
        "the write to disk (fsync) fails": ("settings.os.fsync", OSError("disk is full")),
        "the temp file cannot be made": ("settings.tempfile.mkstemp", PermissionError("no permission")),
        "the JSON cannot be built": ("settings.json.dumps", TypeError("cannot serialize")),
    }
    for label, (target, error) in failures.items():
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sammi_settings.json"
            s = store_at(d)
            s.set("voice", ARIA)
            before = path.read_bytes()
            with mock.patch(target, side_effect=error):
                try:
                    ok, msg = s.set("voice", JENNY)
                    crashed = False
                except Exception as e:  # noqa: BLE001
                    ok, msg, crashed = None, repr(e), True
            check(f"[{label}] SAMMI does not crash", not crashed, msg)
            check(f"[{label}] set returns (False, message)", ok is False and bool(msg), (ok, msg))
            check(f"[{label}] the old file is byte-for-byte unchanged", path.read_bytes() == before)
            check(f"[{label}] no temp file is left behind", leftovers(d) == [], leftovers(d))
            check(f"[{label}] the voice still works in this session", s.get("voice") == JENNY)
            check(f"[{label}] after a restart the old saved voice is back", store_at(d).get("voice") == ARIA)
            ok2, _ = s.set("voice", JENNY)
            check(f"[{label}] saving works again once the problem is gone",
                  ok2 is True and read_json(path)["settings"]["voice"] == JENNY)
    with tempfile.TemporaryDirectory() as d:  # first ever save fails: no file appears
        s = store_at(d)
        with mock.patch("settings.os.replace", side_effect=OSError("locked")):
            ok, _ = s.set("voice", ARIA)
        check("a failed first save leaves no file and no temp file",
              ok is False and not (Path(d) / "sammi_settings.json").exists() and leftovers(d) == [])
        check("a failed save is not marked saved", s.is_saved("voice") is False)


def test_memory_and_real_files_untouched():
    section("Extra: memory file and real files are never touched")
    with tempfile.TemporaryDirectory() as d:
        memory_file = Path(d) / "sammi_memory.json"
        memory_bytes = json.dumps({"version": 1, "items": [{"text": "a note", "saved": "2026-11-04"}]}).encode()
        memory_file.write_bytes(memory_bytes)
        s = store_at(d)
        s.set("voice", ARIA)
        (Path(d) / "sammi_settings.json").write_text("broken!", encoding="utf-8")
        store_at(d)
        check("sammi_memory.json is byte-for-byte unchanged", memory_file.read_bytes() == memory_bytes)
    check("the real sammi_settings.json was not created by these tests",
          REAL_PATH.exists() == REAL_EXISTED_BEFORE)
    if REAL_EXISTED_BEFORE:
        check("the real sammi_settings.json was not changed by these tests", REAL_PATH.read_bytes() == REAL_BYTES_BEFORE)


def main():
    test_defaults()
    test_save()
    test_load()
    test_restart()
    test_missing_file()
    test_empty_file()
    test_invalid_json()
    test_unknown_voice()
    test_missing_setting()
    test_unexpected_values()
    test_atomic_save()
    test_failed_save()
    test_memory_and_real_files_untouched()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME SETTINGS TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} settings tests passed.")


if __name__ == "__main__":
    main()
