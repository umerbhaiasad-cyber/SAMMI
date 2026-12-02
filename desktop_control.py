"""
desktop_control.py -- Dexter plan Phase D/I (2026-11-27): windows, media keys and volume by voice.

What it can do (all of it only ARRANGES or PRESSES keys a person could press; nothing is closed, deleted or sent):
  * side_by_side(app_a, app_b) -- app A on the left half, app B on the right half of the screen
  * maximize(app), focus(app)   -- maximize / bring to the front ONE window of a known app
  * show_desktop()              -- Win+D (all windows go down);  restore_all() -- Win+Shift+M (they come back)
  * media(action)               -- the keyboard's media keys: play_pause, next, previous (YouTube in Chrome, VLC ...)
  * volume(action, value)       -- the keyboard's volume keys: up, down, mute (toggles), set <0-100>. Decision D3
                                   (2026-11-27, Umer): volume change by voice is allowed. laptop_control.py stays
                                   READ-ONLY (it is only used to read the level before "set to N").
Only apps in KNOWN_APPS can be arranged; a window is found by its program file name (chrome.exe ...), so a spoken name
can never pick some other program. Closing stays where it was (app_control.py, asks every time).
Windows only (user32 through ctypes); every Windows call is injectable for tests. Never raises.

2026-12-01 (Umer's live test; approved by Umer before the change):
  * side_by_side waits a few seconds for windows that are just opening (dexter.py opens a missing app first), and
    side_by_side_one(app) puts app next to the window that was in front ("open youtube", then "put VS Code side by side").
  * minimize(target): a window of a known app (not only the ones SAMMI opened), "this window" (the front window that
    is not SAMMI) or SAMMI's own window ("minimize your tab"). Minimize only hides a window; nothing is closed.
"""

import ctypes
import os
import re
import time

# app key -> (spoken names, program file names)
KNOWN_APPS = {
    "chrome": (("chrome", "google chrome", "crome"), ("chrome.exe",)),
    "brave": (("brave",), ("brave.exe",)),
    "edge": (("edge", "microsoft edge"), ("msedge.exe",)),
    "vscode": (("vs code", "vscode", "visual studio code", "code", "vs court", "vs cord", "vs coat", "vs cold", "vs cod",
                "vs codes", "bs code", "v s code", "visual code"), ("code.exe",)),
    "whatsapp": (("whatsapp", "whats app"), ("whatsapp.exe", "whatsapp.root.exe")),
    "explorer": (("file explorer", "explorer", "files", "folder"), ("explorer.exe",)),
    "notepad": (("notepad",), ("notepad.exe",)),
    "vlc": (("vlc", "vlc player", "media player"), ("vlc.exe",)),
    "steam": (("steam",), ("steam.exe", "steamwebhelper.exe")),
    "capcut": (("capcut", "cap cut"), ("capcut.exe",)),
    "wps": (("wps", "wps office", "word", "excel"), ("wps.exe", "et.exe", "wpp.exe", "wpsoffice.exe")),
    "thunderbird": (("thunderbird", "email app", "mail app"), ("thunderbird.exe",)),
    "sammi": (("sammi", "sammy"), ("python.exe", "pythonw.exe")),
    # 2026-12-01 (Umer's live test): the Claude app ("open Claude" is often heard as "open cloud"), and YouTube = a
    # browser window whose title says YouTube ("open youtube and vs code side by side").
    "claude": (("claude", "cloud", "clod", "clawed", "claud", "claude app", "cloud app"), ("claude.exe",)),
    "youtube": (("youtube", "you tube"), ("chrome.exe", "msedge.exe", "brave.exe", "firefox.exe")),
}
# A window of these keys must also have this word in its title (lower case).
TITLE_WORD = {"sammi": "sammi", "youtube": "youtube"}

VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2,
      "mute": 0xAD, "down": 0xAE, "up": 0xAF}
VK_LWIN, VK_SHIFT, VK_MENU, VK_D, VK_M = 0x5B, 0x10, 0x12, 0x44, 0x4D
KEYEVENTF_KEYUP = 0x0002
VOLUME_STEP = 2            # one volume key press = 2 percent on Windows
VOLUME_PRESSES = 5         # "volume up" = 10 percent
SW_RESTORE, SW_MAXIMIZE, SW_MINIMIZE = 9, 3, 6
GW_OWNER, GWL_EXSTYLE, WS_EX_TOOLWINDOW, DWMWA_CLOAKED = 4, -20, 0x00000080, 14
FRONT = "front"            # minimize(FRONT): the window in front that is not SAMMI
POLL_S = 0.3               # how often a just-opened window is looked for

