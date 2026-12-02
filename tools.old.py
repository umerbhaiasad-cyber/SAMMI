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
        if ok:
            return True, f"Opened {label} in the browser."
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
    if result.returncode == 0:
        return True, f"I sent the command to open {label}. If it does not open, tell me."
    return False, f"{label} was not found or did not open (Windows gave an error)."
