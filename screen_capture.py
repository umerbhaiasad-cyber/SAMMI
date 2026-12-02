"""
screen_capture.py -- Milestone 5.2: take a screenshot of the whole desktop and save it as a local PNG.

What it does:
  - screenshot_command(text): "capture" for /screenshot, take a screenshot, screenshot lo;
    "on" / "off" / "status" for /screenshot on|off|status; "help" for /screenshot <anything else>; else None.
  - take_screenshot(): (ok, message, saved_path). Captures the desktop exactly as it is, writes
    SAMMI_YYYY-MM-DD_HH-MM-SS.png into  <home>\\Pictures\\SAMMI Screenshots\\  and never overwrites a file.
    (Permission, enabling and the action log are main.py's and permissions.py's job: Phase B, not wired yet.)

Privacy: the image stays on this laptop. This module imports nothing from SAMMI's brain or the network,
never opens, uploads or analyses the file, and never returns pixel data to a caller other than its own save.
PNG files are NOT encrypted: anyone with access to the Windows account or the file can open them.

Windows calls (verified 2026-11-10 against Microsoft Learn API pages; constants also against Microsoft's
windows-rs bindings and pywin32's win32con):
  user32: GetDC, ReleaseDC, GetSystemMetrics (SM_*VIRTUALSCREEN 76-79), SetThreadDpiAwarenessContext
          (DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4; this thread only, restored afterwards)
  gdi32:  CreateCompatibleDC, CreateDIBSection (32 bpp, BI_RGB = 0, DIB_RGB_COLORS = 0, top-down), SelectObject,
          BitBlt (SRCCOPY 0x00CC0020 | CAPTUREBLT 0x40000000), GdiFlush, DeleteObject, DeleteDC
  Only the functions in ALLOWED_API can ever be loaded: _GdiOps._fn() checks the list BEFORE ctypes is used.
  No keyboard/mouse input, no window changes, no clipboard. ctypes is imported only inside _windows_capture().
"""

import os
import stat
import struct
import sys
import zlib
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

# ---- commands ------------------------------------------------------------------------------
SCREENSHOT_TRIGGERS = frozenset({"/screenshot", "take a screenshot", "screenshot lo"})
SUBCOMMANDS = frozenset({"on", "off", "status"})

MSG_SAVED = "Screenshot saved."
MSG_FAILED = "I couldn't take the screenshot."
MSG_UNSAFE_FOLDER = "I couldn't save the screenshot because the screenshots folder is not safe to use."
MSG_TOO_LARGE = "I couldn't take the screenshot because the screen is larger than I am allowed to save."

# ---- storage and limits ---------------------------------------------------------------------
FOLDER_NAME = "SAMMI Screenshots"
MAX_SIDE = 16384
MAX_PIXELS = 100_000_000
MAX_NAME_TRIES = 100
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# A folder with any of these is a link/junction, or (partly) stored elsewhere such as a cloud provider.
FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
FILE_ATTRIBUTE_OFFLINE = 0x00001000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
FILE_ATTRIBUTE_PINNED = 0x00080000
FILE_ATTRIBUTE_UNPINNED = 0x00100000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
UNSAFE_ATTRIBUTES = (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN
                     | FILE_ATTRIBUTE_PINNED | FILE_ATTRIBUTE_UNPINNED | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)
ONEDRIVE_ENV_VARS = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")

# ---- Windows constants (sources in the module docstring) --------------------------------------
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
BI_RGB = 0
DIB_RGB_COLORS = 0
ALLOWED_API = MappingProxyType({
    "user32": frozenset({"GetDC", "ReleaseDC", "GetSystemMetrics", "SetThreadDpiAwarenessContext"}),
    "gdi32": frozenset({"CreateCompatibleDC", "CreateDIBSection", "SelectObject", "BitBlt", "GdiFlush",
                        "DeleteObject", "DeleteDC"}),
})


class ScreenshotError(Exception):
    """Capture or saving failed. The message is always fixed text (no paths, no Windows error text)."""

    def __init__(self, message=MSG_FAILED):
        super().__init__(message)
        self.message = message


class ApiNotAllowed(Exception):
    """A Windows function outside ALLOWED_API was requested. Raised before anything is loaded or called."""


# ---- text ----------------------------------------------------------------------------------
def normalize_command(text):
    """Lower case, curly apostrophes made straight, single spaces, no trailing ? . ! (same as laptop_control)."""
    if not isinstance(text, str):
        return ""
    t = text.replace(chr(0x2019), "'").replace(chr(0x2018), "'").lower()
    t = " ".join(t.split())
    return t.rstrip("?.! ").strip()


