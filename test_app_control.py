"""
test_app_control.py -- tests for app_control.py (Milestone 5.3 Phase A).

Run:  python test_app_control.py
No real program is started, no real window is touched, no registry is read and no network is used: windows,
processes, the registry and the clock are fakes. The real check (Phase D1) is a separate, separately approved step.
"""

import sys

CTYPES_LOADED_BEFORE = "ctypes" in sys.modules

import ast  # noqa: E402
from functools import partial  # noqa: E402
from pathlib import Path  # noqa: E402

import app_control as ac  # noqa: E402

CTYPES_LOADED_BY_IMPORT = (not CTYPES_LOADED_BEFORE) and "ctypes" in sys.modules
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
SPOTIFY = r"C:\Program Files\Spotify\Spotify.exe"

passed = failed = skipped = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def skip(name, why):
    global skipped
    skipped += 1
    print(f"  SKIP  {name} ({why})")


def section(title):
    print(f"\n== {title}")


def raises(exc, fn, *a, **k):
    try:
        fn(*a, **k)
    except exc:
        return True
    except BaseException:  # noqa: BLE001
        return False
    return False


# ---- fakes -----------------------------------------------------------------------------------
class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeWindows:
    """Windows that exist from a given time: {hwnd: dict(pid, visible, owner, exists, appear_at)}."""

    def __init__(self, clock, windows=None, enum_fails=False):
        self.clock = clock
        self.w = {h: dict({"visible": True, "owner": None, "exists": True, "appear_at": 0.0}, **props)
                  for h, props in (windows or {}).items()}
        self.enum_fails = enum_fails
        self.actions = []

    def add(self, hwnd, **props):
        self.w[hwnd] = dict({"visible": True, "owner": None, "exists": True, "appear_at": 0.0}, **props)

    def _live(self, h):
        x = self.w.get(h)
        return x is not None and x["exists"] and x["appear_at"] <= self.clock.t

    def top_level_windows(self):
        if self.enum_fails:
            raise OSError("enum failed")
        return [h for h in self.w if self._live(h)]

    def process_id(self, h):
        return self.w[h]["pid"] if self._live(h) else None

    def is_window(self, h):
        return self._live(h)

    def is_visible(self, h):
        return self._live(h) and self.w[h]["visible"]

    def owner(self, h):
        return self.w[h]["owner"] if self._live(h) else None

    def minimize(self, h):
        self.actions.append(("minimize", h))

    def restore(self, h):
        self.actions.append(("restore", h))

    def close(self, h):
        self.actions.append(("close", h))
        if self.w.get(h, {}).get("refuse_close"):
            raise OSError("refused")


class FakeProcesses:
    def __init__(self, clock, pid=100, image=CHROME, exits_at=None, start_error=None, image_error_at=None):
        self.clock, self.pid, self.image, self.exits_at = clock, pid, image, exits_at
        self.start_error, self.image_error_at = start_error, image_error_at
        self.started, self.closed = [], []

    def start(self, exe):
        self.started.append(exe)
        if self.start_error is not None:
            raise self.start_error
        return f"H{self.pid}", self.pid

    def is_running(self, handle):
        return self.exits_at is None or self.clock.t < self.exits_at

    def image_path(self, handle):
        if self.image_error_at is not None and self.clock.t >= self.image_error_at:
            raise OSError("process gone")
        return self.image

    def close(self, handle):
        self.closed.append(handle)


def tracked_set(t):
    return {h for proc in t._procs for h in proc.hwnds}


def tracker(windows=None, image=CHROME, **proc):
    clock = Clock()
    wins = FakeWindows(clock, windows)
    procs = FakeProcesses(clock, image=image, **proc)
    return ac.AppTracker(wins, procs, clock=clock, sleep=clock.sleep), wins, procs, clock


# ---- tests -------------------------------------------------------------------------------------
def test_module_shape():
    section("A. module shape: lazy native imports, no dangerous functions")
    if CTYPES_LOADED_BEFORE:
        skip("importing app_control does not load ctypes", "already loaded")
    else:
        check("importing app_control does not load ctypes", not CTYPES_LOADED_BY_IMPORT)
    tree = ast.parse(Path(ac.__file__).read_text(encoding="utf-8"))
    top = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top.add((node.module or "").split(".")[0])
    check("module-level imports are only os, time, types", top == {"os", "time", "types"}, str(top))
    inner = {}
    everything = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for node in ast.walk(fn):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        inner.setdefault(a.name, set()).add(fn.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            everything |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            everything.add((node.module or "").split(".")[0])
    check("ctypes / _winapi / winreg / subprocess are imported only inside the functions that need them",
          inner.get("ctypes") == {"ct"} and inner.get("_winapi") == {"winapi"} and inner.get("winreg") == {"read_app_path"}
          and inner.get("subprocess") == {"start"}, str(inner))
    check("no brain / network / browser / tools / permissions import",
          not everything & {"brain", "google", "socket", "urllib", "http", "requests", "webbrowser", "tools", "permissions", "main", "comtypes"},
          str(everything))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    bad = {"TerminateProcess", "kill", "SendInput", "keybd_event", "mouse_event", "SetForegroundWindow", "SetWindowPos",
           "Popen", "system", "run", "call", "check_output", "ShellExecuteW", "SendMessageW", "DestroyWindow", "EndTask"}
    check("no process-killing, input, focus-stealing or shell function is named (the real guard is section H)",
          not names & bad, str(names & bad))
    # Revision 2026-11-11: OpenProcess is allowed ONLY as the query-only handle used to read a program path.
    opens = [(fn.name, node) for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef) for node in ast.walk(fn)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "OpenProcess"]
    check("OpenProcess is called exactly once, in image_path_of_pid, with PROCESS_QUERY_LIMITED_INFORMATION (0x1000) only",
          len(opens) == 1 and opens[0][0] == "image_path_of_pid" and isinstance(opens[0][1].args[0], ast.Name)
          and opens[0][1].args[0].id == "PROCESS_QUERY_LIMITED_INFORMATION" and ac.PROCESS_QUERY_LIMITED_INFORMATION == 0x1000,
          str([(n, ast.dump(c.args[0])) for n, c in opens]))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "startfile"]
    check("os.startfile is referenced only as the fallback launcher, never called directly", calls == [], str(len(calls)))


