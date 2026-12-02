"""
test_installed_apps.py -- tests the Start Menu app lookup added to tools.py (Milestone 4, Step 3),
plus check_start_menu.py.

No internet, no Gemini, nothing is opened or started. Shortcut files are made up by this test (built from the
Windows .lnk format description) inside temporary folders. Windows paths are only TEXT here, and "files that
exist" is a fake list, so this runs on Linux and Windows. A fake launcher stands in for os.startfile.

What this CANNOT show: that the reader understands your REAL Start Menu shortcuts. For that, run
check_start_menu.py on the laptop.

Run:  python test_installed_apps.py
"""

import ast
import hashlib
import io
import json
import os
import random
import struct
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

import action_log
import check_start_menu
import permissions as perm
import tools

passed = 0
failed = 0

ROOTS = (r"C:\Program Files", r"C:\Program Files (x86)", r"C:\Users\umer\AppData\Local\Programs")
SPOTIFY = r"C:\Program Files\Spotify\Spotify.exe"
VLC = r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"
VLC_EDITOR = r"C:\Program Files (x86)\VideoLAN\VLC\skin-editor.exe"
PREMIERE = r"C:\Program Files\Adobe\Adobe Premiere Pro 2025\Adobe Premiere Pro.exe"
CODE = r"C:\Users\umer\AppData\Local\Programs\Microsoft VS Code\Code.exe"
EVIL = r"C:\Program Files\Evil\Spotify.exe"
OTHER = r"C:\Program Files\Other\other.exe"
CMD = r"C:\Windows\System32\cmd.exe"
FILES = {p.lower() for p in (SPOTIFY, VLC, VLC_EDITOR, PREMIERE, CODE, EVIL, OTHER, CMD, r"C:\Program Files\Tools\cmd.exe")}
# M11 (2026-11-25, Umer: "say 'open Chrome', don't talk too much"): the old block changed in exactly two reply texts of
# run_action ("Opening {label}." instead of "I sent the command to open {label}. If it does not open, tell me." and
# "Opened {label} in the browser."). Hash of the old block before that: 8a8d126ba388e79456e888192e80f08d80f5dd6681a863d9713cf9661c706abc.
ORIGINAL_TOOLS_SHA256 = "68af94192d9df0dee0a2fe10d1c567a573511614b0e56f9f5eeda947d6ff6c5d"


def isfile(p):
    return p.lower() in FILES


def ident(p):
    return p


KW = dict(roots=ROOTS, resolve=ident, isfile=isfile)


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def section(title):
    print(f"\n== {title}")


# ---- a maker of .lnk bytes, following the Windows shortcut file format -------------------------

def _text_field(text, wide):
    if wide:
        return struct.pack("<H", len(text)) + text.encode("utf-16-le")
    raw = text.encode("cp1252", errors="replace")
    return struct.pack("<H", len(raw)) + raw


def make_lnk(target=SPOTIFY, split=False, args=None, name=None, rel=None, workdir=None, wide_text=True,
             wide_info=True, id_list=True, link_info=True, local=True, force_no_info=False, ansi_override=None,
             extra=b"", info_size_delta=0):
    base, suffix = (target.rsplit("\\", 1) if split else (target, ""))
    flags = (1 if id_list else 0) | (2 if link_info else 0) | (4 if name is not None else 0) | (8 if rel is not None else 0)
    flags |= (0x10 if workdir is not None else 0) | (0x20 if args is not None else 0) | (0x80 if wide_text else 0)
    flags |= 0x100 if force_no_info else 0
    data = struct.pack("<I", 0x4C) + tools._LNK_CLSID + struct.pack("<I", flags) + b"\x00" * 52
    if id_list:
        data += struct.pack("<H", 3) + b"\x01\x02\x03"
    if link_info:
        header = 0x24 if wide_info else 0x1C
        a_base = (ansi_override if ansi_override is not None else base).encode("cp1252", errors="replace") + b"\x00"
        a_suffix = suffix.encode("cp1252", errors="replace") + b"\x00"
        w_base = base.encode("utf-16-le") + b"\x00\x00"
        w_suffix = suffix.encode("utf-16-le") + b"\x00\x00"
        local_off = header
        suffix_off = local_off + len(a_base)
        wide_local = suffix_off + len(a_suffix)
        wide_suffix = wide_local + len(w_base)
        body = a_base + a_suffix + (w_base + w_suffix if wide_info else b"")
        info = struct.pack("<IIIIIII", header + len(body) + info_size_delta, header, 1 if local else 2, 0, local_off, 0, suffix_off)
        if wide_info:
            info += struct.pack("<II", wide_local, wide_suffix)
        data += info + body
    for text in (name, rel, workdir, args):
        if text is not None:
            data += _text_field(text, wide_text)
    return data + extra


def menu(folder, files):
    """Create {relative path: bytes} below folder. Returns the folder as a string."""
    for rel, data in files.items():
        path = Path(folder) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return str(folder)


def test_parser_good():
    section("A. the shortcut reader accepts real-looking shortcuts")
    P = tools.parse_shortcut
    r = P(make_lnk())
    check("full path in LinkInfo", r.ok and r.target == SPOTIFY and r.arguments == "" and r.reason == "ok", str(r))
    r = P(make_lnk(split=True))
    check("folder + file name parts are joined with a backslash", r.ok and r.target == SPOTIFY, str(r))
    r = P(make_lnk(target=SPOTIFY.rsplit("\\", 1)[0] + "\\"))
    check("a folder path with a trailing backslash is kept as is", r.ok and r.target.endswith("\\"), str(r))
    r = P(make_lnk(wide_info=False))
    check("old style (ANSI only) LinkInfo", r.ok and r.target == SPOTIFY, str(r))
    r = P(make_lnk(args="", name="Spotify", rel=r"..\..\Spotify.exe", workdir=r"C:\Program Files\Spotify"))
    check("name, relative path and folder fields before the arguments are skipped correctly; empty arguments", r.ok and r.arguments == "", str(r))
    r = P(make_lnk(args="--minimized", name="Spotify"))
    check("arguments are read (and will be refused later)", r.ok and r.arguments == "--minimized", str(r))
    r = P(make_lnk(args="--minimized", name="Spotify", rel="x", workdir="y", wide_text=False))
    check("the same with ANSI text fields", r.ok and r.arguments == "--minimized", str(r))
    check("no IDList is fine", P(make_lnk(id_list=False)).ok)
    check("extra data after the text fields is ignored", P(make_lnk(args="", extra=b"\x00" * 40 + b"junk")).ok)
    cafe = r"C:\Program Files\Caf\u00e9\app.exe".replace("\\u00e9", "\u00e9")
    r = P(make_lnk(target=cafe))
    check("a non-ASCII path is read from the Unicode part", r.ok and r.target == cafe, str(r))
    r = P(bytearray(make_lnk()))
    check("bytearray input works", r.ok and r.target == SPOTIFY)