MSG_NO_WINDOW = "I can't see a {label} window right now."
MSG_NO_OTHER_WINDOW = "I can't see another window to put next to {label}."
MSG_NOTHING_TO_MINIMIZE = "I can't see a window to minimize."
MSG_SELF_MINIMIZED = "Okay, I'm minimized. I'm still listening."
MSG_UNKNOWN_APP = "I can only arrange windows of apps I know, like Chrome, VS Code, WhatsApp or File Explorer."
MSG_FAILED = "Windows did not let me do that."
MEDIA_DONE = {"play_pause": "Done.", "next": "Next one.", "previous": "Going back.", "stop": "Stopped."}

_LABELS = {"chrome": "Chrome", "brave": "Brave", "edge": "Edge", "vscode": "VS Code", "whatsapp": "WhatsApp",
           "explorer": "File Explorer", "notepad": "Notepad", "vlc": "VLC", "steam": "Steam", "capcut": "CapCut",
           "wps": "WPS Office", "thunderbird": "Thunderbird", "sammi": "SAMMI", "claude": "Claude",
           "youtube": "YouTube"}


def label(key):
    return _LABELS.get(key, key)


def app_key(spoken):
    """'chrome' for 'Google Chrome' / 'chrome browser'; None if not a known app."""
    t = " ".join(re.sub(r"[^a-z0-9 ]", " ", str(spoken or "").lower()).split())
    t = re.sub(r"^(?:the|my)\s+", "", t)
    t = " ".join(re.sub(r"\b(?:app|window|browser)\b", " ", t).split())
    for key, (names, _exes) in KNOWN_APPS.items():
        if t == key or t in names:
            return key
    return None


# ---- Windows calls (replaceable in tests) ------------------------------------------------------------------------
class Win:
    """The few user32/kernel32 calls used here. Tests pass a fake with the same methods."""

    def __init__(self):
        self.user32 = ctypes.windll.user32
        self.kernel32 = ctypes.windll.kernel32

    def windows(self):
        """[(hwnd, exe_name_lower, title)] of visible top-level windows with a title."""
        from ctypes import wintypes
        found = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def each(hwnd, _lp):
            if not self.user32.IsWindowVisible(hwnd):
                return True
            n = self.user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            self.user32.GetWindowTextW(hwnd, buf, n + 1)
            pid = wintypes.DWORD()
            self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.append((int(hwnd), self._exe(pid.value), buf.value))
            return True

        self.user32.EnumWindows(proto(each), 0)
        return found

    def _exe(self, pid):
        from ctypes import wintypes
        handle = self.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(520)
            buf = ctypes.create_unicode_buffer(520)
            if self.kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return buf.value.replace("/", "\\").rsplit("\\", 1)[-1].lower()
            return ""
        finally:
            self.kernel32.CloseHandle(handle)

    def work_area(self):
        from ctypes import wintypes
        rect = wintypes.RECT()
        self.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
        return rect.left, rect.top, rect.right, rect.bottom

    def show(self, hwnd, cmd):
        return bool(self.user32.ShowWindow(hwnd, cmd)) or True

    def move(self, hwnd, x, y, w, h):
        return bool(self.user32.SetWindowPos(hwnd, 0, x, y, w, h, 0x0040))  # SWP_SHOWWINDOW

    def front(self, hwnd):
        self.key(VK_MENU, up=False)  # the Alt trick lets a background program bring a window to the front
        self.key(VK_MENU, up=True)
        return bool(self.user32.SetForegroundWindow(hwnd))

    def is_minimized(self, hwnd):
        return bool(self.user32.IsIconic(hwnd))

    def app_windows(self):
        """[(hwnd, pid, exe_name_lower, title)] of real app windows, front to back: visible, titled, not owned by
        another window, not a tool window, not a hidden ("cloaked") Store app window."""
        from ctypes import wintypes
        found = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def each(hwnd, _lp):
            try:
                if not self.user32.IsWindowVisible(hwnd) or self.user32.GetWindow(hwnd, GW_OWNER):
                    return True
                if self.user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
                    return True
                cloaked = wintypes.DWORD(0)
                ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked),
                                                           ctypes.sizeof(cloaked))
                if cloaked.value:
                    return True
                n = self.user32.GetWindowTextLengthW(hwnd)
                if n <= 0:
                    return True
                buf = ctypes.create_unicode_buffer(n + 1)
                self.user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value == "Program Manager":
                    return True
                pid = wintypes.DWORD()
                self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                found.append((int(hwnd), int(pid.value), self._exe(pid.value), buf.value))
            except Exception:  # noqa: BLE001  one odd window never stops the list
                pass
            return True

        self.user32.EnumWindows(proto(each), 0)
        return found

    def minimize_window(self, hwnd):
        self.user32.ShowWindow(hwnd, SW_MINIMIZE)  # return value = previous visibility, not success
        return True

    def key(self, vk, up=False):
        self.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP if up else 0, 0)


