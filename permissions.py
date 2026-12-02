"""
permissions.py -- SAMMI's permission system (Milestone 4, Step 1).

This file only DECIDES. It runs nothing, opens nothing, and speaks to no one.
(main.py will ask the questions and tools.py will run the actions in later steps.)

Every action has an action_id like  "open_app:chrome"  or  "open_installed_app:spotify".
The permission level is decided HERE, in local code. Gemini never decides it and can
never change it (this file does not import brain.py or any AI module).

LEVELS
  TRUSTED     runs directly, no question.
              - developer list (DEV_TRUSTED below), or
              - an installed app Umer approved earlier AT THE SAME LOCATION (sammi_permissions.json)
  NEW_ACTION  not trusted yet. SAMMI asks once. If Umer says yes, it can be remembered.
              Only the kinds in PERSISTABLE_KINDS (and, since 2026-11-28, open_windows_app) can ever become NEW_ACTION.
  SENSITIVE   delete / send / overwrite / change settings ... ALWAYS asks, every time.
              Never remembered. SENSITIVE is checked BEFORE trusted, so no trusted
              list (developer or user) can ever make a sensitive action trusted.
  DENIED      kinds that must never run (shell commands, eval, editing permissions),
              and installed apps whose real target is not safe (see below).
  UNKNOWN     anything SAMMI does not recognise, or a broken action_id. Treated as deny.

INSTALLED APPS (Start Menu shortcuts) -- the part that needs the most care
- "open_installed_app:<name>" must always come WITH the real target: the full path of the
  .exe that the shortcut points to. The name alone is never enough.
- The target is checked here by check_app_target() (pure text checks, nothing is opened):
    * a normal local path like C:\\Program Files\\App\\app.exe  (no UNC, no relative, no "..",
      no "/", no quotes/&/|/%, no hidden characters, no trailing space or dot, no ":stream")
    * the file must be an .exe  (.lnk .bat .cmd .ps1 .vbs .msi .dll ... are all refused)
    * not a program that runs other programs or scripts (cmd, powershell, wscript, mshta,
      rundll32, python, ... see BLOCKED_TARGET_NAMES)
    * located inside a normal install folder (Program Files, Program Files (x86),
      %LOCALAPPDATA%\\Programs). Anything else is refused, not even asked about.
    * the shortcut must not pass extra arguments (SAMMI would start the .exe alone)
- A saved approval is tied to the name AND that exact target. If the shortcut later points
  somewhere else, the app is NEW_ACTION again (Umer is asked again). Trust is never given
  to "every shortcut in the Start Menu".
- This module cannot look at the disk. The caller (tools.py, Step 3) must resolve the real
  path (symlinks, junctions) BEFORE calling, and must start only the target this module accepted.

KEY RULES
- A permission is for ONE exact action_id. "open_installed_app:spotify" does not give
  "control_app:spotify" (that kind is UNKNOWN anyway) and does not trust other apps.
- open_app / open_site are trusted only through the developer list. Any other name is UNKNOWN.
- The saved file can only contain open_installed_app entries with source "user" and a valid
  target. A hand-edited or broken entry (for example "delete_file:x") is rejected when loading.
- If saving fails, the permission is NOT granted.
- Names are checked strictly (ASCII letters, digits, space . _ + - only), so a path like
  ..\\x, C:\\x, a/b, a new line, or text like "x; calc" can never become an action_id.

SAFETY of the file (same pattern as settings.py and memory.py)
- missing file = empty list (nothing created)
- invalid JSON / wrong shape / missing or unsupported schema version = moved to
  sammi_permissions.corrupt-<time>.json, start empty; unrecognized versions never grant trust
- a bad single entry = only that entry is rejected, a copy of the original file is kept
  as sammi_permissions.rejected-<time>.json before the next save
- atomic save: temp file first, then swap in
- only action_id, approved_at, source and target are stored. No secrets, no text from chats.

This module needs no other SAMMI module, so it can be tested anywhere (test_permissions.py).

FEATURE GRANTS (Milestone 5.2: screenshots)
- FEATURE_GRANTS lists exact action_ids that are OFF by default and that Umer can switch ON deliberately
  (main.py: "/screenshot on" + typed YES) and OFF again ("/screenshot off", /untrust, /permission-reset).
  Today it holds only "take_screenshot:screen".
- Switched on  = one entry in sammi_permissions.json with source "user" and "target": null -> TRUSTED.
  Switched off = no entry -> DENIED (no question is asked). Missing/corrupt/unreadable file = off.
- They are NOT developer-trusted and NOT sensitive: SENSITIVE_KINDS and DEV_TRUSTED are unchanged, and
  approve()/revoke()/reset() behave as before. "target": null is accepted ONLY for a FEATURE_GRANTS id.

FOLDER GRANTS (Milestone 6.1: authorized folders, read-only search)
- "folder_access:<alias>" entries hold ONE folder Umer authorized (main.py: "/folders add <alias> <path>" + typed
  YES; never by voice). The target is the folder path; this module checks only its FORM (pure text). The disk checks
  (inside the user folder, not AppData/OneDrive, not SAMMI's own folders, no links/junctions) are done by
  file_manager.validate_folder() when the folder is added and again before EVERY search.
- "folder_search:<alias>" is TRUSTED only while that alias is authorized; "folder_search:all" while at least one
  folder is authorized. Otherwise DENIED without a question. Search is read-only.
- At most MAX_FOLDERS folders. approve() can never create a folder entry. /untrust and /permission-reset remove
  folder entries like any other approval; disable_folder() removes one at once (even if saving fails).
- M6.2: "create_folder:<alias>" and "create_file:<alias>" are SENSITIVE (asked every time, never remembered, voice
  only through the local Vosk exact "yes"). main.py runs them only for an authorized alias; file_create.py re-checks
  the folder on disk and creates through a locked folder handle (never overwrite).
- M6.4: "trash_file:<alias>" is SENSITIVE (same rules). main.py moves ONE file into the SAMMI_Trash folder of the
  same authorized folder with the unchanged M6.3 file_move.move(); nothing is ever deleted permanently.
"""

