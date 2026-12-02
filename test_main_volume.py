"""
test_main_volume.py -- Milestone 5.1 Phase B: the volume triggers inside the REAL main() chat loop.

Run:  python test_main_volume.py
Safe and free: brain, mic, Vosk and tools are fakes (no Gemini, no microphone, no app launches); the volume
reader is a fake (no Windows audio call); speaking is a fake that only records the text; settings, memory,
permission and action-log files live in a temporary folder.
"""

import contextlib
import io
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import action_log as real_action_log
import memory
import permissions as real_permissions
import settings

READER_CALLS = []
READER_RESULT = (0.37, 0)
VOICE_TEXT = ""
BRAIN_INSTANCES = []
RUNS = []


class BrainError(Exception):
    pass


class FakeBrain:
    def __init__(self, memory_text=""):
        BRAIN_INSTANCES.append(self)
        self.memory_text = memory_text
        self.reply_calls = []
        self.transcribe_calls = 0
        self.thinking_warning = ""

    def reply(self, text):
        self.reply_calls.append(text)
        return "Brain answer."

    def transcribe(self, _wav):
        self.transcribe_calls += 1
        return VOICE_TEXT

    def set_memory(self, text):
        self.memory_text = text


fake_brain = types.ModuleType("brain")
fake_brain.Brain = FakeBrain
fake_brain.BrainError = BrainError


class MicError(Exception):
    pass


fake_mic = types.ModuleType("mic")
fake_mic.MicError = MicError
fake_mic.listen = lambda brain: brain.transcribe(b"fake wav")
fake_vosk = types.ModuleType("vosk_confirmation")
fake_vosk.listen_for_confirmation = lambda: ""
fake_tools = types.ModuleType("tools")
fake_tools.match_action = lambda text: None
fake_tools.extract_app_name = lambda text: None
fake_tools.run_action = lambda action: (RUNS.append(action) or True, "ran")
sys.modules["brain"] = fake_brain
sys.modules["mic"] = fake_mic
sys.modules["vosk_confirmation"] = fake_vosk
sys.modules["tools"] = fake_tools

import laptop_control  # noqa: E402  (the real module; only its Windows reader is replaced)
import main  # noqa: E402
import voice  # noqa: E402
import voice_fast  # noqa: E402

passed = 0
failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def section(title):
    print(f"\n== {title}")


def fake_reader():
    READER_CALLS.append(1)
    if isinstance(READER_RESULT, BaseException):
        raise READER_RESULT
    return READER_RESULT


class Session:
    def __init__(self):
        self.out = ""
        self.prompts = []
        self.spoken = []
        self.brain = None


def run_session(folder, lines, reader_result=(0.37, 0), voice_on=True, patches=()):
    """Start SAMMI, type `lines`, then exit. Returns what was printed, asked and spoken."""
    global READER_CALLS, READER_RESULT, RUNS
    READER_CALLS, READER_RESULT, RUNS = [], reader_result, []
    BRAIN_INSTANCES.clear()
    s = Session()
    typed = iter(list(lines) + ["exit"])

    def input_line(prompt=""):
        s.prompts.append(prompt)
        return next(typed)

    main.voice_on = voice_on
    main.fast_ok = True
    env = {"SAMMI_VOICE": "", "SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1"}
    out = io.StringIO()
    folder = Path(folder)
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(settings, "DEFAULT_PATH", folder / "sammi_settings.json"))
        stack.enter_context(mock.patch.object(memory, "DEFAULT_PATH", folder / "sammi_memory.json"))
        stack.enter_context(mock.patch.object(real_permissions, "DEFAULT_PATH", folder / "sammi_permissions.json"))
        stack.enter_context(mock.patch.object(real_action_log, "DEFAULT_PATH", folder / "sammi_action_log.json"))
        stack.enter_context(mock.patch.object(laptop_control, "_windows_reader", fake_reader))
        stack.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=lambda text, synth=None, play=None: s.spoken.append(text) or {}))
        stack.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: s.spoken.append(text)))
        stack.enter_context(mock.patch.dict(os.environ, env))
        stack.enter_context(mock.patch("builtins.input", side_effect=input_line))
        stack.enter_context(contextlib.redirect_stdout(out))
        for p in patches:
            stack.enter_context(p)
        main.main()
    s.out = out.getvalue()
    s.brain = BRAIN_INSTANCES[-1] if BRAIN_INSTANCES else None
    return s