_win = None
MSG_NOT_HERE = "Window and key control works only in the SAMMI app itself."


class NotHere(Exception):
    """Raised instead of touching real windows or keys outside the real app."""


def _live():
    """True only in the real app (main.py / sammi_gui.py / sammi_runtime.py), like the microphone features."""
    try:
        import gmail_send
        return bool(gmail_send.live_allowed())
    except Exception:  # noqa: BLE001
        return False


def _get_win(win):
    """The Windows layer. Outside the real app (tests, tools) the REAL layer is never used: a test passes its own fake
    or sets desktop_control._win; otherwise NotHere is raised and nothing is pressed or moved (2026-11-27: a direct,
    unguarded test run once pressed the real volume key)."""
    global _win
    if win is not None:
        return win
    if _win is None:
        if not _live():
            raise NotHere(MSG_NOT_HERE)
        _win = Win()
    return _win


def window_is(key, exe, title):
    """True when a window (program file name + title) belongs to the known app `key`."""
    exes = KNOWN_APPS.get(key, ((), ()))[1]
    if exe not in exes or not title or (key == "explorer" and title in ("Program Manager", "")):
        return False
    word = TITLE_WORD.get(key)
    return word is None or word in title.lower()


def find_window(key, win=None):
    """The first visible window of a known app, or None."""
    w = _get_win(win)  # NotHere outside the real app (handled by the public functions)
    try:
        for hwnd, exe, title in w.windows():
            if window_is(key, exe, title):
                return hwnd
    except Exception:  # noqa: BLE001
        return None
    return None


def _wait_window(key, w, wait_s, sleep, clock):
    """find_window, looking again every POLL_S for up to wait_s seconds (an app that is just opening)."""
    deadline = clock() + max(0.0, wait_s)
    while True:
        hwnd = find_window(key, w)
        if hwnd is not None or clock() >= deadline:
            return hwnd
        sleep(POLL_S)


def _key_of(exe, title):
    for key in KNOWN_APPS:
        if key not in ("sammi", "youtube") and window_is(key, exe, title):
            return key
    return None


def _is_sammi(pid, exe, title):
    return pid == os.getpid() or window_is("sammi", exe, title)


def other_windows(w, skip_keys=()):
    """[(hwnd, exe, title)] of real app windows, front to back, without SAMMI's own and without `skip_keys` apps."""
    rows = []
    for hwnd, pid, exe, title in w.app_windows():
        if _is_sammi(pid, exe, title) or any(window_is(k, exe, title) for k in skip_keys):
            continue
        rows.append((hwnd, exe, title))
    return rows


def _arrange(w, left, right):
    """Left window on the left half, right window on the right half of the work area. (ok, problem)"""
    try:
        x0, y0, x1, y1 = w.work_area()
        half = (x1 - x0) // 2
        for hwnd, x in ((left, x0), (right, x0 + half)):
            w.show(hwnd, SW_RESTORE)
            if not w.move(hwnd, x, y0, half, y1 - y0):
                return False
        w.front(right)
        w.front(left)
    except Exception:  # noqa: BLE001
        return False
    return True


def _not_here(fn):
    """Outside the real app every action answers MSG_NOT_HERE and touches nothing."""
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except NotHere:
            return False, MSG_NOT_HERE
    wrapper.__name__, wrapper.__doc__ = fn.__name__, fn.__doc__
    return wrapper