import json
import os
import re
import shutil
import tempfile
import unicodedata
from collections import namedtuple
from datetime import datetime
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "sammi_permissions.json"
FILE_VERSION = 1
MAX_USER_TRUSTED = 200
MAX_TARGET_LENGTH = 260  # Windows' normal path limit

# ---- levels --------------------------------------------------------------------------
TRUSTED = "TRUSTED"
NEW_ACTION = "NEW_ACTION"
SENSITIVE = "SENSITIVE"
DENIED = "DENIED"
UNKNOWN = "UNKNOWN"

# ---- what the code knows -------------------------------------------------------------
# Trusted by default (the developer's list). Same apps/sites that tools.py already allows.
# If a new entry is added to APPS/SITES in tools.py, it must be added here too (a test checks it).
DEV_TRUSTED = frozenset({
    "open_app:chrome",
    "open_app:brave",
    "open_app:notepad",
    "open_app:calculator",
    "open_site:youtube",
    "open_site:google",
    "open_site:github",
    "open_site:gmail",
    "read_time:now",
    "read_volume:current",
    "play_youtube:video",  # 2026-11-26: open ONE YouTube watch/search page (quick_actions.safe_youtube_url)
    # 2026-11-27 Dexter plan (decisions D3/D4 approved by Umer; test_dexter_control.py). Each one only OPENS a fixed
    # website / Store app / search page, ARRANGES windows of known apps, or presses keys a person could press.
    # Phase E: the approved websites (tools.SITES) and their own search pages (site_search.py)
    "open_site:instagram", "open_site:facebook", "open_site:whatsappweb", "open_site:twitter", "open_site:tiktok",
    "open_site:linkedin", "open_site:netflix", "open_site:chatgpt", "open_site:drive", "open_site:maps",
    "open_site:wikipedia", "open_site:amazon", "open_site:daraz",
    "site_search:google", "site_search:youtube", "site_search:daraz", "site_search:amazon", "site_search:wikipedia",
    "site_search:maps", "site_search:directions", "site_search:instagram", "site_search:facebook",
    "site_search:twitter", "site_search:tiktok", "site_search:linkedin", "site_search:netflix", "site_search:github",
    "site_search:drive", "site_search:chatgpt",
    # Phase D: the fixed list of Store apps (store_apps.py), windows of known apps, hide / bring back all windows,
    # media keys and the volume keys (D3: volume change by voice allowed; laptop_control.py stays read-only)
    "open_store_app:whatsapp", "open_store_app:camera", "open_store_app:clock", "open_store_app:mediaplayer",
    "open_store_app:store", "open_store_app:paint", "open_store_app:photos", "open_store_app:snippingtool",
    "open_store_app:stickynotes", "open_store_app:settings", "open_store_app:xbox", "open_store_app:weatherapp",
    "open_store_app:soundrecorder", "open_store_app:todo", "open_store_app:phonelink", "open_store_app:clipchamp",
    "open_store_app:gamebar",
    "window_arrange:side-by-side", "window_arrange:maximize", "window_arrange:focus",
    "desktop_view:show", "desktop_view:restore",
    "media_key:play-pause", "media_key:next", "media_key:previous",
    "volume_change:up", "volume_change:down", "volume_change:mute", "volume_change:unmute", "volume_change:set",
    # Phase I: Umer's own Music folder in VLC (VLC's PlayWithVLC folder verb; no arguments from SAMMI)
    "play_music:vlc",
    # Phase F: open a WhatsApp chat (no text) with a number from Umer's own contacts book. SENDING a message is
    # send_message:whatsapp, a SENSITIVE kind: asked every time (decision D5: Send card + click).
    "whatsapp_chat:open",
    # Phase G: reminders / timers saved on the laptop, and opening a link from SAMMI's own last answer (https only)
    "set_reminder:reminder", "set_reminder:timer", "open_source:link",
    # 2026-12-01 (Umer's live test, approved by him before the change): minimize a window of a known app, the window in
    # front, or SAMMI's own window (desktop_control.minimize: only hides, never closes); and play ONE song / video file
    # found by name in his own standard folders with its default player (local_songs.py: media file types only).
    "window_arrange:minimize", "play_song:local",
})

# 2026-11-26 (Umer, after the Dexter video): open a folder in File Explorer, by voice too. Opening only SHOWS it;
# nothing is read, changed or sent. Trusted for the six standard Windows folders and for folders Umer authorized
# himself (folder_access:<alias>); every other name is denied. quick_actions.py checks the real path again.
OPEN_FOLDER_KIND = "open_folder"
OPEN_FOLDER_STANDARD = frozenset({"desktop", "documents", "downloads", "pictures", "music", "videos"})
OPEN_FOLDER_REASON = ("I can only open desktop, documents, downloads, pictures, music, videos, or a folder you added "
                      "with /folders add.")

