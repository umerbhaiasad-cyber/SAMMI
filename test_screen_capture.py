"""
test_screen_capture.py -- tests for screen_capture.py (Milestone 5.2 Phase A).

Run:  python test_screen_capture.py
No real screenshot, no Windows drawing call, no network: capture and Windows functions are fakes, and every
file is written inside a temporary folder. The real capture (Phase D1) is a separate, separately approved step.
"""

import sys

CTYPES_LOADED_BEFORE = "ctypes" in sys.modules  # recorded before screen_capture is imported

import ast  # noqa: E402
import os  # noqa: E402
import struct  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import zlib  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402
from unittest import mock  # noqa: E402

import screen_capture as sc  # noqa: E402

CTYPES_LOADED_BY_IMPORT = (not CTYPES_LOADED_BEFORE) and "ctypes" in sys.modules
NOW = datetime(2026, 11, 10, 22, 30, 5)

passed = 0
failed = 0
skipped = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def skip(name, why):
    global skipped
    skipped += 1
    print(f"  SKIP  {name} ({why})")


def section(title):
    print(f"\n== {title}")


def raises(exc, fn, *a, **k):
    try:
        fn(*a, **k)
    except exc:
        return True
    except BaseException:  # noqa: BLE001
        return False
    return False


def error_message(fn, *a, **k):
    try:
        fn(*a, **k)
    except sc.ScreenshotError as e:
        return e.message
    return None


