"""
quick_actions.py -- 2026-11-26 (Umer, after the Dexter video): open a folder by voice and play a YouTube video.

1) Open a folder. "open downloads", "downloads folder kholo", "show my documents": SAMMI opens the folder in File
   Explorer. Only two kinds of folders can ever be opened:
     - the six standard Windows folders (permissions.OPEN_FOLDER_STANDARD: desktop, documents, downloads, pictures,
       music, videos), found through Windows itself (SHGetKnownFolderPath, so a OneDrive move is followed), and
     - a folder Umer authorized himself with /folders add.
   Opening only SHOWS the folder on the screen: nothing is read, changed, deleted or sent anywhere. That is why it is
   allowed by voice (a misheard word can only pick another of these fixed folders, never a file). Files are never
   opened this way: the path must be an existing folder and Explorer gets the "explore" verb.

2) Play a YouTube video. "play the crimson desert trailer on youtube", "youtube pe arijit singh ke gaane chalao":
   SAMMI asks YouTube's own search page for the words (the same request a browser makes; no API key, nothing else is
   sent), takes the first video and opens https://www.youtube.com/watch?v=<id> in the default browser. If no video can
   be found, the YouTube search page for the words opens instead. Only these two URL shapes can ever be opened
   (checked by safe_youtube_url right before opening).

Standard library only. Nothing here asks permission: sammi_core / tool_executor run these through the permission gate
(open_folder:<name> and play_youtube:video) and the action log.
"""

import ctypes
import html
import json
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

import permissions

# ---- 1) folders -------------------------------------------------------------------------------------------------
# Windows known-folder ids (stable since Vista).
_KNOWN_FOLDER_IDS = {
    "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
    "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
}
# How people say them (speech recognition often drops or adds an "s").
FOLDER_ALIASES = {
    "desktop": ("desktop", "desk top"),
    "documents": ("documents", "document", "docs", "my documents"),
    "downloads": ("downloads", "download", "downloaded files"),
    "pictures": ("pictures", "picture", "photos", "images"),
    "music": ("music", "songs folder"),
    "videos": ("videos", "video"),
}
assert set(_KNOWN_FOLDER_IDS) == set(FOLDER_ALIASES) == set(permissions.OPEN_FOLDER_STANDARD)

MSG_FOLDER_OPENED = "Opening {label}."
MSG_FOLDER_MISSING = "I could not find that folder on this laptop, so I did not open anything."
MSG_FOLDER_UNKNOWN = ("I can open desktop, documents, downloads, pictures, music, videos, or a folder you added with "
                      "/folders add.")
MSG_FOLDER_FAILED = "Windows could not open that folder."

# The wake words often stay in the transcript, misheard ("hey semi open downloads", 2026-11-27 live test).
_WAKE_NAMES = r"(?:sammi|sammy|sami|samy|semi|semmi|sammie|samee|sumi|summy|shami)"
_FILLER = (r"(?:(?:hey|hi|ok|okay|a)\s+)?(?:" + _WAKE_NAMES + r"\s*)?[\s,]*"
           r"(?:please\s+|can you\s+|could you\s+|zara\s+|just\s+)?")
# Words that mean the sentence asks for more than opening a folder: then it is never taken as a folder request.
_OTHER_ACTION = re.compile(r"\b(?:and|aur|then|phir|also|delete|remove|trash|move|rename|copy|create|make|find|search|"
                           r"send|email|close|band|play|chalao|youtube)\b")
_OPEN_WORD = re.compile(r"\b(?:open|show|kholo|khol|dikhao|dikha|go to)\b")
MAX_LOOSE_WORDS = 9
_LOOSE_FILLER = frozenset("""
open show go to kholo khol do dikhao dikha karo kar up me my the a folder folders like i mean matlab please plz yaar
na uh um hey hi ok okay can you could just zara wala wala waala mujhe mera meri files of
""".split())
_OPEN_EN = r"(?:open|show|show me|open up|go to|take me to)"
_OPEN_UR = r"(?:kholo|khol do|kholdo|khol|open karo|open kar do|open kardo|open|dikhao|dikhado|dikha do)"
_TAIL = r"(?:\s+(?:please|for me|plz|yaar|na))*"


def _clean(text):
    t = unicodedata.normalize("NFKC", str(text or "")).lower()
    t = re.sub(r"[^\w\s']", " ", t)
    return " ".join(t.split())


def parse_open_folder(text):
    """The spoken folder words for a plain 'open <folder>' request, else None. Strict on purpose: anything more
    ('open downloads and chrome', 'delete ... from downloads') is NOT a plain folder request and goes on as before."""
    t = _clean(text)
    m = (re.fullmatch(_FILLER + _OPEN_EN + r"\s+(?:my\s+|the\s+)?(.+?)(\s+folder)?" + _TAIL, t)
         or re.fullmatch(_FILLER + r"(?:my\s+|the\s+)?(.+?)(\s+folder)?\s+" + _OPEN_UR + _TAIL, t))
    if not m:
        return None
    name = m.group(1).strip()
    if not name or len(name) > 40 or re.search(r"\b(?:and|aur|then|phir|also)\b", name):
        return None
    return name, bool(m.group(2))


