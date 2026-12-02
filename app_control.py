"""
app_control.py -- Milestone 5.3: minimize, restore and close ONLY windows that SAMMI itself opened this session.

Ownership is proven by the PROCESS, not by timing or by the program name:
  1. SAMMI starts the exact, already-validated program itself (_winapi.CreateProcess: no shell, no arguments) and
     KEEPS the process handle. While SAMMI holds it, Windows cannot reuse that process id for another program.
  2. A window counts as SAMMI's only if: its owning process id == the id of the process SAMMI started and still holds;
     that process is still running; the program path read from SAMMI's OWN handle equals the expected path; it is a
     visible top-level window without an owner; it was NOT in the window list taken just before launching; and it
     appeared during the tracking period.
  3. Tracking period: windows are collected until 1 s passes without a new one (SETTLE_SECONDS), at most 5 s
     (TRACK_SECONDS). Then the set is FROZEN: windows created later are never added. Up to MAX_WINDOWS (10) qualifying
     windows are tracked; more than that -> NOTHING is tracked. Zero -> nothing is tracked.
     One process entry holds ONE process handle and the frozen set of its window handles.
  4. Before every minimize / restore / close: the process is checked (handle held, still running, same program path);
     if that fails, ALL its windows are dropped and the handle is released. Then EACH window is checked on its own
     (exists, same process id, visible, unowned); a window that fails is removed from the set by itself. The handle is
     released once, when the process fails or its last window is gone. Only windows that pass are acted on.
  5. If the started process exits or hands off to another process (browser already running, single-instance or Store
     app), nothing is tracked. The app still opens normally; it just cannot be controlled.
  6. If starting needs elevation (or fails in any other way before a process exists), the caller falls back to the
     existing untracked route (os.startfile / tools.run_action), exactly as before. A process that WAS started is never
     started a second time.
  7. Nothing is remembered after SAMMI exits (forget_all() releases every handle).
Close = posting WM_CLOSE to every verified window (like clicking each window's X: the app may ask to save, or treat it
as Cancel on a dialog). A posted request is NOT proof that the app closed: control() reports how many requests were
posted and refused, and open_window_count() reports what is still open afterwards. Never TerminateProcess, never input,
never any window outside the frozen set.

Revision (2026-11-11, approved by Umer): CLOSE also works for an app that SAMMI did not open (minimize / restore stay
limited to the tracker above). find_app_windows() lists the visible, unowned top-level windows whose process program
path (read with a query-only handle: _winapi.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION), closed at once) equals
the caller's validated path exactly; SAMMI's own process is never included. A disabled window (the app has a dialog
such as "Save changes?" open) is "busy" and gets nothing. close_app_windows() re-checks each window of the confirmed,
frozen list right before posting ONE WM_CLOSE to it; still_open() reports what is left. Dialogs are never touched.

This module decides nothing about permissions (main.py + permissions.py do, Phase B) and logs nothing.
Windows calls (verified 2026-11-10 against Microsoft Learn; constants also in pywin32 win32con/winerror; CreateProcess
usage as in CPython's own subprocess.py):
  user32: EnumWindows, IsWindow, IsWindowVisible, GetWindow (GW_OWNER 4), GetWindowThreadProcessId, ShowWindow
          (SW_MINIMIZE 6, SW_RESTORE 9; its return value is the previous visibility, not success), PostMessageW (WM_CLOSE 16)
  kernel32: QueryFullProcessImageNameW (flags 0 = Win32 path)
  _winapi (stdlib): CreateProcess (CREATE_NEW_CONSOLE 16), WaitForSingleObject (WAIT_TIMEOUT 258; used instead of the
          STILL_ACTIVE exit code, which a program can return on purpose), CloseHandle
Only the functions in ALLOWED_API can ever be loaded through ctypes; the list is checked BEFORE ctypes is used.
ctypes, _winapi and winreg are imported only inside the functions that need them.
"""

import os
import time
from types import MappingProxyType

