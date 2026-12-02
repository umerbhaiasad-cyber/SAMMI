"""
windows_apps.py -- 2026-11-28 "open all my apps" (Umer: "open my vs code" did not work).

SAMMI's older lookup (tools.find_installed_app) reads Start Menu .lnk files and needs every spoken word in the shortcut
name, so "vs code" missed "Visual Studio Code", and Store apps, WPS, AppData installs etc. could not be opened.

This module reads Windows' OWN app list (the "All apps" list of the Start menu: shell:AppsFolder) through pywin32 COM,
once, in the background (~0.3 s, measured 142 apps on Umer's laptop). A lookup in the saved list is pure Python.
Each entry gives its AppUserModelID, the real program (System.Link.TargetParsingPath) and its shortcut arguments
(System.Link.Arguments), so dangerous programs can still be refused:
  - never: cmd, PowerShell, Python, Terminal, Registry Editor, uninstallers, admin consoles (.msc), the Run box,
    Control Panel, Quick Assist, Power Automate, Windows Backup ... (see verdict()).
  - help / manual / website / licence entries are not apps at all and are skipped.
  - a shortcut that adds its own options is refused unless the options are one of a few known harmless forms
    (Chrome/Edge/Brave "--source-shortcut-location", Chrome web apps "--app-id", WPS "/prometheus ...").
Opening goes through Windows itself: os.startfile("shell:AppsFolder\\<AppUserModelID>") -- SAMMI passes no program
path, no arguments, no command line. Every app found here is "open_windows_app:<name>" in permissions.py:
asked ONCE (Umer can say yes, or /trust to remember it), and the approval is tied to the exact app id + program.
Nothing is read or launched outside the real app (tests pass their own reader / starter).
"""

import os
import re
import sys
import threading
import time
import unicodedata
from collections import namedtuple

APPS_FOLDER = "shell:::{4234d49b-0245-4df3-b780-3893943456e1}"
KIND = "open_windows_app"
MAX_AGE = 600.0         # the saved list is read again after 10 minutes (only when SAMMI needs it)
MISS_REFRESH_AGE = 20.0  # a name that is not in a list older than this: read the list again once (a new install)
MAX_APPS = 2000
RECHECK_AGE = 60.0       # before opening: the entry is checked against a list at most this old

Entry = namedtuple("Entry", "name slug app_id target args")
Found = namedtuple("Found", "ok status action_id label target reason entry candidates")

MSG_NOT_FOUND = "I could not find an app with that name on this laptop."
MSG_ERROR = "I could not read the list of apps on this laptop."

# ---- names ----------------------------------------------------------------------------------------------------------
# Spoken names that are not words of the app's own name. value = the exact app name (slug) in Windows' list.
NICKNAMES = {
    "vs code": "visual studio code", "vscode": "visual studio code", "vs": "visual studio code",
    "visual code": "visual studio code", "visual studio": "visual studio code",
    "idm": "internet download manager", "download manager": "internet download manager",
    "explorer": "file explorer", "file manager": "file explorer", "my computer": "file explorer",
    "this pc": "file explorer",
    "task manager": "task manager", "cmd": "command prompt", "terminal": "terminal",
    "wps": "wps office", "word": "wps docs", "ms word": "wps docs", "microsoft word": "wps docs",
    "excel": "wps sheets", "ms excel": "wps sheets", "powerpoint": "wps slides", "power point": "wps slides",
    "pdf reader": "wps pdf",
    "vlc": "vlc media player", "vmware": "vmware workstation pro", "torrent": "utorrent web",
    "utorrent": "utorrent web", "cs": "counter-strike 1.6", "counter strike": "counter-strike 1.6",
    "cod": "call of duty modern warfare 2", "call of duty": "call of duty modern warfare 2",
    "igi": "play", "igi 2": "play", "project igi": "play", "rar": "winrar", "win rar": "winrar",
    "thunder bird": "thunderbird", "email app": "thunderbird", "solitaire": "solitaire casual games",
    "keyboard": "on-screen keyboard", "on screen keyboard": "on-screen keyboard", "captions": "live captions",
    "edge": "microsoft edge", "chrome": "google chrome",
    # 2026-12-01 (Umer's live test: "open Claude" was heard as "open cloud", "vs code" as "vs court"): the forms the
    # laptop's speech-to-text writes for these two names. Only whole spoken names; nothing else is guessed.
    "cloud": "claude", "clod": "claude", "clawed": "claude", "claud": "claude", "clawd": "claude", "cloude": "claude",
    "klod": "claude", "claude ai": "claude", "cloud ai": "claude", "claude app": "claude", "cloud app": "claude",
    "vs court": "visual studio code", "vs cord": "visual studio code", "vs coat": "visual studio code",
    "vs cold": "visual studio code", "vs cod": "visual studio code", "vs codes": "visual studio code",
    "bs code": "visual studio code", "v s code": "visual studio code", "visual studio court": "visual studio code",
}


