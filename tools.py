"""
tools.py -- SAMMI's hands. First tool: opening approved apps and websites.

Two separate parts:
1. match_action(text)  -- only understands text, runs nothing. So it can be tested anywhere
                          (test_tools.py).
2. run_action(action)  -- actually opens the app/website. Windows only.

SECURITY (please understand this):
- Only the APPS and SITES lists below can ever be opened.
- A command is NEVER run from the text you type. The text is only read to see which name
  from the list appears in it.
- Before every action, main.py asks you yes/no.
To add a new app, just add one entry to APPS.
"""

import re
import subprocess
import sys
import webbrowser

# key -> label (shown on screen), aliases (how people write it), target (Windows name)
APPS = {
    "chrome": {
        "label": "Chrome",
        "aliases": ["google chrome", "chrome", "crome"],
        "target": "chrome",
    },
    "brave": {"label": "Brave", "aliases": ["brave"], "target": "brave"},
    "notepad": {
        "label": "Notepad",
        "aliases": ["notepad", "note pad"],
        "target": "notepad",
    },
    "calculator": {
        "label": "Calculator",
        "aliases": ["calculator", "calculater", "calc"],
        "target": "calc",
    },
}

SITES = {
    "youtube": {
        "label": "YouTube",
        "aliases": ["youtube", "yt"],
        "url": "https://www.youtube.com",
    },
    "google": {
        "label": "Google",
        "aliases": ["google"],
        "url": "https://www.google.com",
    },
    "github": {
        "label": "GitHub",
        "aliases": ["github"],
        "url": "https://github.com",
    },
    "gmail": {
        "label": "Gmail",
        "aliases": ["gmail"],
        "url": "https://mail.google.com",
    },
}

# "open", "start", "launch" -- and the Roman Urdu words "kholo", "khol do", "chalao" still work
_OPEN_WORDS = re.compile(
    r"\b(kholo|khol|kholna|kholein|kholiye|open|start|launch|chalao|chala)\b"
)
# To ignore sentences like "don't open" / "nahi khol" / "mat kholo"
_NEGATIVE_WORDS = re.compile(r"\b(nahi|nahin|nhi|mat|dont|don't)\b")


_OPEN_LIST = ["kholo", "khol", "kholna", "kholein", "kholiye", "open", "start", "launch", "chalao", "chala"]


# --- Typo-friendly matching -----------------------------------------------------
# A typo like "chorme" or "opne" still counts, but only when it is very close to a name
# that is already in the lists above. Nothing new can ever be opened this way: the target
# is always taken from APPS/SITES, and main.py still asks yes/no first.


def _distance(a: str, b: str) -> int:
    """Number of typos between two words (insert, delete, change, or swap two neighbors)."""
    prev2 = None
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)  # two neighbors swapped
        prev2, prev = prev, cur
    return prev[len(b)]


def _allowed_typos(name: str) -> int:
    """Short names must be exact. Medium names allow 1 typo. Long names allow 2."""
    if len(name) < 4:
        return 0
    return 1 if len(name) < 10 else 2


def _is_close(word: str, name: str):
    """Return the number of typos if `word` is close enough to `name`, else None."""
    if len(word) < 4:  # very short words are never fuzzy-matched
        return None
    d = _distance(word, name)
    return d if d <= _allowed_typos(name) else None


def _has_open_word(text: str) -> bool:
    if _OPEN_WORDS.search(text):
        return True
    return any(_is_close(w, ow) is not None for w in re.findall(r"[a-z0-9]+", text) for ow in _OPEN_LIST)


def _find_target(text: str):
    """Find a name from the lists inside the text. The longest name wins
    (so 'google chrome' opens the Chrome app, not the Google website).
    Exact spelling beats a typo when the lengths are equal."""
    words = re.findall(r"[a-z0-9]+", text)
    grams = words + [f"{a} {b}" for a, b in zip(words, words[1:])]  # single words + word pairs
    best = None  # (alias_len, -typos, kind, key)
    for kind, table in (("app", APPS), ("site", SITES)):
        for key, info in table.items():
            for alias in info["aliases"]:
                if re.search(r"\b" + re.escape(alias) + r"\b", text):
                    typos = 0
                else:
                    close = [t for t in (_is_close(g, alias) for g in grams) if t is not None]
                    if not close:
                        continue
                    typos = min(close)
                cand = (len(alias), -typos, kind, key)
                if best is None or cand[:2] > best[:2]:
                    best = cand
    return None if best is None else (best[0], best[2], best[3])