CONTROLLABLE_DEVELOPER_APPS = MappingProxyType({"chrome": "chrome.exe", "brave": "brave.exe"})
TRACK_SECONDS = 5.0     # longest tracking period (approved by Umer)
SETTLE_SECONDS = 1.0    # stop collecting once this long has passed without a new window (approved by Umer)
POLL_SECONDS = 0.2
MAX_WINDOWS = 10        # more qualifying windows than this -> nothing is tracked (approved by Umer)
ACTIONS = frozenset({"minimize", "restore", "close"})

GW_OWNER = 4
SW_MINIMIZE = 6
SW_RESTORE = 9
WM_CLOSE = 0x0010
ERROR_ELEVATION_REQUIRED = 740
WAIT_TIMEOUT = 258
CREATE_NEW_CONSOLE = 0x00000010
APP_PATHS_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000  # read the program path only: cannot end, change or read the process
MAX_NAME_WORDS = 4
ALLOWED_API = MappingProxyType({
    "user32": frozenset({"EnumWindows", "IsWindow", "IsWindowVisible", "GetWindow", "GetWindowThreadProcessId",
                         "ShowWindow", "PostMessageW", "IsWindowEnabled"}),
    "kernel32": frozenset({"QueryFullProcessImageNameW"}),
})


class LaunchFailed(Exception):
    """No process was started (or the window list could not be read before starting). The caller uses the old route."""

    def __init__(self, elevation=False):
        super().__init__("elevation required" if elevation else "launch failed")
        self.elevation = elevation


class NotOwned(Exception):
    """No window of this app that SAMMI provably opened in this session."""


class ApiNotAllowed(Exception):
    """A Windows function outside ALLOWED_API was requested. Raised before anything is loaded."""


def norm_path(path):
    return os.path.normcase(os.path.abspath(str(path)))


# ---- commands ------------------------------------------------------------------------------
_VERBS_BEFORE = {"minimize": "minimize", "minimise": "minimize", "restore": "restore", "close": "close"}
_VERBS_AFTER = {"minimize karo": "minimize", "minimise karo": "minimize", "restore karo": "restore",
                "band karo": "close", "band kar do": "close"}


def normalize_command(text):
    if not isinstance(text, str):
        return ""
    t = text.replace(chr(0x2019), "'").replace(chr(0x2018), "'").lower()
    t = " ".join(t.split())
    return t.rstrip("?.! ").strip()


def parse_control_command(text, known_names):
    """(action, name) for exactly 'minimize|restore|close <name>' or '<name> minimize karo|restore karo|band karo|
    band kar do', where <name> is one of `known_names` exactly (no typo matching). Anything else -> None."""
    t = normalize_command(text)
    names = {str(n).lower() for n in known_names}
    first, _, rest = t.partition(" ")
    if first in _VERBS_BEFORE and rest in names:
        return _VERBS_BEFORE[first], rest
    for tail, action in _VERBS_AFTER.items():
        if t.endswith(" " + tail):
            name = t[: -len(tail) - 1]
            if name in names:
                return action, name
    return None


# ---- the tracker ---------------------------------------------------------------------------
class _Process:
    """One process SAMMI started: ONE retained handle and the FROZEN set of its tracked window handles."""
    __slots__ = ("key", "exe", "handle", "pid", "hwnds")

    def __init__(self, key, exe, handle, pid, hwnds):
        self.key, self.exe, self.handle, self.pid = key, exe, handle, pid
        self.hwnds = set(hwnds)


class ControlResult:
    """What a control action did. For close, `requested` counts WM_CLOSE requests Windows ACCEPTED -- not windows that
    actually closed (the app decides that); `refused` counts requests Windows did not accept."""
    __slots__ = ("action", "requested", "refused")

    def __init__(self, action, requested, refused=0):
        self.action, self.requested, self.refused = action, requested, refused

    def __eq__(self, other):
        return isinstance(other, ControlResult) and (self.action, self.requested, self.refused) == (other.action, other.requested, other.refused)

    def __repr__(self):
        return f"ControlResult({self.action!r}, requested={self.requested}, refused={self.refused})"