# Only these kinds can be asked about once and then remembered.
# (Opening an installed app, tied to its real target. Never controlling it, never files.)
PERSISTABLE_KINDS = frozenset({"open_installed_app"})

# 2026-11-28 (Umer: "open my vs code" failed; "open all my apps"): an app from Windows' own app list
# (windows_apps.py, shell:AppsFolder). Asked ONCE like open_installed_app ("/trust" remembers it); the approval is tied to
# the exact "<app id>|<real program>" text (lower case). windows_apps.verdict() refuses dangerous programs before this
# module is asked; here only the FORM of that text is checked (pure text, like check_app_target).
WINDOWS_APP_KIND = "open_windows_app"
MAX_WINDOWS_APP_TARGET = 600
_WINDOWS_APP_ID_FORBIDDEN = frozenset('<>"|?*%^&;`$/')


def windows_app_target_problem(target):
    """None if `target` has the form '<app id>|<program path or nothing>' (lower case), else a reason."""
    if not isinstance(target, str) or not target or len(target) > MAX_WINDOWS_APP_TARGET or target != target.lower():
        return "I could not read which app this is."
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") for ch in target):
        return "The app's entry has a character that is not allowed."
    parts = target.split("|")
    if len(parts) != 2:
        return "I could not read which app this is."
    app_id, program = parts
    if not app_id or len(app_id) > 300 or app_id != app_id.strip() or any(c in _WINDOWS_APP_ID_FORBIDDEN for c in app_id):
        return "The app's id is not in a form I accept."
    if program:
        problem = _target_problem(program)
        if problem:
            return problem
    return None

# Always ask, every time, never remember.
SENSITIVE_KINDS = frozenset({
    "delete_file",
    "permanent_delete",
    "overwrite_file",
    "modify_file",
    "move_file",
    "rename_file",
    "send_email",
    "send_message",
    "make_payment",
    "download_file",
    "change_system_setting",
    "sim_delete",  # harmless simulated action, used only to test this level
    "app_close",   # M5.3: closing windows SAMMI opened (WM_CLOSE) -- a fresh confirmation every time
    "create_folder",  # M6.2: a new folder inside an authorized folder (main.py also requires the folder to be authorized)
    "create_file",    # M6.2: a new EMPTY .txt file inside an authorized folder (same rule)
    "trash_file",     # M6.4: move ONE file into SAMMI_Trash inside the same authorized folder (never a permanent delete)
    "mail_handoff",   # M7: hand ONE local draft to the Windows email-link handler (mailto:); SAMMI never sends email
    "draft_delete",   # M7: delete ONE local draft from sammi_drafts.json (main.py asks for a typed yes; never by voice)
})

# Never run, never asked.
DENIED_KINDS = frozenset({
    "run_shell",
    "run_command",
    "run_script",
    "eval",
    "exec",
    "edit_permissions",
    "trust_action",
})

# Programs that start other programs, scripts or commands, or change the system.
# A shortcut pointing to one of these is never accepted, even inside Program Files.
BLOCKED_TARGET_NAMES = frozenset({
    "cmd.exe", "powershell.exe", "powershell_ise.exe", "pwsh.exe", "wscript.exe", "cscript.exe",
    "mshta.exe", "rundll32.exe", "regsvr32.exe", "msiexec.exe", "wmic.exe", "bitsadmin.exe",
    "certutil.exe", "curl.exe", "forfiles.exe", "installutil.exe", "msbuild.exe", "regasm.exe",
    "regsvcs.exe", "cmstp.exe", "control.exe", "explorer.exe", "schtasks.exe", "sc.exe", "reg.exe",
    "net.exe", "net1.exe", "taskkill.exe", "at.exe", "ftp.exe", "tftp.exe", "bash.exe", "wsl.exe",
    "conhost.exe", "python.exe", "pythonw.exe", "py.exe", "node.exe", "java.exe", "javaw.exe",
    "ssh.exe", "scp.exe", "telnet.exe", "psexec.exe", "mmc.exe", "hh.exe", "pcalua.exe",
    "scriptrunner.exe", "infdefaultinstall.exe", "wt.exe", "windowsterminal.exe",
})

# Uninstallers (unins000.exe, uninstall.exe, Uninstall_App.exe ...) are never opened, even after approval.
# The check is on the lower-case file name: it starts with "unins" (covers unins*, uninst*, uninstall*)
# or contains the word "uninstall" anywhere.
UNINSTALLER_PREFIXES = ("unins",)
UNINSTALLER_WORDS = ("uninstall",)

# Old Windows device names. A file called con.exe, nul.exe ... is never a real app.
_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
)

# Characters that never belong in an app path ('/' because we only accept C:\...).
_FORBIDDEN_PATH_CHARS = frozenset('<>"|?*%^&;`$/')

# Other known kinds. They are only trusted if listed in DEV_TRUSTED.
OTHER_KNOWN_KINDS = frozenset({"read_time", "read_volume"})

# Exact action_ids that Umer switches on/off himself (see FEATURE GRANTS in the module docstring).
FEATURE_GRANTS = frozenset({"take_screenshot:screen"})
FEATURE_OFF_REASONS = {
    "take_screenshot:screen": "Screenshots are off. Type /screenshot on to turn them on.",
}

# M5.3: minimize / restore a window. Trusted at this level because they change nothing lasting, BUT main.py
# runs them only through app_control.py, which acts solely on windows SAMMI itself opened this session (proved by
# the process handle SAMMI holds) and refuses everything else. "control_app" stays unknown; approving an app to
# OPEN still never gives control of it.
WINDOW_CONTROL_KINDS = frozenset({"window_minimize", "window_restore"})