def test_parser_bad():
    section("B. the shortcut reader refuses damaged or unsuitable shortcuts")
    P = tools.parse_shortcut
    good = make_lnk(args="")
    for label, data in {
        "None": None, "text": "C:\\x.lnk", "number": 5, "list": [1, 2], "empty": b"", "too short": b"L" * 40,
        "wrong header size": struct.pack("<I", 0x4D) + good[4:], "wrong CLSID": good[:4] + b"\x00" * 16 + good[20:],
        "too big": good + b"\x00" * (tools._LNK_MAX_BYTES + 1),
        "no LinkInfo (Store app / special shortcut)": make_lnk(link_info=False),
        "network location only": make_lnk(local=False),
        "ForceNoLinkInfo flag": make_lnk(force_no_info=True),
        "LinkInfo bigger than the file": make_lnk(info_size_delta=5000),
        "LinkInfo smaller than its header": make_lnk(info_size_delta=-30),
        "ANSI and Unicode paths differ": make_lnk(ansi_override=r"C:\Program Files\Other\other.exe"),
        "arguments field cut off": make_lnk(args="--long-arguments-here")[:-10],
        "string field before the arguments cut off": make_lnk(name="Spotify" * 5, args="x")[: 76 + 5 + 150],
    }.items():
        r = P(data)
        check(f"refused: {label}", isinstance(r, tools.ShortcutInfo) and not r.ok and r.target is None and r.reason != "", str(r))
    broken = bytearray(good)
    info_start = 76 + 2 + 3
    struct.pack_into("<I", broken, info_start + 16, 0xFFFFFF)  # LocalBasePathOffset far outside
    check("refused: a path offset outside the data", not P(bytes(broken)).ok)
    broken = bytearray(good)
    struct.pack_into("<H", broken, 76, 60000)  # IDList size far too big
    check("refused: an IDList size outside the data", not P(bytes(broken)).ok)
    broken = bytearray(good)
    end = broken.find(b"\x00", info_start + 36)
    for i in range(info_start + 36, info_start + 36 + len(SPOTIFY) + 1):
        broken[i] = 0x41  # no zero byte left in the ANSI path: unterminated text
    check("refused: unterminated path text", not P(bytes(broken)).ok)