def screenshot_command(text):
    t = normalize_command(text)
    if t in SCREENSHOT_TRIGGERS:
        return "capture"
    if t.startswith("/screenshot "):
        arg = t[len("/screenshot "):].strip()
        return arg if arg in SUBCOMMANDS else "help"
    return None


# ---- pixels and PNG ------------------------------------------------------------------------
def check_dimensions(width, height):
    for v in (width, height):
        if isinstance(v, bool) or not isinstance(v, int) or v < 1:
            raise ScreenshotError()
    if width > MAX_SIDE or height > MAX_SIDE or width * height > MAX_PIXELS:
        raise ScreenshotError(MSG_TOO_LARGE)


def bgra_to_rgb(data, width, height):
    """32-bit top-down pixels in blue, green, red, unused order -> packed RGB bytes."""
    check_dimensions(width, height)
    if not isinstance(data, (bytes, bytearray, memoryview)) or len(data) != width * height * 4:
        raise ScreenshotError()
    src = bytes(data)
    rgb = bytearray(width * height * 3)
    rgb[0::3] = src[2::4]
    rgb[1::3] = src[1::4]
    rgb[2::3] = src[0::4]
    return bytes(rgb)


def _chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


def encode_png(width, height, rgb, level=6):
    """Standard 8-bit RGB PNG (colour type 2, no interlace, filter 0 on every row)."""
    check_dimensions(width, height)
    stride = width * 3
    if not isinstance(rgb, (bytes, bytearray)) or len(rgb) != stride * height:
        raise ScreenshotError()
    raw = b"".join(b"\x00" + rgb[i * stride:(i + 1) * stride] for i in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return PNG_SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, level)) + _chunk(b"IEND", b"")


def looks_like_png(head, width=None, height=None):
    """PNG signature + IHDR at the start of `head` (and the expected size, if given)."""
    if len(head) < 33 or head[:8] != PNG_SIGNATURE or head[12:16] != b"IHDR":
        return False
    w, h = struct.unpack(">II", head[16:24])
    return (width is None or w == width) and (height is None or h == height)


# ---- destination ---------------------------------------------------------------------------
def approved_folder(home=None):
    return Path(home if home is not None else Path.home()) / "Pictures" / FOLDER_NAME


def _norm(path):
    return os.path.normcase(os.path.abspath(str(path)))


def _within(path, root):
    p, r = _norm(path), _norm(root)
    return p == r or p.startswith(r.rstrip("\\/") + os.sep)


def onedrive_roots(environ=None):
    env = os.environ if environ is None else environ
    return [env[k] for k in ONEDRIVE_ENV_VARS if isinstance(env.get(k), str) and env.get(k).strip()]


def _safe_directory(path, lstat):
    """A real, local directory: exists, is a directory, no link/junction, not cloud-placeholder/offline."""
    try:
        st = lstat(path)
    except OSError:
        return False
    if not stat.S_ISDIR(st.st_mode):
        return False
    return not (getattr(st, "st_file_attributes", 0) & UNSAFE_ATTRIBUTES)


def check_destination(home=None, environ=None, lstat=os.lstat, create=True):
    """Return the approved screenshots folder after checking it is safe; create it (one level) on first use.
    Raises ScreenshotError(MSG_UNSAFE_FOLDER) for anything unexpected. Nothing outside Pictures is ever created."""
    folder = approved_folder(home)
    pictures = folder.parent
    if not _safe_directory(pictures, lstat):
        raise ScreenshotError(MSG_UNSAFE_FOLDER)
    for root in onedrive_roots(environ):
        if _within(pictures, root) or _within(folder, root):
            raise ScreenshotError(MSG_UNSAFE_FOLDER)
    if any(part.lower().startswith("onedrive") for part in folder.parts):
        raise ScreenshotError(MSG_UNSAFE_FOLDER)
    if create:
        try:
            os.mkdir(folder)
        except FileExistsError:
            pass
        except OSError as e:
            raise ScreenshotError(MSG_UNSAFE_FOLDER) from e
    if not _safe_directory(folder, lstat):
        raise ScreenshotError(MSG_UNSAFE_FOLDER)
    try:
        real = os.path.realpath(folder)
    except OSError as e:
        raise ScreenshotError(MSG_UNSAFE_FOLDER) from e
    if _norm(real) != _norm(folder):  # a junction or link somewhere above would show up here
        raise ScreenshotError(MSG_UNSAFE_FOLDER)
    return folder


def make_filename(now, n=1):
    base = f"SAMMI_{now:%Y-%m-%d_%H-%M-%S}"
    return f"{base}.png" if n == 1 else f"{base}_{n}.png"