def close_message(label, result, still_open):
    """Honest wording for a close request: never says the app closed unless no tracked window is left open."""
    asked = result.requested
    word = "window" if asked == 1 else "windows"
    parts = [f"I asked {label} to close {asked} {word}."] if asked else []
    if result.refused:
        parts.append(f"Windows refused {result.refused} close request{'s' if result.refused != 1 else ''}.")
    if still_open:
        parts.append(f"{still_open} still open{' (it may be asking you to save)' if asked else ''}.")
    elif asked:
        parts.append(f"No {label} window that I opened is open now.")
    return " ".join(parts) if parts else f"I could not ask {label} to close."


# ---- closing a running app's windows, opened by SAMMI or not (revision 2026-11-11) ----------
def parse_close_command(text):
    """The app name in exactly 'close <name>' or '<name> band karo|band kar do' (1-4 words), else None.
    The caller decides whether the name is really an app (otherwise the sentence goes to Gemini as before)."""
    t = normalize_command(text)
    first, _, rest = t.partition(" ")
    name = rest if first == "close" else None
    if name is None:
        for tail in ("band karo", "band kar do"):
            if t.endswith(" " + tail):
                name = t[: -len(tail) - 1]
                break
    if not name or not 1 <= len(name.split()) <= MAX_NAME_WORDS:
        return None
    return name


class CloseReport:
    """requested = WM_CLOSE requests Windows accepted (not proof of closing); refused = requests Windows did not
    accept; skipped = confirmed windows that failed the re-check (gone, changed or now busy) and got nothing."""
    __slots__ = ("requested", "refused", "skipped")

    def __init__(self, requested=0, refused=0, skipped=0):
        self.requested, self.refused, self.skipped = requested, refused, skipped

    def __eq__(self, other):
        return isinstance(other, CloseReport) and (self.requested, self.refused, self.skipped) == (other.requested, other.refused, other.skipped)

    def __repr__(self):
        return f"CloseReport(requested={self.requested}, refused={self.refused}, skipped={self.skipped})"


def _pid_path(processes, pid):
    try:
        return norm_path(processes.image_path_of_pid(pid))
    except Exception:  # noqa: BLE001  path cannot be read -> cannot prove it is the app
        return None


def find_app_windows(exe, windows, processes, own_pid=None):
    """Windows of the program at `exe` (already validated by the caller): visible, unowned top-level windows whose
    process path equals `exe` exactly, never SAMMI's own process. Returns (closable, busy): lists of (hwnd, pid);
    busy = disabled windows (a dialog is open in that app). Raises OSError if the window list cannot be read."""
    exe_n = norm_path(exe)
    own = os.getpid() if own_pid is None else own_pid
    paths, closable, busy = {}, [], []
    for hwnd in windows.top_level_windows():
        try:
            pid = windows.process_id(hwnd)
            if not pid or pid == own or not windows.is_visible(hwnd) or windows.owner(hwnd):
                continue
            if pid not in paths:
                paths[pid] = _pid_path(processes, pid)
            if paths[pid] != exe_n:
                continue
            (closable if windows.is_enabled(hwnd) else busy).append((hwnd, pid))
        except Exception:  # noqa: BLE001  a window that cannot be checked is left alone
            continue
    return closable, busy


def close_app_windows(exe, targets, windows, processes, own_pid=None):
    """Post ONE WM_CLOSE to each window of the confirmed list `targets` (from find_app_windows) that still passes every
    check right now; nothing else is ever touched. Returns a CloseReport."""
    exe_n = norm_path(exe)
    own = os.getpid() if own_pid is None else own_pid
    report = CloseReport()
    for hwnd, pid in targets:
        try:
            ok = bool(pid != own and windows.is_window(hwnd) and windows.process_id(hwnd) == pid and windows.is_visible(hwnd)
                      and not windows.owner(hwnd) and windows.is_enabled(hwnd) and _pid_path(processes, pid) == exe_n)
        except Exception:  # noqa: BLE001
            ok = False
        if not ok:
            report.skipped += 1
            continue
        try:
            windows.close(hwnd)
            report.requested += 1
        except OSError:
            report.refused += 1
    return report


