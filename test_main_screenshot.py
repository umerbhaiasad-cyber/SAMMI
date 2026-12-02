"""
test_main_screenshot.py -- Milestone 5.2 Phase B: screenshots inside the REAL main() chat loop.

Run:  python test_main_screenshot.py
Safe and free: brain, mic, Vosk and tools are fakes (no Gemini, no microphone, no app launches); the capture is a
fake (no real screenshot); speaking is a fake that only records the text; settings, memory, permission and
action-log files, and every "screenshot" file, live in temporary folders.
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

import action_log as real_action_log
import memory
import permissions as real_permissions
import settings

SHOT = "take_screenshot:screen"
VOICE_TEXT = ""
BRAIN_INSTANCES = []
CAPTURES = []


class BrainError(Exception):
    pass


class FakeBrain:
    def __init__(self, memory_text=""):
        BRAIN_INSTANCES.append(self)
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
        pass


fake_brain = types.ModuleType("brain")
fake_brain.Brain = FakeBrain
fake_brain.BrainError = BrainError


class MicError(Exception):
    pass


fake_mic = types.ModuleType("mic")
fake_mic.MicError = MicError
fake_mic.listen = lambda brain: brain.transcribe(b"fake wav")
fake_vosk = types.ModuleType("vosk_confirmation")
fake_vosk.listen_for_confirmation = lambda: "yes"  # must never be able to switch screenshots on
fake_tools = types.ModuleType("tools")
fake_tools.match_action = lambda text: None
fake_tools.extract_app_name = lambda text: None
fake_tools.run_action = lambda action: (True, "ran")
sys.modules["brain"] = fake_brain
sys.modules["mic"] = fake_mic
sys.modules["vosk_confirmation"] = fake_vosk
sys.modules["tools"] = fake_tools

import main  # noqa: E402
import screen_capture  # noqa: E402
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


class Session:
    out = ""
    prompts = None
    spoken = None
    brain = None


def run_session(folder, lines, capture_result="ok", patches=()):
    """Start SAMMI, type `lines`, then exit. The capture is a fake that writes a small file into <folder>/shots."""
    global CAPTURES
    CAPTURES = []
    BRAIN_INSTANCES.clear()
    folder = Path(folder)
    shots = folder / "shots"
    s = Session()
    s.prompts, s.spoken = [], []
    typed = iter(list(lines) + ["exit"])

    def input_line(prompt=""):
        s.prompts.append(prompt)
        return next(typed)

    def fake_take_screenshot():
        CAPTURES.append(1)
        if capture_result == "ok":
            shots.mkdir(exist_ok=True)
            path = shots / f"SAMMI_test_{len(list(shots.iterdir())) + 1}.png"
            path.write_bytes(b"\x89PNG fake")
            return True, screen_capture.MSG_SAVED, path
        return False, screen_capture.MSG_FAILED, None

    main.voice_on = True
    main.fast_ok = True
    env = {"SAMMI_VOICE": "", "SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1"}
    out = io.StringIO()
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(settings, "DEFAULT_PATH", folder / "sammi_settings.json"))
        stack.enter_context(mock.patch.object(memory, "DEFAULT_PATH", folder / "sammi_memory.json"))
        stack.enter_context(mock.patch.object(real_permissions, "DEFAULT_PATH", folder / "sammi_permissions.json"))
        stack.enter_context(mock.patch.object(real_action_log, "DEFAULT_PATH", folder / "sammi_action_log.json"))
        stack.enter_context(mock.patch.object(screen_capture, "take_screenshot", fake_take_screenshot))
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


def rows(folder):
    path = Path(folder) / "sammi_action_log.json"
    return real_action_log.ActionLog(path).entries() if path.exists() else []


def shot_rows(folder):
    return [(r["level"], r["result"], r.get("event_type")) for r in rows(folder) if r["action_id"] == SHOT]


def shots_in(folder):
    d = Path(folder) / "shots"
    return sorted(x.name for x in d.iterdir()) if d.exists() else []


def enabled_on_disk(folder):
    return real_permissions.PermissionStore(Path(folder) / "sammi_permissions.json").feature_enabled(SHOT)


def prompts_other_than_chat(s):
    return [p for p in s.prompts if p != "Umer: "]


def test_default_off():
    # 2026-11-26 (Umer: "why do I have to type for screenshots"): while off, a request asks ONCE "Turn screenshots on?"
    # (a YES_NO card = one click in the window; typed 'yes' in the terminal). Anything but 'yes' keeps it off.
    section("A. off by default; a request offers to switch on with one click")
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/screenshot", "no", "take a screenshot", "", "screenshot lo", "y", "/screenshot status"])
        check("all three triggers are refused when the answer is not 'yes' ('no', empty, 'y'); no capture, no file",
              CAPTURES == [] and shots_in(d) == [] and not enabled_on_disk(d))
        check("each request asked the one question 'Turn screenshots on?' (with the privacy warning)",
              len(prompts_other_than_chat(s)) == 3 and all(p == main.SCREENSHOT_ENABLE_QUESTION for p in prompts_other_than_chat(s)), s.prompts)
        check("each refusal says screenshots are off (shown and spoken)", s.out.count(main.SCREENSHOT_OFF_DECLINED) == 3
              and s.spoken.count(main.SCREENSHOT_OFF_DECLINED) == 3, s.spoken)
        check("each refused request is logged DENIED (auditable), no GRANT", shot_rows(d) == [("DENIED", "DENIED", None)] * 3, shot_rows(d))
        check("/screenshot status says off", "Screenshots are off. Type /screenshot on to turn them on." in s.out)
        check("Gemini never asked", s.brain.reply_calls == [])
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["take a screenshot", "yes"])
        check("one 'yes' (the click) switches on AND takes the screenshot at once", enabled_on_disk(d) and CAPTURES == [1]
              and len(shots_in(d)) == 1 and "Screenshot saved." in s.spoken, (s.spoken, shot_rows(d)))
        check("...audited: GRANT PENDING -> SUCCESS, then the capture TRUSTED PENDING -> SUCCESS", shot_rows(d) == [
            ("PERMISSION", "PENDING", "GRANT"), ("PERMISSION", "SUCCESS", "GRANT"), ("TRUSTED", "PENDING", None),
            ("TRUSTED", "SUCCESS", None)], shot_rows(d))
        s2 = run_session(d, ["screenshot lo"])
        check("...after that (also after a restart) no question any more", CAPTURES == [1] and prompts_other_than_chat(s2) == [])
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/screenshot", "YES"])
        check("'YES' in capitals also counts", enabled_on_disk(d) and CAPTURES == [1])
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/screenshot", "yes"], patches=[mock.patch.object(real_action_log.ActionLog, "begin_permission_change", return_value=(False, "x", None))])
        check("the GRANT cannot be logged -> stays off and nothing is captured (fails closed)",
              not enabled_on_disk(d) and CAPTURES == [] and "could not be recorded" in s.out, s.out)


def test_enable_flow():
    section("B. /screenshot on asks the same one-click question, then it persists")
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/screenshot on", "no"])
        check("'no' at the confirmation: stays off, no GRANT logged", not enabled_on_disk(d) and "stay off" in s.out and shot_rows(d) == [])
        check("the confirmation explains the privacy point and is a yes/no question (no typed YES any more)",
              any("passwords" in p and "never sent to Gemini" in p and p.endswith("(yes/no): ") and "Type YES" not in p
                  for p in s.prompts), s.prompts)
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/screenshot on", "maybe"])
        check("unclear answer: stays off", not enabled_on_disk(d))
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/screenshot on", "YES", "/screenshot status"])
        check("typed YES: switched on and saved", enabled_on_disk(d) and "Screenshots are on." in s.out, s.out)
        check("GRANT logged as PENDING then SUCCESS", shot_rows(d) == [("PERMISSION", "PENDING", "GRANT"), ("PERMISSION", "SUCCESS", "GRANT")], shot_rows(d))
        check("status says on", "Screenshots are on. Type /screenshot off" in s.out)
        s2 = run_session(d, ["/screenshot"])
        check("after a restart: /screenshot captures at once, no question", CAPTURES == [1] and prompts_other_than_chat(s2) == [] and len(shots_in(d)) == 1)
        check("'Screenshot saved.' shown and spoken; the file name is shown on screen only",
              "SAMMI: Screenshot saved." in s2.out and s2.spoken == ["Screenshot saved."] and "[screenshot] Saved as SAMMI_test_1.png" in s2.out, (s2.out, s2.spoken))
        check("capture logged TRUSTED PENDING then SUCCESS with one intent id",
              shot_rows(d)[-2:] == [("TRUSTED", "PENDING", None), ("TRUSTED", "SUCCESS", None)]
              and rows(d)[-1]["intent_id"] == rows(d)[-2]["intent_id"], shot_rows(d))
        s3 = run_session(d, ["take a screenshot", "screenshot lo", "/SCREENSHOT."])
        check("every trigger captures without asking", CAPTURES == [1, 1, 1] and prompts_other_than_chat(s3) == [] and len(shots_in(d)) == 4)
        check("/screenshot on when already on: says so, no second GRANT",
              "already on" in run_session(d, ["/screenshot on"]).out and [r for r in shot_rows(d) if r[2] == "GRANT"] == [("PERMISSION", "PENDING", "GRANT"), ("PERMISSION", "SUCCESS", "GRANT")])
        log_text = (Path(d) / "sammi_action_log.json").read_text(encoding="utf-8")
        check("the action log never holds a screenshot file name or folder",
              "SAMMI_test" not in log_text and Path(d).name not in log_text and "Pictures" not in log_text and ".png" not in log_text)
        check("Gemini never asked", s2.brain.reply_calls == [] and s3.brain.reply_calls == [])


def test_disable_flow():
    section("C. switching off: immediate, persisted, audited")
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/screenshot on", "yes"])
        s = run_session(d, ["/screenshot off", "/screenshot", "/screenshot status"])
        check("off takes effect at once: the next /screenshot in the same session is refused", CAPTURES == [] and "Screenshots are off." in s.out, s.out)
        check("REVOKE logged PENDING then SUCCESS, then the refused capture DENIED",
              shot_rows(d)[-3:] == [("PERMISSION", "PENDING", "REVOKE"), ("PERMISSION", "SUCCESS", "REVOKE"), ("DENIED", "DENIED", None)], shot_rows(d))
        check("off is saved", not enabled_on_disk(d))
        s2 = run_session(d, ["/screenshot"])
        check("after a restart still off; no file created", CAPTURES == [] and shots_in(d) == [])
        check("/screenshot off when already off: says so, no audit entry", "already off" in run_session(d, ["/screenshot off"]).out
              and [r for r in shot_rows(d) if r[2] == "REVOKE"] == [("PERMISSION", "PENDING", "REVOKE"), ("PERMISSION", "SUCCESS", "REVOKE")])
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/screenshot on", "yes"])
        s = run_session(d, ["/screenshot off", "/screenshot"], patches=[mock.patch.object(real_permissions.PermissionStore, "_save", side_effect=OSError("disk full"))])
        check("off but saving fails: off for this session at once (next request refused)", CAPTURES == [], s.out)
        check("...clear warning that it may not be remembered after a restart",
              "may not be remembered after a restart" in s.out and "type /screenshot off again" in s.out and "[permissions] Warning" in s.out, s.out)
        check("...REVOKE logged as FAILED (not saved)", ("PERMISSION", "FAILED", "REVOKE") in shot_rows(d), shot_rows(d))
        s2 = run_session(d, ["/screenshot"])
        check("...accepted limitation: after a restart the old 'on' is back", CAPTURES == [1])
        run_session(d, ["/screenshot off"])
        check("...and /screenshot off again then sticks", not enabled_on_disk(d))
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/screenshot on", "yes"])
        s = run_session(d, ["/screenshot off", "/screenshot"], patches=[mock.patch.object(real_action_log.ActionLog, "begin_permission_change", return_value=(False, "x", None))])
        check("off when the audit cannot be written: still switched off (fail-open for revocations), with a warning",
              CAPTURES == [] and not enabled_on_disk(d) and "not recorded" in s.out, s.out)
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/screenshot on", "yes"])
        s = run_session(d, ["/trusted", "/untrust 1", "/screenshot"])
        check("/trusted lists it and /untrust 1 switches it off", f"1. {SHOT}" in s.out and CAPTURES == [] and not enabled_on_disk(d), s.out)
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/screenshot on", "yes"])
        s = run_session(d, ["/permission-reset", "yes", "/screenshot"])
        check("/permission-reset switches it off too", CAPTURES == [] and not enabled_on_disk(d))


def test_enable_failures():
    section("D. switching on fails closed")
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/screenshot on", "yes", "/screenshot"], patches=[mock.patch.object(real_action_log.ActionLog, "begin_permission_change", return_value=(False, "x", None))])
        check("GRANT audit cannot be written: stays off, nothing captured", not enabled_on_disk(d) and CAPTURES == [] and "could not be recorded" in s.out, s.out)
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/screenshot on", "yes", "/screenshot"], patches=[mock.patch.object(real_permissions.PermissionStore, "_save", side_effect=OSError("disk full"))])
        check("permission cannot be saved: stays off, GRANT logged FAILED, nothing captured",
              not enabled_on_disk(d) and CAPTURES == [] and ("PERMISSION", "FAILED", "GRANT") in shot_rows(d) and "still off" in s.out, s.out)
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "sammi_permissions.json").write_text("{ broken", encoding="utf-8")
        s = run_session(d, ["/screenshot"])
        check("corrupt permissions file: off (fails closed), warning shown", CAPTURES == [] and "[permissions]" in s.out and "Screenshots are off" in s.out, s.out)
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "sammi_permissions.json").write_text(json.dumps({"version": 1, "trusted_actions": [
            {"action_id": SHOT, "approved_at": "x", "source": "user", "target": "c:\\program files\\evil.exe"}]}), encoding="utf-8")
        s = run_session(d, ["/screenshot"])
        check("hand-edited invalid grant (with a target): ignored, off", CAPTURES == [])


def test_capture_outcomes():
    section("E. capture outcomes and logging")
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/screenshot on", "yes"])
        s = run_session(d, ["/screenshot"], capture_result="fail")
        check("capture/save failure: fixed message, logged FAILED, no file", "SAMMI: I couldn't take the screenshot." in s.out
              and shot_rows(d)[-2:] == [("TRUSTED", "PENDING", None), ("TRUSTED", "FAILED", None)] and shots_in(d) == [], shot_rows(d))
        s = run_session(d, ["/screenshot"], patches=[mock.patch.object(real_action_log.ActionLog, "begin_trusted", return_value=(False, "disk", None))])
        check("capture intent cannot be logged: nothing is captured", CAPTURES == [] and "trusted action was not run" in s.out, s.out)
    with tempfile.TemporaryDirectory() as d:
        s = run_session(d, ["/screenshot please", "/screenshot 5", "screenshot of a website", "how do screenshots work?"])
        check("'/screenshot <other>' gives the help line locally", s.out.count(main.SCREENSHOT_HELP) == 2, s.out)
        check("ordinary sentences about screenshots go to Gemini, nothing captured or logged",
              s.brain.reply_calls == ["screenshot of a website", "how do screenshots work?"] and CAPTURES == [] and shot_rows(d) == [])


def test_voice_paths():
    section("F. /mic voice input cannot switch screenshots on")
    global VOICE_TEXT
    try:
        with tempfile.TemporaryDirectory() as d:
            VOICE_TEXT = "/screenshot on"
            s = run_session(d, ["/mic", "no"])
            check("voice '/screenshot on' still needs the confirmation (click / typed); typed 'no' keeps it off",
                  not enabled_on_disk(d) and s.brain.transcribe_calls == 1 and main.SCREENSHOT_ENABLE_QUESTION in s.prompts)
            VOICE_TEXT = "take a screenshot"
            s = run_session(d, ["/mic"])
            check("voice 'take a screenshot' while off: asks; no answer -> refused, nothing captured",
                  CAPTURES == [] and "Screenshots are off" in s.out and main.SCREENSHOT_ENABLE_QUESTION in s.prompts)
            run_session(d, ["/screenshot on", "yes"])
            s = run_session(d, ["/mic"])
            check("voice 'take a screenshot' while on: captured (no confirmation by design), logged",
                  CAPTURES == [1] and shot_rows(d)[-1] == ("TRUSTED", "SUCCESS", None) and s.brain.reply_calls == [])
            VOICE_TEXT = "/screenshot off"
            run_session(d, ["/mic"])
            check("voice '/screenshot off' works (reducing permission)", not enabled_on_disk(d))
    finally:
        VOICE_TEXT = ""


def test_m4_unchanged():
    section("G. existing M4 sensitive behaviour unchanged")
    with tempfile.TemporaryDirectory() as d:
        run_session(d, ["/screenshot on", "yes"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json")
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran = []
        with mock.patch("builtins.input", side_effect=["yes", "yes"]), contextlib.redirect_stdout(io.StringIO()):
            r1 = main.execute_with_permission({"action_id": "sim_delete:demo", "label": "demo", "run": lambda: (ran.append(1) or True, "ok")}, store, log, FakeBrain())
            r2 = main.execute_with_permission({"action_id": "sim_delete:demo", "label": "demo", "run": lambda: (ran.append(1) or True, "ok")}, store, log, FakeBrain())
        sens = [r for r in log.entries() if r["action_id"] == "sim_delete:demo"]
        check("with screenshots on, a SENSITIVE action still asks every time and logs its own invocation",
              r1[0] == r2[0] == "success" and ran == [1, 1] and [x["result"] for x in sens] == ["PENDING", "SUCCESS", "PENDING", "SUCCESS"], sens)
        with mock.patch("builtins.input", side_effect=["no"]), contextlib.redirect_stdout(io.StringIO()):
            r3 = main.execute_with_permission({"action_id": "sim_delete:demo", "label": "demo", "run": lambda: (ran.append(1) or True, "ok")}, store, log, FakeBrain())
        check("...and 'no' still stops it", r3[0] == "denied" and ran == [1, 1])


def test_real_module_end_to_end():
    section("H. real screen_capture module with a fake capture and a temporary home folder")
    with tempfile.TemporaryDirectory() as d:
        home = Path(d) / "home"
        (home / "Pictures").mkdir(parents=True)
        bgra = bytes([10, 20, 30, 0]) * 6
        out = io.StringIO()
        with mock.patch.object(screen_capture, "_windows_capture", lambda: (3, 2, bgra)), \
                mock.patch.object(screen_capture.Path, "home", classmethod(lambda cls: home)), \
                mock.patch.dict(os.environ, {"OneDrive": "", "OneDriveConsumer": "", "OneDriveCommercial": ""}), \
                contextlib.redirect_stdout(out):
            ok, message = main._screenshot_action()
        files = list((home / "Pictures" / "SAMMI Screenshots").glob("SAMMI_*.png"))
        check("main's capture callback with the real module saves one valid PNG in <home>\\Pictures\\SAMMI Screenshots",
              ok and message == "Screenshot saved." and len(files) == 1 and screen_capture.looks_like_png(files[0].read_bytes()[:33], 3, 2))
        check("the file name is printed on screen", f"[screenshot] Saved as {files[0].name}" in out.getvalue())


def main_tests():
    for t in (test_default_off, test_enable_flow, test_disable_flow, test_enable_failures, test_capture_outcomes,
              test_voice_paths, test_m4_unchanged, test_real_module_end_to_end):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME MAIN/SCREENSHOT TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} main/screenshot integration tests passed.")


if __name__ == "__main__":
    main_tests()
