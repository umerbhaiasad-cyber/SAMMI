"""
file_manager.py -- Milestone 6.1 Phase A: authorized-folder checks and READ-ONLY file-name search.

This module only READS directory listings. It has no function that creates, writes, renames, moves or deletes
anything, and it never opens a file. It decides nothing about permissions (that is permissions.py, Phase B) and is
not connected to main.py yet (Phase B). It imports no other SAMMI module and no AI code, so nothing here can reach
Gemini; it uses the Python standard library only.

AUTHORIZED FOLDER (validate_folder) -- every rule must pass, otherwise the folder is refused:
  - a plain local path like C:\\Users\\Umer\\Documents: drive letter + backslashes only; no UNC (\\\\server),
    no \\\\?\\ prefix, no '/', no ':' stream, no '.'/'..', no empty or invalid names, at most 260 characters
  - strictly INSIDE the user's home folder (not the home folder itself), not under AppData, not in OneDrive
  - not one of SAMMI's protected places (see below), and not inside one
  - it exists, and the home folder plus every folder below it on the way is a real directory: no junction,
    symbolic link or other reparse point, no cloud placeholder / offline file, not hidden or system
  - its real location (os.path.realpath) is exactly the path given, so links, junctions and 8.3 short names fail
  The returned path is the real one (true letter case).

PROTECTED (never authorized, never searched, never touched by any later phase):
  - the SAMMI project folder (where this file is), with its permissions file, action log, settings and memory
  - <home>\\Documents\\SAMMI (project, backups, the _testing folder)
  - every folder directly in <home>\\Downloads whose name starts with "SAMMI_" (the Vosk model, old update folders)
  - the Vosk model folder named by SAMMI_VOSK_MODEL_PATH, if that is set

SEARCH (search) -- file and folder NAMES only:
  - the query is 1 to 8 words, at most 100 characters; every word must appear in the name (case-insensitive,
    Unicode-normalised). Wildcards and path characters are refused.
  - walks each authorized folder (re-checked right before) with os.scandir: never follows symbolic links,
    junctions or other reparse points; skips cloud placeholders/offline files, hidden and system items,
    protected places and names that Windows or SAMMI cannot handle safely
  - limits: 6 folder levels, 20,000 items looked at, 3 seconds, 20 results. Whenever a limit is hit, a folder
    cannot be read or checked, or an item is skipped for its name, the result says it is INCOMPLETE and why.
  - spoken_summary() gives text without any file name or path (spoken text can leave the laptop).
Anything unexpected = refuse / report incomplete (fail closed). Nothing here raises into SAMMI except a bug in the
caller's arguments (for example a query that is not text simply gives None).
"""

import os
import re
import stat
import time
import unicodedata
from collections import namedtuple
from pathlib import Path

MAX_PATH_CHARS = 260
MAX_NAME_CHARS = 255
MAX_QUERY_CHARS = 100
MAX_QUERY_WORDS = 8
SEARCH_MAX_DEPTH = 6
SEARCH_MAX_ENTRIES = 20_000
SEARCH_MAX_SECONDS = 3.0
SEARCH_MAX_RESULTS = 20

FILE_ATTRIBUTE_HIDDEN = 0x00000002
FILE_ATTRIBUTE_SYSTEM = 0x00000004
FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
FILE_ATTRIBUTE_OFFLINE = 0x00001000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
FILE_ATTRIBUTE_PINNED = 0x00080000
FILE_ATTRIBUTE_UNPINNED = 0x00100000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
UNSAFE_ATTRIBUTES = (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN
                     | FILE_ATTRIBUTE_PINNED | FILE_ATTRIBUTE_UNPINNED | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)
SKIPPED_ATTRIBUTES = FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM

ONEDRIVE_ENV_VARS = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
VOSK_MODEL_ENV = "SAMMI_VOSK_MODEL_PATH"
PROTECTED_DOWNLOADS_PREFIX = "sammi_"