# M6.1: authorized folders (see FOLDER GRANTS in the module docstring).
FOLDER_ACCESS_KIND = "folder_access"
FOLDER_READ_KINDS = frozenset({"folder_search"})
FOLDER_ALL = "all"
MAX_FOLDERS = 10
_ALIAS_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]{0,23}$")
_FOLDER_FORBIDDEN_CHARS = frozenset('<>"|?*/')
FOLDER_OFF_REASON = "That folder is not authorized. Type /folders to see your folders, or /folders add <name> <path>."
NO_FOLDERS_REASON = "No folders are authorized yet. Type /folders add <name> <path> to add one."


def valid_folder_alias(alias):
    """A short folder name for commands and action ids: a-z, 0-9, _ and -, at most 24 characters, never 'all'."""
    return isinstance(alias, str) and bool(_ALIAS_RE.fullmatch(alias)) and alias != FOLDER_ALL


def folder_target_problem(target):
    """None if `target` has the plain form of a local folder path (C:\\a\\b), else a reason. Pure text check."""
    if not isinstance(target, str) or not target:
        return "No folder path."
    if len(target) > MAX_TARGET_LENGTH or target != target.strip():
        return "The folder path is too long or has spaces at the start or end."
    if not _DRIVE_PATH_RE.match(target) or ":" in target[2:]:
        return "The folder path is not a plain local path like C:\\Users\\Umer\\Documents."
    for ch in target:
        if ch in _FOLDER_FORBIDDEN_CHARS or unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp"):
            return "The folder path has a character that is not allowed."
    for part in target[3:].split("\\"):
        if part in ("", ".", "..") or part != part.rstrip(" ."):
            return "The folder path has an empty, '.', '..' or badly ended name."
    return None

_KIND_RE = re.compile(r"^[a-z][a-z_]{0,31}$")
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9 ._+\-]{0,63}$")
_DRIVE_PATH_RE = re.compile(r"^[A-Za-z]:\\[^\\]")  # C:\something  (not C:foo, not \\server\share)
_ROOT_RE = re.compile(r"^[a-z]:\\[^\\].*$")  # a root must be a folder, never a whole drive
_LOCALAPPDATA_RE = re.compile(r"^[A-Za-z]:\\Users\\[^\\]+\\AppData\\Local$", re.IGNORECASE)

Decision = namedtuple("Decision", "level run_directly ask_user can_remember reason")


# ---- action ids ----------------------------------------------------------------------

def normalize_action_id(action_id):
    """Return the clean action_id ('kind:name', lower case, single spaces) or None if it is not valid.
    Anything that is not plain ASCII text of the form kind:name gives None (and is then denied).
    Control characters (new line, tab, NUL...) are refused, not turned into spaces."""
    if not isinstance(action_id, str) or len(action_id) > 200:
        return None
    if not action_id.isascii() or any(ord(ch) < 32 or ord(ch) == 127 for ch in action_id):
        return None
    kind, sep, name = action_id.partition(":")
    if not sep:
        return None
    kind = kind.strip().lower()
    name = " ".join(name.split()).lower()
    if not _KIND_RE.match(kind) or not _NAME_RE.match(name) or ".." in name:
        return None
    return f"{kind}:{name}"


def split_action_id(canonical):
    kind, _, name = canonical.partition(":")
    return kind, name


def make_action_id(kind, name):
    """Build an action_id from parts. Returns None if the result is not valid."""
    if not isinstance(kind, str) or not isinstance(name, str):
        return None
    return normalize_action_id(f"{kind}:{name}")


# ---- app targets (the real .exe behind a Start Menu shortcut) -----------------------------
# Pure text checks. Nothing here touches the disk or starts anything.

def _target_problem(target, arguments=""):
    """Return a short reason if the target (or the shortcut's arguments) is unsafe, else None.
    This checks the FORM of the path only (no install-folder check)."""
    if not isinstance(target, str) or not target:
        return "I could not find where this app really is."
    if not isinstance(arguments, str):
        return "I could not read the shortcut's options."
    if arguments.strip():
        return "The shortcut passes extra options to the program, so I will not use it."
    if len(target) > MAX_TARGET_LENGTH:
        return "The app's location is too long."
    if target != target.strip():
        return "The app's location has spaces at the start or end."
    for ch in target:
        if ch in _FORBIDDEN_PATH_CHARS or unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp"):
            return "The app's location has a character that is not allowed."
    if not _DRIVE_PATH_RE.match(target):
        return "The app's location is not a normal local path like C:\\Program Files\\App\\app.exe."
    if ":" in target[2:]:
        return "The app's location has a hidden stream or an extra colon."
    parts = target[3:].split("\\")
    for part in parts:
        if part == "":
            return "The app's location has an empty folder name."
        if part in (".", ".."):
            return "The app's location tries to move around folders (. or ..)."
        if part != part.rstrip(" ."):
            return "A name in the app's location ends with a space or a dot."
    name = parts[-1].lower()
    if not name.endswith(".exe") or name == ".exe":
        return "Only .exe programs can be opened this way."
    if name in BLOCKED_TARGET_NAMES:
        return "That program can run other programs or commands, so I will never open it this way."
    if name[:-4] in _RESERVED_NAMES:
        return "That is not a real program name."
    if name.startswith(UNINSTALLER_PREFIXES) or any(word in name for word in UNINSTALLER_WORDS):
        return "That looks like an uninstaller, so I will never open it this way."
    return None


