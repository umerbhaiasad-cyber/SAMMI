"""
sammi_shortcut.py -- Dexter plan Phase A (2026-11-27): SAMMI's own shortcut, icon and taskbar identity.

Why: the desktop app runs as python.exe, so without an identity of its own Windows groups the SAMMI window under
"Python" with the Python icon, and "Pin to taskbar" would pin plain Python (useless). This module gives SAMMI ONE
Windows app identity (AppUserModelID "SAMMI.Desktop"), used by both:
  * the running desktop app: set_process_app_id(), called by sammi_gui.py before any window exists;
  * the shortcut SAMMI.lnk (Start Menu + Desktop): pythonw.exe "<this folder>\\sammi_gui.py", icon gui\\sammi.ico.
So the window shows SAMMI's own icon and name on the taskbar, a pin keeps working after restarts, and a click on the
pin starts SAMMI (or brings the running one to the front: the app is single-instance).

Windows 11 does not let programs pin themselves to the taskbar (Microsoft blocks it): the pin is one right-click on
the Start Menu entry > "Pin to taskbar", done once.

Only these two files are ever written, for the current Windows user only (no administrator rights):
    <Start Menu>\\Programs\\SAMMI.lnk      <Desktop>\\SAMMI.lnk
"remove" deletes only a SAMMI.lnk that carries SAMMI's identity; any other file is left alone.

    python sammi_shortcut.py status | create | remove | icon
"""

import ctypes
import os
import struct
import sys
from pathlib import Path

import sammi_startup

APP_ID = "SAMMI.Desktop"
LINK_NAME = "SAMMI.lnk"
APP_DIR = Path(__file__).resolve().parent
GUI_SCRIPT = APP_DIR / "sammi_gui.py"
ICON_FILE = APP_DIR / "gui" / "sammi.ico"
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ICON_COLOR = (59, 227, 255)  # the orb's "listening" colour (sammi_gui.TRAY_COLORS)
DESCRIPTION = "SAMMI voice assistant"
PLACES = ("start_menu", "desktop")

ON, OFF, OTHER = "on", "off", "other"  # OTHER: a SAMMI.lnk exists but points somewhere else (e.g. a moved folder)


class ShortcutError(Exception):
    """A shortcut could not be read or written. The message is fixed text (no paths, no system details)."""


# ---------------------------------------------------------------------------------------------- the identity
def set_process_app_id(setter=None):
    """Give this process SAMMI's taskbar identity. Must run before the first window is created. Never raises."""
    try:
        if setter is None:
            setter = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        return setter(ctypes.c_wchar_p(APP_ID)) == 0  # S_OK
    except Exception:  # noqa: BLE001  a missing identity only changes the taskbar icon, never SAMMI itself
        return False


def link_spec(executable=None, script=None):
    """Everything stored in SAMMI.lnk. No --startup: a click shows the window at once."""
    return {
        "target": str(sammi_startup.windowless_python(executable)),
        "arguments": f'"{Path(script or GUI_SCRIPT)}"',
        "workdir": str(APP_DIR),
        "icon": str(ICON_FILE),
        "app_id": APP_ID,
        "description": DESCRIPTION,
    }


def _same(a, b):
    return os.path.normcase(str(a or "")) == os.path.normcase(str(b or ""))


def matches(found, spec):
    """True when a shortcut read back from disk is exactly SAMMI's (target, arguments, icon, identity)."""
    return bool(found) and all(_same(found.get(k), spec[k]) for k in ("target", "arguments", "icon")) \
        and found.get("app_id") == spec["app_id"]


# ---------------------------------------------------------------------------------------------- Windows shell
class _Shell:
    """The Windows calls this module needs (pywin32 COM). Replaced by a fake in tests."""

    def __init__(self):
        import pythoncom
        from win32com.propsys import propsys, pscon
        from win32com.shell import shell

        self._pc, self._ps, self._pscon, self._sh = pythoncom, propsys, pscon, shell

    def folder(self, place):
        fid = {"start_menu": self._sh.FOLDERID_Programs, "desktop": self._sh.FOLDERID_Desktop}[place]
        return Path(self._sh.SHGetKnownFolderPath(fid))

    def _new_link(self):
        return self._pc.CoCreateInstance(self._sh.CLSID_ShellLink, None, self._pc.CLSCTX_INPROC_SERVER,
                                         self._sh.IID_IShellLink)

    def write(self, path, spec):
        link = self._new_link()
        link.SetPath(spec["target"])
        link.SetArguments(spec["arguments"])
        link.SetWorkingDirectory(spec["workdir"])
        link.SetIconLocation(spec["icon"], 0)
        link.SetDescription(spec["description"])
        store = link.QueryInterface(self._ps.IID_IPropertyStore)
        store.SetValue(self._pscon.PKEY_AppUserModel_ID, self._ps.PROPVARIANTType(spec["app_id"], self._pc.VT_LPWSTR))
        store.Commit()
        link.QueryInterface(self._pc.IID_IPersistFile).Save(str(path), 0)

    def read(self, path):
        if not Path(path).is_file():
            return None
        link = self._new_link()
        link.QueryInterface(self._pc.IID_IPersistFile).Load(str(path), 0)
        store = link.QueryInterface(self._ps.IID_IPropertyStore)
        app_id = store.GetValue(self._pscon.PKEY_AppUserModel_ID).GetValue()
        return {"target": link.GetPath(self._sh.SLGP_RAWPATH)[0], "arguments": link.GetArguments(),
                "workdir": link.GetWorkingDirectory(), "icon": link.GetIconLocation()[0], "app_id": app_id or ""}

    def remove(self, path):
        os.remove(path)