@_not_here
def side_by_side(left_key, right_key, win=None, wait_s=0.0, sleep=time.sleep, clock=time.monotonic):
    """(ok, message). Both apps must have a window open; with wait_s, a window that is just opening is waited for."""
    w = _get_win(win)
    if left_key not in KNOWN_APPS or right_key not in KNOWN_APPS or left_key == right_key:
        return False, MSG_UNKNOWN_APP
    a, b = _wait_window(left_key, w, wait_s, sleep, clock), _wait_window(right_key, w, wait_s, sleep, clock)
    for key, hwnd in ((left_key, a), (right_key, b)):
        if hwnd is None:
            return False, MSG_NO_WINDOW.format(label=label(key))
    if a == b:  # e.g. "chrome and youtube": the same browser window
        return False, MSG_NO_OTHER_WINDOW.format(label=label(left_key))
    if not _arrange(w, a, b):
        return False, MSG_FAILED
    return True, f"{label(left_key)} on the left, {label(right_key)} on the right."


@_not_here
def side_by_side_one(key, win=None, wait_s=0.0, sleep=time.sleep, clock=time.monotonic):
    """(ok, message). "put VS Code side by side": the window that was in front (not SAMMI, not this app) on the left,
    this app on the right."""
    w = _get_win(win)
    if key not in KNOWN_APPS or key == "sammi":
        return False, MSG_UNKNOWN_APP
    right = _wait_window(key, w, wait_s, sleep, clock)
    if right is None:
        return False, MSG_NO_WINDOW.format(label=label(key))
    try:
        others = [r for r in other_windows(w, skip_keys=(key,)) if r[0] != right]
    except Exception:  # noqa: BLE001
        others = []
    if not others:
        return False, MSG_NO_OTHER_WINDOW.format(label=label(key))
    left, exe, title = others[0]
    if not _arrange(w, left, right):
        return False, MSG_FAILED
    other = _key_of(exe, title)
    return True, f"{label(other) if other else 'Your other window'} on the left, {label(key)} on the right."


def front_app_key(win=None):
    """2026-12-02 ("SAMMI ye band kar do"): the KNOWN_APPS key of the front window that is not SAMMI and not
    minimized, or None when it is no app SAMMI knows. Reads only; raises NotHere outside the real app."""
    w = _get_win(win)
    try:
        for hwnd, exe, title in other_windows(w):
            if not w.is_minimized(hwnd):
                return _key_of(exe, title)
    except Exception:  # noqa: BLE001
        return None
    return None


@_not_here
def minimize(target, win=None):
    """(ok, message). target: a KNOWN_APPS key (every open window of it), FRONT (the front window that is not SAMMI)
    or "sammi" (SAMMI's own window). Minimize only hides a window: nothing is closed."""
    w = _get_win(win)
    try:
        rows = w.app_windows()
        if target == "sammi":
            mine = [hwnd for hwnd, pid, exe, title in rows if pid == os.getpid()]
            if not mine:
                return False, MSG_NOTHING_TO_MINIMIZE
            for hwnd in mine:
                w.minimize_window(hwnd)
            return True, MSG_SELF_MINIMIZED
        if target == FRONT:
            for hwnd, exe, title in other_windows(w):
                if not w.is_minimized(hwnd):
                    w.minimize_window(hwnd)
                    key = _key_of(exe, title)
                    return True, f"Minimized {label(key)}." if key else "Minimized the window."
            return False, MSG_NOTHING_TO_MINIMIZE
        if target not in KNOWN_APPS:
            return False, MSG_UNKNOWN_APP
        hits = [hwnd for hwnd, pid, exe, title in rows
                if window_is(target, exe, title) and not _is_sammi(pid, exe, title) and not w.is_minimized(hwnd)]
        if not hits:
            return False, MSG_NO_WINDOW.format(label=label(target))
        for hwnd in hits:
            w.minimize_window(hwnd)
    except Exception:  # noqa: BLE001
        return False, MSG_FAILED
    return True, f"Minimized {label(target)}."


@_not_here
def maximize(key, win=None):
    w = _get_win(win)
    if key not in KNOWN_APPS:
        return False, MSG_UNKNOWN_APP
    hwnd = find_window(key, w)
    if hwnd is None:
        return False, MSG_NO_WINDOW.format(label=label(key))
    try:
        w.show(hwnd, SW_MAXIMIZE)
        w.front(hwnd)
    except Exception:  # noqa: BLE001
        return False, MSG_FAILED
    return True, f"{label(key)} is full screen."