def test_commands():
    section("B. commands")
    names = ["chrome", "brave", "spotify", "vs code"]
    for text, want in [("minimize chrome", ("minimize", "chrome")), ("Minimise Brave.", ("minimize", "brave")),
                       ("restore spotify", ("restore", "spotify")), ("close chrome", ("close", "chrome")),
                       ("chrome minimize karo", ("minimize", "chrome")), ("spotify restore karo", ("restore", "spotify")),
                       ("chrome band karo", ("close", "chrome")), ("brave band kar do!", ("close", "brave")),
                       ("close vs code", ("close", "vs code")), ("  CLOSE   CHROME ", ("close", "chrome"))]:
        check(f"{text!r} -> {want}", ac.parse_control_command(text, names) == want, str(ac.parse_control_command(text, names)))
    for text in ["how do I close chrome?", "close", "minimize", "close chorme", "close notepad", "close chrome now",
                 "please close chrome", "chrome band", "chrome", "close chrome and brave", "", None, "kill chrome",
                 "terminate chrome", "maximize chrome", "open chrome"]:
        check(f"{text!r} -> nothing", ac.parse_control_command(text, names) is None, str(ac.parse_control_command(text, names)))


def test_tracking():
    section("C. ownership tracking (fake windows, processes and clock)")
    t, w, p, clock = tracker({"OLD": {"pid": 50}, "NEW": {"pid": 100, "appear_at": 1.0}})
    ok, why = t.launch_and_track("chrome", CHROME)
    check("one new visible top-level window of the started process -> tracked", ok and t.tracked_count("chrome") == 1, why)
    check("the process handle is KEPT (not closed) while tracked", p.closed == [] and p.started == [CHROME])
    check("decided after the 1 s settle period, well inside 5 s", 2.0 <= clock.t <= 2.4, str(clock.t))

    check("one process entry holding one handle", t.process_count("chrome") == 1 and t._procs[0].handle == "H100")
    t, w, p, clock = tracker({"MINE": {"pid": 100, "appear_at": 0.6}, "USERS": {"pid": 222, "appear_at": 0.8}})
    ok, _ = t.launch_and_track("chrome", CHROME)
    check("a window the USER opened in another process during the wait is never counted (different process id)",
          ok and tracked_set(t) == {"MINE"})
    t, w, p, clock = tracker({"PRE": {"pid": 100}})
    ok, why = t.launch_and_track("chrome", CHROME)
    check("a window that already existed before launching is never counted", not ok and t.tracked_count() == 0 and p.closed == ["H100"], why)
    t, w, p, clock = tracker({"MAIN": {"pid": 100, "appear_at": 0.4}, "NOTICE": {"pid": 100, "appear_at": 0.4}})
    ok, why = t.launch_and_track("chrome", CHROME)
    check("two new windows of the started process at once (main + notice, the WinRAR case) -> BOTH tracked in one entry",
          ok and tracked_set(t) == {"MAIN", "NOTICE"} and t.process_count() == 1 and p.closed == [], why)
    t, w, p, clock = tracker({"A": {"pid": 100, "appear_at": 0.4}, "B": {"pid": 100, "appear_at": 1.2}})
    ok, _ = t.launch_and_track("chrome", CHROME)
    check("a second window inside the 1 s settle period is collected and restarts the 1 s wait",
          ok and tracked_set(t) == {"A", "B"} and 2.2 <= clock.t <= 2.6, str(clock.t))
    t, w, p, clock = tracker({"A": {"pid": 100, "appear_at": 0.4}, "B": {"pid": 100, "appear_at": 3.0}})
    ok, _ = t.launch_and_track("chrome", CHROME)
    check("a window appearing after 1 s without new windows is NOT added (the set is frozen)", ok and tracked_set(t) == {"A"})
    staggered = {f"S{i}": {"pid": 100, "appear_at": 0.2 + 0.8 * i} for i in range(8)}
    t, w, p, clock = tracker(staggered)
    ok, _ = t.launch_and_track("chrome", CHROME)
    got = tracked_set(t)
    check("windows keep arriving under 1 s apart: collection still stops at the 5 s maximum, later ones are not added",
          ok and 5.0 <= clock.t <= 5.4 and {f"S{i}" for i in range(6)} <= got and "S7" not in got and len(got) <= 7,
          (clock.t, sorted(got)))
    t, w, p, clock = tracker({f"W{i}": {"pid": 100, "appear_at": 0.4} for i in range(10)})
    ok, _ = t.launch_and_track("chrome", CHROME)
    check("exactly 10 qualifying windows (the cap) -> all 10 tracked", ok and t.tracked_count() == 10)
    t, w, p, clock = tracker({f"W{i}": {"pid": 100, "appear_at": 0.4} for i in range(11)})
    ok, why = t.launch_and_track("chrome", CHROME)
    check("11 qualifying windows (over the cap of 10) -> NOTHING tracked, handle released",
          not ok and t.tracked_count() == 0 and p.closed == ["H100"] and "more than 10" in why, why)
    t, w, p, clock = tracker({"A": {"pid": 100, "appear_at": 0.4}, "B": {"pid": 100, "appear_at": 0.4}})
    real_window_ok = t._window_ok
    t._window_ok = lambda proc, h: h == "A" and real_window_ok(proc, h)
    ok, _ = t.launch_and_track("chrome", CHROME)
    t._window_ok = real_window_ok
    check("one of two windows vanishes before the final confirmation -> only the confirmed one is tracked", ok and tracked_set(t) == {"A"})
    t, w, p, clock = tracker({})
    ok, why = t.launch_and_track("chrome", CHROME)
    check("no window within 5 s -> nothing tracked, handle released, waited about 5 s", not ok and p.closed == ["H100"] and 5.0 <= clock.t <= 5.4, (why, clock.t))
    t, w, p, clock = tracker({"LATE": {"pid": 100, "appear_at": 6.0}})
    ok, _ = t.launch_and_track("chrome", CHROME)
    check("a window that appears after 5 s is not tracked", not ok)
    t, w, p, clock = tracker({"HANDOFF": {"pid": 333, "appear_at": 0.5}}, exits_at=0.3)
    ok, why = t.launch_and_track("chrome", CHROME)
    check("started process exits / hands off (browser already running) -> nothing tracked", not ok and "handed off" in why and p.closed == ["H100"], why)
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}}, image=r"C:\Program Files\Other\other.exe")
    ok, why = t.launch_and_track("chrome", CHROME)
    check("the started program's path (read from SAMMI's own handle) differs -> nothing tracked", not ok and t.tracked_count() == 0, why)
    t, w, p, clock = tracker({"HIDDEN": {"pid": 100, "visible": False, "appear_at": 0.5}})
    check("an invisible window is not counted", t.launch_and_track("chrome", CHROME)[0] is False)
    t, w, p, clock = tracker({"DIALOG": {"pid": 100, "owner": "SOMEONE", "appear_at": 0.5}})
    check("an owned window (dialog / popup) is not counted", t.launch_and_track("chrome", CHROME)[0] is False)
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}})
    real_window_ok = t._window_ok
    t._window_ok = lambda proc, h: False
    ok, why = t.launch_and_track("chrome", CHROME)
    t._window_ok = real_window_ok
    check("all windows gone before the final confirmation -> nothing tracked, handle released",
          not ok and "disappeared" in why and p.closed == ["H100"], why)
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}})
    w.enum_fails = True
    check("window list unreadable BEFORE launching -> LaunchFailed and nothing was started",
          raises(ac.LaunchFailed, t.launch_and_track, "chrome", CHROME) and p.started == [])
    t, w, p, clock = tracker({}, start_error=ac.LaunchFailed(elevation=True))
    check("start fails (elevation) -> LaunchFailed passed on, nothing tracked", raises(ac.LaunchFailed, t.launch_and_track, "chrome", CHROME) and t.tracked_count() == 0)
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}}, image_error_at=0.0)
    ok, why = t.launch_and_track("chrome", CHROME)
    check("an error AFTER the process started: no exception, nothing tracked, started exactly once",
          not ok and p.started == [CHROME] and p.closed == ["H100"], why)

    class Interrupting(FakeWindows):
        calls = 0

        def top_level_windows(self):
            Interrupting.calls += 1
            if Interrupting.calls == 3:
                raise KeyboardInterrupt
            return super().top_level_windows()
    clock = Clock()
    procs = FakeProcesses(clock)
    t = ac.AppTracker(Interrupting(clock, {}), procs, clock=clock, sleep=clock.sleep)
    check("Ctrl+C while waiting: the handle is released and Ctrl+C passed on",
          raises(KeyboardInterrupt, t.launch_and_track, "chrome", CHROME) and procs.closed == ["H100"])