def still_open(targets, windows):
    """How many of the confirmed windows still exist with the same process id. Unknown counts as open."""
    count = 0
    for hwnd, pid in targets:
        try:
            if windows.is_window(hwnd) and windows.process_id(hwnd) == pid:
                count += 1
        except Exception:  # noqa: BLE001
            count += 1
    return count


def _n(count, one, many):
    return f"{count} {one if count == 1 else many}"


def app_close_message(label, report, busy, still):
    """Honest wording: says what was sent and what is still open; never claims a close that did not happen."""
    parts = []
    if report.requested:
        parts.append(f"I asked {label} to close {_n(report.requested, 'window', 'windows')}.")
    else:
        parts.append(f"I did not send any close request to {label}.")
    if report.refused:
        parts.append(f"Windows refused {_n(report.refused, 'close request', 'close requests')}.")
    if report.skipped:
        them = "it" if report.skipped == 1 else "them"
        parts.append(f"{_n(report.skipped, 'window', 'windows')} changed before I could close {them}, so I left {them} alone.")
    if busy:
        them = "it" if busy == 1 else "them"
        parts.append(f"{_n(busy, label + ' window has', label + ' windows have')} a dialog open, so I left {them} for you.")
    if still:
        parts.append(f"{_n(still, 'is', 'are')} still open{' (it may be asking you to save)' if report.requested else ''}.")
    elif report.requested:
        parts.append(f"None of those {label} windows is open now.")
    return " ".join(parts)