@_not_here
def focus(key, win=None):
    w = _get_win(win)
    if key not in KNOWN_APPS:
        return False, MSG_UNKNOWN_APP
    hwnd = find_window(key, w)
    if hwnd is None:
        return False, MSG_NO_WINDOW.format(label=label(key))
    try:
        if w.is_minimized(hwnd):
            w.show(hwnd, SW_RESTORE)
        w.front(hwnd)
    except Exception:  # noqa: BLE001
        return False, MSG_FAILED
    return True, f"Switched to {label(key)}."


def _combo(w, *vks):
    for vk in vks:
        w.key(vk, up=False)
    for vk in reversed(vks):
        w.key(vk, up=True)


@_not_here
def show_desktop(win=None):
    w = _get_win(win)
    try:
        _combo(w, VK_LWIN, VK_D)
    except Exception:  # noqa: BLE001
        return False, MSG_FAILED
    return True, "Everything is hidden."


@_not_here
def restore_all(win=None):
    w = _get_win(win)
    try:
        _combo(w, VK_LWIN, VK_SHIFT, VK_M)
    except Exception:  # noqa: BLE001
        return False, MSG_FAILED
    return True, "Everything is back."


@_not_here
def media(action, win=None):
    if action not in MEDIA_DONE:
        return False, MSG_FAILED
    w = _get_win(win)
    try:
        _combo(w, VK[action])
    except Exception:  # noqa: BLE001
        return False, MSG_FAILED
    return True, MEDIA_DONE[action]


@_not_here
def volume(action, value=None, win=None, read=None, sleep=time.sleep):
    """(ok, message). action: up | down | mute | unmute | set (value 0-100). read() -> (percent, muted)."""
    w = _get_win(win)
    try:
        if action in ("up", "down"):
            for _ in range(VOLUME_PRESSES):
                _combo(w, VK[action])
            return True, "Volume up." if action == "up" else "Volume down."
        if action in ("mute", "unmute"):
            if read is not None:
                _percent, muted = read()
                if muted == (action == "mute"):
                    return True, "It's already muted." if muted else "Sound is already on."
            _combo(w, VK["mute"])
            return True, "Muted." if action == "mute" else "Sound is on."
        if action == "set":
            if type(value) is not int or not 0 <= value <= 100 or read is None:
                return False, "Tell me a volume from 0 to 100."
            percent, _muted = read()
            presses = round((value - percent) / VOLUME_STEP)
            vk = VK["up"] if presses > 0 else VK["down"]
            for _ in range(min(abs(presses), 50)):
                _combo(w, vk)
            return True, f"Volume set to about {value} percent."
    except Exception:  # noqa: BLE001
        return False, MSG_FAILED
    return False, MSG_FAILED


# ---- local fast parser: the most common window / media / volume sentences, no AI request -------------------------
_W = r"(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)[\s,]*)?(?:please\s+|can you\s+|could you\s+)?"
_LEAD = r"(?:(?:and|now|also|then|ok|okay|so) )?"  # a follow-up sentence ("and put VS Code side by side")