def loose_folder_key(text):
    """For a short spoken sentence that clearly says open + ONE standard folder but has extra words the strict parser
    does not accept ("open downloads like downloads folder", "uh open my downloads yaar"): that folder's key, else None.
    Several different folders, any other action word or a long sentence -> None."""
    t = _clean(text)
    words = t.split()
    if not words or len(words) > MAX_LOOSE_WORDS or not _OPEN_WORD.search(t) or _OTHER_ACTION.search(t):
        return None
    found, alias_words = set(), set()
    for key, aliases in FOLDER_ALIASES.items():
        for alias in (key,) + aliases:
            if re.search(r"\b" + re.escape(alias) + r"\b", t):
                found.add(key)
                alias_words.update(alias.split())
    if len(found) != 1:
        return None
    # Every other word must be filler, so "open spotify music" is never taken as the Music folder.
    for word in words:
        if word not in alias_words and word not in _LOOSE_FILLER and not re.fullmatch(_WAKE_NAMES, word):
            return None
    return found.pop()


def standard_folder_key(name):
    """'downloads' for 'download' / 'Downloads' / 'downloaded files', else None."""
    n = _clean(name)
    if n.endswith(" folder"):
        n = n[:-len(" folder")]
    for key, aliases in FOLDER_ALIASES.items():
        if n == key or n in aliases:
            return key
    return None


def _known_folder_path(key):
    """The real path Windows uses for a standard folder (follows a OneDrive / other-drive move), or None."""
    guid_text = _KNOWN_FOLDER_IDS[key]
    try:
        class GUID(ctypes.Structure):
            _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort), ("d3", ctypes.c_ushort),
                        ("d4", ctypes.c_ubyte * 8)]

        g = GUID()
        ole32 = ctypes.windll.ole32
        if ole32.CLSIDFromString(ctypes.c_wchar_p(guid_text), ctypes.byref(g)) != 0:
            return None
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) != 0:
            return None
        try:
            return out.value
        finally:
            ole32.CoTaskMemFree(out)
    except (AttributeError, OSError, ValueError):
        return None


def standard_folder_path(key, known=None, home=None):
    """Windows' path for the standard folder, falling back to <home>\\<Name>. None if it is not an existing folder."""
    path = (known or _known_folder_path)(key)
    if not path:
        path = str(Path(home or Path.home()) / key.capitalize())
    return path if os.path.isdir(path) else None


def open_folder_path(path, starter=None):
    """Open an EXISTING folder in File Explorer. (ok, message). Never opens a file."""
    if not isinstance(path, str) or permissions.folder_target_problem(path) is not None or not os.path.isdir(path):
        return False, MSG_FOLDER_MISSING
    try:
        (starter or (lambda p: os.startfile(p, "explore")))(path)
    except OSError:
        return False, MSG_FOLDER_FAILED
    return True, None


# ---- 2) YouTube -------------------------------------------------------------------------------------------------
SEARCH_URL = "https://www.youtube.com/results?search_query="
WATCH_URL = "https://www.youtube.com/watch?v="
_VIDEO_ID = r"[A-Za-z0-9_-]{11}"
_SAFE_URL = re.compile(r"https://www\.youtube\.com/(?:watch\?v=" + _VIDEO_ID +
                       r"|results\?search_query=[A-Za-z0-9%+._~\-]{1,600})")
MAX_QUERY = 200
FETCH_TIMEOUT_S = 3.0    # one network wait
FETCH_DEADLINE_S = 3.0   # the whole page read; then the search page opens instead
READ_CHUNK = 65536
MAX_PAGE_BYTES = 4_000_000

MSG_FINDING = "Finding it on YouTube."
MSG_PLAYING = "Here it is on YouTube."
MSG_SEARCH_PAGE = "I could not pick one video, so I opened the YouTube search for it."
MSG_YT_FAILED = "I could not open YouTube."

_PLAY_EN = r"(?:play|put on|open|show|show me|find|search|search for|watch|start)"
_YT_UR = r"(?:chalao|chala do|chalado|lagao|laga do|lagado|play karo|play kar do|play kardo|dikhao|dikha do|dikhado|" \
         r"kholo|khol do|search karo|search kar do|sunao|suna do)"
_ON_YT = r"(?:on|in|from)\s+(?:the\s+)?(?:youtube|you tube|yt)"
_YT_PREP = r"(?:youtube|you tube|yt)\s+(?:pe|par|per|pr|mein|main|me|pay)"