class AppTracker:
    """Session-only list of processes SAMMI started, each with its frozen set of provably-owned windows.
    `windows` and `processes` are the Windows operations (real ones are created on first use; tests pass fakes)."""

    def __init__(self, windows=None, processes=None, clock=time.monotonic, sleep=time.sleep,
                 track_seconds=TRACK_SECONDS, settle_seconds=SETTLE_SECONDS, poll_seconds=POLL_SECONDS,
                 max_windows=MAX_WINDOWS):
        self._windows, self._processes = windows, processes
        self._clock, self._sleep = clock, sleep
        self.track_seconds, self.settle_seconds, self.poll_seconds = track_seconds, settle_seconds, poll_seconds
        self.max_windows = max_windows
        self._procs = []

    @property
    def windows(self):
        if self._windows is None:
            self._windows = _WindowOps()
        return self._windows

    @property
    def processes(self):
        if self._processes is None:
            self._processes = _ProcessOps()
        return self._processes

    def tracked_count(self, key=None):
        """Number of tracked windows (as last verified; call open_window_count() to re-check now)."""
        return sum(len(p.hwnds) for p in self._procs if key is None or p.key == key)

    def process_count(self, key=None):
        return sum(1 for p in self._procs if key is None or p.key == key)

    def launch_and_track(self, key, exe):
        """Start `exe` (already validated by the caller) and track its new windows if ownership is proven.
        Returns (tracked, reason). Raises LaunchFailed ONLY if no process was started; after a process exists this
        never raises an ordinary exception (so the caller never starts the app twice)."""
        exe_n = norm_path(exe)
        try:
            before = set(self.windows.top_level_windows())
        except Exception as e:  # noqa: BLE001  cannot prove anything: let the caller use the old route
            raise LaunchFailed() from e
        handle, pid = self.processes.start(exe)  # LaunchFailed if no process
        keep = False
        try:
            try:
                if norm_path(self.processes.image_path(handle)) != exe_n:
                    return False, "the started program is not the expected one"
                proc = _Process(key, exe_n, handle, pid, ())
                hwnds, reason = self._collect(proc, before)
            except Exception:  # noqa: BLE001  app is open; it simply is not tracked
                return False, "the windows could not be checked"
            if not hwnds:
                return False, reason
            proc.hwnds = set(hwnds)  # frozen from here on: nothing is ever added
            self._procs.append(proc)
            keep = True
            return True, "tracked"
        finally:
            if not keep:
                self._close_handle(handle)

    def _candidate(self, hwnd, pid, before):
        if hwnd in before:
            return False
        w = self.windows
        return w.process_id(hwnd) == pid and w.is_visible(hwnd) and not w.owner(hwnd)

    def _collect(self, proc, before):
        """Collect the new windows of `proc` until SETTLE_SECONDS pass without a new one (at most TRACK_SECONDS).
        Returns (set_of_hwnds, reason); an empty set means nothing is tracked."""
        deadline = self._clock() + self.track_seconds
        seen = set()
        last_new = None
        while True:
            if not self.processes.is_running(proc.handle):
                return set(), "the started program handed off or closed, so ownership cannot be proven"
            for hwnd in self.windows.top_level_windows():
                if hwnd not in seen and self._candidate(hwnd, proc.pid, before):
                    seen.add(hwnd)
                    last_new = self._clock()
            if len(seen) > self.max_windows:
                return set(), f"more than {self.max_windows} new windows appeared, so I track none of them"
            now = self._clock()
            if (seen and now - last_new >= self.settle_seconds) or now >= deadline:
                break
            self._sleep(self.poll_seconds)
        if not seen:
            return set(), "no new window of that program appeared in time"
        if not self._process_ok(proc):
            return set(), "the started program could not be confirmed"
        confirmed = {h for h in seen if self._window_ok(proc, h)}
        if not confirmed:
            return set(), "the windows disappeared before they could be confirmed"
        return confirmed, "tracked"

    def _process_ok(self, proc):
        p = self.processes
        return bool(proc.handle is not None and p.is_running(proc.handle) and norm_path(p.image_path(proc.handle)) == proc.exe)

    def _window_ok(self, proc, hwnd):
        w = self.windows
        return bool(w.is_window(hwnd) and w.process_id(hwnd) == proc.pid and w.is_visible(hwnd) and not w.owner(hwnd))

    def _close_handle(self, handle):
        try:
            self.processes.close(handle)
        except Exception:  # noqa: BLE001
            pass

    def _release(self, proc):
        """Forget a process entry and release its handle exactly once."""
        if proc in self._procs:
            self._procs.remove(proc)
        if proc.handle is not None:
            handle, proc.handle = proc.handle, None
            self._close_handle(handle)
        proc.hwnds.clear()

    def verified_windows(self, key):
        """Re-check every tracked process and window of `key` NOW. Drops what fails (a single window on its own; all
        windows plus the handle if the process fails or its last window is gone). Returns [(process, hwnd), ...]."""
        result = []
        for proc in [p for p in self._procs if p.key == key]:
            try:
                ok = self._process_ok(proc)
            except Exception:  # noqa: BLE001
                ok = False
            if not ok:
                self._release(proc)
                continue
            for hwnd in sorted(proc.hwnds, key=str):
                try:
                    ok = self._window_ok(proc, hwnd)
                except Exception:  # noqa: BLE001
                    ok = False
                if ok:
                    result.append((proc, hwnd))
                else:
                    proc.hwnds.discard(hwnd)
            if not proc.hwnds:
                self._release(proc)
        return result

    def open_window_count(self, key):
        """How many tracked windows of `key` are provably still open right now (used after a close request)."""
        return len(self.verified_windows(key))

    def control(self, key, action):
        """minimize / restore / close every verified tracked window of `key`. Returns a ControlResult.
        Raises NotOwned if there is none (nothing is touched). Never touches a window outside the frozen sets."""
        if action not in ACTIONS:
            raise ValueError(action)
        targets = self.verified_windows(key)
        if not targets:
            raise NotOwned(key)
        if action == "close":
            requested = refused = 0
            for _proc, hwnd in targets:
                try:
                    self.windows.close(hwnd)
                    requested += 1
                except OSError:
                    refused += 1
            return ControlResult("close", requested, refused)
        for _proc, hwnd in targets:
            if action == "minimize":
                self.windows.minimize(hwnd)
            else:
                self.windows.restore(hwnd)
        return ControlResult(action, len(targets))

    def forget_all(self):
        """Release every handle (SAMMI exits). Nothing is kept for the next session."""
        for proc in list(self._procs):
            self._release(proc)