_FORBIDDEN_NAME_CHARS = frozenset('<>:"/\\|?*')
_BAD_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})  # control, invisible/bidi format, surrogate, private
_SUPERSCRIPT_DIGITS = "\u00b9\u00b2\u00b3"
_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"{d}{n}" for d in ("com", "lpt") for n in list("0123456789") + list(_SUPERSCRIPT_DIGITS)}
)
_DRIVE_RE = re.compile(r"^[A-Za-z]:\\")

FolderCheck = namedtuple("FolderCheck", "ok reason path")
Match = namedtuple("Match", "alias relative name is_dir size modified")
SearchResult = namedtuple("SearchResult", "matches complete stopped scanned unreadable skipped_names folders_refused")

# reasons (fixed texts, never containing a path)
R_FORM = "That is not a plain local folder path like C:\\Users\\Umer\\Documents."
R_LONG = "That folder path is too long."
R_OUTSIDE = "I can only use folders inside your own user folder (not the user folder itself)."
R_APPDATA = "I will not use folders inside AppData."
R_ONEDRIVE = "I will not use OneDrive folders."
R_PROTECTED = "That folder belongs to SAMMI itself, so I will never use it."
R_MISSING = "That folder does not exist."
R_NOT_DIR = "That is not a folder."
R_UNSAFE = "That folder (or a folder above it) is a link, junction, cloud placeholder, hidden or system folder."
R_REAL = "That folder is not at its real location (a link, junction or short name is involved)."
R_ERROR = "I could not check that folder, so I will not use it."


# ---- names and paths -----------------------------------------------------------------------
def check_name(name):
    """None if `name` is one safe Windows file/folder name, else a short reason. Pure text check."""
    if not isinstance(name, str) or not name:
        return "The name is empty."
    if len(name) > MAX_NAME_CHARS:
        return "The name is too long."
    if name in (".", ".."):
        return "That is not a real name."
    for ch in name:
        if ch in _FORBIDDEN_NAME_CHARS or unicodedata.category(ch) in _BAD_CATEGORIES:
            return "The name has a character that is not allowed."
    if name != name.strip() or name.endswith("."):
        return "The name starts or ends with a space, or ends with a dot."
    base = name.split(".", 1)[0].rstrip(" ").casefold()
    if base in _RESERVED_NAMES:
        return "That is a reserved Windows device name."
    return None


def clean_path(path):
    """(reason, clean_path): reason is None when `path` has the plain form C:\\a\\b (pure text check)."""
    if isinstance(path, os.PathLike):
        path = os.fspath(path)
    if not isinstance(path, str) or not path:
        return R_FORM, None
    if len(path) > MAX_PATH_CHARS:
        return R_LONG, None
    if "/" in path or not _DRIVE_RE.match(path) or ":" in path[2:]:
        return R_FORM, None
    body = path[3:]
    if body.endswith("\\"):
        body = body[:-1]
    if not body:
        return R_FORM, None  # a whole drive is never a folder SAMMI uses
    for part in body.split("\\"):
        if check_name(part) is not None:
            return R_FORM, None
    return None, path[:3] + body


def _norm(path):
    return os.path.normcase(os.path.abspath(str(path)))


def _within(path_n, root_n):
    """Both already normalised. True if path is root or inside it."""
    return path_n == root_n or path_n.startswith(root_n.rstrip("\\") + "\\")


def _home(home):
    return str(home) if home is not None else str(Path.home())


def protected_roots(home=None, environ=None, project_dir=None):
    """Normalised folders SAMMI never uses. The Downloads\\SAMMI_* rule is applied by is_protected()."""
    env = os.environ if environ is None else environ
    roots = [project_dir if project_dir is not None else os.path.dirname(os.path.abspath(__file__)),
             os.path.join(_home(home), "Documents", "SAMMI")]
    vosk = env.get(VOSK_MODEL_ENV)
    if isinstance(vosk, str) and vosk.strip():
        roots.append(os.path.expanduser(vosk.strip()))
    return tuple(_norm(r) for r in roots)


