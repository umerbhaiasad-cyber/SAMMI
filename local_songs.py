"""
local_songs.py -- 2026-12-01 (Umer's live test: "open media player and play intro song" did nothing).

"play intro song" / "intro song chalao" / "open media player and play intro" -> find a song or video FILE with those
words in its name in Umer's own Music, Videos, Downloads, Desktop and Documents folders, and play it with Windows'
default player for that file type (on this laptop .mp3 opens in Media Player). Everything happens on the laptop: the
file name is never sent to Gemini (the sentence is answered locally) and is only PRINTED, never spoken (spoken text
may go to the online voice); nothing is changed, moved or uploaded.

Safety:
  - only these media file types are ever opened (a song or video is not a program); never a folder or shortcut;
  - only regular local files: links / junctions, hidden or system files, and cloud placeholders / offline files are
    skipped, and the file is checked again right before it is opened;
  - the search is limited (depth 3, 20,000 entries, 1.5 s), runs nothing, and reads only names;
  - nothing found -> None: the sentence goes on exactly as before (a YouTube song etc.).
Outside the real app nothing is ever opened (tests pass their own starter).
"""

import os
import re
import stat
import time

import desktop_control
import quick_actions

MEDIA_EXTS = frozenset({".mp3", ".m4a", ".wav", ".wma", ".flac", ".aac", ".ogg", ".opus",
                        ".mp4", ".mkv", ".avi", ".wmv", ".mov", ".webm"})
SEARCH_FOLDERS = ("music", "videos", "downloads", "desktop", "documents")  # in this order of preference
MAX_DEPTH = 3
MAX_ENTRIES = 20000
MAX_SECONDS = 1.5
FILE_ATTRIBUTE_HIDDEN, FILE_ATTRIBUTE_SYSTEM = 0x2, 0x4
FILE_ATTRIBUTE_REPARSE_POINT, FILE_ATTRIBUTE_OFFLINE = 0x400, 0x1000
FILE_ATTRIBUTE_RECALL_ON_OPEN, FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x40000, 0x400000
_BAD_ATTRS = (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM | FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_OFFLINE
              | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)

MSG_PLAYING = "Playing your song."  # the file name is only printed: spoken text can go to the online voice
MSG_FAILED = "The song did not open."

_W = r"(?:(?:hey )?(?:sammi|sammy|sami|semi) )?(?:please |can you |could you )?"
_PLAYER = r"(?:the |my )?(?:windows )?(?:media player|music player|vlc(?: player)?|vlc media player|groove(?: music)?)"
_KIND = r"(?: (?:song|songs|gana|gaana|track|music|mp3|video|audio))?"
_OPEN_AND_PLAY = re.compile(_W + r"(?:open|start|launch) " + _PLAYER + r"(?: and| then| and then)? (?:play|chalao|lagao) "
                            r"(.+?)" + _KIND + r"(?: please)?")
_PLAY = re.compile(_W + r"(?:play|bajao|sunao) (?:the |my |a )?(.+?)" + _KIND + r"(?: please| for me)?")
_URDU = re.compile(_W + r"(?:mera |meri |mere )?(.+?) (?:song|gana|gaana) (?:chalao|lagao|bajao|play karo|sunao|laga do"
                   r"|chala do)")
# Words that are not a song name ("play music" / "play next song" are other commands)
_NOT_A_NAME = frozenset({"music", "song", "songs", "something", "anything", "it", "this", "that", "next", "previous",
                         "last", "the", "a", "my", "some", "video", "videos", "playlist", "gana", "gaana", "pause",
                         "again", "more", "on"})


def _words(text):
    return " ".join(re.sub(r"[^a-z0-9' ]", " ", str(text or "").lower().replace("_", " ")).split())


def parse(text):
    """(query, player_named) for a request to play a named song, else None."""
    t = _words(text)
    if not t or len(t.split()) > 12 or "youtube" in t or "you tube" in t:
        return None
    m = _OPEN_AND_PLAY.fullmatch(t)
    player = bool(m)
    m = m or _PLAY.fullmatch(t) or _URDU.fullmatch(t)
    if not m:
        return None
    query = m.group(1).strip()
    words = query.split()
    if not 1 <= len(words) <= 6 or all(w in _NOT_A_NAME for w in words) or any(len(w) > 30 for w in words):
        return None
    return query, player


def _bad_attrs(st):
    return bool(getattr(st, "st_file_attributes", 0) & _BAD_ATTRS) or stat.S_ISLNK(st.st_mode)


def _name_words(file_name):
    stem = os.path.splitext(file_name)[0]
    return re.sub(r"[^a-z0-9' ]", " ", stem.lower().replace("_", " ")).split()


def match_rank(query, file_name):
    """(extra_words, length) when every word of `query` is a word of the file's name, else None. Lower = better."""
    q = query.split()
    words = _name_words(file_name)
    if not q or not words or not all(w in words for w in q):
        return None
    return (len(words) - len(set(q)), len(file_name))


def _walk(root, clock, deadline, budget):
    """Yield (path, name) of regular media files under root (depth MAX_DEPTH), skipping links / hidden / cloud items."""
    stack = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            budget[0] -= 1
            if budget[0] <= 0 or clock() > deadline:
                return
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if _bad_attrs(st):
                continue
            if stat.S_ISDIR(st.st_mode):
                if depth < MAX_DEPTH:
                    stack.append((entry.path, depth + 1))
            elif stat.S_ISREG(st.st_mode) and os.path.splitext(entry.name)[1].lower() in MEDIA_EXTS:
                yield entry.path, entry.name


def find_song(query, roots=None, clock=time.monotonic):
    """The best matching media file path, or None. roots: [(key, path)] (tests); default = Umer's standard folders."""
    if roots is None:
        roots = [(k, quick_actions.standard_folder_path(k)) for k in SEARCH_FOLDERS]
    deadline, budget = clock() + MAX_SECONDS, [MAX_ENTRIES]
    best, seen = None, set()
    for order, (_key, root) in enumerate(roots):
        if not root or not os.path.isdir(root) or os.path.normcase(root) in seen:
            continue
        seen.add(os.path.normcase(root))
        for path, name in _walk(root, clock, deadline, budget):
            rank = match_rank(query, name)
            if rank is not None:
                key = (rank[0], order, rank[1], path.lower())
                if best is None or key < best[0]:
                    best = (key, path)
    return best[1] if best else None


def file_ok(path):
    """The file is still a regular local media file (checked right before it is opened)."""
    try:
        st = os.lstat(path)
    except (OSError, TypeError, ValueError):
        return False
    return (stat.S_ISREG(st.st_mode) and not _bad_attrs(st)
            and os.path.splitext(str(path))[1].lower() in MEDIA_EXTS)


def song_name(path):
    return os.path.splitext(os.path.basename(str(path)))[0].strip()[:60] or "it"


def play(path, starter=None):
    """(ok, message). Opens the media file with its default player."""
    if starter is None and not desktop_control._live():
        return False, desktop_control.MSG_NOT_HERE  # tests and tools never open a file
    if not file_ok(path):
        return False, MSG_FAILED
    try:
        (starter or os.startfile)(path)
    except OSError:
        return False, MSG_FAILED
    return True, MSG_PLAYING
