"""
test_main_settings.py -- tests that main.py really remembers the /voice choice (Milestone 3).

Run:  python test_main_settings.py

It runs the REAL main() chat loop, several times in a row (= "close SAMMI and start it again"),
with typed commands. To keep it safe and free:
  - brain.py, mic.py and tools.py are replaced by tiny fakes (no Gemini, no microphone, no apps opened)
  - nothing is spoken: voice_fast.speak_chunked and voice.speak are fakes that only write down
    WHICH voice name they were asked to use (so we can see that voice_fast follows the choice)
  - settings and memory files live in a temporary folder. Your real sammi_settings.json and
    sammi_memory.json are never used.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

# ---- fakes for modules that need Gemini / the microphone / Windows apps ------------
fake_brain = types.ModuleType("brain")


class BrainError(Exception):
    pass


class FakeBrain:
    def __init__(self, memory_text=""):
        self.memory_text = memory_text
        self.thinking_warning = ""

    def reply(self, text):
        return "Hello there."

    def set_memory(self, memory_text):
        self.memory_text = memory_text


fake_brain.Brain = FakeBrain
fake_brain.BrainError = BrainError
fake_mic = types.ModuleType("mic")


class MicError(Exception):
    pass


fake_mic.MicError = MicError
fake_mic.listen = lambda brain: ""
fake_tools = types.ModuleType("tools")
fake_tools.match_action = lambda text: None
fake_tools.run_action = lambda action: (True, "ok")
sys.modules["brain"] = fake_brain
sys.modules["mic"] = fake_mic
sys.modules["tools"] = fake_tools
# Audio safety (remediation 2026-11-14): the local Vosk confirmation is faked too, so no real recorder can be reached.
fake_vosk = types.ModuleType("vosk_confirmation")
fake_vosk.listen_for_confirmation = lambda: ""
sys.modules["vosk_confirmation"] = fake_vosk

import main  # noqa: E402  (must come after the fakes)
import memory  # noqa: E402
import settings  # noqa: E402
import voice  # noqa: E402
import voice_fast  # noqa: E402

SONIA, ARIA, JENNY = [name for name, _ in voice.VOICE_CHOICES]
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


class Session:
    """One run of main(): the typed lines in, the screen text out, the voices used."""

    def __init__(self):
        self.out = ""
        self.spoken_with = []  # voice name used each time SAMMI "spoke"

    def now_voice_in_list(self):
        for line in self.out.splitlines():
            if "<-- now" in line:
                return line.strip()
        return None


def run_session(folder, lines, env=None, patches=()):
    """Start SAMMI (as a new process would), type `lines`, then exit."""
    folder = Path(folder)
    s = Session()
    typed = iter(list(lines) + ["exit"])

    def fake_speak_chunked(text, synth=None, play=None):
        s.spoken_with.append(voice.get_voice())
        return {}

    def fake_speak(text):
        s.spoken_with.append(voice.get_voice())

    voice._selected = ""  # a new process starts with no chat choice
    main.voice_on = True
    main.fast_ok = True
    env_values = {"SAMMI_VOICE": "", "SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1"}
    env_values.update(env or {})
    buf = io.StringIO()
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(settings, "DEFAULT_PATH", folder / "sammi_settings.json"))
        stack.enter_context(mock.patch.object(memory, "DEFAULT_PATH", folder / "sammi_memory.json"))
        stack.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=fake_speak_chunked))
        stack.enter_context(mock.patch.object(voice, "speak", side_effect=fake_speak))
        stack.enter_context(mock.patch.dict(os.environ, env_values))
        stack.enter_context(mock.patch("builtins.input", side_effect=lambda prompt="": next(typed)))
        stack.enter_context(contextlib.redirect_stdout(buf))
        for p in patches:
            stack.enter_context(p)
        main.main()
    s.out = buf.getvalue()
    return s


def settings_file(folder):
    return Path(folder) / "sammi_settings.json"


def saved_voice(folder):
    return json.loads(settings_file(folder).read_text(encoding="utf-8"))["settings"]["voice"]


def test_fresh_start():
    section("A. First start: nothing saved yet")
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/voice list", "hello"])
        check("list shows Sonia as the current voice", "Sonia" in (s.now_voice_in_list() or ""), s.now_voice_in_list())
        check("SAMMI spoke with Sonia", s.spoken_with == [SONIA], s.spoken_with)
        check("no settings file is created just by starting and chatting", not settings_file(d).exists())
        check("no [settings] warning", "[settings]" not in s.out, s.out)


def test_persistence_across_restarts():
    section("B. /voice 2 is remembered after a restart (and voice_fast uses it)")
    with tempfile.TemporaryDirectory() as d:
        s1 = run_session(d, ["/voice 2"])
        check("session 1: the confirmation was spoken with Aria", s1.spoken_with == [ARIA], s1.spoken_with)
        check("session 1: the choice is saved in sammi_settings.json", settings_file(d).exists() and saved_voice(d) == ARIA)

        s2 = run_session(d, ["/voice list", "hello"])
        check("session 2 (restart): list shows Aria as current", "Aria" in (s2.now_voice_in_list() or ""), s2.now_voice_in_list())
        check("session 2: a normal answer is spoken with Aria through voice_fast", s2.spoken_with == [ARIA], s2.spoken_with)
        check("session 2: no warning", "[settings]" not in s2.out)

        s3 = run_session(d, ["/voice 3"])
        check("session 3: changing to Jenny works and is spoken with Jenny", s3.spoken_with == [JENNY], s3.spoken_with)
        s4 = run_session(d, ["hello"])
        check("session 4 (restart): Jenny is remembered", s4.spoken_with == [JENNY], s4.spoken_with)

        s5 = run_session(d, ["/voice 1"])
        s6 = run_session(d, ["hello"])
        check("choosing voice 1 (Sonia) is remembered too", saved_voice(d) == SONIA and s6.spoken_with == [SONIA])


def test_env_priority():
    section("C. SAMMI_VOICE in .env still works until a voice is chosen")
    ryan = "en-GB-RyanNeural"
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["hello"], env={"SAMMI_VOICE": ryan})
        check("nothing saved: the .env voice is used (old behaviour kept)", s.spoken_with == [ryan], s.spoken_with)
        run_session(d, ["/voice 1"], env={"SAMMI_VOICE": ryan})
        s2 = run_session(d, ["hello"], env={"SAMMI_VOICE": ryan})
        check("after /voice 1 was chosen, the saved choice beats .env", s2.spoken_with == [SONIA], s2.spoken_with)


def test_commands_still_work():
    section("D. Existing /voice commands still work")
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/voice list"])
        for i, (_n, label) in enumerate(voice.VOICE_CHOICES, start=1):
            check(f"/voice list shows '{i}. {label}'", f"{i}. {label}" in s.out)
        s = run_session(d, ["/voice"])
        check("/voice alone turns voice off", "voice off" in s.out, s.out)
        s = run_session(d, ["/voice", "/voice", "hello"])
        check("/voice twice turns it on again and SAMMI speaks", "voice on" in s.out and s.spoken_with == [SONIA], s.spoken_with)
        before = settings_file(d).exists()
        s = run_session(d, ["/voice 9", "/voice abc", "/voice 0"])
        check("a bad number or word prints the help line", s.out.count("use /voice, /voice list") == 3, s.out)
        check("...and saves nothing", settings_file(d).exists() == before and not settings_file(d).exists())
        check("...and speaks nothing", s.spoken_with == [], s.spoken_with)


def test_broken_files_at_start():
    section("E. A bad settings file never crashes SAMMI")
    with tempfile.TemporaryDirectory() as d:
        settings_file(d).write_text("{{ broken", encoding="utf-8")
        s = run_session(d, ["hello", "/voice 2"])
        check("SAMMI starts and shows a [settings] warning", "[settings]" in s.out and "broken" in s.out, s.out)
        check("normal voice (Sonia) is used for the first answer", s.spoken_with[0] == SONIA, s.spoken_with)
        check("the broken file was kept as a backup", any(".corrupt-" in p.name for p in Path(d).iterdir()))
        check("/voice 2 still works afterwards and saves a good file", saved_voice(d) == ARIA)
    with tempfile.TemporaryDirectory() as d:
        text = json.dumps({"version": 1, "settings": {"voice": "en-XX-FakeNeural"}})
        settings_file(d).write_text(text, encoding="utf-8")
        s = run_session(d, ["hello"])
        check("unknown saved voice: warning shown, Sonia used", "[settings]" in s.out and s.spoken_with == [SONIA], (s.out, s.spoken_with))
        check("unknown saved voice: file not touched", settings_file(d).read_text(encoding="utf-8") == text)
    with tempfile.TemporaryDirectory() as d:
        settings_file(d).write_text("", encoding="utf-8")
        s = run_session(d, ["hello"])
        check("empty file: no warning, Sonia used", "[settings]" not in s.out and s.spoken_with == [SONIA])


def test_failed_save_in_chat():
    section("F. Saving fails while chatting")
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/voice 3"])
        before = settings_file(d).read_bytes()
        s = run_session(d, ["/voice 2", "hello"], patches=[mock.patch("settings.os.replace", side_effect=OSError("locked"))])
        check("SAMMI does not crash and shows a [settings] message", "[settings]" in s.out and "could not save" in s.out, s.out)
        check("the voice still changes for this session", s.spoken_with == [ARIA, ARIA], s.spoken_with)
        check("the old settings file is unchanged", settings_file(d).read_bytes() == before)
        s2 = run_session(d, ["hello"])
        check("after a restart the old saved voice (Jenny) is back", s2.spoken_with == [JENNY], s2.spoken_with)


def test_memory_untouched():
    section("G. Memory file is not touched, memory commands still work")
    with tempfile.TemporaryDirectory() as d:
        mem = Path(d) / "sammi_memory.json"
        data = json.dumps({"version": 1, "items": [{"text": "my exam is on Friday", "saved": "2026-11-04"}]}, indent=2)
        mem.write_text(data, encoding="utf-8")
        s = run_session(d, ["/memories", "/voice 2", "hello"])
        check("/memories still lists the note", "my exam is on Friday" in s.out, s.out)
        check("sammi_memory.json is byte-for-byte unchanged", mem.read_text(encoding="utf-8") == data)
        s = run_session(d, ["/remember I like football"])
        check("/remember still saves a note (memory file changes only because of /remember)",
              "I like football" in mem.read_text(encoding="utf-8"))
        check("the settings file has no memory text in it", "football" not in settings_file(d).read_text(encoding="utf-8"))


def test_apply_saved_voice_edge():
    section("H. apply_saved_voice with a voice that is not in the list")

    class Prefs:
        def is_saved(self, key):
            return True

        def get(self, key):
            return "en-ZZ-NotInListNeural"

    voice._selected = ""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        main.apply_saved_voice(Prefs())
    check("does not crash, prints a note, keeps the normal voice", "[settings]" in buf.getvalue() and voice._selected == "")


def main_tests():
    test_fresh_start()
    test_persistence_across_restarts()
    test_env_priority()
    test_commands_still_work()
    test_broken_files_at_start()
    test_failed_save_in_chat()
    test_memory_untouched()
    test_apply_saved_voice_edge()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME MAIN/SETTINGS TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} main/settings integration tests passed.")


if __name__ == "__main__":
    main_tests()