# ---- launch routes -------------------------------------------------------------------------
def tracked_launcher(tracker, key, startfile=None):
    """For tools.open_installed_app(..., launcher=...): receives the path tools.py has ALREADY validated.
    Tracked launch; if no process could be started (elevation needed or any start error) -> os.startfile exactly as
    before (untracked)."""
    def launch(real_path):
        try:
            tracker.launch_and_track(key, real_path)
        except LaunchFailed:
            (startfile or os.startfile)(real_path)
    return launch


def read_app_path(exe_name, winreg_module=None):
    """The registered App Paths program for chrome.exe / brave.exe (read only), or None."""
    if exe_name not in CONTROLLABLE_DEVELOPER_APPS.values():
        return None
    if winreg_module is None:
        import winreg as winreg_module
    reg = winreg_module
    sub = APP_PATHS_KEY + "\\" + exe_name
    for root in (reg.HKEY_CURRENT_USER, reg.HKEY_LOCAL_MACHINE):
        try:
            with reg.OpenKey(root, sub) as k:
                value, kind = reg.QueryValueEx(k, "")
        except OSError:
            continue
        if isinstance(value, str):
            value = value.strip().strip('"')
            if kind == getattr(reg, "REG_EXPAND_SZ", 2):
                value = os.path.expandvars(value)
            if value:
                return value
    return None


def open_developer_app(action, tracker, run_action, validate, read_path=read_app_path):
    """Replacement for the `run` callback of developer apps (main.py, Phase B). Runs only AFTER the permission gate.
    Tracks chrome/brave when every check passes; in EVERY other case it calls run_action(action) unchanged
    (today's cmd /c start route). `validate` is tools.validate_installed_target (M4 checks, unchanged)."""
    key = action.get("key") if isinstance(action, dict) else None
    exe_name = CONTROLLABLE_DEVELOPER_APPS.get(key)
    if not isinstance(action, dict) or action.get("kind") != "app" or exe_name is None:
        return run_action(action)
    try:
        path = read_path(exe_name)
        if not path or os.path.basename(path).lower() != exe_name:
            return run_action(action)
        ok, _why, canon = validate(path)
        if not ok or not canon or os.path.basename(str(canon)).lower() != exe_name:
            return run_action(action)
    except Exception:  # noqa: BLE001  any doubt: today's route
        return run_action(action)
    try:
        tracker.launch_and_track(key, canon)
    except LaunchFailed:
        return run_action(action)
    return True, f"Opening {action.get('label') or key}."  # M11 (2026-11-25, Umer: "don't talk too much")


# ---- real Windows operations ---------------------------------------------------------------
def check_api(dll, name):
    allowed = ALLOWED_API.get(dll)
    if allowed is None or name not in allowed:
        raise ApiNotAllowed(f"{dll}.{name} is not an allowed app-control function")


class _Door:
    """Loads Windows functions through ctypes, but only those in ALLOWED_API (checked first)."""

    def __init__(self, ct=None):
        self._ct = ct
        self._dlls = {}
        self._cache = {}

    @property
    def ct(self):
        if self._ct is None:
            import ctypes
            self._ct = ctypes
        return self._ct

    def enum_proc_type(self):
        ct = self.ct
        return ct.WINFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_ssize_t)

    def signature(self, name):
        ct = self.ct
        h = ct.c_void_p
        return {
            "EnumWindows": (ct.c_int, [self.enum_proc_type(), ct.c_ssize_t]),
            "IsWindow": (ct.c_int, [h]),
            "IsWindowVisible": (ct.c_int, [h]),
            "GetWindow": (h, [h, ct.c_uint]),
            "GetWindowThreadProcessId": (ct.c_uint32, [h, ct.POINTER(ct.c_uint32)]),
            "ShowWindow": (ct.c_int, [h, ct.c_int]),
            "PostMessageW": (ct.c_int, [h, ct.c_uint, ct.c_size_t, ct.c_ssize_t]),
            "IsWindowEnabled": (ct.c_int, [h]),
            "QueryFullProcessImageNameW": (ct.c_int, [h, ct.c_uint32, ct.c_wchar_p, ct.POINTER(ct.c_uint32)]),
        }[name]

    def fn(self, dll, name):
        check_api(dll, name)
        key = (dll, name)
        if key not in self._cache:
            if dll not in self._dlls:
                self._dlls[dll] = self.ct.WinDLL(dll)
            f = getattr(self._dlls[dll], name)
            f.restype, f.argtypes = self.signature(name)
            self._cache[key] = f
        return self._cache[key]


