"""Focused integration tests for Milestone 4, Step 4 permission routing.

No Gemini, microphone, Start Menu, or real app launches are used. Tool actions and
voice transcripts are fake; all persistent state stays in temporary directories.
Run: python test_main_permissions.py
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


ROOTS = (r"C:\Program Files", r"C:\Program Files (x86)")
SPOTIFY = r"C:\Program Files\Spotify\Spotify.exe"
MOVED_SPOTIFY = r"C:\Program Files\NewSpotify\Spotify.exe"
RUNS = []
VOICE_TEXT = ""
VOSK_TEXT = ""
VOSK_CALLS = []
LOOKUP_STATUS = "ok"
LOOKUP_TARGET = SPOTIFY
BRAIN_INSTANCES = []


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
        return "yes"  # Must never be consulted as an approval.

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


def fake_listen(brain):
    return brain.transcribe(b"fake wav")


fake_mic.listen = fake_listen

fake_vosk_confirmation = types.ModuleType("vosk_confirmation")


def fake_vosk_listen():
    VOSK_CALLS.append("local")
    return VOSK_TEXT


fake_vosk_confirmation.listen_for_confirmation = fake_vosk_listen

fake_tools = types.ModuleType("tools")


def match_action(text):
    value = text.strip().lower()
    if value == "open chrome":
        return {"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"}
    if value == "open google":
        return {"kind": "site", "key": "google", "label": "Google", "url": "https://google.com"}
    return None


def extract_app_name(text):
    return "spotify" if text.strip().lower() == "open spotify" else None


def find_installed_app(_query):
    return types.SimpleNamespace(
        status=LOOKUP_STATUS,
        action_id="open_installed_app:spotify",
        label="Spotify",
        target=LOOKUP_TARGET if LOOKUP_STATUS == "ok" else None,
        reason="The installed app was refused by the fake lookup.",
    )


def run_action(action):
    RUNS.append(("legacy", action["key"]))
    return True, f"Opened {action['label']}."


def open_installed_app(target, label):
    RUNS.append(("installed", target))
    return True, f"Opened {label}."


fake_tools.match_action = match_action
fake_tools.extract_app_name = extract_app_name
fake_tools.find_installed_app = find_installed_app
fake_tools.run_action = run_action
fake_tools.open_installed_app = open_installed_app

sys.modules["brain"] = fake_brain
sys.modules["mic"] = fake_mic
sys.modules["vosk_confirmation"] = fake_vosk_confirmation
sys.modules["tools"] = fake_tools

import main  # noqa: E402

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


def run_session(folder, lines, lookup_status="ok", lookup_target=SPOTIFY):
    global RUNS, LOOKUP_STATUS, LOOKUP_TARGET, VOSK_CALLS
    RUNS = []
    VOSK_CALLS = []
    LOOKUP_STATUS, LOOKUP_TARGET = lookup_status, lookup_target
    typed = iter(list(lines) + ["exit"])
    prompts, output = [], io.StringIO()

    def input_line(prompt=""):
        prompts.append(prompt)
        return next(typed)

    main.voice_on = False
    main.fast_ok = True
    env = {"SAMMI_VOICE": "", "SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1"}
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(settings, "DEFAULT_PATH", Path(folder) / "sammi_settings.json"))
        stack.enter_context(mock.patch.object(memory, "DEFAULT_PATH", Path(folder) / "sammi_memory.json"))
        stack.enter_context(mock.patch.object(real_permissions := main.permissions, "DEFAULT_PATH", Path(folder) / "sammi_permissions.json"))
        stack.enter_context(mock.patch.object(real_action_log, "DEFAULT_PATH", Path(folder) / "sammi_action_log.json"))
        stack.enter_context(mock.patch.object(real_permissions, "default_app_roots", lambda: ROOTS))
        stack.enter_context(mock.patch.dict(os.environ, env))
        stack.enter_context(mock.patch("builtins.input", side_effect=input_line))
        stack.enter_context(contextlib.redirect_stdout(output))
        main.main()
    return output.getvalue(), prompts, list(RUNS)


def fake_action(action_id="sim_delete:demo", run=None):
    return {"action_id": action_id, "label": "the harmless simulated action", "run": run or (lambda: (True, "Simulated."))}


def test_trusted_and_installed_routes():
    print("\n== A. legacy trusted app and installed app routing")
    with tempfile.TemporaryDirectory() as d:
        out, prompts, runs = run_session(d, ["open chrome"])
        check("trusted Chrome launches through the existing tool", runs == [("legacy", "chrome")], runs)
        check("trusted Chrome is not prompted", not any("Allow" in p for p in prompts), prompts)
        check("trusted action is logged", real_action_log.ActionLog(Path(d) / "sammi_action_log.json").entries()[0]["action_id"] == "open_app:chrome")

    with tempfile.TemporaryDirectory() as d:
        _out, prompts, runs = run_session(d, ["open google"])
        check("trusted website still opens through the existing tool", runs == [("legacy", "google")], runs)
        check("trusted website is not prompted", not any("Allow" in p for p in prompts), prompts)

    with tempfile.TemporaryDirectory() as d:
        out, prompts, runs = run_session(d, ["open spotify", "/trust"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        check("new installed app is asked and launched only after /trust", runs == [("installed", SPOTIFY)], runs)
        check("the new app approval is saved against its exact target", store.user_trusted_map() == {"open_installed_app:spotify": SPOTIFY.lower()})
        check("the app name is shown in the prompt", any("Spotify" in p for p in prompts), prompts)

        out2, prompts2, runs2 = run_session(d, ["open spotify"])
        check("saved app target runs without asking after restart", runs2 == [("installed", SPOTIFY)] and not any("Allow" in p for p in prompts2), prompts2)

        LOOKUP_TARGET = MOVED_SPOTIFY
        out3, prompts3, runs3 = run_session(d, ["open spotify", "cancel"], lookup_target=MOVED_SPOTIFY)
        check("changed target requires a new approval", runs3 == [] and any("Allow" in p for p in prompts3), prompts3)

    with tempfile.TemporaryDirectory() as d:
        out, prompts, runs = run_session(d, ["open spotify"], lookup_status="refused")
        rows = real_action_log.ActionLog(Path(d) / "sammi_action_log.json").entries()
        check("unsafe installed app is denied through the permission gate", runs == [] and rows[-1]["level"] == "DENIED" and rows[-1]["result"] == "DENIED", (runs, rows))
        check("unsafe app is never prompted", not any("Allow" in p for p in prompts), prompts)


def test_commands_and_cancel():
    print("\n== B. permission commands and cancellation")
    with tempfile.TemporaryDirectory() as d:
        out, _prompts, runs = run_session(d, ["/permissions", "/trusted", "/trust", "/untrust 1", "/permission-reset", "no"])
        check("permission commands are handled locally", "Permission rules:" in out and "Developer trusted actions:" in out and "Use /trust" in out, out)
        check("invalid untrust and reset cancellation are harmless", "There is no approval number 1" in out and "kept your saved approvals" in out)
        check("management commands do not call Gemini or run tools", runs == [])

    with tempfile.TemporaryDirectory() as d:
        out, prompts, runs = run_session(d, ["open spotify", "cancel"])
        check("cancel stops a pending new-app action", runs == [] and "cancelled" in out.lower(), (out, prompts))
        check("cancel is shown as a permission response", any("cancel" in p.lower() for p in prompts))

    with tempfile.TemporaryDirectory() as d:
        out, _prompts, runs = run_session(d, ["open spotify", "/trust", "/permission-reset", "yes", "/trusted"])
        check("permission reset removes only the user's approval", runs == [("installed", SPOTIFY)] and "(none)" in out, out)

    with tempfile.TemporaryDirectory() as d:
        out, _prompts, runs = run_session(d, ["open spotify", "/trust", "/trusted", "/untrust 1", "/trusted"])
        check("/trusted lists saved apps and /untrust removes the selected approval", runs == [("installed", SPOTIFY)]
              and "1. open_installed_app:spotify" in out and out.count("(none)") == 1, out)


def test_sensitive_typed_and_voice():
    print("\n== C. fresh typed and voice confirmation for SENSITIVE actions")
    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        brain = FakeBrain()
        ran = []
        with mock.patch("builtins.input", return_value="yes"):
            first = main.execute_with_permission(fake_action(run=lambda: (ran.append("typed") or True, "Done.")), store, log, brain)
        global VOSK_TEXT
        VOSK_TEXT = "yes"
        with mock.patch("builtins.input", return_value="/mic"):
            second = main.execute_with_permission(fake_action(run=lambda: (ran.append("voice") or True, "Done.")), store, log, brain)
        rows = log.entries()
        check("typed approval runs the fake action", first[0] == "success" and "typed" in ran, first)
        check("a separate voice yes runs the fake action", second[0] == "success" and "voice" in ran, second)
        check("each sensitive run has its own write-ahead intent and outcome", [e["result"] for e in rows] == ["PENDING", "SUCCESS", "PENDING", "SUCCESS"], rows)
        check("sensitive approval is never remembered", store.user_entries() == [])
        check("Gemini conversation replies were never consulted", brain.reply_calls == [])
        check("voice approval used local Vosk, not Gemini transcription", brain.transcribe_calls == 0 and VOSK_CALLS == ["local"], (brain.transcribe_calls, VOSK_CALLS))


def test_unclear_voice_and_fail_closed():
    print("\n== D. unclear voice and sensitive log failure fail closed")
    global VOSK_TEXT, VOICE_TEXT
    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        brain = FakeBrain()
        ran = []
        VOSK_TEXT = "I think yes, do it"
        with mock.patch("builtins.input", return_value="/mic"):
            status, _message = main.execute_with_permission(fake_action(run=lambda: (ran.append(1) or True, "Done.")), store, log, brain)
        check("extra or uncertain voice words are not approval", status == "cancelled" and ran == [], (status, ran))
        check("unclear voice result is logged without an intent", [e["result"] for e in log.entries()] == ["CANCELLED"])
        with mock.patch("builtins.input", return_value="/mic"), mock.patch.object(main.vosk_confirmation, "listen_for_confirmation", side_effect=RuntimeError("recognizer failure")):
            status, _message = main.execute_with_permission(fake_action(run=lambda: (ran.append(2) or True, "Done.")), store, log, brain)
        check("unexpected transcription failure cancels and never approves", status == "cancelled" and ran == [], (status, ran))

    for transcript in ("no", "", "maybe", "open chrome", "yeah", "yes please"):
        with tempfile.TemporaryDirectory() as d:
            store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
            log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
            ran = []
            VOSK_TEXT = transcript
            with mock.patch("builtins.input", return_value="/mic"):
                status, _message = main.execute_with_permission(
                    fake_action(run=lambda: (ran.append(1) or True, "Done.")), store, log, FakeBrain()
                )
            check(f"Vosk transcript {transcript!r} never approves", status != "success" and ran == [], (status, ran))

    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran = []
        VOICE_TEXT = "yes"  # a Gemini transcription would say yes
        VOSK_TEXT = ""
        brain = FakeBrain()
        with mock.patch("builtins.input", return_value="/mic"):
            status, _message = main.execute_with_permission(
                fake_action(run=lambda: (ran.append(1) or True, "Done.")), store, log, brain
            )
        check("a Gemini transcript of yes cannot authorize sensitive voice approval",
              status == "cancelled" and ran == [] and brain.transcribe_calls == 0, (status, ran, brain.transcribe_calls))

    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran = []
        with mock.patch("builtins.input", return_value="yeah"):
            status, _message = main.execute_with_permission(
                fake_action(run=lambda: (ran.append(1) or True, "Done.")), store, log, FakeBrain()
            )
        check("sensitive typed approval accepts exact yes only", status == "cancelled" and ran == [], (status, ran))

    with tempfile.TemporaryDirectory() as d:
        VOICE_TEXT = "hello from Gemini"
        out, _prompts, _runs = run_session(d, ["/mic"])
        brain = BRAIN_INSTANCES[-1]
        # (label corrected 2026-11-15: this fake mic.listen happens to read its text via FakeBrain.transcribe; the REAL
        #  mic.listen is local Vosk and never calls brain.transcribe -- see test_mic_local.py)
        check("ordinary /mic goes through mic.listen (test fake) and its text reaches the chat",
              brain.transcribe_calls == 1 and "hello from Gemini" in out)
        check("ordinary /mic never invokes the sensitive Vosk path", VOSK_CALLS == [])

    with tempfile.TemporaryDirectory() as d:
        VOICE_TEXT = "haan"
        _out, _prompts, runs = run_session(d, ["open spotify", "/mic"])
        check("non-sensitive new-app voice approvals retain existing short yes variants",
              runs == [("installed", SPOTIFY)] and VOSK_CALLS == [])

    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran = []
        with mock.patch("builtins.input", return_value="yes"), mock.patch.object(log, "begin_sensitive", return_value=(False, "disk unavailable", None)):
            status, _message = main.execute_with_permission(fake_action(run=lambda: (ran.append(1) or True, "Done.")), store, log, FakeBrain())
        check("sensitive action stops when intent logging fails", status == "denied" and ran == [], (status, ran))

    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran = []
        output = io.StringIO()
        with mock.patch("builtins.input", return_value="yes"), mock.patch.object(
            log, "record", return_value=(False, "disk unavailable after action")
        ), contextlib.redirect_stdout(output):
            status, _message = main.execute_with_permission(fake_action(run=lambda: (ran.append(1) or True, "Done.")), store, log, FakeBrain())
        rows = log.entries()
        check("action runs once after a durable intent even if final logging later fails", status == "success" and ran == [1], (status, ran))
        check("failed outcome write leaves the approved pending intent", [e["result"] for e in rows] == ["PENDING"], rows)
        check("outcome logging failure is reported", "[action log]" in output.getvalue(), output.getvalue())


def test_interruption_and_startup_recovery():
    print("\n== E2. interrupted sensitive actions remain unresolved and are never retried")
    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran, output = [], io.StringIO()

        def interrupted_action():
            ran.append("started")
            raise KeyboardInterrupt()

        with mock.patch("builtins.input", return_value="yes"), contextlib.redirect_stdout(output):
            status, message = main.execute_with_permission(fake_action(run=interrupted_action), store, log, FakeBrain())
        rows = log.entries()
        restarted = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        check("KeyboardInterrupt returns an explicit interrupted status", status == "interrupted" and "unknown" in message.lower(), (status, message))
        check("interruption preserves only its PENDING invocation", len(rows) == 1 and rows[0]["result"] == "PENDING" and rows[0]["invocation_id"])
        check("interrupted action is never retried automatically", ran == ["started"])
        check("restart reports the interrupted action unresolved", len(restarted.unresolved_pending()) == 1)
        check("interruption warning says no automatic retry", "will not be retried automatically" in output.getvalue(), output.getvalue())

    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sammi_action_log.json"
        log = real_action_log.ActionLog(path)
        ok, _, _ = log.begin_sensitive("sim_delete:startup_demo")
        out, _prompts, runs = run_session(d, [])
        check("startup clearly warns about unresolved PENDING with action and time",
              ok and "unresolved PENDING" in out and "will not retry" in out
              and "sim_delete:startup_demo" in out and "2026-" in out, out)
        check("startup recovery never dispatches the interrupted action", runs == [])


def test_normal_log_failure_and_unknown_denial():
    print("\n== E. TRUSTED write-ahead logging fails closed")
    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran, output = [], io.StringIO()
        with mock.patch.object(log, "_save", side_effect=OSError("disk unavailable")), contextlib.redirect_stdout(output):
            result = main.execute_with_permission(
                {"action_id": "open_app:chrome", "label": "Chrome", "run": lambda: (ran.append(1) or True, "Opened.")},
                store, log, FakeBrain(),
            )
        check("trusted action is blocked when its intent write fails", result[0] == "denied" and ran == [], result)
        check("trusted intent failure is visible", "[action log]" in output.getvalue(), output.getvalue())

    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        observed = []

        def inspect_before_run():
            rows = log.entries()
            observed.extend((row["result"], row.get("intent_id")) for row in rows)
            return True, "Opened."

        result = main.execute_with_permission(
            {"action_id": "open_app:chrome", "label": "Chrome", "run": inspect_before_run},
            store, log, FakeBrain(),
        )
        rows = log.entries()
        check("trusted callback starts only after durable PENDING intent", observed and observed[0][0] == "PENDING", observed)
        check("trusted terminal result is bound to the exact intent", result[0] == "success" and len(rows) == 2
              and rows[0]["intent_id"] == rows[1]["intent_id"] and [r["result"] for r in rows] == ["PENDING", "SUCCESS"], rows)

    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran, output = [], io.StringIO()
        with mock.patch.object(log, "record", return_value=(False, "disk unavailable after action")), contextlib.redirect_stdout(output):
            result = main.execute_with_permission(
                {"action_id": "open_app:chrome", "label": "Chrome", "run": lambda: (ran.append(1) or True, "Opened.")},
                store, log, FakeBrain(),
            )
        rows = log.entries()
        check("outcome write failure does not repeat trusted callback", result[0] == "success" and ran == [1], (result, ran))
        check("failed terminal write retains unresolved trusted intent", len(rows) == 1 and rows[0]["result"] == "PENDING"
              and len(log.unresolved_intents()) == 1, rows)
        check("failed terminal write is reported", "[action log]" in output.getvalue(), output.getvalue())
        startup, _prompts, startup_runs = run_session(d, [])
        check("startup warns about the unresolved trusted action without retrying it",
              "open_app:chrome" in startup and "unresolved PENDING" in startup and startup_runs == [], startup)

    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran = []
        with mock.patch("builtins.input", return_value="yes"), mock.patch.object(
            log, "record", return_value=(False, "disk unavailable after action")
        ):
            result = main.execute_with_permission(
                {"action_id": "open_installed_app:spotify", "target": SPOTIFY, "label": "Spotify",
                 "run": lambda: (ran.append(1) or True, "Opened.")},
                store, log, FakeBrain(),
            )
        check("NEW_ACTION confirmation behavior is unchanged by TRUSTED-only fail-closed policy",
              result[0] == "success" and ran == [1], (result, ran))

    with tempfile.TemporaryDirectory() as d:
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ran = []
        status, _message = main.execute_with_permission(fake_action("unknown_kind:thing", lambda: (ran.append(1) or True, "bad")), store, log, FakeBrain())
        check("unknown action is denied without invoking its callback", status == "denied" and ran == [], (status, ran))


def _seed_spotify_approval(folder):
    store = real_permissions.PermissionStore(Path(folder) / "sammi_permissions.json", allowed_roots=ROOTS)
    return store.approve("open_installed_app:spotify", SPOTIFY)


def _permission_events(folder):
    log = real_action_log.ActionLog(Path(folder) / "sammi_action_log.json")
    return [e for e in log.entries() if e["level"] == "PERMISSION"], log


def test_permission_change_auditing():
    print("\n== F. permission management has invocation-bound audit events")
    global VOICE_TEXT

    with tempfile.TemporaryDirectory() as d:
        out, _prompts, runs = run_session(d, ["open spotify", "/trust"])
        events, log = _permission_events(d)
        check("typed /trust writes GRANT PENDING then SUCCESS and launches once",
              runs == [("installed", SPOTIFY)] and [(e["event_type"], e["result"]) for e in events]
              == [("GRANT", "PENDING"), ("GRANT", "SUCCESS")]
              and events[0]["invocation_id"] == events[1]["invocation_id"], (runs, events))
        text = Path(d, "sammi_action_log.json").read_text(encoding="utf-8")
        check("permission audit contains action IDs but no raw executable paths", "open_installed_app:spotify" in text and "Spotify.exe" not in text)

    with tempfile.TemporaryDirectory() as d:
        with mock.patch.object(real_action_log.ActionLog, "begin_permission_change", return_value=(False, "private path", None)):
            out, _prompts, runs = run_session(d, ["open spotify", "/trust"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        check("GRANT intent-log failure blocks grant and action", store.user_entries() == [] and runs == []
              and "blocked" in out.lower(), (store.user_entries(), runs, out))

    with tempfile.TemporaryDirectory() as d:
        with mock.patch.object(real_permissions.PermissionStore, "approve", return_value=(False, "disk failed C:\\Users\\private\\hunter2")):
            out, _prompts, runs = run_session(d, ["open spotify", "/trust"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, _log = _permission_events(d)
        all_entries = real_action_log.ActionLog(Path(d) / "sammi_action_log.json").entries()
        text = Path(d, "sammi_action_log.json").read_text(encoding="utf-8")
        check("failed GRANT store save records FAILED but grants and launches nothing",
              store.user_entries() == [] and runs == [] and [(e["result"]) for e in events] == ["PENDING", "FAILED"]
              and "hunter2" not in text and "C:\\Users\\private" not in text
              and "hunter2" not in out and "C:\\Users\\private" not in out, (events, text, out))
        check("failed grant does not emit contradictory NEW_ACTION DENIED with granted=true",
              not any(e["level"] == "NEW_ACTION" and e["result"] == "DENIED"
                      and e["approval_granted"] is True for e in all_entries), all_entries)

    with tempfile.TemporaryDirectory() as d:
        with mock.patch.object(real_action_log.ActionLog, "finish_permission_change", return_value=(False, "disk unavailable")):
            out, _prompts, runs = run_session(d, ["open spotify", "/trust"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, log = _permission_events(d)
        check("failed GRANT outcome keeps unresolved intent and blocks app launch",
              store.user_trusted_map().get("open_installed_app:spotify") == SPOTIFY.lower() and runs == []
              and [e["result"] for e in events] == ["PENDING"] and len(log.unresolved_intents()) == 1
              and "could not be logged" in out.lower(), (events, runs, out))

    with tempfile.TemporaryDirectory() as d:
        VOICE_TEXT = "/trust"
        out, _prompts, runs = run_session(d, ["open spotify", "/mic"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, _log = _permission_events(d)
        check("voice-originated /trust cannot authorize a grant", store.user_entries() == [] and runs == [] and events == [], (runs, events, out))

    # Final security remediation 2026-11-15 (R-23): until then a spoken /untrust removed the approval with NO question
    # (this check asserted that). Now a spoken /untrust needs a fresh typed YES.
    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        VOICE_TEXT = "/untrust 1"
        out, prompts, runs = run_session(d, ["/mic", "no"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, log = _permission_events(d)
        check("voice-originated /untrust WITHOUT a typed YES changes nothing and writes no audit row",
              len(store.user_entries()) == 1 and events == [] and any("type YES" in p for p in prompts)
              and main.VOICE_CHANGE_CANCELLED in out, (events, prompts, out))

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        VOICE_TEXT = "/untrust 1"
        out, _prompts, runs = run_session(d, ["/mic", "YES"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, log = _permission_events(d)
        check("voice-originated /untrust + typed YES removes only the selected approval and audits REVOKE",
              store.user_entries() == [] and runs == [] and [(e["event_type"], e["result"]) for e in events]
              == [("REVOKE", "PENDING"), ("REVOKE", "SUCCESS")] and not log.unresolved_intents(), (events, out))

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        VOICE_TEXT = "/permission-reset"
        out, _prompts, _runs = run_session(d, ["/mic", "YES"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, _log = _permission_events(d)
        check("voice-originated RESET command still requires a separate typed YES",
              store.user_entries() == [] and [(e["event_type"], e["result"]) for e in events]
              == [("RESET", "PENDING"), ("RESET", "SUCCESS")], (events, out))

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        with mock.patch.object(real_action_log.ActionLog, "begin_permission_change", return_value=(False, "ignored", None)):
            out, _prompts, _runs = run_session(d, ["/untrust 1"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        check("REVOKE proceeds after audit-intent failure with fixed undocumented warning",
              store.user_entries() == [] and "not documented" in out.lower(), out)

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        with mock.patch.object(real_action_log.ActionLog, "finish_permission_change", return_value=(False, "ignored")):
            out, _prompts, _runs = run_session(d, ["/untrust 1"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, log = _permission_events(d)
        check("failed REVOKE terminal log leaves unresolved intent but removal stands",
              store.user_entries() == [] and [e["result"] for e in events] == ["PENDING"]
              and len(log.unresolved_intents()) == 1 and "unresolved" in out.lower(), (events, out))

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        out, _prompts, _runs = run_session(d, ["/permission-reset", "YES"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, _log = _permission_events(d)
        check("typed exact YES resets and audits RESET", store.user_entries() == []
              and [(e["event_type"], e["result"]) for e in events] == [("RESET", "PENDING"), ("RESET", "SUCCESS")], (events, out))

    for answer in ("y", "haan", "yes please"):
        with tempfile.TemporaryDirectory() as d:
            _seed_spotify_approval(d)
            out, _prompts, _runs = run_session(d, ["/permission-reset", answer])
            store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
            events, _log = _permission_events(d)
            check(f"reset rejects non-exact typed confirmation {answer!r}", len(store.user_entries()) == 1 and events == [], (events, out))

    with tempfile.TemporaryDirectory() as d:
        out, _prompts, _runs = run_session(d, ["/permission-reset", "YES"])
        events, _log = _permission_events(d)
        check("reset with no saved approvals never claims a successful change",
              len(events) == 2 and [e["result"] for e in events] == ["PENDING", "FAILED"], events)

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        with mock.patch.object(real_action_log.ActionLog, "begin_permission_change", return_value=(False, "ignored", None)):
            out, _prompts, _runs = run_session(d, ["/permission-reset", "YES"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        check("RESET proceeds after audit-intent failure and says it was not documented",
              store.user_entries() == [] and "not documented" in out.lower(), out)

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        with mock.patch.object(real_action_log.ActionLog, "finish_permission_change", return_value=(False, "ignored")):
            out, _prompts, _runs = run_session(d, ["/permission-reset", "YES"])
        events, log = _permission_events(d)
        check("failed RESET terminal log leaves unresolved intent without retry",
              [e["result"] for e in events] == ["PENDING"] and len(log.unresolved_intents()) == 1
              and "unresolved" in out.lower(), (events, out))

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        with mock.patch.object(main.permissions.PermissionStore, "revoke", side_effect=KeyboardInterrupt):
            out, _prompts, _runs = run_session(d, ["/untrust 1"])
        events, log = _permission_events(d)
        check("interrupted REVOKE leaves a PENDING intent and does not retry",
              [e["result"] for e in events] == ["PENDING"] and len(log.unresolved_intents()) == 1
              and "interrupted" in out.lower(), (events, out))

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        with mock.patch.object(real_permissions.PermissionStore, "revoke", return_value=(False, "disk failure private")):
            out, _prompts, _runs = run_session(d, ["/untrust 1"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, _log = _permission_events(d)
        check("failed REVOKE store update retains approval and records FAILED",
              len(store.user_entries()) == 1 and [e["result"] for e in events] == ["PENDING", "FAILED"]
              and "disk failure private" not in out, (events, out))

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        with mock.patch.object(real_permissions.PermissionStore, "reset", return_value=(False, "disk failure private")):
            out, _prompts, _runs = run_session(d, ["/permission-reset", "YES"])
        store = real_permissions.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        events, _log = _permission_events(d)
        check("failed RESET store update retains approval and records FAILED",
              len(store.user_entries()) == 1 and [e["result"] for e in events] == ["PENDING", "FAILED"]
              and "disk failure private" not in out, (events, out))

    with tempfile.TemporaryDirectory() as d:
        with mock.patch.object(real_permissions.PermissionStore, "approve", side_effect=KeyboardInterrupt):
            out, _prompts, runs = run_session(d, ["open spotify", "/trust"])
        events, log = _permission_events(d)
        check("interrupted GRANT leaves unresolved intent and does not launch",
              runs == [] and [e["result"] for e in events] == ["PENDING"]
              and len(log.unresolved_intents()) == 1 and "interrupted" in out.lower(), (events, runs, out))

    with tempfile.TemporaryDirectory() as d:
        _seed_spotify_approval(d)
        with mock.patch.object(real_permissions.PermissionStore, "reset", side_effect=KeyboardInterrupt):
            out, _prompts, _runs = run_session(d, ["/permission-reset", "YES"])
        events, log = _permission_events(d)
        check("interrupted RESET leaves unresolved intent and does not retry",
              [e["result"] for e in events] == ["PENDING"] and len(log.unresolved_intents()) == 1
              and "interrupted" in out.lower(), (events, out))

    with tempfile.TemporaryDirectory() as d:
        log = real_action_log.ActionLog(Path(d) / "sammi_action_log.json")
        ok, _note, _invocation_id = log.begin_permission_change("REVOKE", "open_installed_app:spotify")
        out, _prompts, _runs = run_session(d, [])
        check("startup unresolved warning displays permission event_type",
              ok and "unresolved PENDING" in out and "open_installed_app:spotify | REVOKE" in out, out)


def main_tests():
    test_trusted_and_installed_routes()
    test_commands_and_cancel()
    test_sensitive_typed_and_voice()
    test_unclear_voice_and_fail_closed()
    test_interruption_and_startup_recovery()
    test_normal_log_failure_and_unknown_denial()
    test_permission_change_auditing()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        raise SystemExit(1)
    print(f"All {passed} main permission tests passed.")


if __name__ == "__main__":
    main_tests()