def slug(text):
    """An app / spoken name as plain lower-case words ('Intel® Graphics Software' -> 'intel graphics software')."""
    if not isinstance(text, str):
        return ""
    t = re.sub("[™®©]", " ", text)  # (TM) (R) (C) are not part of a name
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii").lower()
    t = re.sub(r"[^a-z0-9.+\- ]", " ", t)
    return " ".join(w.strip(".-") for w in t.split() if w.strip(".-"))[:64].strip()


def _word_hits(word, words):
    """Indexes of the app-name words that `word` covers: the same word, the initials of 2-3 words in a row
    ('vs' = visual studio), or 2 words written together ('whatsapp' = whats app)."""
    for i, w in enumerate(words):
        if word == w:
            return {i}
    for n in (2, 3):
        for i in range(len(words) - n + 1):
            part = words[i:i + n]
            if word == "".join(p[0] for p in part) or word == "".join(part):
                return set(range(i, i + n))
    return None


def match_rank(query, name):
    """(rank, extra_words) when `query` names the app called `name` (both slugs), else None. rank 0 = exact."""
    if not query or not name:
        return None
    if query == name:
        return (0, 0)
    words, covered = name.split(), set()
    for q in query.split():
        hit = _word_hits(q, words)
        if hit is None:
            return None
        covered |= hit
    return (1, len(words) - len(covered))


# ---- the safety verdict ---------------------------------------------------------------------------------------------
SKIP_WORDS = ("uninstall", "help", "manual", "manuals", "documentation", "readme", "release notes", "license",
              "licence", "website", "tutorials", "what is new", "online documentation", "reset preferences")
DOC_SUFFIXES = (".txt", ".chm", ".url", ".html", ".htm", ".pdf", ".rtf", ".md", ".hlp", ".ini", ".log")
_AUMID_RE = re.compile(r"^[A-Za-z0-9.\-]{3,80}_[a-z0-9]{13}![A-Za-z0-9.\-]{1,80}$")
BLOCKED_PACKAGES = ("microsoft.windowsterminal_", "microsoftcorporationii.quickassist_",
                    "microsoft.powerautomatedesktop_", "pythonsoftwarefoundation.pythonmanager_",
                    "microsoftwindows.client.cbs_cw5n1h2txyewy!windowsbackup")
SHELL_ALLOWED = {"microsoft.windows.explorer": "File Explorer"}  # ::{...} entries: only File Explorer opens
# Programs in addition to permissions.BLOCKED_TARGET_NAMES: they change the system, record the screen, or run commands.
EXTRA_BLOCKED_EXES = frozenset({
    "regedit.exe", "regedt32.exe", "msconfig.exe", "mdsched.exe", "recoverydrive.exe", "cleanmgr.exe", "dfrgui.exe",
    "iscsicpl.exe", "odbcad32.exe", "perfmon.exe", "sapisvr.exe", "psr.exe", "eventvwr.exe", "compmgmtlauncher.exe",
    "taskschd.exe", "services.exe", "systempropertiesadvanced.exe", "commandline.exe", "vctl.exe", "sammi.exe",
})
# Programs inside C:\Windows that only SHOW something (everything else from the Windows folder is refused).
WINDOWS_ALLOWED_EXES = frozenset({"charmap.exe", "magnify.exe", "osk.exe", "narrator.exe", "livecaptions.exe",
                                  "voiceaccess.exe", "wfs.exe", "msinfo32.exe", "taskmgr.exe", "notepad.exe",
                                  "mspaint.exe", "snippingtool.exe", "write.exe"})