def parse(text):
    """('media', action) | ('volume', action, value) | ('desktop', 'show'|'restore') | ('maximize', key) |
    ('focus', key) | ('side_by_side', key_a, key_b) | None. Strict; anything else goes on as before."""
    t = " ".join(re.sub(r"[^a-z0-9% ]", " ", str(text or "").lower()).split())
    if not t or len(t.split()) > 12:
        return None
    m = re.fullmatch(_W + r"(?:(?:pause|resume|play)(?: (?:the )?(?:music|song|video|it))?|pause karo|band karo music)"
                     r"(?: please)?", t)
    if m and not re.search(r"\bplay \w+ on\b", t):
        return ("media", "play_pause")
    if re.fullmatch(_W + r"(?:next|skip)(?: (?:song|track|video|one))?(?: please)?|agla (?:gana|song)(?: lagao)?", t):
        return ("media", "next")
    if re.fullmatch(_W + r"(?:previous|last|go back to the (?:last|previous))(?: (?:song|track|video|one))?(?: please)?|"
                    r"pichla (?:gana|song)(?: lagao)?", t):
        return ("media", "previous")
    if re.fullmatch(_W + r"(?:turn (?:the )?volume up|volume up|louder|turn it up|increase (?:the )?volume|"
                    r"awaz (?:barhao|tez karo|bara karo|oonchi karo))(?: please)?", t):
        return ("volume", "up", None)
    if re.fullmatch(_W + r"(?:turn (?:the )?volume down|volume down|quieter|turn it down|lower (?:the )?volume|"
                    r"decrease (?:the )?volume|awaz (?:kam karo|ahista karo|dheemi karo))(?: please)?", t):
        return ("volume", "down", None)
    if re.fullmatch(_W + r"(?:mute(?: (?:the )?(?:sound|volume|audio|laptop|speakers))?|awaz band karo)(?: please)?", t):
        return ("volume", "mute", None)
    if re.fullmatch(_W + r"(?:unmute(?: (?:the )?(?:sound|volume|audio|laptop|speakers))?|sound on|awaz kholo)"
                    r"(?: please)?", t):
        return ("volume", "unmute", None)
    m = re.fullmatch(_W + r"(?:set |put |change )?(?:the )?volume (?:to |at )?(\d{1,3})(?: ?%| percent)?(?: please)?", t)
    if m and int(m.group(1)) <= 100:
        return ("volume", "set", int(m.group(1)))
    if re.fullmatch(_W + r"(?:hide everything|show (?:me )?(?:the )?desktop|minimi[sz]e everything|clear (?:the )?screen|"
                    r"sab (?:kuch )?(?:chupao|hide karo))(?: please)?", t):
        return ("desktop", "show")
    if re.fullmatch(_W + r"(?:bring (?:everything|it all|all windows) back|restore (?:everything|all windows)|"
                    r"show everything again|sab wapas lao)(?: please)?", t):
        return ("desktop", "restore")
    m = re.fullmatch(_W + r"(?:maximi[sz]e|full ?screen) (.{2,30}?)(?: please)?", t) or \
        re.fullmatch(_W + r"(?:make )?(.{2,30}?) (?:full ?screen|maximi[sz]ed?|bara karo)(?: please)?", t)
    if m and app_key(m.group(1)):
        return ("maximize", app_key(m.group(1)))
    m = re.fullmatch(_W + r"(?:switch to|go to|show me|bring up|focus(?: on)?) (.{2,30}?)(?: please)?", t)
    if m and app_key(m.group(1)) and app_key(m.group(1)) != "explorer":
        return ("focus", app_key(m.group(1)))
    m = re.fullmatch(_W + _LEAD + r"(?:put |open |show |place |arrange |snap |keep |set |move |to |do )?(.{2,30}?) and "
                     r"(.{2,30}?) side by side(?: please)?", t)
    if m and app_key(m.group(1)) and app_key(m.group(2)) and app_key(m.group(1)) != app_key(m.group(2)):
        return ("side_by_side", app_key(m.group(1)), app_key(m.group(2)))
    # 2026-12-01: ONE app ("open youtube", then "and put VS Code side by side"): next to the window in front
    m = re.fullmatch(_W + _LEAD + r"(?:put |open |show |place |arrange |snap |keep |set |move |to |do )(.{2,30}?) "
                     r"(?:side by side|next to (?:it|this|that))(?: (?:with )?(?:it|this|that))?(?: please)?", t)
    if m and app_key(m.group(1)) and app_key(m.group(1)) != "sammi":
        return ("side_by_side_one", app_key(m.group(1)))
    # 2026-12-01: minimize SAMMI's own window, the window in front, or a known app's windows
    if re.fullmatch(_W + _LEAD + r"(?:minimi[sz]e|hide) (?:yourself|you|your (?:tab|window|screen|app)|"
                    r"(?:the )?sammi(?: (?:tab|window|app))?|(?:the )?sammy)(?: please)?", t):
        return ("minimize", "sammi")
    if re.fullmatch(_W + _LEAD + r"(?:minimi[sz]e(?: (?:it|this|that|(?:this |that |the |current |my )?"
                    r"(?:tab|window|app|screen)))?|hide (?:it|this|that|(?:this |that |the |current )(?:tab|window|app)))"
                    r"(?: please)?|(?:ye |yeh |is )?(?:tab|window) (?:minimi[sz]e|chhota|chota) karo", t):
        return ("minimize", FRONT)
    m = re.fullmatch(_W + _LEAD + r"(?:minimi[sz]e|hide) (.{2,30}?)(?: please)?", t) or \
        re.fullmatch(_W + r"(.{2,30}?) (?:minimi[sz]e|chhota|chota) karo", t)
    if m and app_key(m.group(1)) and app_key(m.group(1)) != "sammi":
        return ("minimize", app_key(m.group(1)))
    return None