def is_protected(path, home=None, roots=None, environ=None, project_dir=None):
    """True if `path` is one of SAMMI's protected places or inside one (letter case ignored)."""
    p = _norm(path)
    for r in roots if roots is not None else protected_roots(home, environ, project_dir):
        if _within(p, r):
            return True
    downloads = _norm(os.path.join(_home(home), "Downloads"))
    if p.startswith(downloads + "\\"):
        first = p[len(downloads) + 1:].split("\\", 1)[0]
        if first.casefold().startswith(PROTECTED_DOWNLOADS_PREFIX):
            return True
    return False


def _onedrive(path_n, home_n, environ):
    env = os.environ if environ is None else environ
    for k in ONEDRIVE_ENV_VARS:
        v = env.get(k)
        if isinstance(v, str) and v.strip() and _within(path_n, _norm(v.strip())):
            return True
    rel = path_n[len(home_n) + 1:]
    return any(part.casefold().startswith("onedrive") for part in rel.split("\\"))


def _safe_dir(path, lstat):
    """'ok', R_MISSING, R_NOT_DIR or R_UNSAFE for ONE folder (never follows a link)."""
    try:
        st = lstat(path)
    except FileNotFoundError:
        return R_MISSING
    except OSError:
        return R_UNSAFE
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & (UNSAFE_ATTRIBUTES | SKIPPED_ATTRIBUTES) or stat.S_ISLNK(st.st_mode):
        return R_UNSAFE
    if not stat.S_ISDIR(st.st_mode):
        return R_NOT_DIR
    return "ok"


def validate_folder(path, home=None, environ=None, project_dir=None, lstat=os.lstat, realpath=os.path.realpath):
    """May this folder be authorized / searched?  Returns FolderCheck(ok, reason, real_path). Never raises."""
    try:
        problem, clean = clean_path(path)
        if problem:
            return FolderCheck(False, problem, None)
        home_s = _home(home)
        home_n, p = _norm(home_s), _norm(clean)
        if not p.startswith(home_n.rstrip("\\") + "\\"):
            return FolderCheck(False, R_OUTSIDE, None)
        rel_parts = clean[len(os.path.abspath(home_s).rstrip("\\")) + 1:].split("\\")
        if rel_parts[0].casefold() == "appdata":
            return FolderCheck(False, R_APPDATA, None)
        if _onedrive(p, home_n, environ):
            return FolderCheck(False, R_ONEDRIVE, None)
        if is_protected(clean, home_s, environ=environ, project_dir=project_dir):
            return FolderCheck(False, R_PROTECTED, None)
        current = os.path.abspath(home_s)
        verdict = _safe_dir(current, lstat)
        if verdict != "ok":
            return FolderCheck(False, R_UNSAFE if verdict == R_NOT_DIR else verdict, None)
        for part in rel_parts:
            current = os.path.join(current, part)
            verdict = _safe_dir(current, lstat)
            if verdict != "ok":
                return FolderCheck(False, verdict, None)
        real = realpath(clean)
        if not isinstance(real, str) or _norm(real) != p or clean_path(real)[0] is not None:
            return FolderCheck(False, R_REAL, None)
        return FolderCheck(True, "ok", real)
    except Exception:  # noqa: BLE001  fail closed
        return FolderCheck(False, R_ERROR, None)


# ---- search ---------------------------------------------------------------------------------
def name_key(name):
    return unicodedata.normalize("NFC", name).casefold()


def normalize_query(text):
    """The search words (tuple) or None if the query is not acceptable."""
    if not isinstance(text, str) or len(text) > MAX_QUERY_CHARS * 4:
        return None
    t = " ".join(name_key(text).split())
    if not t or len(t) > MAX_QUERY_CHARS:
        return None
    if any(ch in _FORBIDDEN_NAME_CHARS or unicodedata.category(ch) in _BAD_CATEGORIES for ch in t):
        return None
    words = tuple(t.split(" "))
    return words if len(words) <= MAX_QUERY_WORDS else None