def test_control():
    section("D. minimize / restore / close: process and every window re-checked before every action")
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}})
    t.launch_and_track("chrome", CHROME)
    check("minimize -> ShowWindow minimize on that window only", t.control("chrome", "minimize") == ac.ControlResult("minimize", 1) and w.actions == [("minimize", "W")])
    check("restore", t.control("chrome", "restore") == ac.ControlResult("restore", 1) and w.actions[-1] == ("restore", "W"))
    check("close -> WM_CLOSE on that window; the result counts REQUESTS, not closed windows",
          t.control("chrome", "close") == ac.ControlResult("close", 1, 0) and w.actions[-1] == ("close", "W"))
    check("another app name: refused, nothing touched", raises(ac.NotOwned, t.control, "brave", "minimize") and len(w.actions) == 3)
    check("unknown action refused", raises(ValueError, t.control, "chrome", "kill"))

    t, w, p, clock = tracker({"MAIN": {"pid": 100, "appear_at": 0.4}, "NOTICE": {"pid": 100, "appear_at": 0.4},
                              "LATER": {"pid": 100, "appear_at": 4.0}, "USERS": {"pid": 222, "appear_at": 0.4}})
    t.launch_and_track("chrome", CHROME)
    clock.t = 10.0  # LATER now exists too
    r = t.control("chrome", "minimize")
    check("minimize acts on ALL verified tracked windows, never on a later window of the same process or another process's window",
          r == ac.ControlResult("minimize", 2) and sorted(w.actions) == [("minimize", "MAIN"), ("minimize", "NOTICE")], str(w.actions))
    w.actions.clear()
    r = t.control("chrome", "close")
    check("close sends WM_CLOSE to every verified tracked window, and only those",
          r == ac.ControlResult("close", 2, 0) and sorted(w.actions) == [("close", "MAIN"), ("close", "NOTICE")])

    t, w, p, clock = tracker({"MAIN": {"pid": 100, "appear_at": 0.4}, "NOTICE": {"pid": 100, "appear_at": 0.4}})
    t.launch_and_track("chrome", CHROME)
    w.w["NOTICE"].update(exists=False)
    r = t.control("chrome", "restore")
    check("one tracked window closed: it is removed on its own, the other is still acted on, the handle stays held",
          r == ac.ControlResult("restore", 1) and w.actions == [("restore", "MAIN")] and tracked_set(t) == {"MAIN"} and p.closed == [])
    w.w["MAIN"].update(pid=999)  # the handle number now belongs to another process
    check("last window fails (handle reused by another process): refused, nothing touched, handle released ONCE",
          raises(ac.NotOwned, t.control, "chrome", "minimize") and w.actions == [("restore", "MAIN")] and p.closed == ["H100"] and t.process_count() == 0)

    t, w, p, clock = tracker({"MAIN": {"pid": 100, "appear_at": 0.4}, "NOTICE": {"pid": 100, "appear_at": 0.4, "refuse_close": True}})
    t.launch_and_track("chrome", CHROME)
    r = t.control("chrome", "close")
    check("partial close: one request accepted, one refused by Windows -> reported as 1 requested, 1 refused (no exception)",
          r == ac.ControlResult("close", 1, 1), repr(r))
    w.w["MAIN"].update(exists=False)  # the app really closed that one
    check("afterwards open_window_count re-checks what is actually still open", t.open_window_count("chrome") == 1)
    check("honest message: asks, never claims closed while a window is still open",
          ac.close_message("Chrome", r, 1) == "I asked Chrome to close 1 window. Windows refused 1 close request. 1 still open (it may be asking you to save).")
    check("honest message when nothing tracked is left open",
          ac.close_message("WinRAR", ac.ControlResult("close", 2, 0), 0) == "I asked WinRAR to close 2 windows. No WinRAR window that I opened is open now.")
    check("message when Windows refused every request", ac.close_message("X", ac.ControlResult("close", 0, 2), 2) == "Windows refused 2 close requests. 2 still open.")

    t, w, p, clock = tracker({"A": {"pid": 100, "appear_at": 0.4}})
    t.launch_and_track("chrome", CHROME)
    p.pid = 101
    w.add("B", pid=101, appear_at=clock.t + 0.4)
    t.launch_and_track("chrome", CHROME)
    check("two launches of the same app: two process entries, each with its own handle",
          t.process_count("chrome") == 2 and sorted(x.handle for x in t._procs) == ["H100", "H101"])
    r = t.control("chrome", "close")
    check("close covers the verified windows of every tracked launch of that app", r == ac.ControlResult("close", 2, 0))
    p.exits_at = clock.t  # both processes exited
    check("processes exited: refused, every handle released exactly once",
          raises(ac.NotOwned, t.control, "chrome", "minimize") and sorted(p.closed) == ["H100", "H101"])
    for label, change in [("the window was closed", lambda: w.w["W"].update(exists=False)),
                          ("the window handle now belongs to another process (reused)", lambda: w.w["W"].update(pid=999)),
                          ("the window became an owned popup", lambda: w.w["W"].update(owner="X")),
                          ("the window is hidden", lambda: w.w["W"].update(visible=False))]:
        t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}})
        t.launch_and_track("chrome", CHROME)
        change()
        refused = raises(ac.NotOwned, t.control, "chrome", "close")
        check(f"{label}: refused, nothing touched, dropped and its handle released",
              refused and w.actions == [] and t.tracked_count() == 0 and p.closed == ["H100"])
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}})
    t.launch_and_track("chrome", CHROME)
    p.exits_at = clock.t
    check("the started process has exited: refused and dropped", raises(ac.NotOwned, t.control, "chrome", "minimize") and w.actions == [])
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}})
    t.launch_and_track("chrome", CHROME)
    p.image = r"C:\Program Files\Other\other.exe"
    check("the program path read from SAMMI's handle changed: refused", raises(ac.NotOwned, t.control, "chrome", "close") and w.actions == [])
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5, "refuse_close": True}})
    t.launch_and_track("chrome", CHROME)
    check("Windows refuses the only close request -> reported as refused, nothing claimed (Phase B logs FAILED)",
          t.control("chrome", "close") == ac.ControlResult("close", 0, 1))
    t, w, p, clock = tracker({"W": {"pid": 100, "appear_at": 0.5}, "V": {"pid": 100, "appear_at": 0.5}})
    t.launch_and_track("chrome", CHROME)
    t.forget_all()
    check("forget_all (SAMMI exits): the one handle released once, nothing tracked", t.tracked_count() == 0 and p.closed == ["H100"])
    t.forget_all()
    check("forget_all twice never releases a handle twice", p.closed == ["H100"])
    check("a NEW tracker (after restart) knows nothing", ac.AppTracker(w, p).tracked_count() == 0)
    check("...so nothing opened earlier can be controlled", raises(ac.NotOwned, ac.AppTracker(w, p).control, "chrome", "minimize"))