def save_png(folder, png, now, fsync=os.fsync):
    """Write `png` as a NEW file in `folder` (exclusive create: an existing file is never touched).
    The file is flushed to disk, its real location and header are re-checked, and only then is its path
    returned. On any failure the file this call created is removed and ScreenshotError is raised."""
    if not looks_like_png(png):
        raise ScreenshotError()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    for n in range(1, MAX_NAME_TRIES + 1):
        path = Path(folder) / make_filename(now, n)
        try:
            fd = os.open(path, flags, 0o644)
        except FileExistsError:
            continue
        except OSError as e:
            raise ScreenshotError() from e
        break
    else:
        raise ScreenshotError()
    try:
        try:
            view = memoryview(png)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError("nothing written")
                view = view[written:]
            fsync(fd)
        finally:
            os.close(fd)
        if _norm(os.path.dirname(os.path.realpath(path))) != _norm(os.path.realpath(folder)):
            raise ScreenshotError(MSG_UNSAFE_FOLDER)
        with open(path, "rb") as f:
            head = f.read(33)
        if os.path.getsize(path) != len(png) or not looks_like_png(head):
            raise ScreenshotError()
        return path
    except BaseException as e:
        try:
            os.remove(path)
        except OSError:
            pass
        if isinstance(e, ScreenshotError) or not isinstance(e, Exception):
            raise
        raise ScreenshotError() from e


# ---- capture -------------------------------------------------------------------------------
def capture_screen(ops):
    """Capture the whole virtual screen. Returns (width, height, bgra_bytes).
    Every acquired resource is released in reverse order on every path, even after Ctrl+C; the DPI setting
    of this thread is always restored. A cleanup interruption is re-raised after cleanup, unless the capture
    itself already failed (then that original exception propagates unchanged)."""
    previous = ops.enter_dpi_awareness()
    undo = []  # cleanup steps, run in reverse
    body_error = None
    try:
        x, y, width, height = ops.virtual_screen()
        check_dimensions(width, height)
        screen_dc = ops.get_screen_dc()
        undo.append(lambda: ops.release_screen_dc(screen_dc))
        mem_dc = ops.create_memory_dc(screen_dc)
        undo.append(lambda: ops.delete_dc(mem_dc))
        bitmap, bits = ops.create_dib(mem_dc, width, height)
        undo.append(lambda: ops.delete_object(bitmap))
        old = ops.select(mem_dc, bitmap)
        undo.append(lambda: ops.select(mem_dc, old))  # put the original object back before deleting
        ops.copy_screen(mem_dc, width, height, screen_dc, x, y)
        ops.flush()
        pixels = ops.read_pixels(bits, width * height * 4)  # copied before the bitmap is deleted
        return width, height, pixels
    except BaseException as e:
        body_error = e
        raise
    finally:
        interrupted = None
        steps = list(reversed(undo)) + [lambda: ops.leave_dpi_awareness(previous)]
        for step in steps:
            try:
                step()
            except Exception:  # noqa: BLE001  a failed cleanup step must not hide the result or the error
                pass
            except BaseException as e:  # noqa: BLE001  e.g. Ctrl+C: finish cleanup first
                interrupted = interrupted or e
        if interrupted is not None and body_error is None:
            raise interrupted


def check_api(dll, name):
    allowed = ALLOWED_API.get(dll)
    if allowed is None or name not in allowed:
        raise ApiNotAllowed(f"{dll}.{name} is not an allowed screenshot function")