def log_rows(folder):
    path = Path(folder) / "sammi_action_log.json"
    return real_action_log.ActionLog(path).entries() if path.exists() else []


def test_permission_mapping():
    section("A. read_volume:current in the existing permission system")
    d = real_permissions.decide("read_volume:current")
    check("read_volume:current is TRUSTED (developer list): runs without a question", d.level == real_permissions.TRUSTED and not d.ask_user)
    check("it can never be remembered or asked about", not d.can_remember)
    check("other read_volume names are not trusted", real_permissions.decide("read_volume:anything").level == real_permissions.UNKNOWN)
    check("a volume CHANGE is not a known action (no such action id exists)",
          real_permissions.decide("set_volume:50").level == real_permissions.UNKNOWN
          and real_permissions.decide("change_system_setting:volume").level == real_permissions.SENSITIVE)


def test_triggers_in_chat():
    section("B. each trigger, in the real chat loop")
    for trigger in ["/volume", "volume status", "what's the volume?", "whats the volume", "/VOLUME", "What\u2019s the volume?"]:
        with tempfile.TemporaryDirectory() as d:
            s = run_session(d, [trigger])
            rows = log_rows(d)
            msg = "Volume is at 37%, not muted."
            check(f"{trigger!r}: shown on screen", f"SAMMI: {msg}" in s.out, s.out)
            check(f"{trigger!r}: spoken once (Sonia voice path)", s.spoken == [msg], s.spoken)
            check(f"{trigger!r}: the reader ran exactly once", READER_CALLS == [1], READER_CALLS)
            check(f"{trigger!r}: Gemini was not asked", s.brain.reply_calls == [], s.brain.reply_calls)
            check(f"{trigger!r}: no permission question (only the normal chat prompt)", set(s.prompts) == {"Umer: "}, s.prompts)
            check(f"{trigger!r}: action log = PENDING then SUCCESS for read_volume:current (TRUSTED)",
                  [(r["action_id"], r["level"], r["result"]) for r in rows]
                  == [("read_volume:current", "TRUSTED", "PENDING"), ("read_volume:current", "TRUSTED", "SUCCESS")], rows)
            check(f"{trigger!r}: both log lines share one intent id, no approval asked",
                  len(rows) == 2 and rows[0].get("intent_id") and rows[0]["intent_id"] == rows[1]["intent_id"]
                  and rows[1]["approval_requested"] is False, rows)
            check(f"{trigger!r}: no app/tool was run", RUNS == [])


def test_values_and_failures():
    section("C. muted, failures and logging")
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/volume"], reader_result=(0.8, 1))
        check("muted: 'Volume is at 80%, and the sound is muted.' shown and spoken",
              "SAMMI: Volume is at 80%, and the sound is muted." in s.out and s.spoken == ["Volume is at 80%, and the sound is muted."], (s.out, s.spoken))
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["volume status"], reader_result=RuntimeError(r"0x80070490 C:\Users\Umer\secret token=abc"))
        rows = log_rows(d)
        log_text = (Path(d) / "sammi_action_log.json").read_text(encoding="utf-8")
        check("reader error: fixed message shown and spoken", f"SAMMI: {laptop_control.MSG_FAILED}" in s.out and s.spoken == [laptop_control.MSG_FAILED], s.out)
        check("reader error: logged PENDING then FAILED", [r["result"] for r in rows] == ["PENDING", "FAILED"], rows)
        check("reader error: no raw error text on screen, in speech or in the log",
              all("secret" not in t and "0x8007" not in t and "Umer" not in t for t in (s.out, " ".join(s.spoken), log_text)))
        check("reader error: Gemini not asked, chat continued to exit", s.brain.reply_calls == [] and "See you later" in s.out)
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/volume"], reader_result=(float("nan"), 0))
        check("invalid reading: fixed failure, logged FAILED",
              laptop_control.MSG_FAILED in s.out and [r["result"] for r in log_rows(d)] == ["PENDING", "FAILED"])
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/volume"], patches=[mock.patch.object(real_action_log.ActionLog, "_save", side_effect=OSError("disk unavailable"))])
        check("intent cannot be logged: the volume is NOT read", READER_CALLS == [], READER_CALLS)
        check("intent cannot be logged: the existing fail-closed message is shown",
              "trusted action was not run because its intent could not be logged" in s.out and "[action log]" in s.out, s.out)