def test_installed_launcher():
    section("E. installed apps: tracking through the existing tools.open_installed_app launcher hook")

    class FakeTracker:
        def __init__(self, result=(True, "tracked"), error=None):
            self.result, self.error, self.calls = result, error, []

        def launch_and_track(self, key, path):
            self.calls.append((key, path))
            if self.error is not None:
                raise self.error
            return self.result
    opened = []
    ft = FakeTracker()
    ac.tracked_launcher(ft, "spotify", startfile=opened.append)(SPOTIFY)
    check("tracked launch uses the given (already validated) path; os.startfile not used", ft.calls == [("spotify", SPOTIFY)] and opened == [])
    for label, err in [("elevation required", ac.LaunchFailed(elevation=True)), ("other start error", ac.LaunchFailed())]:
        opened = []
        ft = FakeTracker(error=err)
        ac.tracked_launcher(ft, "spotify", startfile=opened.append)(SPOTIFY)
        check(f"{label}: falls back to os.startfile(path) exactly as today (untracked)", opened == [SPOTIFY])
    opened = []
    ft = FakeTracker(result=(False, "handed off"))
    ac.tracked_launcher(ft, "spotify", startfile=opened.append)(SPOTIFY)
    check("process started but not tracked: os.startfile is NOT called (never opened twice)", opened == [])

    import tools  # unchanged M4 module; nothing below starts a program
    roots = (r"C:\Program Files", r"C:\Program Files (x86)")
    ft = FakeTracker()
    launcher = ac.tracked_launcher(ft, "spotify", startfile=lambda p: (_ for _ in ()).throw(AssertionError("startfile")))
    ok, msg = tools.open_installed_app(SPOTIFY, "Spotify", roots=roots, resolve=lambda p: p, isfile=lambda p: True, launcher=launcher)
    check("with the real tools.open_installed_app: the M4-validated real path reaches the tracking launcher", ok and ft.calls == [("spotify", SPOTIFY)], msg)
    for label, target, resolve in [("program outside Program Files", r"C:\Temp\evil.exe", lambda p: p),
                                   ("cmd.exe", r"C:\Windows\System32\cmd.exe", lambda p: p),
                                   ("shortcut target resolves to an unsafe place", SPOTIFY, lambda p: r"C:\Users\x\AppData\Roaming\evil.exe"),
                                   ("an uninstaller", r"C:\Program Files\App\unins000.exe", lambda p: p)]:
        ft = FakeTracker()
        ok, _ = tools.open_installed_app(target, "X", roots=roots, resolve=resolve, isfile=lambda p: True, launcher=ac.tracked_launcher(ft, "x"))
        check(f"M4 checks still run first ({label}): refused, the tracking launcher is never called", not ok and ft.calls == [])