def _make_shell():
    if sys.platform != "win32":
        raise ShortcutError("SAMMI shortcuts need Windows.")
    try:
        return _Shell()
    except ImportError as e:
        raise ShortcutError("SAMMI shortcuts need pywin32 (pip install pywin32).") from e


def link_paths(shell=None):
    shell = shell or _make_shell()
    try:
        return {place: Path(shell.folder(place)) / LINK_NAME for place in PLACES}
    except OSError as e:
        raise ShortcutError("Windows did not tell SAMMI where the Start Menu and Desktop are.") from e


def status(shell=None, spec=None):
    """{place: ON | OFF | OTHER}."""
    shell = shell or _make_shell()
    spec = spec or link_spec()
    out = {}
    for place, path in link_paths(shell).items():
        try:
            found = shell.read(path)
        except Exception as e:  # noqa: BLE001  pywin32 raises pywintypes.com_error (not an OSError)
            raise ShortcutError("Windows did not let SAMMI read its shortcut.") from e
        out[place] = OFF if found is None else (ON if matches(found, spec) else OTHER)
    return out


def create(shell=None, spec=None, icon_file=None):
    """Write SAMMI.lnk in the Start Menu and on the Desktop. Returns the paths written."""
    shell = shell or _make_shell()
    spec = spec or link_spec()
    if not Path(icon_file or spec["icon"]).is_file():
        raise ShortcutError("SAMMI's icon file is missing (run: python sammi_shortcut.py icon).")
    written = []
    for path in link_paths(shell).values():
        try:
            shell.write(path, spec)
        except Exception as e:  # noqa: BLE001
            raise ShortcutError("Windows did not let SAMMI save its shortcut.") from e
        written.append(path)
    return written


def remove(shell=None):
    """Delete only SAMMI.lnk files that carry SAMMI's identity. Returns the paths removed."""
    shell = shell or _make_shell()
    removed = []
    for path in link_paths(shell).values():
        try:
            found = shell.read(path)
            if found is not None and found.get("app_id") == APP_ID:
                shell.remove(path)
                removed.append(path)
        except Exception as e:  # noqa: BLE001
            raise ShortcutError("Windows did not let SAMMI remove its shortcut.") from e
    return removed


# ---------------------------------------------------------------------------------------------- the icon file
def ico_bytes(pngs):
    """A Windows .ico holding one PNG image per size ({size: png bytes}), smallest first."""
    sizes = sorted(pngs)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = len(header) + 16 * len(sizes)
    entries, data = b"", b""
    for size in sizes:
        png = pngs[size]
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return header + entries + data


def parse_ico(raw):
    """[(width, height, png bytes)] from .ico bytes; raises ValueError for anything that is not an icon."""
    reserved, kind, count = struct.unpack_from("<HHH", raw, 0)
    if reserved != 0 or kind != 1 or count == 0:
        raise ValueError("not an icon")
    out = []
    for i in range(count):
        w, h, _c, _r, _planes, _bits, size, offset = struct.unpack_from("<BBBBHHII", raw, 6 + 16 * i)
        if offset + size > len(raw):
            raise ValueError("icon image outside the file")
        out.append((w or 256, h or 256, raw[offset:offset + size]))
    return out


def render_png(size, color=ICON_COLOR):
    """SAMMI's orb (the same look as the tray icon), drawn locally with Qt. Small sizes get a bigger orb body."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QRadialGradient

    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841  Qt painting needs an app
    r, g, b = color
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    half = size / 2
    glow = QRadialGradient(half, half, half)
    glow.setColorAt(0.55, QColor(r, g, b, 130))
    glow.setColorAt(1.0, QColor(r, g, b, 0))
    p.setBrush(glow)
    p.drawEllipse(0, 0, size, size)
    inset = size * (0.06 if size <= 24 else 0.14)
    d = size - 2 * inset
    body = QRadialGradient(inset + d * 0.32, inset + d * 0.27, d * 0.68)
    body.setColorAt(0.0, QColor(255, 255, 255))
    body.setColorAt(0.32, QColor(r, g, b))
    body.setColorAt(0.85, QColor(26, 42, 106))
    p.setBrush(body)
    p.drawEllipse(int(round(inset)), int(round(inset)), int(round(d)), int(round(d)))
    p.end()
    buf = QByteArray()
    dev = QBuffer(buf)
    dev.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(dev, "PNG")
    dev.close()
    return bytes(buf)


def build_icon(path=None, render=render_png):
    data = ico_bytes({s: render(s) for s in ICON_SIZES})
    Path(path or ICON_FILE).write_bytes(data)
    return len(data)


# ---------------------------------------------------------------------------------------------- command line
STATUS_TEXT = {ON: "present", OFF: "not there", OTHER: "present but points somewhere else (run create again)"}
PLACE_TEXT = {"start_menu": "Start Menu", "desktop": "Desktop"}


def main(argv=None, out=print, shell=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    sub = argv[0].lower() if argv else "status"
    if sub not in {"status", "create", "remove", "icon"} or len(argv) > 1:
        out("Use: python sammi_shortcut.py status | create | remove | icon")
        return 2
    try:
        if sub == "icon":
            out(f"Icon written ({build_icon()} bytes, sizes {', '.join(map(str, ICON_SIZES))}).")
            return 0
        if sub == "create":
            for path in create(shell):
                out(f"Written: {path}")
        elif sub == "remove":
            removed = remove(shell)
            out("Removed: " + (", ".join(map(str, removed)) if removed else "nothing (no SAMMI shortcut found)"))
        for place, state in status(shell).items():
            out(f"{PLACE_TEXT[place]} shortcut: {STATUS_TEXT[state]}")
        return 0
    except ShortcutError as e:
        out(f"SAMMI: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