def match_action(text: str):
    """Work out what Umer wants to open from his text.

    Returns:
      None                          -- nothing to open (or not understood)
      {"kind", "key", "label", ...} -- one approved app or site
    This function runs nothing.
    """
    t = text.lower().strip()
    if not _has_open_word(t):
        return None
    if _NEGATIVE_WORDS.search(t):
        return None
    found = _find_target(t)
    if found is None:
        return None
    _, kind, key = found
    info = (APPS if kind == "app" else SITES)[key]
    action = {"kind": kind, "key": key, "label": info["label"]}
    if kind == "app":
        action["target"] = info["target"]
    else:
        action["url"] = info["url"]
    return action


def run_action(action: dict):
    """Run the action. Returns (ok, message)."""
    label = action["label"]
    if action["kind"] == "site":
        try:
            ok = webbrowser.open(action["url"])
        except Exception as e:
            return False, f"Could not open {label}: {e}"
        if ok:  # M11 (2026-11-25, Umer: "don't talk too much"): a short reply
            return True, f"Opening {label}."
        return False, f"Could not open {label} (the browser did not respond)."

    # kind == "app"
    if sys.platform != "win32":
        return False, "Opening apps only works on Windows for now."
    try:
        # "start" is Windows' own command. The target comes only from the APPS list,
        # not from your text. shell=True is not used.
        result = subprocess.run(
            ["cmd", "/c", "start", "", action["target"]],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception as e:
        return False, f"Could not open {label}: {e}"
    if result.returncode == 0:  # M11 (2026-11-25, Umer: "say 'open Chrome', don't talk too much")
        return True, f"Opening {label}."
    return False, f"{label} was not found or did not open (Windows gave an error)."


# =====================================================================================
# === Milestone 4, Step 3: installed apps through Start Menu shortcuts (.lnk) =========
# Everything ABOVE this line is unchanged. The code below is NEW. match_action() and
# run_action() do not use it, and main.py does not call it yet (that is Step 4).
#
# This is a second, stricter path. It is the only way an app outside the APPS list can ever
# be opened, and it works like this:
#   1. read_shortcut: a Start Menu .lnk file is READ as bytes by our own small parser
#      (parse_shortcut). Nothing is run, no PowerShell, no COM, no shell.
#   2. validate_installed_target: the program the shortcut points to must pass
#      permissions.check_app_target (a plain .exe inside Program Files / Program Files (x86) /
#      %LocalAppData%\Programs, not cmd/powershell/python/..., no extra arguments), its real
#      path (after symlinks/junctions) must pass the same check, and the file must exist.
#   3. find_installed_app: returns the action_id and the exact target for permissions.py to
#      decide on. A shortcut is never trusted just because it is in the Start Menu.
#   4. open_installed_app: checks everything AGAIN right before starting, and starts only the
#      one approved .exe path: os.startfile(path). No shell, no cmd, no arguments, nothing else.
# This code does not ask Umer and does not decide permissions. main.py does that (Step 4).
# It only works on Windows (os.startfile, real Start Menu). On Linux it is tested with fake
# shortcut files and a fake launcher.
# =====================================================================================

import os
import struct
from collections import namedtuple

ShortcutInfo = namedtuple("ShortcutInfo", "ok target arguments reason")
# status: "ok" | "not_found" (nothing with that name: the chat may carry on) | "refused" (found, but SAMMI will not open it:
# tell Umer and log DENIED, do NOT pass it on to the chat) | "ambiguous" | "invalid" (not an app name) | "error"
AppLookup = namedtuple("AppLookup", "ok status action_id label target reason candidates")

_LNK_MAX_BYTES = 256 * 1024  # real shortcuts are a few KB; anything bigger is refused
_LNK_CLSID = bytes([0x01, 0x14, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46])
_LNK_HAS_ID_LIST = 0x01
_LNK_HAS_LINK_INFO = 0x02
_LNK_HAS_NAME = 0x04
_LNK_HAS_RELATIVE_PATH = 0x08
_LNK_HAS_WORKING_DIR = 0x10
_LNK_HAS_ARGUMENTS = 0x20
_LNK_IS_UNICODE = 0x80
_LNK_FORCE_NO_LINK_INFO = 0x100
_ANSI_CODEC = "mbcs" if sys.platform == "win32" else "cp1252"
_MAX_SHORTCUTS = 3000  # how many .lnk files one scan looks at
_MAX_DEPTH = 5  # how deep in Start Menu folders one scan goes


def _permissions():
    import permissions  # imported here, so the old parts of tools.py work even without this module

    return permissions


def _lnk_fail(reason):
    return ShortcutInfo(False, None, None, reason)


def _lnk_cstring(buf, offset, wide):
    """A zero-terminated text inside `buf` starting at `offset`. Raises ValueError if it is not there."""
    if offset <= 0 or offset >= len(buf):
        raise ValueError("offset outside the data")
    if wide:
        i = offset
        while i + 1 < len(buf):
            if buf[i] == 0 and buf[i + 1] == 0:
                return bytes(buf[offset:i]).decode("utf-16-le", errors="replace")
            i += 2
        raise ValueError("unterminated text")
    end = bytes(buf).find(b"\x00", offset)
    if end < 0:
        raise ValueError("unterminated text")
    return bytes(buf[offset:end]).decode(_ANSI_CODEC, errors="replace")


def _lnk_join(base, suffix):
    if not suffix:
        return base
    return base + suffix if base.endswith("\\") else base + "\\" + suffix


def _parse_shortcut(data):
    if not isinstance(data, (bytes, bytearray)):
        return _lnk_fail("That is not a shortcut file.")
    if len(data) > _LNK_MAX_BYTES:
        return _lnk_fail("The shortcut file is too big.")
    if len(data) < 76 or struct.unpack_from("<I", data, 0)[0] != 0x4C or bytes(data[4:20]) != _LNK_CLSID:
        return _lnk_fail("That is not a normal Windows shortcut file.")
    flags = struct.unpack_from("<I", data, 20)[0]
    if flags & _LNK_FORCE_NO_LINK_INFO:
        return _lnk_fail("The shortcut does not say where the program is.")
    pos = 76
    if flags & _LNK_HAS_ID_LIST:
        pos += 2 + struct.unpack_from("<H", data, pos)[0]
    if not flags & _LNK_HAS_LINK_INFO:
        return _lnk_fail("The shortcut has no plain file location (a Store app or a special shortcut).")

    info_start = pos
    info_size = struct.unpack_from("<I", data, info_start)[0]
    if info_size < 0x1C or info_start + info_size > len(data):
        return _lnk_fail("The shortcut file is damaged.")
    info = bytes(data[info_start:info_start + info_size])
    header_size, info_flags, _volume, local_off, _network, suffix_off = struct.unpack_from("<IIIIII", info, 4)
    if header_size < 0x1C or header_size > info_size:
        return _lnk_fail("The shortcut file is damaged.")
    if not info_flags & 0x1:
        return _lnk_fail("The shortcut does not point to a file on this laptop.")

    ansi_path = _lnk_join(_lnk_cstring(info, local_off, False), _lnk_cstring(info, suffix_off, False) if suffix_off else "")
    path = ansi_path
    if header_size >= 0x24:
        wide_local, wide_suffix = struct.unpack_from("<II", info, 28)
        if wide_local:
            wide_path = _lnk_join(_lnk_cstring(info, wide_local, True), _lnk_cstring(info, wide_suffix, True) if wide_suffix else "")
            if ansi_path.isascii() and "?" not in ansi_path and ansi_path.lower() != wide_path.lower():
                return _lnk_fail("The shortcut gives two different locations, so I will not use it.")
            path = wide_path

    # Text fields after LinkInfo, in this fixed order. Only the arguments are needed, so stop after them.
    pos = info_start + info_size
    wide_text = bool(flags & _LNK_IS_UNICODE)
    arguments = ""
    for flag in (_LNK_HAS_NAME, _LNK_HAS_RELATIVE_PATH, _LNK_HAS_WORKING_DIR, _LNK_HAS_ARGUMENTS):
        if not flags & flag:
            continue
        count = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        size = count * 2 if wide_text else count
        if pos + size > len(data):
            return _lnk_fail("The shortcut file is damaged.")  # cannot tell if it has options: refuse
        if flag == _LNK_HAS_ARGUMENTS:
            raw = bytes(data[pos:pos + size])
            arguments = raw.decode("utf-16-le", errors="replace") if wide_text else raw.decode(_ANSI_CODEC, errors="replace")
            break
        pos += size
    return ShortcutInfo(True, path, arguments, "ok")


def parse_shortcut(data):
    """Read the bytes of a .lnk file. Returns ShortcutInfo(ok, target, arguments, reason). Never raises.
    Only the plain file location (LinkInfo) is used. The shortcut itself is never opened or run."""
    try:
        return _parse_shortcut(data)
    except Exception:  # noqa: BLE001  any damage = refuse
        return _lnk_fail("The shortcut file is damaged.")


def _strip_extended_prefix(path):
    if isinstance(path, str) and path.startswith("\\\\?\\") and re.match(r"^[A-Za-z]:\\", path[4:]):
        return path[4:]
    return path


def _resolve_target(target, arguments="", roots=None, resolve=None, isfile=None):
    """Check a target. Returns (ok, reason, real_path, canonical). `real_path` is what may be started."""
    perm = _permissions()
    roots = perm.default_app_roots() if roots is None else roots
    resolve = resolve or os.path.realpath
    isfile = isfile or os.path.isfile
    ok, why, _canon = perm.check_app_target(target, roots, arguments)
    if not ok:
        return False, why, None, None
    try:
        real = _strip_extended_prefix(resolve(target))
        if not isinstance(real, str):
            raise TypeError("not text")
    except Exception:  # noqa: BLE001
        return False, "I could not work out where that program really is.", None, None
    ok, why, real_canon = perm.check_app_target(real, roots)
    if not ok:
        return False, "The shortcut really leads somewhere else, and that place is not safe: " + why, None, None
    try:
        exists = bool(isfile(real))
    except Exception:  # noqa: BLE001
        exists = False
    if not exists:
        return False, "The program file is not on this laptop (the shortcut may be old).", None, None
    return True, "ok", real, real_canon


def validate_installed_target(target, arguments="", roots=None, resolve=None, isfile=None):
    """Is this the real, safe .exe of an installed app? Returns (ok, reason, canonical_real_target)."""
    ok, why, _real, canon = _resolve_target(target, arguments, roots, resolve, isfile)
    return ok, why, canon


def start_menu_dirs(environ=None):
    """The two Start Menu 'Programs' folders (all users, this user), only if they look like the real places."""
    env = os.environ if environ is None else environ
    tail = "\\Microsoft\\Windows\\Start Menu\\Programs"
    found = []
    common = env.get("ProgramData", "")
    own = env.get("APPDATA", "")
    if isinstance(common, str) and re.fullmatch(r"[A-Za-z]:\\ProgramData", common, re.IGNORECASE):
        found.append(common + tail)
    if isinstance(own, str) and re.fullmatch(r"[A-Za-z]:\\Users\\[^\\]+\\AppData\\Roaming", own, re.IGNORECASE):
        found.append(own + tail)
    return found


def _app_name(text):
    """A shortcut/app name in the clean form used by action ids (lower case, plain), or None."""
    if not isinstance(text, str) or len(text) > 200:
        return None
    action_id = _permissions().make_action_id("open_installed_app", text)
    return None if action_id is None else action_id.split(":", 1)[1]


def _iter_shortcuts(dirs, max_files=_MAX_SHORTCUTS, max_depth=_MAX_DEPTH):
    """Yield (name, path) of .lnk files below the folders. Symlinked files are skipped; the walk is limited."""
    count = 0
    for base in dirs:
        base = str(base)
        if not os.path.isdir(base):
            continue
        base_depth = base.rstrip("\\/").count(os.sep)
        for root, subdirs, files in os.walk(base, followlinks=False):
            if root.rstrip("\\/").count(os.sep) - base_depth >= max_depth:
                subdirs[:] = []
            subdirs.sort()
            for name in sorted(files):
                full = os.path.join(root, name)
                if not name.lower().endswith(".lnk") or os.path.islink(full):
                    continue
                count += 1
                if count > max_files:
                    return
                yield name[:-4], full


def _check_shortcut_file(path, roots, resolve, isfile):
    """Read one .lnk file and check it. Returns (ok, reason, canonical_target)."""
    try:
        if os.path.getsize(path) > _LNK_MAX_BYTES:
            return False, "The shortcut file is too big.", None
        with open(path, "rb") as f:
            data = f.read(_LNK_MAX_BYTES + 1)
    except OSError:
        return False, "I could not read the shortcut file.", None
    info = parse_shortcut(data)
    if not info.ok:
        return False, info.reason, None
    return validate_installed_target(info.target, info.arguments, roots, resolve, isfile)


def list_installed_apps(dirs=None, roots=None, resolve=None, isfile=None, max_files=_MAX_SHORTCUTS):
    """Every Start Menu shortcut with SAMMI's verdict. Read only. Used by check_start_menu.py.
    Returns a list of {"name", "action_name", "ok", "target", "reason"}."""
    rows = []
    for name, path in _iter_shortcuts(start_menu_dirs() if dirs is None else dirs, max_files=max_files):
        ok, reason, canon = _check_shortcut_file(path, roots, resolve, isfile)
        action_name = _app_name(name)
        if ok and action_name is None:
            ok, reason, canon = False, "The shortcut's name has characters SAMMI does not accept.", None
        rows.append({"name": name, "action_name": action_name, "ok": ok, "target": canon, "reason": reason})
    return rows


def find_installed_app(query, dirs=None, roots=None, resolve=None, isfile=None, max_files=_MAX_SHORTCUTS):
    """Find ONE installed app by name in the Start Menu. Runs nothing.

    Returns AppLookup(ok, status, action_id, label, target, reason, candidates). When ok, `action_id` and `target`
    go to permissions.py (store.classify(action_id, target)). The name must be the whole shortcut name, or
    words of it; if two different programs match, nothing is chosen (status "ambiguous", candidates lists them).
    When status is "refused" the app was found but is not safe: action_id and label are given (for the log),
    target is None, and nothing may be opened."""
    def no(status, reason, candidates=(), action_id=None, label=None):
        return AppLookup(False, status, action_id, label, None, reason, list(candidates))

    try:
        name = _app_name(query)
        if name is None:
            return no("invalid", "I could not understand that app name.")
        words = name.split()
        matches = []
        for stem, path in _iter_shortcuts(start_menu_dirs() if dirs is None else dirs, max_files=max_files):
            shortcut_name = _app_name(stem)
            if shortcut_name is None:
                continue
            if shortcut_name == name:
                matches.append((0, stem, shortcut_name, path))
            elif all(w in shortcut_name.split() for w in words):
                matches.append((1, stem, shortcut_name, path))
        if not matches:
            return no("not_found", "I could not find an app with that name in the Start Menu.")
        best = min(m[0] for m in matches)
        pool = [m for m in matches if m[0] == best]  # an exact name beats a partial one

        good, refused = {}, []
        for _rank, stem, shortcut_name, path in pool:
            ok, reason, canon = _check_shortcut_file(path, roots, resolve, isfile)
            if ok:
                good.setdefault(canon, (stem, shortcut_name))
            else:
                refused.append((stem, shortcut_name, reason))
        if len(good) == 1:
            canon, (stem, shortcut_name) = next(iter(good.items()))
            return AppLookup(True, "ok", f"open_installed_app:{shortcut_name}", stem, canon, "ok", [])
        if len(good) > 1:
            names = sorted({stem for stem, _n in good.values()})
            return no("ambiguous", "More than one app matches (" + ", ".join(names) + "). Please say the full name.", names)
        stem, shortcut_name, reason = refused[0]
        return no("refused", f"I found '{stem}' but I will not open it: {reason}",
                  action_id=f"open_installed_app:{shortcut_name}", label=stem)
    except Exception:  # noqa: BLE001
        return no("error", "I could not search the Start Menu.")


def open_installed_app(target, label=None, roots=None, resolve=None, isfile=None, launcher=None):
    """Start ONE installed app. Returns (ok, message), like run_action().

    `target` must be the exact canonical path that find_installed_app gave and that was approved. Everything
    is checked again now (path form, real path, file exists), and the real path must still be the same one.
    The launcher gets exactly one thing: that path. No arguments, no shell. Permission is NOT checked here:
    main.py must only call this after permissions.py said TRUSTED or Umer said yes."""
    try:
        ok, why, real, canon = _resolve_target(target, "", roots, resolve, isfile)
        if not ok:
            return False, f"I will not open that app: {why}"
        if canon != str(target).lower():
            return False, "I will not open that app: the program is not in the same place as when it was approved."
        label = str(label)[:60] if label else os.path.basename(real.replace("\\", "/"))
        if launcher is None:
            if sys.platform != "win32":
                return False, "Opening apps only works on Windows for now."
            launcher = os.startfile
        launcher(real)
        return True, f"Opening {label}."  # M11 (2026-11-25, Umer): short reply
    except Exception as e:  # noqa: BLE001
        return False, f"Could not open the app: {type(e).__name__}"


# Words that are not part of an app's name in "open Spotify please" / "Spotify kholo do".
_FILLER_WORDS = frozenset({
    "please", "pls", "plz", "the", "a", "an", "my", "app", "application", "program", "software", "for", "me",
    "can", "you", "could", "would", "kar", "karo", "do", "dena", "de", "ko", "ye", "woh", "wo", "mera", "meri",
    "zara", "jaldi", "now", "abhi", "it",
})


def extract_app_name(text):
    """The app name inside a request like 'open Visual Studio Code please' or 'spotify kholo'.
    Returns the clean name (1 to 4 words) or None. Runs nothing. Use it only when match_action() found nothing."""
    if not isinstance(text, str) or len(text) > 200:
        return None
    t = text.lower().strip()
    if not _OPEN_WORDS.search(t) or _NEGATIVE_WORDS.search(t):
        return None
    words = [w for w in re.findall(r"[a-z0-9][a-z0-9.+\-]*", t) if w not in _FILLER_WORDS and not _OPEN_WORDS.fullmatch(w)]
    if not 1 <= len(words) <= 4:
        return None
    return _app_name(" ".join(words))


# =====================================================================================
# === 2026-11-27 Dexter plan Phase E (decision D4, approved by Umer): more approved websites ===
# Added below everything else (the old code above is unchanged). SAMMI only OPENS these; Umer reads and posts himself
# (there is no safe official way for an assistant to use these accounts). "whatsapp" alone means the Desktop app
# (store_apps.py), so WhatsApp Web needs the word "web". Each one is developer-trusted in permissions.py.
# =====================================================================================
DEXTER_SITES = {
    "instagram": {"label": "Instagram", "aliases": ["instagram", "insta"], "url": "https://www.instagram.com"},
    "facebook": {"label": "Facebook", "aliases": ["facebook", "fb"], "url": "https://www.facebook.com"},
    "whatsappweb": {"label": "WhatsApp Web", "aliases": ["whatsapp web", "web whatsapp"], "url": "https://web.whatsapp.com"},
    "twitter": {"label": "X", "aliases": ["twitter", "x.com"], "url": "https://x.com"},
    "tiktok": {"label": "TikTok", "aliases": ["tiktok", "tik tok"], "url": "https://www.tiktok.com"},
    "linkedin": {"label": "LinkedIn", "aliases": ["linkedin", "linked in"], "url": "https://www.linkedin.com"},
    "netflix": {"label": "Netflix", "aliases": ["netflix"], "url": "https://www.netflix.com"},
    "chatgpt": {"label": "ChatGPT", "aliases": ["chatgpt", "chat gpt"], "url": "https://chatgpt.com"},
    "drive": {"label": "Google Drive", "aliases": ["google drive"], "url": "https://drive.google.com"},
    "maps": {"label": "Google Maps", "aliases": ["google maps", "maps"], "url": "https://www.google.com/maps"},
    "wikipedia": {"label": "Wikipedia", "aliases": ["wikipedia"], "url": "https://en.wikipedia.org"},
    "amazon": {"label": "Amazon", "aliases": ["amazon"], "url": "https://www.amazon.com"},
    "daraz": {"label": "Daraz", "aliases": ["daraz"], "url": "https://www.daraz.pk"},
}
SITES.update(DEXTER_SITES)