class _GdiOps:
    """The real Windows operations. Every function is loaded through _fn(), which checks ALLOWED_API first."""

    def __init__(self, ct):
        self.ct = ct
        self._dlls = {}
        self._cache = {}

    def _signature(self, name):
        ct = self.ct
        h = ct.c_void_p
        return {
            "GetDC": (h, [h]),
            "ReleaseDC": (ct.c_int, [h, h]),
            "GetSystemMetrics": (ct.c_int, [ct.c_int]),
            "SetThreadDpiAwarenessContext": (h, [h]),
            "CreateCompatibleDC": (h, [h]),
            "CreateDIBSection": (h, [h, h, ct.c_uint, ct.POINTER(ct.c_void_p), h, ct.c_uint32]),
            "SelectObject": (h, [h, h]),
            "BitBlt": (ct.c_int, [h, ct.c_int, ct.c_int, ct.c_int, ct.c_int, h, ct.c_int, ct.c_int, ct.c_uint32]),
            "GdiFlush": (ct.c_int, []),
            "DeleteObject": (ct.c_int, [h]),
            "DeleteDC": (ct.c_int, [h]),
        }[name]

    def _fn(self, dll, name):
        check_api(dll, name)
        key = (dll, name)
        if key not in self._cache:
            if dll not in self._dlls:
                self._dlls[dll] = self.ct.WinDLL(dll)
            fn = getattr(self._dlls[dll], name)
            fn.restype, fn.argtypes = self._signature(name)
            self._cache[key] = fn
        return self._cache[key]

    def enter_dpi_awareness(self):
        previous = self._fn("user32", "SetThreadDpiAwarenessContext")(self.ct.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))
        if not previous:  # NULL = not supported / not changed: refuse rather than save a scaled-down image
            raise ScreenshotError()
        return previous

    def leave_dpi_awareness(self, previous):
        self._fn("user32", "SetThreadDpiAwarenessContext")(self.ct.c_void_p(previous))

    def virtual_screen(self):
        metric = self._fn("user32", "GetSystemMetrics")
        return (metric(SM_XVIRTUALSCREEN), metric(SM_YVIRTUALSCREEN), metric(SM_CXVIRTUALSCREEN), metric(SM_CYVIRTUALSCREEN))

    def get_screen_dc(self):
        dc = self._fn("user32", "GetDC")(None)
        if not dc:
            raise ScreenshotError()
        return dc

    def release_screen_dc(self, dc):
        self._fn("user32", "ReleaseDC")(None, dc)

    def create_memory_dc(self, screen_dc):
        dc = self._fn("gdi32", "CreateCompatibleDC")(screen_dc)
        if not dc:
            raise ScreenshotError()
        return dc

    def create_dib(self, mem_dc, width, height):
        ct = self.ct

        class BITMAPINFOHEADER(ct.Structure):
            _fields_ = [("biSize", ct.c_uint32), ("biWidth", ct.c_int32), ("biHeight", ct.c_int32),
                        ("biPlanes", ct.c_uint16), ("biBitCount", ct.c_uint16), ("biCompression", ct.c_uint32),
                        ("biSizeImage", ct.c_uint32), ("biXPelsPerMeter", ct.c_int32), ("biYPelsPerMeter", ct.c_int32),
                        ("biClrUsed", ct.c_uint32), ("biClrImportant", ct.c_uint32)]

        class BITMAPINFO(ct.Structure):
            _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ct.c_uint32 * 1)]

        info = BITMAPINFO()
        info.bmiHeader.biSize = ct.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = width
        info.bmiHeader.biHeight = -height  # negative = top-down rows
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = BI_RGB
        bits = ct.c_void_p()
        bitmap = self._fn("gdi32", "CreateDIBSection")(mem_dc, ct.byref(info), DIB_RGB_COLORS, ct.byref(bits), None, 0)
        if not bitmap or not bits.value:
            raise ScreenshotError()
        return bitmap, bits.value

    def select(self, dc, obj):
        previous = self._fn("gdi32", "SelectObject")(dc, obj)
        if not previous:  # NULL = error for a bitmap
            raise ScreenshotError()
        return previous

    def copy_screen(self, mem_dc, width, height, screen_dc, x, y):
        if not self._fn("gdi32", "BitBlt")(mem_dc, 0, 0, width, height, screen_dc, x, y, SRCCOPY | CAPTUREBLT):
            raise ScreenshotError()

    def flush(self):
        if not self._fn("gdi32", "GdiFlush")():
            raise ScreenshotError()

    def read_pixels(self, address, size):
        return (self.ct.c_char * size).from_address(address).raw

    def delete_object(self, obj):
        self._fn("gdi32", "DeleteObject")(obj)

    def delete_dc(self, dc):
        self._fn("gdi32", "DeleteDC")(dc)


def _windows_capture():
    """The real capture: (width, height, bgra). Windows only; ctypes is imported here, not at module level."""
    if sys.platform != "win32":
        raise ScreenshotError()
    import ctypes

    return capture_screen(_GdiOps(ctypes))


# ---- the whole action ----------------------------------------------------------------------
def take_screenshot(home=None, environ=None, capture=None, clock=None):
    """Check the folder, capture, encode, save. Returns (ok, message, saved_path or None).
    Never raises an ordinary exception (Ctrl+C is passed on). The folder is checked BEFORE capturing."""
    try:
        folder = check_destination(home, environ)
        width, height, bgra = (capture or _windows_capture)()
        png = encode_png(width, height, bgra_to_rgb(bgra, width, height))
        path = save_png(folder, png, (clock or datetime.now)())
    except ScreenshotError as e:
        return False, e.message, None
    except Exception:  # noqa: BLE001  never pass raw error text on
        return False, MSG_FAILED, None
    return True, MSG_SAVED, path