def decode_png(data):
    """Independent minimal PNG reader for the tests: checks the signature and every chunk CRC.
    Returns (width, height, bit_depth, colour_type, list_of_rgb_rows, chunk_names)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "bad signature"
    pos, chunks = 8, []
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
        assert crc == (zlib.crc32(kind + payload) & 0xFFFFFFFF), f"bad CRC in {kind!r}"
        chunks.append((kind, payload))
        pos += 12 + length
    names = [k for k, _ in chunks]
    w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", chunks[0][1])
    raw = zlib.decompress(b"".join(p for k, p in chunks if k == b"IDAT"))
    stride = w * 3
    rows = []
    for i in range(h):
        row = raw[i * (stride + 1):(i + 1) * (stride + 1)]
        assert row[0] == 0, "unexpected filter byte"
        rows.append(row[1:])
    assert (comp, filt, inter) == (0, 0, 0)
    return w, h, depth, ctype, rows, names


def bgra_image(width, height, pixel_fn):
    """BGRA bytes where pixel_fn(x, y) -> (r, g, b)."""
    out = bytearray()
    for y in range(height):
        for x in range(width):
            r, g, b = pixel_fn(x, y)
            out += bytes((b, g, r, 0xAA))  # the 4th byte is unused and must be ignored
    return bytes(out)


# ---------------------------------------------------------------------------------------------
def test_module_shape():
    section("A. lazy ctypes import, imports, no network or brain")
    if CTYPES_LOADED_BEFORE:
        skip("importing screen_capture does not load ctypes", "ctypes was already loaded")
    else:
        check("importing screen_capture does not load ctypes", not CTYPES_LOADED_BY_IMPORT)
    tree = ast.parse(Path(sc.__file__).read_text(encoding="utf-8"))
    top = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top.add((node.module or "").split(".")[0])
    check("module-level imports are only the standard library pieces it needs",
          top == {"os", "stat", "struct", "sys", "zlib", "datetime", "pathlib", "types"}, str(top))
    everything = set()
    inner = {}
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for node in ast.walk(fn):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        inner.setdefault(a.name, set()).add(fn.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            everything |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            everything.add((node.module or "").split(".")[0])
    check("ctypes is imported only inside _windows_capture()", inner.get("ctypes") == {"_windows_capture"}, str(inner))
    forbidden = {"brain", "google", "genai", "socket", "urllib", "http", "requests", "httpx", "aiohttp", "subprocess",
                 "webbrowser", "winreg", "comtypes", "PIL", "mss", "pyautogui", "numpy", "main", "voice", "mic"}
    check("no brain / network / process / registry / image-library import anywhere", not everything & forbidden, str(everything & forbidden))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    words = {"SendInput", "keybd_event", "mouse_event", "SetCursorPos", "OpenClipboard", "SetClipboardData",
             "ShowWindow", "SetWindowPos", "PostMessage", "SendMessage", "startfile", "ShellExecute", "system"}
    check("no input / window / clipboard / launch function is named (secondary; the real guard is section J)",
          not names & words, str(names & words))


def test_commands():
    section("B. commands")
    for text in ["/screenshot", "take a screenshot", "screenshot lo", "/SCREENSHOT", "Take a Screenshot.",
                 "  screenshot   lo!", "take a screenshot?"]:
        check(f"{text!r} -> capture", sc.screenshot_command(text) == "capture")
    for text, want in [("/screenshot on", "on"), ("/screenshot off", "off"), ("/screenshot status", "status"),
                       ("/SCREENSHOT ON", "on"), ("/screenshot  off.", "off"), ("/screenshot please", "help"),
                       ("/screenshot on now", "help"), ("/screenshot 5", "help")]:
        check(f"{text!r} -> {want}", sc.screenshot_command(text) == want, str(sc.screenshot_command(text)))
    for text in ["screenshot of a website", "how do screenshots work?", "screenshot", "take screenshot",
                 "/screenshots", "/screen", "screenshot lo please", "take a screenshot of chrome", "", None, 5,
                 "/volume", "screenshots lo"]:
        check(f"{text!r} -> nothing", sc.screenshot_command(text) is None, str(sc.screenshot_command(text)))


def test_png():
    section("C. PNG encoding (decoded again by an independent reader, every CRC checked)")
    colours = {(0, 0): (255, 0, 0), (1, 0): (0, 255, 0), (2, 0): (0, 0, 255), (0, 1): (255, 255, 255),
               (1, 1): (0, 0, 0), (2, 1): (12, 34, 56)}
    bgra = bgra_image(3, 2, lambda x, y: colours[(x, y)])
    rgb = sc.bgra_to_rgb(bgra, 3, 2)
    check("BGRA -> RGB: exact bytes, unused 4th byte dropped",
          rgb == bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255, 0, 0, 0, 12, 34, 56]), rgb.hex())
    png = sc.encode_png(3, 2, rgb)
    try:
        w, h, depth, ctype, rows, names = decode_png(png)
        ok = True
    except AssertionError as e:
        ok, w, h, depth, ctype, rows, names = False, 0, 0, 0, 0, [], [str(e)]
    check("PNG decodes with valid signature and CRCs", ok, names)
    check("IHDR: 3x2, 8-bit, RGB, chunks IHDR/IDAT/IEND", (w, h, depth, ctype) == (3, 2, 8, 2) and names == [b"IHDR", b"IDAT", b"IEND"])
    check("decoded pixels equal the captured colours",
          [tuple(rows[y][x * 3:x * 3 + 3]) for y in range(2) for x in range(3)] == [colours[(x, y)] for y in range(2) for x in range(3)])
    one = sc.encode_png(1, 1, b"\x01\x02\x03")
    check("1x1 image round-trips", decode_png(one)[4] == [b"\x01\x02\x03"])
    big_w, big_h = 1920, 1080
    t0 = time.perf_counter()
    big = sc.encode_png(big_w, big_h, sc.bgra_to_rgb(bytes(big_w * big_h * 4), big_w, big_h))
    took = time.perf_counter() - t0
    check(f"a 1920x1080 frame encodes to a valid PNG ({took:.2f} s here)",
          decode_png(big)[:2] == (big_w, big_h) and sc.looks_like_png(big[:33], big_w, big_h))
    check("looks_like_png refuses non-PNG and wrong size", not sc.looks_like_png(b"x" * 40) and not sc.looks_like_png(png[:33], 4, 2))
    for label, args in [("wrong BGRA length", (b"\x00" * 23, 3, 2)), ("text instead of bytes", ("abcd" * 6, 3, 2)),
                        ("zero width", (b"", 0, 2))]:
        check(f"bgra_to_rgb refuses {label}", raises(sc.ScreenshotError, sc.bgra_to_rgb, *args))
    check("encode_png refuses a wrong RGB length", raises(sc.ScreenshotError, sc.encode_png, 3, 2, b"\x00" * 17))


def test_dimensions():
    section("D. size limits")
    for w, h in [(1, 1), (1920, 1080), (3840, 2160), (16384, 6103)]:
        check(f"{w}x{h} accepted", not raises(sc.ScreenshotError, sc.check_dimensions, w, h))
    for w, h in [(0, 10), (10, 0), (-5, 10), (16385, 10), (10, 16385), (10000, 10001), (True, 5), (5.0, 5), ("8", 8), (None, 8)]:
        check(f"{w!r}x{h!r} refused", raises(sc.ScreenshotError, sc.check_dimensions, w, h))
    check("too large says so", error_message(sc.check_dimensions, 16385, 1) == sc.MSG_TOO_LARGE)


def test_filenames_and_saving():
    section("E. file names, never overwrite, flush and verify, cleanup")
    check("timestamp name", sc.make_filename(NOW) == "SAMMI_2026-11-10_22-30-05.png")
    check("second name for the same second", sc.make_filename(NOW, 2) == "SAMMI_2026-11-10_22-30-05_2.png")
    png = sc.encode_png(2, 1, b"\x01\x02\x03\x04\x05\x06")
    with tempfile.TemporaryDirectory() as d:
        p = sc.save_png(d, png, NOW)
        check("saved with the timestamp name, exact bytes", p.name == "SAMMI_2026-11-10_22-30-05.png" and p.read_bytes() == png)
        p2 = sc.save_png(d, png, NOW)
        check("same second again -> _2, first file untouched", p2.name.endswith("_2.png") and p.read_bytes() == png)
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "SAMMI_2026-11-10_22-30-05.png").write_bytes(b"OLD ONE")
        (Path(d) / "SAMMI_2026-11-10_22-30-05_2.png").write_bytes(b"OLD TWO")
        p = sc.save_png(d, png, NOW)
        check("existing files are never overwritten", p.name.endswith("_3.png")
              and (Path(d) / "SAMMI_2026-11-10_22-30-05.png").read_bytes() == b"OLD ONE"
              and (Path(d) / "SAMMI_2026-11-10_22-30-05_2.png").read_bytes() == b"OLD TWO")
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sc, "MAX_NAME_TRIES", 2):
        (Path(d) / "SAMMI_2026-11-10_22-30-05.png").write_bytes(b"A")
        (Path(d) / "SAMMI_2026-11-10_22-30-05_2.png").write_bytes(b"B")
        check("all names taken -> error, nothing new created",
              raises(sc.ScreenshotError, sc.save_png, d, png, NOW) and sorted(os.listdir(d)) == ["SAMMI_2026-11-10_22-30-05.png", "SAMMI_2026-11-10_22-30-05_2.png"])
    with tempfile.TemporaryDirectory() as d:
        check("data that is not a PNG is refused before any file exists", raises(sc.ScreenshotError, sc.save_png, d, b"not a png", NOW) and os.listdir(d) == [])

    def run_failure(label, patches, fsync=os.fsync, expect=sc.ScreenshotError):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "keep.txt").write_bytes(b"keep")
            with mock.patch.multiple(sc.os, **patches) if patches else mock.patch.object(sc, "MAX_NAME_TRIES", sc.MAX_NAME_TRIES):
                got = raises(expect, sc.save_png, d, png, NOW, fsync=fsync)
            check(f"{label}: error raised, the partial file removed, other files untouched",
                  got and sorted(os.listdir(d)) == ["keep.txt"] and (Path(d) / "keep.txt").read_bytes() == b"keep", str(os.listdir(d)))

    real_write = os.write
    calls = {"n": 0}

    def partial_then_fail(fd, data):
        calls["n"] += 1
        if calls["n"] == 1:
            return real_write(fd, bytes(data[:5]))
        raise OSError("disk full")
    run_failure("write fails after a partial write", {"write": partial_then_fail})
    run_failure("write writes nothing", {"write": lambda fd, data: 0})

    def bad_fsync(fd):
        raise OSError("flush failed")
    run_failure("flush to disk fails", None, fsync=bad_fsync)

    def interrupt_fsync(fd):
        raise KeyboardInterrupt
    run_failure("Ctrl+C during the write: file removed and Ctrl+C passed on", None, fsync=interrupt_fsync, expect=KeyboardInterrupt)
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as elsewhere:
        real_realpath = os.path.realpath

        def moved(p):
            p = str(p)
            return os.path.join(elsewhere, os.path.basename(p)) if p.endswith(".png") else real_realpath(p)
        with mock.patch.object(sc.os.path, "realpath", moved):
            msg = error_message(sc.save_png, d, png, NOW)
        check("file turns out to be outside the folder after creation (swap race): removed, 'not safe' error",
              msg == sc.MSG_UNSAFE_FOLDER and os.listdir(d) == [])
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sc.os.path, "getsize", lambda p: 1):
        check("size on disk differs from what was written: removed, error", raises(sc.ScreenshotError, sc.save_png, d, png, NOW) and os.listdir(d) == [])
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sc.os, "open", side_effect=PermissionError("denied")):
        check("cannot create the file: error, nothing created", raises(sc.ScreenshotError, sc.save_png, d, png, NOW) and os.listdir(d) == [])


def make_home(root):
    home = Path(root) / "home"
    (home / "Pictures").mkdir(parents=True)
    return home


def junction(target, link):
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


def test_destination():
    section("F. destination folder checks")
    env = {}
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        folder = sc.check_destination(home, env)
        check("first use: 'SAMMI Screenshots' is created inside Pictures", folder == home / "Pictures" / "SAMMI Screenshots" and folder.is_dir())
        check("second use: the existing folder is accepted", sc.check_destination(home, env) == folder)
    with tempfile.TemporaryDirectory() as d:
        home = Path(d) / "home"
        home.mkdir()
        check("no Pictures folder: refused, nothing created",
              error_message(sc.check_destination, home, env) == sc.MSG_UNSAFE_FOLDER and list(home.iterdir()) == [])
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        check("create=False and no folder yet: refused", raises(sc.ScreenshotError, sc.check_destination, home, env, create=False)
              and not (home / "Pictures" / "SAMMI Screenshots").exists())
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        (home / "Pictures" / "SAMMI Screenshots").write_text("a file, not a folder")
        check("'SAMMI Screenshots' is a file: refused", raises(sc.ScreenshotError, sc.check_destination, home, env))
    for label, setup in [("'SAMMI Screenshots' is a junction to another folder", "folder"),
                         ("Pictures is a junction", "pictures"),
                         ("the home folder above Pictures is a junction", "home")]:
        with tempfile.TemporaryDirectory() as d:
            real = Path(d) / "real"
            (real / "Pictures" / "SAMMI Screenshots").mkdir(parents=True)
            other = Path(d) / "other"
            other.mkdir()
            try:
                if setup == "folder":
                    home = make_home(Path(d) / "a")
                    junction(other, home / "Pictures" / "SAMMI Screenshots")
                elif setup == "pictures":
                    home = Path(d) / "b"
                    home.mkdir()
                    junction(real / "Pictures", home / "Pictures")
                else:
                    home = Path(d) / "c"
                    junction(real, home)
            except OSError as e:
                skip(label, f"junction could not be created: {type(e).__name__}")
                continue
            check(f"{label}: refused", error_message(sc.check_destination, home, env) == sc.MSG_UNSAFE_FOLDER)
            check(f"{label}: nothing written into the junction target", sorted(os.listdir(other)) == [])
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        target = Path(d) / "target"
        target.mkdir()
        try:
            os.symlink(target, home / "Pictures" / "SAMMI Screenshots", target_is_directory=True)
            check("'SAMMI Screenshots' is a symbolic link: refused", raises(sc.ScreenshotError, sc.check_destination, home, env))
        except OSError as e:
            skip("'SAMMI Screenshots' is a symbolic link", f"symlinks cannot be created here ({type(e).__name__})")
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        check("inside the OneDrive folder (OneDrive variable): refused", raises(sc.ScreenshotError, sc.check_destination, home, {"OneDrive": str(home)}))
        check("inside OneDriveCommercial: refused", raises(sc.ScreenshotError, sc.check_destination, home, {"OneDriveCommercial": str(home / "Pictures")}))
        check("OneDrive elsewhere: accepted", not raises(sc.ScreenshotError, sc.check_destination, home, {"OneDrive": str(Path(d) / "OneDriveSomewhere")}))
    with tempfile.TemporaryDirectory() as d:
        home = make_home(Path(d) / "OneDrive - Personal")
        check("a folder named OneDrive... in the path: refused", raises(sc.ScreenshotError, sc.check_destination, home, env))
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        (home / "Pictures" / "SAMMI Screenshots").mkdir()
        real_lstat = os.lstat
        for name, flag in [("REPARSE_POINT", sc.FILE_ATTRIBUTE_REPARSE_POINT), ("OFFLINE", sc.FILE_ATTRIBUTE_OFFLINE),
                           ("RECALL_ON_OPEN", sc.FILE_ATTRIBUTE_RECALL_ON_OPEN), ("RECALL_ON_DATA_ACCESS", sc.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS),
                           ("PINNED", sc.FILE_ATTRIBUTE_PINNED), ("UNPINNED", sc.FILE_ATTRIBUTE_UNPINNED)]:
            for which in ("Pictures", "SAMMI Screenshots"):
                def fake_lstat(p, flag=flag, which=which):
                    st = real_lstat(p)
                    attrs = getattr(st, "st_file_attributes", 0) | (flag if Path(p).name == which else 0)
                    return SimpleNamespace(st_mode=st.st_mode, st_file_attributes=attrs)
                check(f"{which} with FILE_ATTRIBUTE_{name}: refused", raises(sc.ScreenshotError, sc.check_destination, home, env, lstat=fake_lstat))
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        with mock.patch.object(sc.os, "mkdir", side_effect=PermissionError("denied")):
            check("folder cannot be created: refused", raises(sc.ScreenshotError, sc.check_destination, home, env))
    check("approved folder is <home>\\Pictures\\SAMMI Screenshots", sc.approved_folder(r"C:\Users\X") == Path(r"C:\Users\X\Pictures\SAMMI Screenshots"))


class FakeGdi:
    """Fake Windows drawing operations; any other operation fails the test."""

    ALLOWED = {"enter_dpi_awareness", "leave_dpi_awareness", "virtual_screen", "get_screen_dc", "release_screen_dc",
               "create_memory_dc", "create_dib", "select", "copy_screen", "flush", "read_pixels", "delete_object", "delete_dc"}

    def __init__(self, fail_at=None, fail_exc=None, cleanup_interrupt=None, size=(0, 0, 4, 2)):
        self.calls = []
        self.fail_at = fail_at
        self.fail_exc = fail_exc
        self.cleanup_interrupt = cleanup_interrupt
        self.size = size
        self._selects = 0

    def __getattr__(self, name):
        raise AssertionError(f"capture_screen asked for a non-allowed operation: {name}")

    def _do(self, name, value, *args):
        self.calls.append((name,) + args)
        if self.fail_at == name:
            raise self.fail_exc if self.fail_exc is not None else sc.ScreenshotError()
        return value

    def _undo(self, name, *args):
        self.calls.append((name,) + args)
        if self.cleanup_interrupt == name:
            raise KeyboardInterrupt

    def enter_dpi_awareness(self):
        return self._do("enter_dpi_awareness", "OLD-DPI")

    def leave_dpi_awareness(self, previous):
        self._undo("leave_dpi_awareness", previous)

    def virtual_screen(self):
        return self._do("virtual_screen", self.size)

    def get_screen_dc(self):
        return self._do("get_screen_dc", "SCREEN")

    def release_screen_dc(self, dc):
        self._undo("release_screen_dc", dc)

    def create_memory_dc(self, screen_dc):
        return self._do("create_memory_dc", "MEM", screen_dc)

    def create_dib(self, dc, w, h):
        return self._do("create_dib", ("BITMAP", "BITS"), dc, w, h)

    def select(self, dc, obj):
        self._selects += 1
        if self._selects == 1:
            return self._do("select", "OLD-OBJ", dc, obj)
        self._undo("select_back", dc, obj)
        return None

    def copy_screen(self, *args):
        return self._do("copy_screen", None, *args)

    def flush(self):
        return self._do("flush", None)

    def read_pixels(self, bits, size):
        return self._do("read_pixels", b"\x10\x20\x30\x00" * (size // 4), bits, size)

    def delete_object(self, obj):
        self._undo("delete_object", obj)

    def delete_dc(self, dc):
        self._undo("delete_dc", dc)


CLEANUP_ALL = [("select_back", "MEM", "OLD-OBJ"), ("delete_object", "BITMAP"), ("delete_dc", "MEM"),
               ("release_screen_dc", "SCREEN"), ("leave_dpi_awareness", "OLD-DPI")]


def cleanup_of(ops):
    return [c for c in ops.calls if c[0] in ("select_back", "delete_object", "delete_dc", "release_screen_dc", "leave_dpi_awareness")]


def test_capture_sequence():
    section("G. capture sequence and cleanup (fake Windows operations)")
    ops = FakeGdi()
    w, h, data = sc.capture_screen(ops)
    check("returns width, height and BGRA bytes", (w, h) == (4, 2) and data == b"\x10\x20\x30\x00" * 8)
    check("exact order, then cleanup in reverse and the DPI setting restored",
          ops.calls == [("enter_dpi_awareness",), ("virtual_screen",), ("get_screen_dc",), ("create_memory_dc", "SCREEN"),
                        ("create_dib", "MEM", 4, 2), ("select", "MEM", "BITMAP"), ("copy_screen", "MEM", 4, 2, "SCREEN", 0, 0),
                        ("flush",), ("read_pixels", "BITS", 32)] + CLEANUP_ALL, str(ops.calls))
    ops = FakeGdi(size=(-1920, -50, 3840, 1130))
    sc.capture_screen(ops)
    check("negative virtual-screen origin (monitor left of the main one) is copied from that origin",
          ("copy_screen", "MEM", 3840, 1130, "SCREEN", -1920, -50) in ops.calls)
    expected_cleanup = {
        "virtual_screen": [("leave_dpi_awareness", "OLD-DPI")],
        "get_screen_dc": [("leave_dpi_awareness", "OLD-DPI")],
        "create_memory_dc": [("release_screen_dc", "SCREEN"), ("leave_dpi_awareness", "OLD-DPI")],
        "create_dib": [("delete_dc", "MEM"), ("release_screen_dc", "SCREEN"), ("leave_dpi_awareness", "OLD-DPI")],
        "select": [("delete_object", "BITMAP"), ("delete_dc", "MEM"), ("release_screen_dc", "SCREEN"), ("leave_dpi_awareness", "OLD-DPI")],
        "copy_screen": CLEANUP_ALL, "flush": CLEANUP_ALL, "read_pixels": CLEANUP_ALL,
    }
    for stage, want in expected_cleanup.items():
        ops = FakeGdi(fail_at=stage)
        got = raises(sc.ScreenshotError, sc.capture_screen, ops)
        check(f"failure at {stage}: error raised, exactly what was acquired is released in reverse, DPI restored",
              got and cleanup_of(ops) == want, str(cleanup_of(ops)))
    ops = FakeGdi(fail_at="enter_dpi_awareness")
    check("DPI awareness cannot be set: nothing else happens", raises(sc.ScreenshotError, sc.capture_screen, ops) and ops.calls == [("enter_dpi_awareness",)])
    ops = FakeGdi(size=(0, 0, 20000, 10))
    check("screen too large: refused before any drawing resource is taken, DPI restored",
          error_message(sc.capture_screen, ops) == sc.MSG_TOO_LARGE and cleanup_of(ops) == [("leave_dpi_awareness", "OLD-DPI")])
    for step in ("select_back", "delete_object", "delete_dc", "release_screen_dc", "leave_dpi_awareness"):
        ops = FakeGdi(cleanup_interrupt=step)
        got = raises(KeyboardInterrupt, sc.capture_screen, ops)
        check(f"Ctrl+C during cleanup step {step}: every other cleanup step still runs, Ctrl+C re-raised",
              got and cleanup_of(ops) == CLEANUP_ALL, str(cleanup_of(ops)))
    original = sc.ScreenshotError("original")
    ops = FakeGdi(fail_at="copy_screen", fail_exc=original, cleanup_interrupt="delete_dc")
    try:
        sc.capture_screen(ops)
        caught = None
    except BaseException as e:  # noqa: BLE001
        caught = e
    check("capture failed AND cleanup interrupted: the original exception object propagates, cleanup completed",
          caught is original and cleanup_of(ops) == CLEANUP_ALL, repr(caught))


class TrapCtypes:
    def __init__(self):
        self.touched = []

    def __getattr__(self, name):
        self.touched.append(name)
        raise AssertionError(f"ctypes.{name} used")


def test_api_door():
    section("H. the Windows function door: only ALLOWED_API can ever be loaded")
    check("ALLOWED_API is exactly the 11 capture functions", {k: set(v) for k, v in sc.ALLOWED_API.items()} == {
        "user32": {"GetDC", "ReleaseDC", "GetSystemMetrics", "SetThreadDpiAwarenessContext"},
        "gdi32": {"CreateCompatibleDC", "CreateDIBSection", "SelectObject", "BitBlt", "GdiFlush", "DeleteObject", "DeleteDC"}})

    def change():
        sc.ALLOWED_API["user32"] = frozenset({"SendInput"})
    check("ALLOWED_API cannot be changed at run time", raises(TypeError, change) and all(isinstance(v, frozenset) for v in sc.ALLOWED_API.values()))
    trap = TrapCtypes()
    ops = sc._GdiOps(trap)
    for dll, name in [("user32", "SendInput"), ("user32", "keybd_event"), ("user32", "mouse_event"), ("user32", "SetCursorPos"),
                      ("user32", "OpenClipboard"), ("user32", "ShowWindow"), ("user32", "SetProcessDpiAwarenessContext"),
                      ("user32", "SystemParametersInfoW"), ("shell32", "ShellExecuteW"), ("kernel32", "CreateProcessW"),
                      ("gdi32", "SetPixel"), ("gdi32", "StretchBlt"), ("user32", "BitBlt"), ("ole32", "CoCreateInstance")]:
        check(f"{dll}.{name} refused before ctypes is touched", raises(sc.ApiNotAllowed, ops._fn, dll, name))
    check("...and ctypes was never touched", trap.touched == [], str(trap.touched))

    import ctypes  # types only below; no foreign function is called

    class FakeFunc:
        restype = None
        argtypes = None

    loaded = []

    class FakeDll:
        def __init__(self, name):
            loaded.append(name)

        def __getattr__(self, name):
            f = FakeFunc()
            self.__dict__[name] = f
            return f

    class FakeCt:
        def __getattr__(self, name):
            return getattr(ctypes, name)

        WinDLL = FakeDll

    ops = sc._GdiOps(FakeCt())
    for dll, names in sc.ALLOWED_API.items():
        for name in names:
            fn = ops._fn(dll, name)
            restype, argtypes = ops._signature(name)
            check(f"{dll}.{name} is loaded with its declared signature", fn.restype is restype and fn.argtypes == argtypes)
    check("each DLL is loaded once", sorted(loaded) == ["gdi32", "user32"], str(loaded))
    check("BitBlt takes 9 arguments, CreateDIBSection 6, GdiFlush none (Microsoft prototypes)",
          len(ops._signature("BitBlt")[1]) == 9 and len(ops._signature("CreateDIBSection")[1]) == 6 and ops._signature("GdiFlush")[1] == [])


def test_real_ops_arguments():
    section("I. real operations pass the documented arguments (function calls replaced by recorders)")
    import ctypes

    calls = []
    results = {}

    def fake_fn(dll, name):
        sc.check_api(dll, name)

        def call(*args):
            calls.append((name, args))
            r = results.get(name, 1)
            return r(*args) if callable(r) else r
        return call

    ops = sc._GdiOps(ctypes)
    ops._fn = fake_fn
    results["SetThreadDpiAwarenessContext"] = 0x1234
    prev = ops.enter_dpi_awareness()
    arg = calls[-1][1][0]
    check("DPI: asks for PER_MONITOR_AWARE_V2 (-4) and returns the old context", prev == 0x1234 and arg.value in (-4, 2 ** 64 - 4, 2 ** 32 - 4))
    ops.leave_dpi_awareness(0x1234)
    check("DPI: the old context is put back", calls[-1][0] == "SetThreadDpiAwarenessContext" and calls[-1][1][0].value == 0x1234)
    results["SetThreadDpiAwarenessContext"] = None
    check("DPI: NULL (not supported) -> error, no scaled-down capture", raises(sc.ScreenshotError, ops.enter_dpi_awareness))
    calls.clear()
    results["GetSystemMetrics"] = lambda i: {76: -10, 77: -20, 78: 1920, 79: 1080}[i]
    check("virtual screen uses SM_X/Y/CX/CYVIRTUALSCREEN (76-79)", ops.virtual_screen() == (-10, -20, 1920, 1080)
          and [c[1][0] for c in calls] == [76, 77, 78, 79])
    calls.clear()
    results["GetDC"] = 0x10
    check("screen DC: GetDC(NULL)", ops.get_screen_dc() == 0x10 and calls[-1] == ("GetDC", (None,)))
    results["GetDC"] = None
    check("GetDC failure -> error", raises(sc.ScreenshotError, ops.get_screen_dc))
    ops.release_screen_dc(0x10)
    check("released with ReleaseDC(NULL, dc), never DeleteDC", calls[-1] == ("ReleaseDC", (None, 0x10)))
    results["CreateCompatibleDC"] = 0x20
    check("memory DC compatible with the screen DC", ops.create_memory_dc(0x10) == 0x20 and calls[-1] == ("CreateCompatibleDC", (0x10,)))
    results["CreateCompatibleDC"] = 0
    check("CreateCompatibleDC failure -> error", raises(sc.ScreenshotError, ops.create_memory_dc, 0x10))

    def dib(dc, info_ref, usage, bits_ref, section_handle, offset):
        bits_ref._obj.value = 0x5000
        return 0x30
    results["CreateDIBSection"] = dib
    bitmap, bits = ops.create_dib(0x20, 1920, 1080)
    name, args = calls[-1]
    header = args[1]._obj.bmiHeader
    check("CreateDIBSection(memDC, &info, DIB_RGB_COLORS, &bits, NULL, 0) returns bitmap and bits",
          (bitmap, bits) == (0x30, 0x5000) and args[0] == 0x20 and args[2] == 0 and args[4] is None and args[5] == 0)
    check("BITMAPINFOHEADER: size 40, width, NEGATIVE height (top-down), 1 plane, 32 bpp, BI_RGB",
          (header.biSize, header.biWidth, header.biHeight, header.biPlanes, header.biBitCount, header.biCompression) == (40, 1920, -1080, 1, 32, 0))
    results["CreateDIBSection"] = lambda *a: 0
    check("CreateDIBSection failure -> error", raises(sc.ScreenshotError, ops.create_dib, 0x20, 4, 4))
    results["CreateDIBSection"] = lambda *a: 0x30  # bitmap but no pixel pointer
    check("CreateDIBSection without a pixel pointer -> error", raises(sc.ScreenshotError, ops.create_dib, 0x20, 4, 4))
    results["SelectObject"] = 0x99
    check("SelectObject returns the previous object", ops.select(0x20, 0x30) == 0x99)
    results["SelectObject"] = None
    check("SelectObject NULL -> error", raises(sc.ScreenshotError, ops.select, 0x20, 0x30))
    results["BitBlt"] = 1
    ops.copy_screen(0x20, 1920, 1080, 0x10, -10, -20)
    check("BitBlt(memDC, 0, 0, w, h, screenDC, x, y, SRCCOPY | CAPTUREBLT)",
          calls[-1] == ("BitBlt", (0x20, 0, 0, 1920, 1080, 0x10, -10, -20, 0x00CC0020 | 0x40000000)))
    results["BitBlt"] = 0
    check("BitBlt failure -> error", raises(sc.ScreenshotError, ops.copy_screen, 0x20, 4, 4, 0x10, 0, 0))
    results["GdiFlush"] = 0
    check("GdiFlush failure -> error", raises(sc.ScreenshotError, ops.flush))
    ops.delete_object(0x30)
    ops.delete_dc(0x20)
    check("bitmap removed with DeleteObject, memory DC with DeleteDC", calls[-2:] == [("DeleteObject", (0x30,)), ("DeleteDC", (0x20,))])
    buffer = ctypes.create_string_buffer(b"\x01\x02\x03\x04\x05\x06\x07\x08", 8)
    check("pixels are copied out of the bitmap memory", ops.read_pixels(ctypes.addressof(buffer), 8) == b"\x01\x02\x03\x04\x05\x06\x07\x08")


def test_take_screenshot():
    section("J. take_screenshot end to end (fake capture, temporary home folder)")
    colours = lambda x, y: (200, 100, 50) if x == 0 else (1, 2, 3)  # noqa: E731
    fake = lambda: (2, 1, bgra_image(2, 1, colours))  # noqa: E731
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        ok, msg, path = sc.take_screenshot(home=home, environ={}, capture=fake, clock=lambda: NOW)
        check("saved: (True, 'Screenshot saved.', path in the approved folder)",
              ok and msg == "Screenshot saved." and path.parent == home / "Pictures" / "SAMMI Screenshots" and path.name == "SAMMI_2026-11-10_22-30-05.png")
        w, h, _d, _c, rows, _n = decode_png(path.read_bytes())
        check("the saved PNG holds the captured pixels", (w, h) == (2, 1) and rows == [bytes([200, 100, 50, 1, 2, 3])])
    captured = []
    with tempfile.TemporaryDirectory() as d:
        home = Path(d) / "home"
        home.mkdir()
        ok, msg, path = sc.take_screenshot(home=home, environ={}, capture=lambda: captured.append(1) or fake())
        check("unsafe folder: refused BEFORE capturing anything", (ok, msg, path) == (False, sc.MSG_UNSAFE_FOLDER, None) and captured == [])
    for label, capture, want in [
        ("capture error", lambda: (_ for _ in ()).throw(sc.ScreenshotError()), sc.MSG_FAILED),
        ("screen too large", lambda: (_ for _ in ()).throw(sc.ScreenshotError(sc.MSG_TOO_LARGE)), sc.MSG_TOO_LARGE),
        ("unexpected error with private text", lambda: (_ for _ in ()).throw(RuntimeError(r"C:\Users\Umer\secret 0x80004005")), sc.MSG_FAILED),
        ("wrong pixel data length", lambda: (2, 1, b"\x00" * 5), sc.MSG_FAILED),
    ]:
        with tempfile.TemporaryDirectory() as d:
            home = make_home(d)
            ok, msg, path = sc.take_screenshot(home=home, environ={}, capture=capture, clock=lambda: NOW)
            folder = home / "Pictures" / "SAMMI Screenshots"
            check(f"{label}: (False, fixed message), no file left, no private text", (ok, msg, path) == (False, want, None)
                  and (not folder.exists() or os.listdir(folder) == []) and "secret" not in msg)
    with tempfile.TemporaryDirectory() as d:
        home = make_home(d)
        check("Ctrl+C during capture is passed on", raises(KeyboardInterrupt, sc.take_screenshot, home=home, environ={},
                                                          capture=lambda: (_ for _ in ()).throw(KeyboardInterrupt)))
    with mock.patch.object(sc.sys, "platform", "linux"):
        check("not Windows: the real capture refuses", raises(sc.ScreenshotError, sc._windows_capture))
    if CTYPES_LOADED_BEFORE:
        skip("saving, checking folders and the non-Windows path never loaded ctypes", "ctypes was already loaded")
    else:
        check("saving, checking folders and the non-Windows path never loaded ctypes", "ctypes" not in sys.modules)


def main():
    for test in (test_module_shape, test_commands, test_png, test_dimensions, test_filenames_and_saving, test_destination,
                 test_capture_sequence, test_take_screenshot, test_api_door, test_real_ops_arguments):
        test()
    print(f"\n{passed} passed, {failed} failed, {skipped} skipped")
    if failed:
        raise SystemExit(1)
    print(f"All {passed} screen_capture tests passed.")


if __name__ == "__main__":
    main()