def _clean_root(root):
    """A root folder in clean form ('c:\\program files'), or None if it is not an acceptable folder."""
    if isinstance(root, os.PathLike):
        root = str(root)
    if not isinstance(root, str):
        return None
    root = root.strip().rstrip("\\").lower()
    if not _ROOT_RE.match(root) or "/" in root:
        return None
    if any(part in (".", "..", "") for part in root[3:].split("\\")):
        return None
    return root


def default_app_roots(environ=None):
    """The install folders accepted for apps. Built from the system drive, never from a path
    that an environment variable could point anywhere. Returns clean lower-case roots."""
    env = os.environ if environ is None else environ
    drive = env.get("SystemDrive", "C:")
    if not (isinstance(drive, str) and re.fullmatch(r"[A-Za-z]:", drive)):
        drive = "C:"
    roots = [drive + "\\Program Files", drive + "\\Program Files (x86)"]
    local = env.get("LOCALAPPDATA", "")
    if isinstance(local, str) and _LOCALAPPDATA_RE.match(local):
        roots.append(local + "\\Programs")
    return tuple(r for r in (_clean_root(x) for x in roots) if r)


def check_app_target(target, allowed_roots, arguments=""):
    """Is this the real .exe of an app we may ever open?  Returns (ok, reason, canonical_target).
    canonical_target is the lower-case form that is saved and compared later (None if not ok).
    `allowed_roots` is required. With no valid root, nothing is accepted."""
    problem = _target_problem(target, arguments)
    if problem:
        return False, problem, None
    canon = target.lower()
    for root in (_clean_root(r) for r in (allowed_roots or ())):
        if root and canon.startswith(root + "\\"):
            return True, "ok", canon
    return False, "That program is not inside a normal install folder (like Program Files), so I will not open it.", None


# ---- the decision (pure function, no files) -------------------------------------------

def decide(action_id, user_trusted=None, target=None, allowed_roots=None):
    """Decide the level of an action.

    `user_trusted` is a dict {action_id: canonical_target} of what Umer approved.
    `target` is the real .exe path of an installed app (required for open_installed_app).

    Order matters (the first match wins):
      invalid id -> UNKNOWN | denied kind -> DENIED | sensitive kind -> SENSITIVE (beats every trusted list)
      developer trusted -> TRUSTED
      open_installed_app: no target -> UNKNOWN | unsafe target -> DENIED
                          approved before at this same target -> TRUSTED | else -> NEW_ACTION
      anything else -> UNKNOWN
    Any unexpected error gives UNKNOWN (deny)."""
    try:
        canon = normalize_action_id(action_id)
        if canon is None:
            return Decision(UNKNOWN, False, False, False, "I do not understand that action, so I will not run it.")
        kind, _name = split_action_id(canon)
        if kind in DENIED_KINDS:
            return Decision(DENIED, False, False, False, "This kind of action is never allowed.")
        if kind in SENSITIVE_KINDS:
            return Decision(SENSITIVE, False, True, False, "Sensitive action: I must ask every single time.")
        if canon in DEV_TRUSTED:
            return Decision(TRUSTED, True, False, False, "Trusted by default.")
        if canon in FEATURE_GRANTS:  # switched on by Umer -> trusted; otherwise denied without a question
            if canon in dict(user_trusted or {}):
                return Decision(TRUSTED, True, False, False, "You switched this on.")
            return Decision(DENIED, False, False, False, FEATURE_OFF_REASONS.get(canon, "This feature is off."))
        if kind in WINDOW_CONTROL_KINDS:  # ownership is enforced by app_control.py right before acting
            return Decision(TRUSTED, True, False, False, "Only windows SAMMI opened this session; checked again before acting.")
        if kind == OPEN_FOLDER_KIND:  # only SHOWS a folder in Explorer (standard folders or ones Umer authorized)
            if _name in OPEN_FOLDER_STANDARD:
                return Decision(TRUSTED, True, False, False, "Opening a standard folder only shows it.")
            if f"{FOLDER_ACCESS_KIND}:{_name}" in dict(user_trusted or {}):
                return Decision(TRUSTED, True, False, False, "Opening a folder you authorized only shows it.")
            return Decision(DENIED, False, False, False, OPEN_FOLDER_REASON)
        if kind in FOLDER_READ_KINDS:  # read-only search: only inside folders Umer authorized
            granted = {a for a in dict(user_trusted or {}) if a.startswith(FOLDER_ACCESS_KIND + ":")}
            if _name == FOLDER_ALL:
                if granted:
                    return Decision(TRUSTED, True, False, False, "Read-only search in your authorized folders.")
                return Decision(DENIED, False, False, False, NO_FOLDERS_REASON)
            if f"{FOLDER_ACCESS_KIND}:{_name}" in granted:
                return Decision(TRUSTED, True, False, False, "Read-only search in a folder you authorized.")
            return Decision(DENIED, False, False, False, FOLDER_OFF_REASON)
        if kind == WINDOWS_APP_KIND:  # an app from Windows' own app list (windows_apps.py)
            if target is None:
                return Decision(UNKNOWN, False, False, False,
                                "I need to know exactly which app this is, so I will not run it.")
            problem = windows_app_target_problem(target)
            if problem:
                return Decision(DENIED, False, False, False, problem)
            saved = dict(user_trusted or {}).get(canon)
            if saved is not None and saved == target:
                return Decision(TRUSTED, True, False, False, "You approved this app earlier.")
            if saved is not None:
                return Decision(NEW_ACTION, False, True, True,
                                "This app now starts a different program than the one you approved. I need your permission again.")
            return Decision(NEW_ACTION, False, True, True, "New action: I need your permission once.")
        if kind in PERSISTABLE_KINDS:  # open_installed_app
            if target is None:
                return Decision(UNKNOWN, False, False, False,
                                "I need the real location of the app to check it, so I will not run it.")
            roots = default_app_roots() if allowed_roots is None else allowed_roots
            ok, why, tcanon = check_app_target(target, roots)
            if not ok:
                return Decision(DENIED, False, False, False, why)
            saved = dict(user_trusted or {}).get(canon)
            if saved is not None and saved == tcanon:
                return Decision(TRUSTED, True, False, False, "You approved this app at this location earlier.")
            if saved is not None:
                return Decision(NEW_ACTION, False, True, True,
                                "This app is now in a different place than the one you approved. I need your permission again.")
            return Decision(NEW_ACTION, False, True, True, "New action: I need your permission once.")
        return Decision(UNKNOWN, False, False, False, "I do not know this kind of action, so I will not run it.")
    except Exception:  # noqa: BLE001  fail safe: classification failed -> deny
        return Decision(UNKNOWN, False, False, False, "I could not check this action, so I will not run it.")