def test_not_volume():
    section("D. things that are not volume reads")
    for text in ["/volume 50", "/volume up", "/VOLUME mute"]:
        with tempfile.TemporaryDirectory() as d:
            s = run_session(d, [text])
            check(f"{text!r}: answered locally with the read-only message",
                  f"SAMMI: {laptop_control.MSG_READ_ONLY}" in s.out and s.spoken == [laptop_control.MSG_READ_ONLY], s.out)
            check(f"{text!r}: no reader call, no Gemini, nothing logged", READER_CALLS == [] and s.brain.reply_calls == [] and log_rows(d) == [])
    for text in ["what is the volume", "hello", "/volumes"]:
        with tempfile.TemporaryDirectory() as d:
            s = run_session(d, [text])
            check(f"{text!r}: goes to Gemini as before, no reader call, nothing logged",
                  s.brain.reply_calls == [text] and READER_CALLS == [] and log_rows(d) == [], (s.brain.reply_calls, READER_CALLS))
    # 2026-11-27 Dexter plan, decision D3 (approved by Umer): "volume up" now CHANGES the volume with the keyboard's volume
    # keys (desktop_control.py, test_dexter_control.py). laptop_control.py stays read-only. In a test program the real
    # key layer is never used, so the action is refused there and nothing is pressed.
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["volume up"])
        check("'volume up' (D3): handled locally as a volume change, not Gemini; no reader call; no real key in tests",
              s.brain.reply_calls == [] and READER_CALLS == [] and "only in the SAMMI app itself" in s.out, s.out[-300:])
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/voice list", "/voice"])
        check("/voice commands are unchanged (not taken by /volume)", "<-- now" in s.out and "voice off" in s.out and READER_CALLS == [], s.out)
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/remember volume status is a phrase"])
        check("memory commands still come first: '/remember volume status ...' saves a note, no volume read",
              READER_CALLS == [] and "volume status is a phrase" in (Path(d) / "sammi_memory.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/trusted"])
        check("/trusted lists read_volume:current among developer trusted actions", "read_volume:current" in s.out, s.out)


def test_voice_input_and_voice_off():
    section("E. voice input and voice off")
    global VOICE_TEXT
    VOICE_TEXT = "What's the volume?"
    try:
        with tempfile.TemporaryDirectory() as d:
            s = run_session(d, ["/mic"])
            check("/mic transcript 'What's the volume?' is routed to the volume read",
                  READER_CALLS == [1] and s.brain.transcribe_calls == 1 and s.brain.reply_calls == []
                  and [r["result"] for r in log_rows(d)] == ["PENDING", "SUCCESS"], s.out)
    finally:
        VOICE_TEXT = ""
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/volume"], voice_on=False)
        check("voice off: shown on screen, not spoken", "SAMMI: Volume is at 37%, not muted." in s.out and s.spoken == [], s.spoken)
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/volume", "volume status"], reader_result=(0.5, 0))
        rows = log_rows(d)
        check("two reads: two separate intents, each closed with SUCCESS",
              [r["result"] for r in rows] == ["PENDING", "SUCCESS", "PENDING", "SUCCESS"]
              and rows[0]["intent_id"] != rows[2]["intent_id"] and READER_CALLS == [1, 1], rows)
        restarted = run_session(d, [])
        check("restart afterwards: no unresolved-intent warning", "unresolved PENDING" not in restarted.out, restarted.out)


def main_tests():
    for test in (test_permission_mapping, test_triggers_in_chat, test_values_and_failures, test_not_volume, test_voice_input_and_voice_off):
        test()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME MAIN/VOLUME TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} main/volume integration tests passed.")


if __name__ == "__main__":
    main_tests()