class _WindowOps:
    def __init__(self, door=None):
        self.door = door or _Door()

    def top_level_windows(self):
        found = []
        proto = self.door.enum_proc_type()

        def collect(hwnd, _lparam):
            found.append(hwnd)
            return 1

        callback = proto(collect)  # kept alive for the whole call
        if not self.door.fn("user32", "EnumWindows")(callback, 0):
            raise OSError("EnumWindows failed")
        return found

    def process_id(self, hwnd):
        ct = self.door.ct
        pid = ct.c_uint32(0)
        if not self.door.fn("user32", "GetWindowThreadProcessId")(hwnd, ct.byref(pid)):
            return None
        return pid.value

    def is_window(self, hwnd):
        return bool(self.door.fn("user32", "IsWindow")(hwnd))

    def is_visible(self, hwnd):
        return bool(self.door.fn("user32", "IsWindowVisible")(hwnd))

    def owner(self, hwnd):
        return self.door.fn("user32", "GetWindow")(hwnd, GW_OWNER) or None

    def is_enabled(self, hwnd):
        return bool(self.door.fn("user32", "IsWindowEnabled")(hwnd))

    def minimize(self, hwnd):
        self.door.fn("user32", "ShowWindow")(hwnd, SW_MINIMIZE)  # return value = previous visibility, not success

    def restore(self, hwnd):
        self.door.fn("user32", "ShowWindow")(hwnd, SW_RESTORE)

    def close(self, hwnd):
        if not self.door.fn("user32", "PostMessageW")(hwnd, WM_CLOSE, 0, 0):
            raise OSError("Windows did not accept the close request")


class _ProcessOps:
    def __init__(self, door=None, winapi=None):
        self.door = door or _Door()
        self._winapi = winapi

    @property
    def winapi(self):
        if self._winapi is None:
            import _winapi
            self._winapi = _winapi
        return self._winapi

    def start(self, exe):
        """Start exactly `exe`: no shell, no arguments, its own folder as working folder. Returns (handle, pid)."""
        import subprocess  # only for its STARTUPINFO attribute holder, exactly what CPython passes; Popen is not used
        w = self.winapi
        try:
            hp, ht, pid, _tid = w.CreateProcess(exe, f'"{exe}"', None, None, False, CREATE_NEW_CONSOLE, None,
                                               os.path.dirname(exe) or None, subprocess.STARTUPINFO())
        except OSError as e:
            raise LaunchFailed(elevation=getattr(e, "winerror", None) == ERROR_ELEVATION_REQUIRED) from e
        try:
            w.CloseHandle(ht)
        except OSError:
            pass
        return hp, pid

    def is_running(self, handle):
        return self.winapi.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT

    def close(self, handle):
        self.winapi.CloseHandle(handle)

    def image_path(self, handle):
        ct = self.door.ct
        size = ct.c_uint32(32768)
        buffer = ct.create_unicode_buffer(size.value)
        if not self.door.fn("kernel32", "QueryFullProcessImageNameW")(handle, 0, buffer, ct.byref(size)):
            raise OSError("QueryFullProcessImageNameW failed")
        return buffer.value

    def image_path_of_pid(self, pid):
        """Program path of ANY process id, through a query-only handle that is always closed again."""
        w = self.winapi
        handle = w.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        try:
            return self.image_path(handle)
        finally:
            w.CloseHandle(handle)