def parse_youtube_request(text):
    """(query, wants_search_page) for a clear 'play <words> on YouTube' request, else None.
    'open youtube' alone is NOT this (that stays the normal 'open site')."""
    t = _clean(text)
    patterns = (
        _FILLER + _PLAY_EN + r"\s+(.+?)\s+" + _ON_YT + _TAIL,                 # play X on youtube
        _FILLER + r"(?:on\s+)?(?:youtube|you tube|yt)\s+" + _PLAY_EN + r"\s+(.+?)" + _TAIL,  # youtube play X
        _FILLER + _YT_PREP + r"\s+(.+?)\s+" + _YT_UR + _TAIL,                 # youtube pe X chalao
        _FILLER + r"(.+?)\s+" + _YT_PREP + r"\s+" + _YT_UR + _TAIL,           # X youtube pe chalao
    )
    for pattern in patterns:
        m = re.fullmatch(pattern, t)
        if m:
            query = m.group(1).strip()
            if query in {"", "youtube", "you tube", "yt", "it", "something", "kuch"} or len(query) > MAX_QUERY:
                return None
            return query, bool(re.search(r"\bsearch\b", t))
    return None


def clean_query(query):
    """Short plain search words, or None."""
    if not isinstance(query, str):
        return None
    q = " ".join(query.split())
    if not q or len(q) > MAX_QUERY:
        return None
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp") for ch in q):
        return None
    return q


def search_url(query):
    return SEARCH_URL + urllib.parse.quote_plus(query)


def watch_url(video_id):
    return WATCH_URL + video_id


def safe_youtube_url(url):
    """True only for a YouTube watch page or a YouTube search page (nothing else is ever opened)."""
    return isinstance(url, str) and bool(_SAFE_URL.fullmatch(url))


_FIRST_VIDEO_MARK = b'"videoRenderer":{"videoId"'


def _fetch_page(url, clock=None):
    """YouTube's results page, read in pieces: it stops as soon as the first video (plus its title) has arrived, or
    after FETCH_DEADLINE_S in total (2026-11-27: one live request took 32 s on a slow connection; the page is ~1.4 MB
    and the first video sits after ~0.9 MB). Whatever arrived by then is returned."""
    clock = clock or time.monotonic
    deadline = clock() + FETCH_DEADLINE_S
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/131.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_S) as response:  # noqa: S310  fixed https URL
        if response.geturl().split("?")[0] != SEARCH_URL.split("?")[0]:
            return ""  # redirected (consent page etc.): treat as "not found"
        data, found_at = bytearray(), -1
        while len(data) < MAX_PAGE_BYTES and clock() < deadline:
            chunk = response.read(READ_CHUNK)
            if not chunk:
                break
            data += chunk
            if found_at < 0:
                found_at = data.find(_FIRST_VIDEO_MARK, max(0, len(data) - len(chunk) - len(_FIRST_VIDEO_MARK)))
            if found_at >= 0 and len(data) - found_at > 20000:  # the title follows within a few KB
                break
        return bytes(data).decode("utf-8", "replace")


def _title_near(page, start):
    m = re.search(r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.){1,200})"', page[start:start + 4000])
    if not m:
        return ""
    try:
        title = json.loads('"' + m.group(1) + '"')
    except ValueError:
        return ""
    title = html.unescape(" ".join(title.split()))
    title = "".join(ch for ch in title if unicodedata.category(ch)[0] != "C")
    return title[:100]


def find_first_video(query, fetch=None):
    """(video_id, title) of the first normal video in YouTube's results for `query`, or (None, '')."""
    try:
        page = (fetch or _fetch_page)(search_url(query))
    except Exception:  # noqa: BLE001  no internet, timeout, YouTube changed: fall back to the search page
        return None, ""
    if not isinstance(page, str):
        return None, ""
    m = re.search(r'"videoRenderer":\{"videoId":"(' + _VIDEO_ID + r')"', page)
    if m:
        return m.group(1), _title_near(page, m.end())
    # YouTube sometimes leads with a newer card layout (artist mix, lockup view): take its first watch target.
    m = re.search(r'"watchEndpoint":\{"videoId":"(' + _VIDEO_ID + r')"', page)
    return (m.group(1), "") if m else (None, "")


def open_youtube_url(url, opener=None):
    """Open a checked YouTube URL in the default browser. (ok, message_or_None)."""
    if not safe_youtube_url(url):
        return False, MSG_YT_FAILED
    try:
        ok = (opener or webbrowser.open)(url)
    except Exception:  # noqa: BLE001
        return False, MSG_YT_FAILED
    return (True, None) if ok else (False, MSG_YT_FAILED)


def play_youtube(query, search_page=False, fetch=None, opener=None, out=None):
    """Find and open the video. (ok, spoken_message). `out` prints the title on screen (never sent anywhere)."""
    q = clean_query(query)
    if q is None:
        return False, MSG_YT_FAILED
    video_id, title = (None, "") if search_page else find_first_video(q, fetch)
    url = watch_url(video_id) if video_id else search_url(q)
    ok, problem = open_youtube_url(url, opener)
    if not ok:
        return False, problem
    if out is not None:
        out(f"  YouTube: {title or q}  ({url})")
    if video_id:
        return True, MSG_PLAYING
    return True, ("Opening the YouTube search." if search_page else MSG_SEARCH_PAGE)