SAFE_ARGS = (
    re.compile(r"--source-shortcut-location=[a-z\-]{1,30}"),
    re.compile(r"--profile-directory=[A-Za-z0-9 ]{1,30} --app-id=[a-p]{32}"),
    re.compile(r"/prometheus /fromksolaunch /from=[a-z_]{1,40}"),
    re.compile(r"-Iskins"),
    re.compile(r"/7"),
)


def _perm():
    import permissions
    return permissions


def is_doc_entry(e):
    """Help pages, manuals, websites, licences, uninstallers ... are not apps: SAMMI never offers them."""
    s = e.slug
    if any(re.search(r"(?:^| )" + re.escape(w) + r"(?: |$)", s) for w in SKIP_WORDS):
        return True
    t = (e.target or e.app_id or "").lower()
    return t.startswith(("http://", "https://")) or t.endswith(DOC_SUFFIXES)


def verdict(e):
    """(ok, reason) for one app entry. Pure text checks; nothing is opened."""
    app_id, target, args = e.app_id or "", e.target or "", (e.args or "").strip()
    low_id = app_id.lower()
    if not app_id or len(app_id) > 300 or any(ord(c) < 32 for c in app_id + target + args):
        return False, "Its entry in the app list looks damaged."
    if low_id == "sammi.desktop":
        return False, "That is me."
    if low_id in SHELL_ALLOWED:
        return True, "ok"
    if target.startswith("::"):
        return False, "That one is part of Windows' controls (Run box / Control Panel), so I will not open it myself."
    if not target:  # a Store / packaged app: Windows starts it by its id; there is no program path to check
        if not _AUMID_RE.fullmatch(app_id):
            return False, "Its app id is not in the usual form, so I will not open it."
        if low_id.startswith(BLOCKED_PACKAGES):
            return False, "That app can run commands, give remote access or change the system, so I will not open it."
        return True, "ok"
    if target.lower().endswith(".msc"):
        return False, "That is a Windows admin console, so I will not open it myself."
    perm = _perm()
    problem = perm._target_problem(target)  # the M4 path form checks + cmd/powershell/python/uninstaller names
    if problem:
        return False, problem
    exe = target.rsplit("\\", 1)[-1].lower()
    if exe in EXTRA_BLOCKED_EXES:
        return False, "That program changes the system, records the screen or runs commands, so I will not open it."
    if target.lower().startswith(("c:\\windows\\", os.environ.get("SystemRoot", "C:\\Windows").lower() + "\\")) \
            and exe not in WINDOWS_ALLOWED_EXES:
        return False, "That is a Windows system tool, so I will not open it myself."
    if args and not any(p.fullmatch(args) for p in SAFE_ARGS):
        return False, "Its shortcut adds its own options to the program, so I will not use it."
    return True, "ok"


def target_text(e):
    """The text an approval is tied to: app id + real program (lower case). Store apps and File Explorer have no
    program path ('<app id>|')."""
    program = "" if (e.target or "").startswith("::") else (e.target or "")
    return f"{e.app_id}|{program}".lower()


def action_id_for(e):
    return _perm().make_action_id(KIND, e.slug)