class FakeReg:
    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, REG_SZ, REG_EXPAND_SZ = "HKCU", "HKLM", 1, 2

    def __init__(self, values):
        self.values, self.opened = values, []

    def OpenKey(self, root, sub):  # noqa: N802
        self.opened.append((root, sub))
        if (root, sub) not in self.values:
            raise OSError("no key")
        reg = self

        class K:
            def __enter__(self):
                return (root, sub)

            def __exit__(self, *a):
                return False
        self._current = (root, sub)
        return K()

    def QueryValueEx(self, key, name):  # noqa: N802
        return self.values[key]


def test_developer_wrapper():
    section("F. developer apps (chrome, brave): tracked launch with fallback to today's route")
    calls = []

    def run_action(action):
        calls.append(action["key"])
        return True, f"Opening {action['label']}."  # M11 (2026-11-25): the short reply Umer asked for

    class FakeTracker:
        def __init__(self, result=(True, "tracked"), error=None):
            self.result, self.error, self.calls = result, error, []

        def launch_and_track(self, key, path):
            self.calls.append((key, path))
            if self.error is not None:
                raise self.error
            return self.result
    good_validate = lambda p: (True, "ok", p.lower())  # noqa: E731
    chrome = {"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"}
    for action in [{"kind": "site", "key": "youtube", "label": "YouTube", "url": "https://www.youtube.com"},
                   {"kind": "app", "key": "notepad", "label": "Notepad", "target": "notepad"},
                   {"kind": "app", "key": "calculator", "label": "Calculator", "target": "calc"}]:
        calls.clear()
        ft = FakeTracker()
        res = ac.open_developer_app(action, ft, run_action, good_validate, read_path=lambda n: CHROME)
        check(f"{action['key']}: today's route unchanged, no tracking", calls == [action["key"]] and ft.calls == [] and res[0])
    calls.clear()
    ft = FakeTracker()
    ok, msg = ac.open_developer_app(chrome, ft, run_action, good_validate, read_path=lambda n: CHROME)
    check("chrome with a valid registered path: tracked launch of the validated path; cmd /c start not used",
          ok and ft.calls == [("chrome", CHROME.lower())] and calls == [] and msg == "Opening Chrome.")  # M11 short reply
    for label, read_path, validate in [
        ("no App Paths entry", lambda n: None, good_validate),
        ("App Paths points to a different program name", lambda n: r"C:\Program Files\Google\Chrome\evil.exe", good_validate),
        ("the M4 validation refuses the path", lambda n: CHROME, lambda p: (False, "unsafe", None)),
        ("validation returns a different program name", lambda n: CHROME, lambda p: (True, "ok", r"c:\program files\x\other.exe")),
        ("reading the registry fails", lambda n: (_ for _ in ()).throw(OSError("registry")), good_validate),
    ]:
        calls.clear()
        ft = FakeTracker()
        res = ac.open_developer_app(chrome, ft, run_action, validate, read_path=read_path)
        check(f"{label}: falls back to today's route, nothing started by the tracker", calls == ["chrome"] and ft.calls == [] and res[0])
    for label, err in [("elevation required", ac.LaunchFailed(elevation=True)), ("start error", ac.LaunchFailed())]:
        calls.clear()
        ft = FakeTracker(error=err)
        ac.open_developer_app(chrome, ft, run_action, good_validate, read_path=lambda n: CHROME)
        check(f"{label} when starting: falls back to today's route once", calls == ["chrome"] and len(ft.calls) == 1)
    calls.clear()
    ft = FakeTracker(result=(False, "handed off"))
    ok, _ = ac.open_developer_app(chrome, ft, run_action, good_validate, read_path=lambda n: CHROME)
    check("browser already running (started process handed off): success, NOT launched a second time", ok and calls == [] and len(ft.calls) == 1)

    import tools
    roots = (r"C:\Program Files", r"C:\Program Files (x86)")
    m4_validate = partial(tools.validate_installed_target, roots=roots, resolve=lambda p: p, isfile=lambda p: True)
    calls.clear()
    ft = FakeTracker()
    ac.open_developer_app(chrome, ft, run_action, m4_validate, read_path=lambda n: CHROME)
    check("with the real M4 tools.validate_installed_target: Chrome in Program Files is accepted", ft.calls == [("chrome", CHROME.lower())] and calls == [])
    calls.clear()
    ft = FakeTracker()
    ac.open_developer_app(chrome, ft, run_action, m4_validate, read_path=lambda n: r"C:\Users\x\AppData\Roaming\chrome.exe")
    check("with the real M4 validation: a chrome.exe outside the install folders is refused -> today's route", ft.calls == [] and calls == ["chrome"])


def test_registry():
    section("G. App Paths registry reading (fake registry, read only)")
    sub = ac.APP_PATHS_KEY + "\\chrome.exe"
    reg = FakeReg({("HKLM", sub): ('"' + CHROME + '"', 1)})
    check("value found under HKLM, quotes removed", ac.read_app_path("chrome.exe", reg) == CHROME)
    reg = FakeReg({("HKCU", sub): (r"C:\user\chrome.exe", 1), ("HKLM", sub): (CHROME, 1)})
    check("the per-user entry is read first", ac.read_app_path("chrome.exe", reg) == r"C:\user\chrome.exe")
    reg = FakeReg({})
    check("no entry -> None", ac.read_app_path("chrome.exe", reg) is None)
    reg = FakeReg({})
    check("a program name that is not chrome/brave is never looked up", ac.read_app_path("cmd.exe", reg) is None and reg.opened == [])
    reg = FakeReg({("HKLM", ac.APP_PATHS_KEY + "\\brave.exe"): ("%ProgramFiles%\\BraveSoftware\\Brave-Browser\\Application\\brave.exe", 2)})
    got = ac.read_app_path("brave.exe", reg)
    check("REG_EXPAND_SZ values are expanded", got is not None and "%" not in got and got.lower().endswith(r"\application\brave.exe"), str(got))
    reg = FakeReg({("HKLM", sub): (12345, 4)})
    check("a non-text value is ignored", ac.read_app_path("chrome.exe", reg) is None)


