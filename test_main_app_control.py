"""
test_main_app_control.py -- Milestone 5.3 Phase B: app-window control inside the REAL main() chat loop.

Run:  python test_main_app_control.py
Safe: brain, mic, Vosk and tools are fakes; the real app_control.AppTracker runs on FAKE windows, processes and
clock (no program is started, no window touched); speaking is recorded only; all files live in temporary folders.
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
import app_control
import memory
import permissions as real_permissions
import settings

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
SPOTIFY = r"C:\Program Files\Spotify\Spotify.exe"
WINRAR = r"C:\Program Files\WinRAR\WinRAR.exe"
ROOTS = (r"C:\Program Files", r"C:\Program Files (x86)")
BRAIN_INSTANCES, RUNS, STARTFILE = [], [], []
VOICE_TEXT = ""
VOSK_TEXT = "yes"


class BrainError(Exception):
    pass


class FakeBrain:
    def __init__(self, memory_text=""):
        BRAIN_INSTANCES.append(self)
        self.reply_calls, self.transcribe_calls, self.thinking_warning = [], 0, ""

    def reply(self, text):
        self.reply_calls.append(text)
        return "Brain answer."

    def transcribe(self, _wav):
        self.transcribe_calls += 1
        return VOICE_TEXT

    def set_memory(self, text):
        pass


fake_brain = types.ModuleType("brain")
fake_brain.Brain, fake_brain.BrainError = FakeBrain, BrainError


class MicError(Exception):
    pass


fake_mic = types.ModuleType("mic")
fake_mic.MicError = MicError
fake_mic.listen = lambda brain: brain.transcribe(b"wav")
fake_vosk = types.ModuleType("vosk_confirmation")
fake_vosk.listen_for_confirmation = lambda: VOSK_TEXT

fake_tools = types.ModuleType("tools")
fake_tools.APPS = {"chrome": {}, "brave": {}, "notepad": {}, "calculator": {}}


def match_action(text):
    t = text.strip().lower()
    if t == "open chrome":
        return {"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"}
    if t == "open notepad":
        return {"kind": "app", "key": "notepad", "label": "Notepad", "target": "notepad"}
    return None


def run_action(action):
    RUNS.append(("cmd start", action["key"]))
    return True, f"I sent the command to open {action['label']}. If it does not open, tell me."


def validate_installed_target(path, arguments="", roots=None, resolve=None, isfile=None):
    return True, "ok", str(path).lower()


def extract_app_name(text):
    return "spotify" if text.strip().lower() == "open spotify" else None


START_MENU = {"spotify": ("Spotify", SPOTIFY), "winrar": ("WinRAR", WINRAR)}


def find_installed_app(query):
    q = str(query).strip().lower()
    if q in START_MENU:
        label, path = START_MENU[q]
        return types.SimpleNamespace(ok=True, status="ok", action_id=f"open_installed_app:{q}", label=label,
                                     target=path.lower(), reason="ok", candidates=())
    if q == "rar":  # partial match of a real app: never enough for close
        return types.SimpleNamespace(ok=True, status="ok", action_id="open_installed_app:winrar", label="WinRAR",
                                     target=WINRAR.lower(), reason="ok", candidates=())
    if q == "badapp":
        return types.SimpleNamespace(ok=False, status="refused", action_id="open_installed_app:badapp", label="BadApp",
                                     target=None, reason="unsafe", candidates=())
    return types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None, target=None, reason="no", candidates=())


def open_installed_app(target, label=None, roots=None, resolve=None, isfile=None, launcher=None):
    RUNS.append(("installed", target))
    (launcher or (lambda p: RUNS.append(("startfile-default", p))))(target)
    return True, f"I sent the command to open {label}. If it does not open, tell me."


for _n in ("match_action", "run_action", "validate_installed_target", "extract_app_name", "find_installed_app", "open_installed_app"):
    setattr(fake_tools, _n, globals()[_n])
sys.modules["brain"], sys.modules["mic"], sys.modules["vosk_confirmation"], sys.modules["tools"] = fake_brain, fake_mic, fake_vosk, fake_tools

import main  # noqa: E402
import voice  # noqa: E402
import voice_fast  # noqa: E402

passed = failed = 0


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


# ---- fake Windows world for the real AppTracker ------------------------------------------------
class World:
    """Fake clock, windows and processes. Starting a program creates its windows a moment later."""

    def __init__(self, windows_per_start=1, exits_immediately=False, start_error=None, refuse_close=False, keep_open=False):
        self.t = 0.0
        self.windows = {}  # hwnd -> dict(pid, visible, owner, exists, appear_at)
        self.next_pid, self.next_h = 100, 1
        self.windows_per_start, self.exits_immediately = windows_per_start, exits_immediately
        self.start_error, self.refuse_close, self.keep_open = start_error, refuse_close, keep_open
        self.started, self.closed_handles, self.actions = [], [], []
        self.alive = {}
        self.images = {}
        self.pid_images = {}  # pid -> program path (what a query-only OpenProcess would read)

    def add_external(self, pid, exe, count=1, enabled=True, dialog=False, keep_open=False):
        """A program that was ALREADY running (not started by SAMMI): `count` windows, optionally one owned dialog."""
        self.pid_images[pid] = exe
        made = []
        for _ in range(count):
            h = f"X{self.next_h}"
            self.next_h += 1
            self.windows[h] = {"pid": pid, "visible": True, "owner": None, "exists": True, "appear_at": 0.0,
                               "enabled": enabled, "keep_open": keep_open}
            made.append(h)
        if dialog:
            h = f"D{self.next_h}"
            self.next_h += 1
            self.windows[h] = {"pid": pid, "visible": True, "owner": made[0], "exists": True, "appear_at": 0.0}
            made.append(h)
        return made

    def is_enabled(self, h):
        return self._live(h) and self.windows[h].get("enabled", True)

    def image_path_of_pid(self, pid):
        if pid not in self.pid_images:
            raise OSError("cannot open process")
        return self.pid_images[pid]

    # clock
    def clock(self):
        return self.t

    def sleep(self, s):
        self.t += s

    def _live(self, h):
        w = self.windows.get(h)
        return w is not None and w["exists"] and w["appear_at"] <= self.t

    # window operations
    def top_level_windows(self):
        return [h for h in self.windows if self._live(h)]

    def process_id(self, h):
        return self.windows[h]["pid"] if self._live(h) else None

    def is_window(self, h):
        return self._live(h)

    def is_visible(self, h):
        return self._live(h) and self.windows[h]["visible"]

    def owner(self, h):
        return self.windows[h].get("owner") if self._live(h) else None

    def minimize(self, h):
        self.actions.append(("minimize", h))

    def restore(self, h):
        self.actions.append(("restore", h))

    def close(self, h):
        self.actions.append(("close", h))
        if self.refuse_close:
            raise OSError("refused")
        if not self.keep_open and not self.windows[h].get("keep_open"):
            self.windows[h]["exists"] = False

    # process operations
    def start(self, exe):
        if self.start_error is not None:
            raise self.start_error
        pid = self.next_pid
        self.next_pid += 1
        handle = f"H{pid}"
        self.started.append(exe)
        self.images[handle] = exe
        self.pid_images[pid] = exe
        self.alive[handle] = not self.exits_immediately
        for _ in range(self.windows_per_start):
            self.windows[f"W{self.next_h}"] = {"pid": pid if not self.exits_immediately else 999, "visible": True,
                                               "owner": None, "exists": True, "appear_at": self.t + 0.4}
            self.next_h += 1
        return handle, pid

    def is_running(self, handle):
        return self.alive.get(handle, False)

    def image_path(self, handle):
        return self.images[handle]

    def close_handle(self, handle):
        self.closed_handles.append(handle)


class Procs:
    def __init__(self, world):
        self.w = world

    def start(self, exe):
        return self.w.start(exe)

    def is_running(self, h):
        return self.w.is_running(h)

    def image_path(self, h):
        return self.w.image_path(h)

    def close(self, h):
        self.w.close_handle(h)

    def image_path_of_pid(self, pid):
        return self.w.image_path_of_pid(pid)


class Session:
    out = ""
    prompts = spoken = None
    brain = None


def run_session(folder, lines, world):
    global RUNS, STARTFILE
    RUNS, STARTFILE = [], []
    BRAIN_INSTANCES.clear()
    s = Session()
    s.prompts, s.spoken = [], []
    typed = iter(list(lines) + ["exit"])

    def input_line(prompt=""):
        s.prompts.append(prompt)
        return next(typed, "exit")  # an unexpected extra question gets "exit" (= not yes), never a crash

    real_tracker = app_control.AppTracker
    main.voice_on = True
    main.fast_ok = True
    out = io.StringIO()
    folder = Path(folder)
    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(settings, "DEFAULT_PATH", folder / "sammi_settings.json"))
        st.enter_context(mock.patch.object(memory, "DEFAULT_PATH", folder / "sammi_memory.json"))
        st.enter_context(mock.patch.object(real_permissions, "DEFAULT_PATH", folder / "sammi_permissions.json"))
        st.enter_context(mock.patch.object(real_permissions, "default_app_roots", lambda: ROOTS))
        st.enter_context(mock.patch.object(real_action_log, "DEFAULT_PATH", folder / "sammi_action_log.json"))
        st.enter_context(mock.patch.object(app_control, "AppTracker",
                                           lambda: real_tracker(world, Procs(world), clock=world.clock, sleep=world.sleep)))
        st.enter_context(mock.patch.object(app_control, "read_app_path", lambda name: CHROME if name == "chrome.exe" else None))
        st.enter_context(mock.patch.object(app_control.os, "startfile", lambda p: STARTFILE.append(p), create=True))
        st.enter_context(mock.patch.object(main, "CLOSE_CHECK_SECONDS", 0.0))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=lambda text, synth=None, play=None: s.spoken.append(text) or {}))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: s.spoken.append(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_VOICE": "", "SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1"}))
        st.enter_context(mock.patch("builtins.input", side_effect=input_line))
        st.enter_context(contextlib.redirect_stdout(out))
        main.main()
    s.out = out.getvalue()
    s.brain = BRAIN_INSTANCES[-1] if BRAIN_INSTANCES else None
    return s


def rows(folder, prefix):
    path = Path(folder) / "sammi_action_log.json"
    if not path.exists():
        return []
    return [(r["action_id"], r["level"], r["result"]) for r in real_action_log.ActionLog(path).entries() if r["action_id"].startswith(prefix)]


def asked(s):
    return [p for p in s.prompts if p != "Umer: "]


# ---- tests ---------------------------------------------------------------------------------------
def test_permissions_layer():
    section("A. permission levels (M4 guarantees kept)")
    d = real_permissions.decide
    check("window_minimize / window_restore are TRUSTED (no question)", d("window_minimize:chrome").level == d("window_restore:spotify").level == real_permissions.TRUSTED)
    check("app_close is SENSITIVE: asks every time, never remembered", d("app_close:chrome").level == real_permissions.SENSITIVE and d("app_close:chrome").ask_user and not d("app_close:chrome").can_remember)
    check("control_app is still UNKNOWN", d("control_app:spotify").level == real_permissions.UNKNOWN)
    check("an open approval still gives no control (control_app stays UNKNOWN even when spotify is approved)",
          d("control_app:spotify", {"open_installed_app:spotify": SPOTIFY.lower()}, SPOTIFY, ROOTS).level == real_permissions.UNKNOWN)
    check("app_close cannot be remembered by approve()", real_permissions.PermissionStore(Path(tempfile.mkdtemp()) / "p.json", allowed_roots=ROOTS).approve("app_close:chrome")[0] is False)
    check("other SENSITIVE kinds unchanged", all(d(f"{k}:x").level == real_permissions.SENSITIVE for k in ("delete_file", "send_message", "sim_delete")))


def test_open_and_minimize():
    section("B. open chrome (tracked) then minimize / restore")
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        s = run_session(dd, ["open chrome", "minimize chrome", "restore chrome", "chrome minimize karo"], w)
        check("open chrome: tracked launch of the validated path; cmd /c start NOT used",
              w.started == [CHROME.lower()] and ("cmd start", "chrome") not in RUNS, (w.started, RUNS))
        check("minimize/restore act on the tracked window with no question", w.actions == [("minimize", "W1"), ("restore", "W1"), ("minimize", "W1")] and asked(s) == [], (w.actions, s.prompts))
        check("SAMMI says what it did", "Minimized chrome (1 window)." in s.out and "Restored chrome (1 window)." in s.out)
        check("logged as TRUSTED PENDING then SUCCESS each time",
              rows(dd, "window_") == [("window_minimize:chrome", "TRUSTED", "PENDING"), ("window_minimize:chrome", "TRUSTED", "SUCCESS"),
                                      ("window_restore:chrome", "TRUSTED", "PENDING"), ("window_restore:chrome", "TRUSTED", "SUCCESS"),
                                      ("window_minimize:chrome", "TRUSTED", "PENDING"), ("window_minimize:chrome", "TRUSTED", "SUCCESS")], rows(dd, "window_"))
        check("the open itself is still logged as open_app:chrome TRUSTED", rows(dd, "open_app:chrome") == [("open_app:chrome", "TRUSTED", "PENDING"), ("open_app:chrome", "TRUSTED", "SUCCESS")])
        check("at exit every handle is released", w.closed_handles == ["H100"])
        check("Gemini never asked", s.brain.reply_calls == [])


def test_close():
    section("C. close: fresh confirmation every time, honest report")
    with tempfile.TemporaryDirectory() as dd:
        w = World(windows_per_start=2)
        s = run_session(dd, ["open chrome", "close chrome", "no", "close chrome", "yes"], w)
        prompts = asked(s)
        check("close asks every time and names the window count", len(prompts) == 2 and all("close chrome (2 windows)" in p for p in prompts), prompts)
        check("'no' closes nothing (only the one request from 'yes' ever reached each window)",
              w.actions.count(("close", "W1")) == 1 and w.actions.count(("close", "W2")) == 1, w.actions)
        check("'yes' sends WM_CLOSE to both tracked windows", sorted(a for a in w.actions if a[0] == "close") == [("close", "W1"), ("close", "W2")])
        check("honest message after close", "I asked chrome to close 2 windows. None of those chrome windows is open now." in s.out, s.out)
        check("log: DENIED for 'no', then SENSITIVE PENDING/SUCCESS for 'yes'",
              rows(dd, "app_close") == [("app_close:chrome", "SENSITIVE", "DENIED"), ("app_close:chrome", "SENSITIVE", "PENDING"), ("app_close:chrome", "SENSITIVE", "SUCCESS")], rows(dd, "app_close"))
    with tempfile.TemporaryDirectory() as dd:
        w = World(keep_open=True)
        s = run_session(dd, ["open chrome", "close chrome", "yes"], w)
        check("app keeps its window open (e.g. asks to save): reported as still open, never claimed closed",
              "1 is still open (it may be asking you to save)" in s.out and "None of those" not in s.out, s.out)
    with tempfile.TemporaryDirectory() as dd:
        w = World(refuse_close=True)
        s = run_session(dd, ["open chrome", "close chrome", "yes"], w)
        check("Windows refuses the close: reported as refused and logged FAILED",
              "Windows refused 1 close request." in s.out and rows(dd, "app_close")[-1] == ("app_close:chrome", "SENSITIVE", "FAILED"), (s.out, rows(dd, "app_close")))
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        global VOICE_TEXT
        VOICE_TEXT = "close chrome"
        try:
            s = run_session(dd, ["open chrome", "/mic", "/mic"], w)
        finally:
            VOICE_TEXT = ""
        check("voice 'close chrome': still SENSITIVE; confirmed through the local Vosk path (exact yes)",
              ("close", "W1") in w.actions and rows(dd, "app_close")[-1] == ("app_close:chrome", "SENSITIVE", "SUCCESS"), rows(dd, "app_close"))


def test_refusals():
    section("D. refusals: minimize/restore never a window SAMMI did not open; close only what can be identified")
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        s = run_session(dd, ["minimize chrome", "close chrome", "close notepad", "open notepad", "minimize notepad", "close brave"], w)
        check("nothing running / nothing opened: refused without any question, nothing touched", w.actions == [] and asked(s) == [], (w.actions, s.prompts))
        check("refusals explain why", s.out.count("windows that I opened myself") == 2 and "I found no open chrome window." in s.out
              and "I could not identify brave's program safely, so I will not close it." in s.out  # no App Paths entry in this test
              and "I cannot do that for notepad" in s.out, repr(s.out))
        check("every refusal is logged DENIED", [r for r in rows(dd, "window_") + rows(dd, "app_close") if r[2] != "DENIED"] == [], rows(dd, "app_close"))
        check("notepad opens through today's route (cmd /c start) and is not controllable", ("cmd start", "notepad") in RUNS and w.started == [])
        check("Gemini never asked", s.brain.reply_calls == [])
    with tempfile.TemporaryDirectory() as dd:
        w = World(exits_immediately=True)
        s = run_session(dd, ["open chrome", "minimize chrome"], w)
        check("browser already running (started process hands off): opened once, untracked, minimize refused",
              len(w.started) == 1 and RUNS == [] and w.actions == [] and "I can only minimize" in s.out, (RUNS, w.actions))
    with tempfile.TemporaryDirectory() as dd:
        w = World(start_error=app_control.LaunchFailed(elevation=True))
        s = run_session(dd, ["open chrome", "minimize chrome"], w)
        check("start fails (elevation): falls back to cmd /c start, untracked, minimize refused",
              ("cmd start", "chrome") in RUNS and w.actions == [] and "I can only minimize" in s.out, RUNS)
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        s = run_session(dd, ["how do I close chrome?", "close chrome please", "kill chrome"], w)
        check("questions and other wording go to Gemini as before", s.brain.reply_calls == ["how do I close chrome?", "close chrome please", "kill chrome"])
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        run_session(dd, ["open chrome"], w)
        s = run_session(dd, ["minimize chrome"], World())
        check("after a restart nothing from the earlier session can be controlled", "I can only minimize" in s.out)


def test_installed_apps():
    section("E. installed apps: tracked through the tools.open_installed_app launcher hook")
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        s = run_session(dd, ["open spotify", "/trust", "minimize spotify", "close spotify", "yes"], w)
        check("new installed app asked once (M4 NEW_ACTION), opened through the tracking launcher",
              any("Allow" in p for p in s.prompts) and w.started == [SPOTIFY.lower()] and STARTFILE == [], (s.prompts, w.started))
        check("then it can be minimized and closed (close asks)", ("minimize", "W1") in w.actions and ("close", "W1") in w.actions
              and any("close Spotify (1 window)" in p for p in s.prompts), s.prompts)
    with tempfile.TemporaryDirectory() as dd:
        w = World(start_error=app_control.LaunchFailed(elevation=True))
        s = run_session(dd, ["open spotify", "/trust", "minimize spotify"], w)
        check("installed app needing elevation: os.startfile fallback exactly as before, untracked, control refused",
              STARTFILE == [SPOTIFY.lower()] and w.actions == [] and "I can only minimize" in s.out, STARTFILE)


def test_close_running_apps():
    section("F. close an app that was already running (not opened by SAMMI) -- revision 2026-11-11")
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        rar = w.add_external(700, WINRAR, count=2, dialog=True)          # 2 main windows + 1 owned dialog
        other = w.add_external(800, CHROME)                               # another app: never touched
        elsewhere = w.add_external(900, r"C:\Users\Umer\Downloads\WinRAR.exe")  # same file name, other folder
        s = run_session(dd, ["close winrar", "no", "winrar band karo", "yes"], w)
        prompts = asked(s)
        check("asks every time, with the app's name and window count", len(prompts) == 2 and all("close WinRAR (2 windows)" in p for p in prompts), prompts)
        check("'no' sends nothing; 'yes' sends exactly one WM_CLOSE to each of the 2 main windows",
              [a for a in w.actions if a[0] == "close"] == [("close", rar[0]), ("close", rar[1])], w.actions)
        check("the dialog, the other app and the same-named program elsewhere are never touched",
              not {a[1] for a in w.actions} & {rar[2], other[0], elsewhere[0]}, w.actions)
        check("honest report", "I asked WinRAR to close 2 windows. None of those WinRAR windows is open now." in s.out, s.out)
        check("logged: DENIED for 'no', SENSITIVE PENDING/SUCCESS for 'yes' (app_close:winrar)",
              rows(dd, "app_close") == [("app_close:winrar", "SENSITIVE", "DENIED"), ("app_close:winrar", "SENSITIVE", "PENDING"),
                                        ("app_close:winrar", "SENSITIVE", "SUCCESS")], rows(dd, "app_close"))
        check("no process ended, nothing started, Gemini never asked", w.started == [] and s.brain.reply_calls == [])
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        free = w.add_external(700, WINRAR, keep_open=True)
        busy = w.add_external(701, WINRAR, enabled=False)
        s = run_session(dd, ["close winrar", "yes"], w)
        check("a window with a dialog open (disabled) is left alone and the question says so",
              any("close WinRAR (1 window); 1 with a dialog open will be left alone" in p for p in s.prompts)
              and ("close", busy[0]) not in w.actions and ("close", free[0]) in w.actions, (s.prompts, w.actions))
        check("report: sent, still open (may be asking to save), dialog left for Umer",
              "I asked WinRAR to close 1 window. 1 WinRAR window has a dialog open, so I left it for you. 1 is still open (it may be asking you to save)." in s.out, s.out)
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        w.add_external(701, WINRAR, enabled=False)
        s = run_session(dd, ["close winrar"], w)
        check("only busy windows: no question, nothing sent, logged DENIED",
              asked(s) == [] and w.actions == [] and "WinRAR has a dialog open, so I left it for you." in s.out
              and rows(dd, "app_close") == [("app_close:winrar", "DENIED", "DENIED")], (s.out, rows(dd, "app_close")))
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        x = w.add_external(800, CHROME)
        s = run_session(dd, ["minimize chrome", "close chrome", "yes"], w)
        check("chrome already running: minimize still refused (unchanged), close works after yes",
              "I can only minimize" in s.out and w.actions == [("close", x[0])], (s.out, w.actions))
    with tempfile.TemporaryDirectory() as dd:
        w = World()
        w.add_external(700, WINRAR)
        s = run_session(dd, ["close the door", "close rar", "close it", "close badapp", "minimize winrar"], w)
        check("not an app / only a partial name / minimize of an unknown app: goes to Gemini, nothing touched",
              s.brain.reply_calls == ["close the door", "close rar", "close it", "minimize winrar"] and w.actions == [], s.brain.reply_calls)
        check("an app whose program fails the safety checks is refused, not closed",
              "did not pass my safety checks" in s.out and rows(dd, "app_close") == [("app_close:badapp", "DENIED", "DENIED")], rows(dd, "app_close"))


def main_tests():
    for t in (test_permissions_layer, test_open_and_minimize, test_close, test_refusals, test_installed_apps, test_close_running_apps):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME MAIN/APP-CONTROL TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} main/app-control integration tests passed.")


if __name__ == "__main__":
    main_tests()