# ---- reading Windows' list --------------------------------------------------------------------------------------------
def _read_live():
    """[(name, app_id, target, args)] from Windows' app list. COM, read only, ~0.3 s."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        folder = win32com.client.Dispatch("Shell.Application").NameSpace(APPS_FOLDER)
        rows = []
        for item in folder.Items():
            if len(rows) >= MAX_APPS:
                break
            def prop(key):
                try:
                    v = item.ExtendedProperty(key)
                except Exception:  # noqa: BLE001
                    return None
                return v if isinstance(v, str) else None
            rows.append((item.Name, item.Path, prop("System.Link.TargetParsingPath"), prop("System.Link.Arguments")))
        return rows
    finally:
        pythoncom.CoUninitialize()


def _default_reader():
    import desktop_control  # the real-app check: tests and tools never read the live list
    if sys.platform != "win32" or not desktop_control._live():
        return []
    return _read_live()


class Catalog:
    """Windows' app list, read once and kept in memory. Thread safe."""

    def __init__(self, reader=None, clock=None):
        self.reader = reader or _default_reader
        self.clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._entries, self._read_at, self.failed = None, None, False

    def age(self):
        return None if self._read_at is None else self.clock() - self._read_at

    def refresh(self):
        try:
            rows = list(self.reader() or [])[:MAX_APPS]
            self.failed = False
        except Exception:  # noqa: BLE001  any COM failure: keep what we had
            self.failed = True
            return self._entries or []
        entries = []
        for row in rows:
            try:
                name, app_id, target, args = row
            except (TypeError, ValueError):
                continue
            if not isinstance(name, str) or not isinstance(app_id, str):
                continue
            s = slug(name)
            if s:
                entries.append(Entry(name[:80], s, app_id, target if isinstance(target, str) else None,
                                     args if isinstance(args, str) else None))
        with self._lock:
            self._entries, self._read_at = entries, self.clock()
        return entries

    def entries(self, max_age=MAX_AGE):
        age = self.age()
        if self._entries is None or age is None or age > max_age:
            return self.refresh()
        return self._entries

    def find(self, query):
        """Found(...) for a spoken / typed app name. Runs nothing."""
        q = slug(query)
        q = re.sub(r"^(?:the|my)\s+", "", q)
        if not q:
            return Found(False, "invalid", None, None, None, "I could not understand that app name.", None, [])
        result = self._find(q, self.entries())
        if result.status == "not_found" and (self.age() or 0) > MISS_REFRESH_AGE:
            result = self._find(q, self.refresh())  # maybe installed since the list was read
        if result.status == "not_found" and self.failed:
            return result._replace(status="error", reason=MSG_ERROR)
        return result

    def _find(self, q, entries):
        apps = [e for e in entries if not is_doc_entry(e)]
        wanted = NICKNAMES.get(q)
        pool = [(r, e) for e in apps for r in [(0, 0) if wanted and e.slug == wanted else match_rank(q, e.slug)] if r]
        if not pool:
            return Found(False, "not_found", None, None, None, MSG_NOT_FOUND, None, [])
        best = min(r for r, _e in pool)
        pool = [e for r, e in pool if r == best]
        good = [e for e in pool if verdict(e)[0]]
        distinct = {target_text(e): e for e in good}
        if len(distinct) == 1:
            e = next(iter(distinct.values()))
            aid = action_id_for(e)
            if aid is None:
                return Found(False, "invalid", None, e.name, None, "That app's name has characters I do not accept.", e, [])
            return Found(True, "ok", aid, e.name, target_text(e), "ok", e, [])
        if len(distinct) > 1:
            names = sorted({e.name for e in distinct.values()})
            return Found(False, "ambiguous", None, None, None,
                         "More than one app matches (" + ", ".join(names) + "). Please say the full name.", None, names)
        e = pool[0]
        return Found(False, "refused", action_id_for(e), e.name, None,
                     f"I found '{e.name}' but I will not open it: {verdict(e)[1]}", e, [])

    def current(self, app_id):
        """The entry with this exact app id in a list at most RECHECK_AGE old, or None."""
        for e in self.entries(max_age=RECHECK_AGE):
            if e.app_id == app_id:
                return e
        return None


CATALOG = Catalog()


def warm_up(catalog=None):
    """Read the list once in the background (the real app only), so the first 'open ...' is instant."""
    try:
        (catalog or CATALOG).entries()
    except Exception:  # noqa: BLE001  the first lookup simply reads it itself
        pass


def find(query, catalog=None):
    return (catalog or CATALOG).find(query)


def launch_target(e):
    return "shell:AppsFolder\\" + e.app_id


def open_app(found, catalog=None, starter=None):
    """(ok, message). Opens ONE app through Windows' own app list, after checking it again: the same app id must still
    lead to the same program as when it was found / approved, and must still pass verdict()."""
    cat = catalog or CATALOG
    e = found.entry
    label = (found.label or (e.name if e else "the app"))[:60]
    if e is None:
        return False, "I will not open that app."
    now = cat.current(e.app_id)
    if now is None or target_text(now) != found.target:
        return False, f"I will not open {label}: it is not the same app as when it was checked."
    ok, why = verdict(now)
    if not ok:
        return False, f"I will not open {label}: {why}"
    if starter is None:
        import desktop_control
        if sys.platform != "win32" or not desktop_control._live():
            return False, desktop_control.MSG_NOT_HERE
        starter = os.startfile
    try:
        starter(launch_target(now))
    except (OSError, ValueError):
        return False, f"{label} did not open."
    return True, f"Opening {label}."