class TrapCtypes:
    def __init__(self):
        self.touched = []

    def __getattr__(self, name):
        self.touched.append(name)
        raise AssertionError(f"ctypes.{name} used")


def test_api_door():
    section("H. the Windows function door")
    check("ALLOWED_API is exactly the 9 functions (IsWindowEnabled added 2026-11-11)", {k: set(v) for k, v in ac.ALLOWED_API.items()} == {
        "user32": {"EnumWindows", "IsWindow", "IsWindowVisible", "GetWindow", "GetWindowThreadProcessId", "ShowWindow", "PostMessageW",
                   "IsWindowEnabled"},
        "kernel32": {"QueryFullProcessImageNameW"}})

    def change():
        ac.ALLOWED_API["user32"] = frozenset({"TerminateProcess"})
    check("ALLOWED_API cannot be changed at run time", raises(TypeError, change))
    trap = TrapCtypes()
    door = ac._Door(trap)
    for dll, name in [("kernel32", "TerminateProcess"), ("kernel32", "OpenProcess"), ("kernel32", "CreateProcessW"),
                      ("user32", "SendInput"), ("user32", "keybd_event"), ("user32", "SetForegroundWindow"),
                      ("user32", "SetWindowPos"), ("user32", "SendMessageW"), ("user32", "DestroyWindow"),
                      ("user32", "ShowWindowAsync"), ("user32", "PostQuitMessage"), ("shell32", "ShellExecuteW"),
                      ("kernel32", "QueryFullProcessImageNameW_x"), ("user32", "QueryFullProcessImageNameW")]:
        check(f"{dll}.{name} refused before ctypes is touched", raises(ac.ApiNotAllowed, door.fn, dll, name))
    check("...ctypes never touched", trap.touched == [])

    import ctypes

    class FakeFunc:
        restype = argtypes = None

    loaded = []

    class FakeDll:
        def __init__(self, name):
            loaded.append(name)

        def __getattr__(self, name):
            f = FakeFunc()
            self.__dict__[name] = f
            return f

    class FakeCt:
        def __getattr__(self, name):
            return getattr(ctypes, name)
        WinDLL = FakeDll

    door = ac._Door(FakeCt())
    for dll, names in ac.ALLOWED_API.items():
        for name in sorted(names):
            fn = door.fn(dll, name)
            check(f"{dll}.{name} loaded with its declared signature", fn.restype is door.signature(name)[0] and len(fn.argtypes) == len(door.signature(name)[1]))
    sig = {n: len(door.signature(n)[1]) for n in ["EnumWindows", "GetWindow", "GetWindowThreadProcessId", "ShowWindow", "PostMessageW",
                                                  "QueryFullProcessImageNameW", "IsWindowEnabled"]}
    check("argument counts match Microsoft's prototypes", sig == {"EnumWindows": 2, "GetWindow": 2, "GetWindowThreadProcessId": 2,
                                                                   "ShowWindow": 2, "PostMessageW": 4, "QueryFullProcessImageNameW": 4,
                                                                   "IsWindowEnabled": 1}, str(sig))
    check("each DLL loaded once", sorted(loaded) == ["kernel32", "user32"])