# ---- the saved list (Umer's approvals) ---------------------------------------------

class PermissionStore:
    def __init__(self, path=None, allowed_roots=None):
        self.path = Path(path) if path else DEFAULT_PATH
        self.allowed_roots = None if allowed_roots is None else tuple(allowed_roots)  # None = default_app_roots()
        self.warning = ""  # set when the file had a problem (shown by main.py later)
        self._user = []  # [{"action_id", "approved_at", "source", "target"}]
        self._backup_before_save = False  # True if the file has entries that were rejected
        self._storage_unavailable = False  # unreadable/unsupported data is never overwritten
        self._load()

    def _roots(self):
        return default_app_roots() if self.allowed_roots is None else self.allowed_roots

    # ---- reading ---------------------------------------------------------------

    def _load(self):
        """Read the file. Never raises. Missing/empty = empty list, broken = moved away."""
        if not self.path.exists():
            return
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as e:  # cannot read right now: change nothing, trust nothing
            self._storage_unavailable = True
            self.warning = f"I could not read the permissions file ({e}). No saved permissions are active."
            return
        except ValueError as e:  # not valid UTF-8
            self._move_broken_file(e)
            return
        if not raw.strip():
            return
        try:
            data = json.loads(raw)
        except ValueError as e:
            self._move_broken_file(e)
            return
        if not isinstance(data, dict):
            self._move_broken_file("the file is not a JSON object")
            return
        version = data.get("version")
        if type(version) is not int or version != FILE_VERSION:
            self._move_broken_file("the permissions file has a missing or unsupported schema version")
            return
        entries = data.get("trusted_actions", [])
        if not isinstance(entries, list):
            self._move_broken_file("'trusted_actions' is not a list")
            return

        seen = set()
        rejected = 0
        for entry in entries:
            good = self._validate_entry(entry)
            if good is None:
                rejected += 1
            elif good["action_id"] not in seen:
                seen.add(good["action_id"])
                self._user.append(good)
        if rejected:
            self._backup_before_save = True
            self.warning = (
                f"{rejected} saved permission(s) were not valid and were ignored. "
                "A copy of the original file is kept before anything is changed."
            )

    @staticmethod
    def _validate_entry(entry):
        """Return a clean entry, or None. Only open_installed_app entries with source 'user' and a safe,
        clean target are accepted. (The install-folder check is repeated on every decision.)"""
        if not isinstance(entry, dict):
            return None
        canon = normalize_action_id(entry.get("action_id"))
        if canon is None or canon != entry.get("action_id"):
            return None
        if canon in FEATURE_GRANTS:  # a switched-on feature: no target at all
            approved_at = entry.get("approved_at")
            if entry.get("source") != "user" or entry.get("target") is not None:
                return None
            if not isinstance(approved_at, str) or not approved_at or len(approved_at) > 40:
                return None
            return {"action_id": canon, "approved_at": approved_at, "source": "user", "target": None}
        if canon.startswith(FOLDER_ACCESS_KIND + ":"):  # M6.1: one authorized folder (form here; disk checks before use)
            name = canon.split(":", 1)[1]
            approved_at = entry.get("approved_at")
            target = entry.get("target")
            if entry.get("source") != "user" or not valid_folder_alias(name):
                return None
            if not isinstance(approved_at, str) or not approved_at or len(approved_at) > 40:
                return None
            if folder_target_problem(target) is not None:
                return None
            return {"action_id": canon, "approved_at": approved_at, "source": "user", "target": target}
        kind, _ = split_action_id(canon)
        if kind == WINDOWS_APP_KIND:  # 2026-11-28: an app from Windows' app list, tied to "<app id>|<program>"
            approved_at = entry.get("approved_at")
            target = entry.get("target")
            if entry.get("source") != "user" or windows_app_target_problem(target) is not None:
                return None
            if not isinstance(approved_at, str) or not approved_at or len(approved_at) > 40:
                return None
            return {"action_id": canon, "approved_at": approved_at, "source": "user", "target": target}
        if kind not in PERSISTABLE_KINDS or kind in SENSITIVE_KINDS or kind in DENIED_KINDS:
            return None
        if entry.get("source") != "user":
            return None
        approved_at = entry.get("approved_at")
        if not isinstance(approved_at, str) or not approved_at or len(approved_at) > 40:
            return None
        target = entry.get("target")
        if not isinstance(target, str) or target != target.lower() or _target_problem(target) is not None:
            return None
        return {"action_id": canon, "approved_at": approved_at, "source": "user", "target": target}

    def _move_broken_file(self, error):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}{self.path.suffix}")
        n = 1
        while backup.exists():
            n += 1
            backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}-{n}{self.path.suffix}")
        try:
            os.replace(self.path, backup)
            where = f"I kept a copy as {backup.name}"
        except OSError:
            self._storage_unavailable = True
            where = "I could not move it"
        self.warning = f"The permissions file was broken ({error}). {where}. No saved permissions are active."

    # ---- writing ---------------------------------------------------------------

    def _save(self, entries):
        """Write atomically. Raises on failure (callers undo their change)."""
        if self._backup_before_save and self.path.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            copy = self.path.with_name(f"{self.path.stem}.rejected-{stamp}{self.path.suffix}")
            n = 1
            while copy.exists():
                n += 1
                copy = self.path.with_name(f"{self.path.stem}.rejected-{stamp}-{n}{self.path.suffix}")
            shutil.copy2(self.path, copy)
        payload = json.dumps(
            {"version": FILE_VERSION, "trusted_actions": entries}, indent=2, ensure_ascii=False
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".sammi_permissions_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        self._backup_before_save = False

    # ---- using -----------------------------------------------------------------

    def user_trusted_ids(self):
        return frozenset(e["action_id"] for e in self._user)

    def user_trusted_map(self):
        """{action_id: target} of Umer's approvals."""
        return {e["action_id"]: e["target"] for e in self._user}

    def user_entries(self):
        """A copy of Umer's approvals, in order (the numbers used by /untrust)."""
        return [dict(e) for e in self._user]

    @staticmethod
    def developer_ids():
        return sorted(DEV_TRUSTED)

    def classify(self, action_id, target=None):
        """The Decision for this action. Never raises."""
        try:
            return decide(action_id, self.user_trusted_map(), target, self._roots())
        except Exception:  # noqa: BLE001
            return Decision(UNKNOWN, False, False, False, "I could not check this action, so I will not run it.")

    def approve(self, action_id, target=None):
        """Umer said yes to a NEW_ACTION: remember it (name + exact target). Returns (ok, message). Never raises.
        Only NEW_ACTION can be saved. SENSITIVE, DENIED and UNKNOWN are refused.
        If the app moved since the last approval, the new location replaces the old one.
        If saving fails, nothing is granted."""
        try:
            if self._storage_unavailable:
                return False, "The permissions file is unreadable or unsupported, so I did not grant a permission."
            canon = normalize_action_id(action_id)
            decision = self.classify(action_id, target)
            if decision.level == TRUSTED:
                return True, "That action is already trusted."
            if decision.level != NEW_ACTION or canon is None or not decision.can_remember:
                return False, "I cannot remember a permission for that action."
            if split_action_id(canon)[0] == WINDOWS_APP_KIND:
                ok, tcanon = windows_app_target_problem(target) is None, target
            else:
                ok, _why, tcanon = check_app_target(target, self._roots())
            if not ok:  # cannot happen after NEW_ACTION, but never save an unchecked target
                return False, "I cannot remember a permission for that action."
            entry = {"action_id": canon, "approved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                     "source": "user", "target": tcanon}
            if any(e["action_id"] == canon for e in self._user):  # same app, new location: replace
                new_list = [entry if e["action_id"] == canon else e for e in self._user]
            else:
                if len(self._user) >= MAX_USER_TRUSTED:
                    return False, f"The trusted list is full ({MAX_USER_TRUSTED}). Remove some with /untrust."
                new_list = self._user + [entry]
            try:
                self._save(new_list)
            except Exception as e:  # noqa: BLE001  failed save = no permission granted
                return False, f"I could not save the permission ({e}). I did not grant it."
            self._user = new_list
            return True, "Okay, I will remember this permission."
        except Exception:  # noqa: BLE001  anything unexpected = nothing granted
            return False, "I could not check that action, so I did not grant it."

    def revoke(self, number):
        """Remove Umer's approval number N (1-based). Developer defaults cannot be removed.
        Returns (ok, message). Never raises."""
        if self._storage_unavailable:
            return False, "The permissions file is unreadable or unsupported, so I did not change permissions."
        text = str(number).strip()
        if not text.isdigit():
            return False, "Tell me the number from /trusted, for example: /untrust 1"
        n = int(text)
        if not 1 <= n <= len(self._user):
            return False, f"There is no approval number {n}. I have {len(self._user)}. Type /trusted to see them."
        removed = self._user[n - 1]
        new_list = self._user[: n - 1] + self._user[n:]
        try:
            self._save(new_list)
        except Exception as e:  # noqa: BLE001  failed save: the permission stays as it was
            return False, f"I could not update the permissions file ({e}). Nothing was removed."
        self._user = new_list
        return True, f"Okay, I no longer trust: {removed['action_id']}"

    def feature_enabled(self, action_id):
        """True only if this FEATURE_GRANTS id is switched on (a valid entry was loaded or saved)."""
        canon = normalize_action_id(action_id)
        return canon in FEATURE_GRANTS and any(e["action_id"] == canon for e in self._user)

    def enable_feature(self, action_id):
        """Switch ON a FEATURE_GRANTS id (main.py asks for a typed YES first). Returns (ok, message).
        Never raises. If saving fails, the feature stays off."""
        try:
            canon = normalize_action_id(action_id)
            if canon not in FEATURE_GRANTS:
                return False, "I cannot switch that on."
            if self._storage_unavailable:
                return False, "The permissions file is unreadable or unsupported, so I did not switch it on."
            if self.feature_enabled(canon):
                return True, "It is already on."
            if len(self._user) >= MAX_USER_TRUSTED:
                return False, f"The trusted list is full ({MAX_USER_TRUSTED}). Remove some with /untrust."
            entry = {"action_id": canon, "approved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                     "source": "user", "target": None}
            new_list = self._user + [entry]
            try:
                self._save(new_list)
            except Exception:  # noqa: BLE001  failed save = still off
                return False, "I could not save the permission, so it is still off."
            self._user = new_list
            return True, "Switched on."
        except Exception:  # noqa: BLE001  anything unexpected = still off
            return False, "I could not change that permission, so it is still off."

    def disable_feature(self, action_id):
        """Switch OFF a FEATURE_GRANTS id. It is off in THIS session at once, even if saving fails.
        Returns (saved, message): saved=False means it may be on again after a restart. Never raises."""
        canon = normalize_action_id(action_id)
        if canon not in FEATURE_GRANTS:
            return False, "I cannot switch that off."
        if not self.feature_enabled(canon):
            return True, "It is already off."
        new_list = [e for e in self._user if e["action_id"] != canon]
        self._user = new_list  # immediate, before trying to save
        not_saved = ("It is off for now, but I could not save that, so it may be on again after SAMMI restarts. "
                     "If so, switch it off again.")
        if self._storage_unavailable:
            return False, not_saved
        try:
            self._save(new_list)
        except Exception:  # noqa: BLE001
            return False, not_saved
        return True, "Switched off."

    def folders(self):
        """{alias: folder_path} of the authorized folders, in the order they were added."""
        prefix = FOLDER_ACCESS_KIND + ":"
        return {e["action_id"][len(prefix):]: e["target"] for e in self._user if e["action_id"].startswith(prefix)}

    def enable_folder(self, alias, target):
        """Authorize ONE folder (main.py checks it on disk with file_manager and asks for a typed YES first).
        Returns (ok, message). Never raises. If saving fails, nothing is authorized."""
        try:
            if not valid_folder_alias(alias):
                return False, "Folder names may use a-z, 0-9, _ and - (at most 24 characters), and cannot be 'all'."
            problem = folder_target_problem(target)
            if problem:
                return False, problem
            if self._storage_unavailable:
                return False, "The permissions file is unreadable or unsupported, so I did not authorize the folder."
            current = self.folders()
            if alias in current:
                return False, f"There is already a folder called '{alias}'. Remove it first with /folders remove {alias}."
            if any(os.path.normcase(p) == os.path.normcase(target) for p in current.values()):
                return False, "That folder is already authorized under another name."
            if len(current) >= MAX_FOLDERS:
                return False, f"You can authorize at most {MAX_FOLDERS} folders. Remove one first."
            if len(self._user) >= MAX_USER_TRUSTED:
                return False, f"The trusted list is full ({MAX_USER_TRUSTED}). Remove some with /untrust."
            entry = {"action_id": f"{FOLDER_ACCESS_KIND}:{alias}", "approved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                     "source": "user", "target": target}
            if self._validate_entry(entry) is None:
                return False, "I could not authorize that folder."
            new_list = self._user + [entry]
            try:
                self._save(new_list)
            except Exception:  # noqa: BLE001  failed save = not authorized
                return False, "I could not save the permission, so the folder is not authorized."
            self._user = new_list
            return True, "Folder authorized."
        except Exception:  # noqa: BLE001  anything unexpected = not authorized
            return False, "I could not authorize that folder."

    def disable_folder(self, alias):
        """Remove ONE authorized folder. It is removed in THIS session at once, even if saving fails.
        Returns (saved, message): saved=False means it may come back after a restart. Never raises."""
        if not isinstance(alias, str) or alias not in self.folders():
            return False, "There is no authorized folder with that name. Type /folders to see them."
        action_id = f"{FOLDER_ACCESS_KIND}:{alias}"
        new_list = [e for e in self._user if e["action_id"] != action_id]
        self._user = new_list  # immediate, before trying to save
        not_saved = ("The folder is removed for now, but I could not save that, so it may come back after SAMMI "
                     "restarts. If so, remove it again.")
        if self._storage_unavailable:
            return False, not_saved
        try:
            self._save(new_list)
        except Exception:  # noqa: BLE001
            return False, not_saved
        return True, "Folder removed."

    def reset(self):
        """Remove ALL of Umer's approvals (developer defaults stay). Returns (ok, message).
        main.py asks yes/no before calling this. Memory and settings files are never touched."""
        if self._storage_unavailable:
            return False, "The permissions file is unreadable or unsupported, so I did not change permissions."
        if not self._user:
            return False, "You have not approved anything yet."
        count = len(self._user)
        try:
            self._save([])
        except Exception as e:  # noqa: BLE001
            return False, f"I could not update the permissions file ({e}). Nothing was removed."
        self._user = []
        return True, f"Okay, I removed {count} approval(s). The default trusted actions stay."