def search(folders, query, home=None, environ=None, project_dir=None, *, max_depth=SEARCH_MAX_DEPTH,
           max_entries=SEARCH_MAX_ENTRIES, max_seconds=SEARCH_MAX_SECONDS, max_results=SEARCH_MAX_RESULTS,
           clock=time.monotonic, scandir=os.scandir, validate=validate_folder):
    """Search names in the authorized `folders` ({alias: path}). Returns a SearchResult, or None if the query is
    not acceptable. Reads directory listings only; never follows links; never opens or changes anything."""
    words = normalize_query(query)
    if words is None:
        return None
    home_s = _home(home)
    roots = protected_roots(home_s, environ, project_dir)
    deadline = clock() + max_seconds
    matches, stopped, refused = [], set(), []
    counts = {"scanned": 0, "unreadable": 0, "names": 0}

    def hard_stop():
        return bool(stopped & {"entries", "time", "results"})

    for alias, folder in sorted(dict(folders or {}).items()):
        if hard_stop():
            break
        check = validate(folder, home_s, environ, project_dir)
        if not check.ok:
            refused.append(alias)
            continue
        stack = [(check.path, "", 0)]
        while stack and not hard_stop():
            dirpath, rel, depth = stack.pop()
            if clock() >= deadline:
                stopped.add("time")
                break
            try:
                with scandir(dirpath) as listing:
                    entries = sorted(listing, key=lambda e: name_key(e.name))
            except OSError:
                counts["unreadable"] += 1
                continue
            subdirs = []
            for entry in entries:
                if counts["scanned"] >= max_entries:
                    stopped.add("entries")
                    break
                if clock() >= deadline:
                    stopped.add("time")
                    break
                counts["scanned"] += 1
                try:
                    if entry.is_symlink() or (hasattr(entry, "is_junction") and entry.is_junction()):
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    counts["unreadable"] += 1
                    continue
                attrs = getattr(st, "st_file_attributes", 0)
                if attrs & (UNSAFE_ATTRIBUTES | SKIPPED_ATTRIBUTES) or stat.S_ISLNK(st.st_mode):
                    continue
                if check_name(entry.name) is not None:
                    counts["names"] += 1
                    continue
                child = os.path.join(dirpath, entry.name)
                if is_protected(child, home_s, roots):
                    continue
                is_dir = stat.S_ISDIR(st.st_mode)
                rel_child = entry.name if not rel else rel + "\\" + entry.name
                key = name_key(entry.name)
                if all(w in key for w in words):
                    if len(matches) >= max_results:
                        stopped.add("results")
                        break
                    matches.append(Match(alias, rel_child, entry.name, is_dir, 0 if is_dir else st.st_size, st.st_mtime))
                if is_dir:
                    if depth + 1 > max_depth:
                        stopped.add("depth")
                    else:
                        subdirs.append((child, rel_child, depth + 1))
            stack.extend(reversed(subdirs))
    complete = not stopped and not counts["unreadable"] and not counts["names"] and not refused
    return SearchResult(tuple(matches), complete, frozenset(stopped), counts["scanned"], counts["unreadable"],
                        counts["names"], tuple(refused))


_INCOMPLETE_TEXT = (
    ("results", "There are more matches than I can show."),
    ("entries", "I stopped early because there were too many items to look at."),
    ("time", "I stopped early because the search took too long."),
    ("depth", "Some folders were too deep for me to search."),
)


def spoken_summary(result):
    """Text that is safe to SPEAK: counts and reasons only, never a file name or path."""
    if result is None:
        return "I could not use that search. Please use plain words without symbols."
    n = len(result.matches)
    parts = ["I found no matching files or folders." if n == 0 else
             f"I found {n} match{'es' if n != 1 else ''}. They are on screen."]
    if not result.complete:
        parts.append("The search is not complete.")
        for key, text in _INCOMPLETE_TEXT:
            if key in result.stopped:
                parts.append(text)
        if result.unreadable:
            parts.append("Some items could not be read.")
        if result.skipped_names:
            parts.append("Some items with unusual names were skipped.")
        if result.folders_refused:
            k = len(result.folders_refused)
            parts.append(f"{k} authorized folder{'s' if k != 1 else ''} failed the safety check, so I did not search "
                         f"{'it' if k == 1 else 'them'}.")
    return " ".join(parts)