def test_real_ops_arguments():
    section("I. real operations pass the documented arguments (calls replaced by recorders)")
    import ctypes
    import _winapi
    check("constants agree with Python's own _winapi", ac.CREATE_NEW_CONSOLE == _winapi.CREATE_NEW_CONSOLE and ac.WAIT_TIMEOUT == _winapi.WAIT_TIMEOUT)
    check("Windows constants (Learn + pywin32)", (ac.GW_OWNER, ac.SW_MINIMIZE, ac.SW_RESTORE, ac.WM_CLOSE, ac.ERROR_ELEVATION_REQUIRED) == (4, 6, 9, 16, 740))
    calls = []
    results = {}

    class RecDoor(ac._Door):
        def fn(self, dll, name):
            ac.check_api(dll, name)

            def call(*args):
                calls.append((name, args))
                r = results.get(name, 1)
                return r(*args) if callable(r) else r
            return call
    w = ac._WindowOps(RecDoor(ctypes))
    w.minimize(0x10)
    w.restore(0x10)
    check("minimize/restore -> ShowWindow(hwnd, 6) / ShowWindow(hwnd, 9)", calls[-2:] == [("ShowWindow", (0x10, 6)), ("ShowWindow", (0x10, 9))])
    w.close(0x10)
    check("close -> PostMessageW(hwnd, WM_CLOSE=16, 0, 0)", calls[-1] == ("PostMessageW", (0x10, 16, 0, 0)))
    results["PostMessageW"] = 0
    check("PostMessageW failure (e.g. a higher-integrity window) -> OSError", raises(OSError, w.close, 0x10))
    results["GetWindow"] = None
    check("owner -> GetWindow(hwnd, GW_OWNER=4); NULL -> None", w.owner(0x10) is None and calls[-1] == ("GetWindow", (0x10, 4)))

    def pid_of(hwnd, pid_ref):
        pid_ref._obj.value = 4321
        return 77
    results["GetWindowThreadProcessId"] = pid_of
    check("process_id reads the process id through the out parameter", w.process_id(0x10) == 4321)
    results["GetWindowThreadProcessId"] = 0
    check("invalid window (thread id 0) -> None", w.process_id(0x10) is None)
    results["EnumWindows"] = 0
    check("EnumWindows failure -> OSError (so tracking cannot start)", raises(OSError, w.top_level_windows))
    results["EnumWindows"] = 1
    w.top_level_windows()
    args = calls[-1][1]
    check("EnumWindows gets a WNDENUMPROC callback and lParam 0", calls[-1][0] == "EnumWindows" and isinstance(args[0], ctypes._CFuncPtr) and args[1] == 0)

    class FakeWinapi:
        def __init__(self, error=None):
            self.error, self.calls = error, []

        def CreateProcess(self, *a):  # noqa: N802
            self.calls.append(("CreateProcess", a))
            if self.error:
                raise self.error
            return "HP", "HT", 4321, 99

        def CloseHandle(self, h):  # noqa: N802
            self.calls.append(("CloseHandle", (h,)))

        def WaitForSingleObject(self, h, ms):  # noqa: N802
            self.calls.append(("WaitForSingleObject", (h, ms)))
            return 258 if h == "RUNNING" else 0
    fw = FakeWinapi()
    p = ac._ProcessOps(RecDoor(ctypes), winapi=fw)
    handle, pid = p.start(CHROME)
    a = fw.calls[0][1]
    import subprocess
    check("CreateProcess(exe, '\"exe\"', None, None, False, CREATE_NEW_CONSOLE, None, exe folder, STARTUPINFO): no shell, no arguments",
          a[:8] == (CHROME, f'"{CHROME}"', None, None, False, 16, None, r"C:\Program Files\Google\Chrome\Application") and isinstance(a[8], subprocess.STARTUPINFO), str(a[:8]))
    check("returns the process handle and id; the thread handle is closed", (handle, pid) == ("HP", 4321) and ("CloseHandle", ("HT",)) in fw.calls)
    e740 = OSError("elevation")
    e740.winerror = 740
    p = ac._ProcessOps(RecDoor(ctypes), winapi=FakeWinapi(error=e740))
    try:
        p.start(CHROME)
        err = None
    except ac.LaunchFailed as e:
        err = e
    check("ERROR_ELEVATION_REQUIRED -> LaunchFailed(elevation=True)", err is not None and err.elevation)
    e2 = OSError("not found")
    e2.winerror = 2
    p = ac._ProcessOps(RecDoor(ctypes), winapi=FakeWinapi(error=e2))
    try:
        p.start(CHROME)
        err = None
    except ac.LaunchFailed as e:
        err = e
    check("any other start error -> LaunchFailed(elevation=False)", err is not None and not err.elevation)
    p = ac._ProcessOps(RecDoor(ctypes), winapi=fw)
    check("is_running uses WaitForSingleObject(handle, 0) == WAIT_TIMEOUT (not the 259 exit code)",
          p.is_running("RUNNING") and not p.is_running("DONE") and fw.calls[-1] == ("WaitForSingleObject", ("DONE", 0)))

    def image(handle, flags, buffer, size_ref):
        buffer.value = CHROME
        size_ref._obj.value = len(CHROME)
        return 1
    results["QueryFullProcessImageNameW"] = image
    check("image_path: QueryFullProcessImageNameW(handle, 0, buffer, &size) returns the Win32 path",
          p.image_path("HP") == CHROME and calls[-1][1][0] == "HP" and calls[-1][1][1] == 0)
    results["QueryFullProcessImageNameW"] = 0
    check("image_path failure -> OSError", raises(OSError, p.image_path, "HP"))


class OpenWindows(FakeWindows):
    """FakeWindows plus is_enabled (prop "enabled", default True: False = a dialog is open in that app)."""

    def is_enabled(self, h):
        return self._live(h) and self.w[h].get("enabled", True)

    def close(self, h):
        super().close(h)
        if self.w.get(h, {}).get("closes"):
            self.w[h]["exists"] = False


class PidPaths:
    """image_path_of_pid from a {pid: path} map; a missing pid -> OSError (e.g. access denied)."""

    def __init__(self, paths):
        self.paths, self.asked = dict(paths), []

    def image_path_of_pid(self, pid):
        self.asked.append(pid)
        if pid not in self.paths:
            raise OSError("cannot open process")
        return self.paths[pid]


WINRAR = r"C:\Program Files\WinRAR\WinRAR.exe"
OWN = 4242


def world(windows, paths=None):
    clock = Clock()
    return OpenWindows(clock, windows), PidPaths(paths or {200: WINRAR, 201: WINRAR, 300: CHROME, OWN: WINRAR,
                                                           400: r"C:\Users\Umer\Downloads\WinRAR.exe"})