def test_parser_fuzz():
    section("C. the shortcut reader cannot be crashed, stalled or fooled by damaged bytes")
    good = make_lnk(args="", name="Spotify", rel="x", workdir="y")
    start = time.time()
    bad_results = 0
    for n in range(len(good)):
        r = tools.parse_shortcut(good[:n])
        if r.ok and r.target != SPOTIFY:
            bad_results += 1
    check(f"all {len(good)} cut-off versions: no exception, never a wrong target", bad_results == 0)
    rng = random.Random(12345)
    wrong, raised = 0, 0
    for _ in range(4000):
        data = bytearray(good)
        for _ in range(rng.randint(1, 6)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        try:
            r = tools.parse_shortcut(bytes(data))
            if not isinstance(r, tools.ShortcutInfo) or (r.ok and not (isinstance(r.target, str) and isinstance(r.arguments, str))):
                wrong += 1
        except BaseException:  # noqa: BLE001
            raised += 1
    check("4000 randomly damaged shortcuts: no exception and always a clean result", raised == 0 and wrong == 0, f"raised={raised} wrong={wrong}")
    big = 0xFFFFFFFF
    count = 0
    for pos in range(0, len(good) - 4, 4):
        data = bytearray(good)
        struct.pack_into("<I", data, pos, big)
        r = tools.parse_shortcut(bytes(data))
        count += isinstance(r, tools.ShortcutInfo)
    check("a huge number written over every 4-byte field: always a clean result", count == len(range(0, len(good) - 4, 4)))
    r = tools.parse_shortcut(make_lnk(args="") + os.urandom(200000))
    check("200 KB of random extra data is ignored or refused, quickly", isinstance(r, tools.ShortcutInfo))
    check("the whole fuzzing took under 10 seconds", time.time() - start < 10, f"{time.time() - start:.1f}s")


def test_target_validation():
    section("D. validate_installed_target: the real program behind a shortcut")
    V = tools.validate_installed_target
    ok, why, canon = V(SPOTIFY, "", **KW)
    check("a normal installed app is accepted; the canonical target is lower case", ok and canon == SPOTIFY.lower(), why)
    check("accepted in Program Files (x86) and LocalAppData\\Programs too", V(VLC, "", **KW)[0] and V(CODE, "", **KW)[0])
    for label, target, args in [
        ("cmd.exe in System32", CMD, ""), ("cmd.exe even inside Program Files", r"C:\Program Files\Tools\cmd.exe", ""),
        ("shortcut with arguments", SPOTIFY, "--evil"), ("arguments /c calc", SPOTIFY, "/c calc"),
        ("outside the install folders", r"C:\Users\umer\Downloads\setup.exe", ""), ("not an .exe", r"C:\Program Files\Spotify\a.bat", ""),
        ("UNC share", r"\\server\share\a.exe", ""), ("relative", r"Spotify\Spotify.exe", ""), ("with ..", r"C:\Program Files\Spotify\..\x.exe", ""),
        ("empty", "", ""), ("None", None, ""), ("number", 5, ""),
    ]:
        ok, why, canon = V(target, args, **KW)
        check(f"refused: {label}", not ok and canon is None and why != "", why)
    for name in ["unins000.exe", "Uninstall.exe", "UNINSTALL.EXE", "uninst.exe", "Uninstall_App.exe"]:
        ok, why, canon = V("C:\\Program Files\\Spotify\\" + name, "", **KW)
        check(f"refused: uninstaller {name}", not ok and canon is None and "uninstaller" in why.lower(), why)
    check("a normal app in the same folder is still accepted", V(SPOTIFY, "", **KW)[0])
    ok, why, _ = V(r"C:\Program Files\Missing\missing.exe", "", **KW)
    check("refused: the file does not exist on this laptop", not ok and "not on this laptop" in why, why)
    ok, why, _ = V(SPOTIFY, "", roots=ROOTS, resolve=ident, isfile=lambda p: (_ for _ in ()).throw(OSError("disk error")))
    check("refused: checking the file raises an error", not ok)

    section("D2. junctions and symlinks: the REAL path must be safe too")
    ok, why, canon = V(SPOTIFY, "", roots=ROOTS, resolve=lambda p: OTHER, isfile=isfile)
    check("a link to another safe place: accepted, and the REAL place is what counts", ok and canon == OTHER.lower(), why)
    ok, why, canon = V(SPOTIFY, "", roots=ROOTS, resolve=lambda p: r"C:\Users\umer\Downloads\evil.exe", isfile=lambda p: True)
    check("a link that leads outside the install folders: refused", not ok and canon is None and "somewhere else" in why, why)
    ok, why, _ = V(SPOTIFY, "", roots=ROOTS, resolve=lambda p: CMD, isfile=isfile)
    check("a link that leads to cmd.exe: refused", not ok)
    ok, why, _ = V(SPOTIFY, "", roots=ROOTS, resolve=lambda p: r"\\server\share\a.exe", isfile=lambda p: True)
    check("a link that leads to a network share: refused", not ok)
    ok, _, canon = V(SPOTIFY, "", roots=ROOTS, resolve=lambda p: "\\\\?\\" + SPOTIFY, isfile=isfile)
    check("the Windows \\\\?\\ prefix on a real path is removed", ok and canon == SPOTIFY.lower())
    ok, _, _ = V(SPOTIFY, "", roots=ROOTS, resolve=lambda p: "\\\\?\\UNC\\server\\share\\a.exe", isfile=lambda p: True)
    check("a \\\\?\\UNC\\ path is refused", not ok)
    for label, res in {"raises": lambda p: (_ for _ in ()).throw(OSError("loop")), "returns None": lambda p: None, "returns a number": lambda p: 5, "returns bytes": lambda p: b"x"}.items():
        ok, _, _ = V(SPOTIFY, "", roots=ROOTS, resolve=res, isfile=isfile)
        check(f"refused: the resolver {label}", not ok)


def test_menu_dirs():
    section("E. Start Menu folders")
    tail = "\\Microsoft\\Windows\\Start Menu\\Programs"
    env = {"ProgramData": r"C:\ProgramData", "APPDATA": r"C:\Users\Umer\AppData\Roaming"}
    check("both folders from a normal environment", tools.start_menu_dirs(env) == [r"C:\ProgramData" + tail, r"C:\Users\Umer\AppData\Roaming" + tail])
    check("nothing in an empty environment", tools.start_menu_dirs({}) == [])
    for label, e in {
        "ProgramData somewhere else": {"ProgramData": r"C:\Temp\evil"}, "APPDATA somewhere else": {"APPDATA": r"D:\evil"},
        "APPDATA with ..": {"APPDATA": r"C:\Users\Umer\AppData\Roaming\..\.."}, "not text": {"ProgramData": 5, "APPDATA": None},
        "ProgramData with extra folder": {"ProgramData": r"C:\ProgramData\x"},
    }.items():
        check(f"a strange value is ignored: {label}", tools.start_menu_dirs(e) == [])
    check("one valid folder next to one strange one", tools.start_menu_dirs({"ProgramData": r"C:\ProgramData", "APPDATA": r"E:\x"}) == [r"C:\ProgramData" + tail])


def test_scanning():
    section("F. looking through Start Menu folders (safe and limited)")
    with tempfile.TemporaryDirectory() as d:
        root = menu(Path(d) / "menu", {
            "Spotify.lnk": make_lnk(), "Tools/Deep/VLC media player.LNK": make_lnk(VLC), "notes.txt": b"x", "Spotify.url": b"[InternetShortcut]",
            "Spotify.exe": b"MZ", "Spotify.lnk.txt": b"x", "Spotify.lnkx": b"x",
        })
        names = [n for n, _ in tools._iter_shortcuts([root])]
        check("finds .lnk files below sub folders, any letter case, nothing else", names == ["Spotify", "VLC media player"], str(names))
        check("a folder that does not exist is ignored", list(tools._iter_shortcuts([str(Path(d) / "nope"), None, ""])) == [])
        try:
            os.symlink(Path(root) / "Spotify.lnk", Path(root) / "Linked.lnk")
            skipped = "Linked" not in [n for n, _ in tools._iter_shortcuts([root])]
            check("a symlinked .lnk is skipped", skipped)
        except (OSError, NotImplementedError, AttributeError):
            print("  SKIP  symlinks cannot be created here")
    with tempfile.TemporaryDirectory() as d:
        files = {f"many/s{i:02d}.lnk": make_lnk() for i in range(30)}
        root = menu(Path(d) / "m", files)
        check("max_files stops the scan", len(list(tools._iter_shortcuts([root], max_files=10))) == 10)
        deep = "/".join(["a", "b", "c", "d", "e"])
        root2 = menu(Path(d) / "m2", {f"{deep}/ok5.lnk": make_lnk(), f"{deep}/f/too_deep.lnk": make_lnk()})
        names = [n for n, _ in tools._iter_shortcuts([root2])]
        check("folders deeper than 5 levels are not entered", names == ["ok5"], str(names))


def test_find():
    section("G. find_installed_app")
    F = lambda q, root, **k: tools.find_installed_app(q, dirs=[root], **KW, **k)
    with tempfile.TemporaryDirectory() as d:
        root = menu(Path(d) / "m", {
            "Spotify.lnk": make_lnk(), "Adobe/Adobe Premiere Pro 2025.lnk": make_lnk(PREMIERE), "Code/Visual Studio Code.lnk": make_lnk(CODE),
            "VLC media player.lnk": make_lnk(VLC), "VLC skin editor.lnk": make_lnk(VLC_EDITOR),
            "Terminal Helper.lnk": make_lnk(r"C:\Program Files\Tools\cmd.exe"), "Fancy.lnk": make_lnk(OTHER, args="--x"),
            "Outsider.lnk": make_lnk(r"C:\Users\umer\Downloads\outsider.exe"), "Ghost.lnk": make_lnk(r"C:\Program Files\Ghost\ghost.exe"),
            "Edge (Beta).lnk": make_lnk(OTHER), "Store App.lnk": make_lnk(link_info=False),
        })
        r = F("spotify", root)
        check("exact name: found, with the action id and the canonical target", r.ok and r.status == "ok" and r.action_id == "open_installed_app:spotify"
              and r.label == "Spotify" and r.target == SPOTIFY.lower() and r.reason == "ok" and r.candidates == [], str(r))
        check("name in other letters/spaces gives the same result", F("  SPOTIFY ", root) == r)
        check("a shortcut in a sub folder is found", F("visual studio code", root).target == CODE.lower())
        r = F("premiere", root)
        check("one word of the name finds it when only one app matches; the action id uses the FULL name",
              r.ok and r.action_id == "open_installed_app:adobe premiere pro 2025" and r.label == "Adobe Premiere Pro 2025", str(r))
        r = F("vlc", root)
        check("two different programs match -> nothing is chosen, both are listed, no target",
              not r.ok and r.status == "ambiguous" and r.target is None and r.action_id is None and r.candidates == ["VLC media player", "VLC skin editor"] and "full name" in r.reason, str(r))
        check("the full name picks one of them", F("vlc media player", root).target == VLC.lower())
        r = F("terminal helper", root)
        check("a shortcut to cmd.exe is 'refused' (found, not safe): never a target, but the action id and label are given for the log",
              not r.ok and r.status == "refused" and r.target is None and r.action_id == "open_installed_app:terminal helper"
              and r.label == "Terminal Helper" and "will not open it" in r.reason, str(r))
        r = F("fancy", root)
        check("a shortcut with arguments is refused", not r.ok and r.status == "refused" and "extra options" in r.reason, str(r))
        check("a program outside the install folders is refused", F("outsider", root).status == "refused" and "install folder" in F("outsider", root).reason)
        check("a shortcut to a missing file is refused", F("ghost", root).status == "refused" and "not on this laptop" in F("ghost", root).reason)
        check("a Store/special shortcut is refused", F("store app", root).status == "refused" and F("store app", root).target is None)
        check("a shortcut whose name has characters SAMMI does not accept cannot be found", F("edge", root).status == "not_found" and "could not find" in F("edge", root).reason)
        r = F("notepadplusplus", root)
        check("not found is said clearly, with its own status (the chat may carry on)", r.status == "not_found" and r.action_id is None and r.reason == "I could not find an app with that name in the Start Menu.")
        check("a word must be a WHOLE word of the name (no partial words)", not F("spot", root).ok and not F("potify", root).ok)

        for q in ["", "   ", None, 5, "x; calc", "../x", "a\nb", "a" * 300, "caf\u00e9", ["spotify"], "C:\\Windows\\System32\\cmd.exe"]:
            with mock.patch.object(tools, "_iter_shortcuts", side_effect=AssertionError("must not scan")):
                r = tools.find_installed_app(q, dirs=[root], **KW)
            check(f"a bad name is refused before anything is searched: {str(q)[:30]!r}", not r.ok and r.status == "invalid" and r.reason == "I could not understand that app name.")
        check("no folders at all: not found", not tools.find_installed_app("spotify", dirs=[], **KW).ok)
        check("a folder that does not exist: not found", not tools.find_installed_app("spotify", dirs=[str(Path(d) / "nope")], **KW).ok)
        with mock.patch.object(tools, "_check_shortcut_file", side_effect=RuntimeError("boom")):
            r = tools.find_installed_app("spotify", dirs=[root], **KW)
        check("an unexpected error gives a clean 'could not search' (never raises)", not r.ok and r.status == "error" and "could not search" in r.reason)

    section("G2. several shortcuts, damaged files, decoys")
    with tempfile.TemporaryDirectory() as d:
        root = menu(Path(d) / "m", {
            "Spotify.lnk": make_lnk(), "Spotify Uninstall.lnk": make_lnk(OTHER), "Broken.lnk": b"garbage", "Empty.lnk": b"", "Huge.lnk": b"\x00" * 300000,
            "Calculator Plus.lnk": make_lnk(r"C:\Program Files\Tools\cmd.exe"), "Calculator Plus Pro.lnk": make_lnk(OTHER),
        })
        r = F("spotify", root)
        check("an exact name beats a partial one", r.ok and r.target == SPOTIFY.lower() and r.label == "Spotify", str(r))
        r = F("calculator plus", root)
        check("a refused exact match is NOT replaced by a partial match (no quiet fallback)", not r.ok and r.target is None, str(r))
        check("damaged, empty and huge .lnk files in the folder do not matter", F("spotify", root).ok)
    with tempfile.TemporaryDirectory() as d:
        common = menu(Path(d) / "common", {"Spotify.lnk": make_lnk()})
        own = menu(Path(d) / "own", {"Spotify.lnk": make_lnk()})
        r = tools.find_installed_app("spotify", dirs=[common, own], **KW)
        check("the same program in two Start Menu folders is one app", r.ok and r.target == SPOTIFY.lower())
        own2 = menu(Path(d) / "own2", {"Spotify.lnk": make_lnk(EVIL)})
        r = tools.find_installed_app("spotify", dirs=[common, own2], **KW)
        check("two DIFFERENT programs with the same name -> refused as ambiguous, not chosen", not r.ok and r.target is None and "More than one" in r.reason, str(r))
    with tempfile.TemporaryDirectory() as d:
        root = menu(Path(d) / "m", {"Spotify.lnk": make_lnk()})
        r = tools.find_installed_app("spotify", dirs=[root], roots=ROOTS, resolve=lambda p: OTHER, isfile=isfile)
        check("a link that points somewhere else safe: the REAL place is returned", r.ok and r.target == OTHER.lower())
        r = tools.find_installed_app("spotify", dirs=[root], roots=ROOTS, resolve=lambda p: CMD, isfile=isfile)
        check("a link that points to cmd.exe: refused", not r.ok and r.target is None)


def test_list():
    section("H. list_installed_apps (used by check_start_menu.py)")
    with tempfile.TemporaryDirectory() as d:
        root = menu(Path(d) / "m", {"Spotify.lnk": make_lnk(), "Bad.lnk": b"x", "Edge (Beta).lnk": make_lnk(OTHER), "Terminal.lnk": make_lnk(CMD)})
        rows = tools.list_installed_apps([root], **KW)
        by = {r["name"]: r for r in rows}
        check("one row per shortcut", len(rows) == 4)
        check("good shortcut: ok with its target and action name", by["Spotify"]["ok"] and by["Spotify"]["target"] == SPOTIFY.lower() and by["Spotify"]["action_name"] == "spotify")
        check("damaged shortcut: refused with a reason", not by["Bad"]["ok"] and by["Bad"]["reason"] != "")
        check("a name SAMMI does not accept is refused even if the program is fine", not by["Edge (Beta)"]["ok"] and "characters" in by["Edge (Beta)"]["reason"] and by["Edge (Beta)"]["action_name"] is None)
        check("shortcut to cmd.exe: refused", not by["Terminal"]["ok"] and by["Terminal"]["target"] is None)
        check("max_files limits the list", len(tools.list_installed_apps([root], max_files=2, **KW)) == 2)


def test_open():
    section("I. open_installed_app (the controlled launcher)")
    target = SPOTIFY.lower()
    calls = []
    launch = lambda *a, **k: calls.append((a, k))
    ok, msg = tools.open_installed_app(target, "Spotify", launcher=launch, **KW)
    check("opens the app: the launcher is called ONCE with exactly ONE argument: the path", ok and calls == [((target,), {})], str(calls))
    check("the message says what happened, briefly (M11: 'Opening Spotify.')", msg == "Opening Spotify.")
    # M11 (2026-11-25, Umer: "say 'open Chrome', don't talk too much"): the listed apps and sites answer just as briefly
    with mock.patch.object(tools.subprocess, "run", lambda *a, **k: mock.Mock(returncode=0)), \
            mock.patch.object(tools.sys, "platform", "win32"):
        ok_app, msg_app = tools.run_action({"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"})
    with mock.patch.object(tools.webbrowser, "open", lambda url: True):
        ok_site, msg_site = tools.run_action({"kind": "site", "key": "youtube", "label": "YouTube", "url": "https://www.youtube.com"})
    check("a listed app / site: 'Opening Chrome.' / 'Opening YouTube.' (no 'if it does not open, tell me')",
          ok_app and msg_app == "Opening Chrome." and ok_site and msg_site == "Opening YouTube.", (msg_app, msg_site))
    with mock.patch.object(tools.subprocess, "run", lambda *a, **k: mock.Mock(returncode=1)), \
            mock.patch.object(tools.sys, "platform", "win32"):
        ok_bad, msg_bad = tools.run_action({"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"})
    check("...a failure is still reported as a failure (short text never claims success)",
          not ok_bad and msg_bad == "Chrome was not found or did not open (Windows gave an error).")
    calls.clear()
    ok, msg = tools.open_installed_app(target, launcher=launch, **KW)
    check("without a label the file name is used", ok and "spotify.exe" in msg)
    calls.clear()
    ok, _ = tools.open_installed_app(SPOTIFY, "Spotify", launcher=launch, **KW)
    check("the same path in normal letter case is the same approved path", ok and calls == [((SPOTIFY,), {})])
    calls.clear()
    bad = [CMD, r"C:\Program Files\Tools\cmd.exe", r"C:\Program Files\Spotify\a.bat", r"\\server\share\a.exe", r"C:\Program Files\..\x.exe", r"C:\Users\umer\Downloads\x.exe",
           r"C:\Program Files\Missing\missing.exe", "spotify", "", None, 5, ["x"], SPOTIFY + "\ncalc", SPOTIFY + " --evil"]
    for t in bad:
        ok, msg = tools.open_installed_app(t, "X", launcher=launch, **KW)
        check(f"refused and the launcher is NOT called: {str(t)[:45]!r}", not ok and calls == [] and "will not open" in msg, msg)
    ok, msg = tools.open_installed_app(target, "X", roots=ROOTS, resolve=ident, isfile=lambda p: False, launcher=launch)
    check("the file vanished after approval: refused", not ok and calls == [])
    ok, msg = tools.open_installed_app(target, "X", roots=ROOTS, resolve=lambda p: OTHER, isfile=isfile, launcher=launch)
    check("the real path changed after approval (swapped link to another safe place): refused", not ok and "same place" in msg and calls == [], msg)
    ok, msg = tools.open_installed_app(target, "X", roots=ROOTS, resolve=lambda p: CMD, isfile=isfile, launcher=launch)
    check("the real path now leads to cmd.exe: refused", not ok and calls == [])
    ok, msg = tools.open_installed_app(target, "X", roots=ROOTS, resolve=lambda p: (_ for _ in ()).throw(OSError("x")), isfile=isfile, launcher=launch)
    check("the resolver fails: refused", not ok and calls == [])

    def exploding(path):
        raise PermissionError("secret detail C:\\Users\\Umer\\x")

    ok, msg = tools.open_installed_app(target, "Spotify", launcher=exploding, **KW)
    check("a launcher error gives (False, short message) without the error details", not ok and "PermissionError" in msg and "Umer" not in msg and "secret" not in msg, msg)
    ok, msg = tools.open_installed_app(target, "x" * 500, launcher=launch, **KW)
    check("a very long label is shortened", ok and len(msg) < 200)
    calls.clear()
    with mock.patch.object(tools.sys, "platform", "linux"):
        ok, msg = tools.open_installed_app(target, "Spotify", **KW)
    check("default launcher on a non-Windows system: nothing happens, a clear message", not ok and msg == "Opening apps only works on Windows for now.")
    fake = mock.MagicMock()
    with mock.patch.object(tools.sys, "platform", "win32"), mock.patch.object(tools.os, "startfile", fake, create=True):
        ok, _ = tools.open_installed_app(target, "Spotify", **KW)
    check("default launcher on Windows is os.startfile(path): one call, one argument, nothing else", ok and fake.call_args_list == [mock.call(target)], str(fake.call_args_list))
    with mock.patch("subprocess.run", side_effect=AssertionError("no subprocess")), mock.patch("subprocess.Popen", side_effect=AssertionError("no subprocess")), \
            mock.patch("os.system", side_effect=AssertionError("no shell")), mock.patch("webbrowser.open", side_effect=AssertionError("no browser")):
        ok, _ = tools.open_installed_app(target, "Spotify", launcher=launch, **KW)
    check("opening an installed app never uses subprocess, a shell, os.system or the browser", ok)


def test_extract():
    section("J. extract_app_name")
    E = tools.extract_app_name
    good = {
        "open spotify": "spotify", "Spotify kholo": "spotify", "please open Visual Studio Code": "visual studio code", "open the spotify app": "spotify",
        "mera vlc media player chalao": "vlc media player", "spotify kholo please": "spotify", "launch Adobe Premiere Pro": "adobe premiere pro",
        "open node.js": "node.js", "open 7-zip": "7-zip", "OPEN   SPOTIFY   NOW": "spotify", "khol do spotify": "spotify",
    }
    for text, want in good.items():
        check(f"{text!r} -> {want!r}", E(text) == want, str(E(text)))
    for text in ["hello", "what is a firewall", "don't open spotify", "spotify mat kholo", "nahi kholo spotify", "open", "open please", "open one two three four five",
                 "", None, 5, ["open spotify"], "open " + "a" * 100, "x" * 300, "\u0627\u0648\u067e\u0646 \u0633\u067e\u0627\u0626\u0679\u06cc\u0641\u0627\u0626\u06cc"]:
        check(f"no app name: {str(text)[:40]!r}", E(text) is None)
    r = E("open spotify; calc")
    check("punctuation like ; never ends up in the name", r == "spotify calc" and ";" not in r)
    check("a path-like request is cut into plain words (no : or \\ or /), which will not match any shortcut", E("open ../../x") == "x"
          and E("open C:\\Windows\\System32\\cmd.exe") == "c windows system32 cmd.exe")


def test_no_execution_while_searching():
    section("K. searching the Start Menu never starts anything")
    with tempfile.TemporaryDirectory() as d:
        root = menu(Path(d) / "m", {"Spotify.lnk": make_lnk(), "Terminal.lnk": make_lnk(CMD)})
        with mock.patch("subprocess.run", side_effect=AssertionError("run")), mock.patch("subprocess.Popen", side_effect=AssertionError("popen")), \
                mock.patch("os.system", side_effect=AssertionError("system")), mock.patch("webbrowser.open", side_effect=AssertionError("browser")), \
                mock.patch.object(tools.os, "startfile", side_effect=AssertionError("startfile"), create=True):
            r1 = tools.find_installed_app("spotify", dirs=[root], **KW)
            r2 = tools.find_installed_app("terminal", dirs=[root], **KW)
            rows = tools.list_installed_apps([root], **KW)
            r3 = tools.parse_shortcut(make_lnk())
        check("find, list and parse never start anything (even for the cmd.exe shortcut)", r1.ok and not r2.ok and len(rows) == 2 and r3.ok)


def test_source():
    section("L. what the new code is made of")
    source = Path(tools.__file__).read_bytes()
    marker = source.find(b"\n\n# ======")
    new_part = source[marker:].decode("utf-8")
    tree = ast.parse(new_part)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    check("the new code imports only os, struct, collections and (inside a function) permissions", imported <= {"os", "struct", "collections", "permissions"}, str(imported))
    builtin_calls, method_calls, attrs, names, shell = set(), set(), [], set(), False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                builtin_calls.add(f.id)
            elif isinstance(f, ast.Attribute):
                method_calls.add(f.attr)
            shell |= any(k.arg == "shell" for k in node.keywords)
        if isinstance(node, ast.Attribute):
            attrs.append(node.attr)
        if isinstance(node, ast.Name):
            names.add(node.id)
    for n in ["eval", "exec", "compile", "__import__", "input", "globals", "locals"]:
        check(f"the new code never calls the built-in {n}()", n not in builtin_calls)
    for n in ["system", "startfile", "popen", "Popen", "run", "call", "check_output", "check_call", "spawn", "execv", "open_new", "unlink", "remove", "rmtree"]:
        check(f"the new code never calls .{n}()", n not in method_calls)
    check("os.startfile appears exactly once, and only as a value that is handed to the launcher (never called directly)", attrs.count("startfile") == 1 and "startfile" not in method_calls)
    check("the new code does not use subprocess or webbrowser at all", not names & {"subprocess", "webbrowser"})
    check("the new code never uses shell=...", not shell)
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    check("the new code has no 'cmd' or '/c' command strings", not [s for s in strings if s.strip().lower() in ("cmd", "/c", "start", "powershell")])
    opens = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open"]
    check("the new code opens exactly one file, for reading bytes ('rb'), and never writes", len(opens) == 1 and [a.value for a in opens[0].args[1:]] == ["rb"] and not opens[0].keywords)


def test_old_code_unchanged():
    section("M. the old tools.py code is unchanged (add only)")
    source = Path(tools.__file__).read_bytes()
    marker = source.find(b"\n\n# ======")
    check("everything before the new block is byte-for-byte the original tools.py", hashlib.sha256(source[:marker]).hexdigest() == ORIGINAL_TOOLS_SHA256, hashlib.sha256(source[:marker]).hexdigest())
    check("APPS keys are the same", sorted(tools.APPS) == ["brave", "calculator", "chrome", "notepad"])
    # 2026-11-27 Dexter plan Phase E (decision D4, approved by Umer): the extra sites live in their own block at the END
    # of tools.py (tools.DEXTER_SITES); the original four and the old code above stay unchanged.
    check("SITES keys are the original four + the D4 sites (Dexter plan)", sorted(tools.SITES) == sorted(
        ["github", "gmail", "google", "youtube"] + ["instagram", "facebook", "whatsappweb", "twitter", "tiktok", "linkedin",
                                                    "netflix", "chatgpt", "drive", "maps", "wikipedia", "amazon", "daraz"]))
    M = tools.match_action
    check("'open chrome' still matches the Chrome app", M("open chrome") == {"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"})
    check("a typo still matches ('chorme kholo')", M("chorme kholo")["key"] == "chrome")
    check("'google chrome kholo' is Chrome, not the Google site", M("google chrome kholo")["key"] == "chrome")
    check("'youtube kholo' still matches the site", M("youtube kholo") == {"kind": "site", "key": "youtube", "label": "YouTube", "url": "https://www.youtube.com"})
    check("normal talk and 'don't open chrome' still match nothing", M("hello how are you") is None and M("don't open chrome") is None)
    check("'open spotify' still matches nothing in match_action (Spotify is not in APPS)", M("open spotify") is None)
    for fn in ("match_action", "run_action", "_find_target", "_has_open_word", "_distance", "_is_close", "_allowed_typos"):
        check(f"{fn} still exists", callable(getattr(tools, fn, None)))
    with mock.patch.object(tools.sys, "platform", "linux"):
        check("run_action for an app still says it only works on Windows (on Linux)", tools.run_action({"kind": "app", "label": "Chrome", "target": "chrome"}) == (False, "Opening apps only works on Windows for now."))
    with mock.patch("subprocess.run") as run:
        run.return_value = mock.Mock(returncode=0)
        with mock.patch.object(tools.sys, "platform", "win32"), mock.patch.object(tools.subprocess, "CREATE_NO_WINDOW", 0, create=True):
            tools.run_action({"kind": "app", "label": "Chrome", "target": "chrome"})
        check("run_action for the APPS list still uses the same 'cmd /c start' command", run.call_args[0][0] == ["cmd", "/c", "start", "", "chrome"])
    with mock.patch("webbrowser.open", return_value=True) as wb:
        check("run_action for a site still uses the browser", tools.run_action({"kind": "site", "label": "Google", "url": "https://www.google.com"})[0] and wb.call_args == mock.call("https://www.google.com"))


def test_with_permissions_and_log():
    section("N. together with permissions.py and action_log.py (the way main.py will use them in Step 4)")
    with tempfile.TemporaryDirectory() as d:
        root = menu(Path(d) / "menu", {"Spotify.lnk": make_lnk(), "Terminal Helper.lnk": make_lnk(r"C:\Program Files\Tools\cmd.exe")})
        store = perm.PermissionStore(Path(d) / "sammi_permissions.json", allowed_roots=ROOTS)
        log = action_log.ActionLog(Path(d) / "sammi_action_log.json")
        launched = []
        state = {"resolve": ident}

        def handle(text, answer):
            """A tiny stand-in for main.py."""
            if tools.match_action(text):
                return "old path"
            name = tools.extract_app_name(text)
            found = tools.find_installed_app(name, dirs=[root], roots=ROOTS, resolve=lambda p: state["resolve"](p), isfile=isfile) if name else None
            if not found or found.status in ("not_found", "invalid", "error"):
                return "not found"
            if found.status == "refused":  # found, but not safe: tell Umer, log it, do NOT pass it on to the chat
                log.record(found.action_id, perm.DENIED, "DENIED")
                return "denied"
            if not found.ok:  # ambiguous
                return "ambiguous"
            dec = store.classify(found.action_id, found.target)
            if dec.level in (perm.DENIED, perm.UNKNOWN):
                log.record(found.action_id, dec.level, "DENIED")
                return "denied"
            if dec.ask_user:
                if answer is not True:
                    log.record(found.action_id, dec.level, "DENIED" if answer is False else "CANCELLED", True, answer)
                    return "not approved"
                store.approve(found.action_id, found.target)
            intent_id = None
            if dec.level == perm.TRUSTED:
                logged, _note, intent_id = log.begin_trusted(found.action_id)
                if not logged:
                    return "trusted intent write failed"
            ok, _ = tools.open_installed_app(found.target, found.label, roots=ROOTS, resolve=lambda p: state["resolve"](p), isfile=isfile, launcher=launched.append)
            log.record(found.action_id, dec.level, "SUCCESS" if ok else "FAILED", dec.ask_user, True if dec.ask_user else None, "" if ok else "refused at launch", intent_id=intent_id)
            return "opened" if ok else "refused at launch"

        check("an app that is in the old list still goes the old way", handle("open chrome", None) == "old path")
        check("1. 'open spotify' asks first (NEW_ACTION); the answer is 'no': nothing starts", handle("open spotify", False) == "not approved" and launched == [])
        check("2. asked again, the answer is 'yes': it opens", handle("open spotify", True) == "opened" and launched == [SPOTIFY.lower()])
        check("3. next time it opens without a question (TRUSTED)", handle("Spotify kholo", None) == "opened" and len(launched) == 2)
        (Path(root) / "Spotify.lnk").write_bytes(make_lnk(EVIL))
        check("4. the shortcut now points to ANOTHER program: it must ask again, nothing starts on its own", handle("open spotify", None) == "not approved" and len(launched) == 2)
        (Path(root) / "Spotify.lnk").write_bytes(make_lnk())
        state["resolve"] = lambda p: OTHER
        check("5. the shortcut is the same, but the link behind it now leads elsewhere: refused (not the approved place)", handle("open spotify", None) == "not approved" and len(launched) == 2)
        state["resolve"] = ident
        check("6. a shortcut to cmd.exe is denied, never asked about", handle("open terminal helper", True) == "denied" and len(launched) == 2)
        check("7. an app that does not exist is 'not found' (the chat would continue to Gemini)", handle("open fortnite", True) == "not found")
        lines = [(e["action_id"], e["level"], e["result"], e["approval_granted"]) for e in log.entries()]
        check("the log tells the same story, in order", lines == [
            ("open_installed_app:spotify", "NEW_ACTION", "DENIED", False),
            ("open_installed_app:spotify", "NEW_ACTION", "SUCCESS", True),
            ("open_installed_app:spotify", "TRUSTED", "PENDING", None),
            ("open_installed_app:spotify", "TRUSTED", "SUCCESS", None),
            ("open_installed_app:spotify", "NEW_ACTION", "CANCELLED", None),
            ("open_installed_app:spotify", "NEW_ACTION", "CANCELLED", None),
            ("open_installed_app:terminal helper", "DENIED", "DENIED", None),
        ], str(lines))
        text = Path(Path(d) / "sammi_action_log.json").read_text(encoding="utf-8").lower()
        check("the log has no paths", "program files" not in text and "spotify.exe" not in text)
        saved = json.loads((Path(d) / "sammi_permissions.json").read_text(encoding="utf-8"))["trusted_actions"]
        check("the permissions file holds only the Spotify approval, tied to its exact target", [(e["action_id"], e["target"]) for e in saved] == [("open_installed_app:spotify", SPOTIFY.lower())])


def test_check_script():
    section("O. check_start_menu.py (read only)")
    with tempfile.TemporaryDirectory() as d:
        root = menu(Path(d) / "m", {"Spotify.lnk": make_lnk(), "Terminal.lnk": make_lnk(CMD), "Bad.lnk": b"x"})
        out = []
        with mock.patch.object(tools.os, "startfile", side_effect=AssertionError("must not start"), create=True), mock.patch("subprocess.run", side_effect=AssertionError("no")):
            real_list = tools.list_installed_apps
            with mock.patch.object(tools, "list_installed_apps", lambda dirs=None, **k: real_list(dirs, **KW)):
                code = check_start_menu.main([], dirs=[root], out=out.append)
        text = "\n".join(out)
        check("it lists the folders, the OK shortcuts and the refused ones, and says nothing was opened", code == 0 and root in text and "OK       Spotify" in text
              and "refused  Terminal" in text and "refused  Bad" in text and "1 OK, 2 refused" in text and "Nothing was opened" in text, text)
        out = []
        real_find = tools.find_installed_app
        with mock.patch.object(tools, "find_installed_app", lambda q, dirs=None, **k: real_find(q, dirs=dirs, **KW)):
            check_start_menu.main(["spotify"], dirs=[root], out=out.append)
            text = "\n".join(out)
            check("with a name it shows what SAMMI would find, and nothing is opened", "FOUND   Spotify" in text and "open_installed_app:spotify" in text and "Nothing was opened" in text, text)
            out = []
            check_start_menu.main(["terminal"], dirs=[root], out=out.append)
            check("a refused app says why", "NOT OK" in "\n".join(out) and "will not open it" in "\n".join(out))
        out = []
        check_start_menu.main([], dirs=[], out=out.append)
        check("no Start Menu folders (not Windows): says so, no crash", "none found" in "\n".join(out))
    section("O2. printing with a narrow Windows code page (found on the laptop: a pipe crashed on Urdu letters)")
    for fixer, label in ((check_start_menu._safe_console, "check_start_menu.py"), (_safe_output, "this test file")):
        raw = io.BytesIO()
        narrow = io.TextIOWrapper(raw, encoding="cp1252")  # what a Windows pipe uses
        with mock.patch.object(sys, "stdout", narrow):
            try:
                print("Urdu: اوپن and Kelvin K")
                crashed_before = False
            except UnicodeEncodeError:
                crashed_before = True
            fixer()
            try:
                print("Urdu: اوپن and Kelvin K")
                crashed_after = False
            except UnicodeEncodeError:
                crashed_after = True
            narrow.flush()
        check(f"{label}: the narrow code page crashes without the fix and does not crash with it",
              crashed_before and not crashed_after and b"\\u0627" in raw.getvalue(), f"before={crashed_before} after={crashed_after}")


def _safe_output():
    """A Windows pipe (| Select-Object) uses a narrow code page. A test name with Urdu/other letters must never crash the run."""
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:  # noqa: BLE001
        pass


def main():
    _safe_output()
    for t in (test_parser_good, test_parser_bad, test_parser_fuzz, test_target_validation, test_menu_dirs, test_scanning, test_find, test_list,
              test_open, test_extract, test_no_execution_while_searching, test_source, test_old_code_unchanged, test_with_permissions_and_log, test_check_script):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME INSTALLED-APP TESTS FAILED")
        raise SystemExit(1)
    print(f"All {passed} installed-app tests passed.")


if __name__ == "__main__":
    main()