def test_close_any_window():
    section("J. close an app's windows even if SAMMI did not open it (revision 2026-11-11)")
    for text, want in [("close winrar", "winrar"), ("Close WinRAR.", "winrar"), ("winrar band karo", "winrar"),
                       ("visual studio code band kar do", "visual studio code"), ("close chrome", "chrome"),
                       ("  CLOSE   Google  Chrome ", "google chrome")]:
        check(f"parse_close_command({text!r}) -> {want!r}", ac.parse_close_command(text) == want, str(ac.parse_close_command(text)))
    for text in ["close", "how do I close winrar?", "please close winrar", "close a b c d e", "minimize winrar", "", None,
                 "band karo", "kill winrar", "open winrar"]:
        check(f"parse_close_command({text!r}) -> None", ac.parse_close_command(text) is None, str(ac.parse_close_command(text)))

    w, p = world({
        "A": {"pid": 200}, "B": {"pid": 201},                    # two WinRAR processes (e.g. opened before SAMMI)
        "DLG": {"pid": 200, "owner": "A"},                       # a dialog (owned window): never a target
        "HID": {"pid": 200, "visible": False},                   # hidden window: ignored
        "BUSY": {"pid": 201, "enabled": False},                  # main window disabled by a "Save?" dialog
        "CHR": {"pid": 300},                                     # another program
        "MINE": {"pid": OWN},                                    # SAMMI's own process: never
        "FAKE": {"pid": 400},                                    # same file name, different path
        "NOPATH": {"pid": 500},                                  # path cannot be read: cannot prove it
    })
    closable, busy = ac.find_app_windows(WINRAR.lower(), w, p, own_pid=OWN)
    check("finds exactly the visible, unowned windows whose process path equals the validated path",
          sorted(closable) == [("A", 200), ("B", 201)], str(closable))
    check("a disabled window (dialog open) is reported busy, not closable", busy == [("BUSY", 201)], str(busy))
    check("dialogs, hidden windows, other programs, a same-named exe elsewhere, unreadable processes and SAMMI itself are ignored",
          not {h for h, _ in closable + busy} & {"DLG", "HID", "CHR", "MINE", "FAKE", "NOPATH"})
    check("each process path is read once per search", sorted(p.asked) == sorted(set(p.asked)), str(p.asked))
    check("finding touches nothing", w.actions == [])
    check("window list unreadable -> OSError (caller refuses)", raises(OSError, ac.find_app_windows, WINRAR, OpenWindows(Clock(), {}, enum_fails=True), p))

    w.w["A"]["closes"] = True
    r = ac.close_app_windows(WINRAR, closable, w, p, own_pid=OWN)
    check("close posts exactly one WM_CLOSE to each confirmed window and nothing else",
          r == ac.CloseReport(2, 0, 0) and w.actions == [("close", "A"), ("close", "B")], f"{r} {w.actions}")
    check("still_open counts the confirmed windows that still exist (B stayed open, e.g. asking to save)",
          ac.still_open(closable, w) == 1)

    w, p = world({"A": {"pid": 200}, "B": {"pid": 201}, "C": {"pid": 200}, "D": {"pid": 201}})
    targets, _ = ac.find_app_windows(WINRAR, w, p, own_pid=OWN)
    w.w["A"]["exists"] = False                    # gone before the yes
    w.w["B"]["enabled"] = False                   # a dialog opened in the meantime
    w.w["C"]["pid"] = 999                         # handle now belongs to another process
    w.add("NEW", pid=200)                         # appeared after the question: never added
    p.paths[201] = WINRAR
    r = ac.close_app_windows(WINRAR, targets, w, p, own_pid=OWN)
    check("windows that vanished, became busy or changed process are skipped; new windows are never added",
          r == ac.CloseReport(1, 0, 3) and w.actions == [("close", "D")], f"{r} {w.actions}")
    w, p = world({"A": {"pid": 200}})
    targets, _ = ac.find_app_windows(WINRAR, w, p, own_pid=OWN)
    p.paths[200] = CHROME                         # process id reused by another program
    check("the process path is re-checked right before closing", ac.close_app_windows(WINRAR, targets, w, p, own_pid=OWN) == ac.CloseReport(0, 0, 1) and w.actions == [])
    w, p = world({"A": {"pid": 200, "refuse_close": True}, "B": {"pid": 201}})
    targets, _ = ac.find_app_windows(WINRAR, w, p, own_pid=OWN)
    check("Windows refusing a request (e.g. an elevated app) is counted, the rest still get theirs",
          ac.close_app_windows(WINRAR, targets, w, p, own_pid=OWN) == ac.CloseReport(1, 1, 0))
    check("a target with SAMMI's own process id is never closed",
          ac.close_app_windows(WINRAR, [("MINE", OWN)], *world({"MINE": {"pid": OWN}}), own_pid=OWN) == ac.CloseReport(0, 0, 1))

    class Broken(OpenWindows):
        def is_window(self, h):
            raise RuntimeError("boom")
    check("still_open counts a window it cannot check as open (never claims closed)", ac.still_open([("A", 200)], Broken(Clock(), {})) == 1)

    m = ac.app_close_message
    check("message: all closed", m("WinRAR", ac.CloseReport(2), 0, 0) == "I asked WinRAR to close 2 windows. None of those WinRAR windows is open now.",
          m("WinRAR", ac.CloseReport(2), 0, 0))
    check("message: still open", m("WinRAR", ac.CloseReport(1), 0, 1) == "I asked WinRAR to close 1 window. 1 is still open (it may be asking you to save).",
          m("WinRAR", ac.CloseReport(1), 0, 1))
    msg = m("WinRAR", ac.CloseReport(1, 1, 1), 1, 2)
    check("message: refused + skipped + busy reported, never 'closed'",
          msg == "I asked WinRAR to close 1 window. Windows refused 1 close request. 1 window changed before I could close it, so I left it alone. "
                 "1 WinRAR window has a dialog open, so I left it for you. 2 are still open (it may be asking you to save).", msg)
    msg = m("WinRAR", ac.CloseReport(0, 2, 0), 0, 2)
    check("message: nothing sent", msg == "I did not send any close request to WinRAR. Windows refused 2 close requests. 2 are still open.", msg)

    import ctypes
    calls = []

    class RecDoor(ac._Door):
        def fn(self, dll, name):
            ac.check_api(dll, name)

            def call(*args):
                calls.append((name, args))
                return 0
            return call
    check("is_enabled -> IsWindowEnabled(hwnd); 0 -> False", ac._WindowOps(RecDoor(ctypes)).is_enabled(0x10) is False and calls[-1] == ("IsWindowEnabled", (0x10,)))

    class FakeWinapi:
        def __init__(self):
            self.calls = []

        def OpenProcess(self, access, inherit, pid):  # noqa: N802
            self.calls.append(("OpenProcess", access, inherit, pid))
            return "QH"

        def CloseHandle(self, h):  # noqa: N802
            self.calls.append(("CloseHandle", h))

    fw = FakeWinapi()
    ops = ac._ProcessOps(RecDoor(ctypes), winapi=fw)
    ops.image_path = lambda h: WINRAR if h == "QH" else None
    check("image_path_of_pid: OpenProcess(0x1000 query-only, no inherit, pid), read path, handle closed",
          ops.image_path_of_pid(200) == WINRAR and fw.calls == [("OpenProcess", 0x1000, False, 200), ("CloseHandle", "QH")], str(fw.calls))

    def fail(_h):
        raise OSError("no path")
    ops.image_path = fail
    fw.calls.clear()
    check("...the handle is closed even when reading the path fails", raises(OSError, ops.image_path_of_pid, 200) and fw.calls[-1] == ("CloseHandle", "QH"))


def main():
    for t in (test_module_shape, test_commands, test_tracking, test_control, test_installed_launcher, test_developer_wrapper,
              test_registry, test_api_door, test_real_ops_arguments, test_close_any_window):
        t()
    print(f"\n{passed} passed, {failed} failed, {skipped} skipped")
    if failed:
        raise SystemExit(1)
    print(f"All {passed} app_control tests passed.")


if __name__ == "__main__":
    main()
