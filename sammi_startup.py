"""
sammi_startup.py -- SAMMI Milestone 11 (2026-11-25): start SAMMI at Windows sign-in (D11-4).

Mechanism: ONE value in the current user's Run key (HKCU, no administrator rights, nothing machine-wide):
    HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run   value "SAMMI"
    data: "<pythonw.exe>" "<this folder>\\sammi_gui.py" --startup
At sign-in Windows starts the desktop app hidden in the tray; it waits STARTUP_DELAY_SECONDS (about 20 s, so audio
devices and the network are ready) before the runtime starts listening.

Reversible: switching it off deletes exactly that one value; nothing else is ever written or removed. It is changed
only after an exact typed YES -- in the terminal:
    python sammi_gui.py --startup-setup on | off | status
or in the desktop app (Settings > Start with Windows, which opens the typed-YES card).
"""

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "SAMMI"
STARTUP_ARG = "--startup"
STARTUP_DELAY_SECONDS = 20
APP_DIR = Path(__file__).resolve().parent
GUI_SCRIPT = APP_DIR / "sammi_gui.py"
EXACT_YES = "YES"

ON, OFF, OTHER = "on", "off", "other"  # OTHER: a "SAMMI" value exists but points somewhere else (e.g. a moved folder)


class StartupError(Exception):
    """The Run key could not be read or written. The message is fixed text (no paths, no system details)."""


class _WinReg:
    """The three registry calls this module needs, on HKEY_CURRENT_USER only. Replaced by a fake in tests."""

    def __init__(self):
        import winreg

        self._w = winreg

    def get(self, name):
        w = self._w
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, RUN_KEY, 0, w.KEY_QUERY_VALUE) as key:
                value, kind = w.QueryValueEx(key, name)
        except FileNotFoundError:
            return None
        return value if kind in (w.REG_SZ, w.REG_EXPAND_SZ) else ""

    def set(self, name, value):
        w = self._w
        with w.CreateKeyEx(w.HKEY_CURRENT_USER, RUN_KEY, 0, w.KEY_SET_VALUE) as key:
            w.SetValueEx(key, name, 0, w.REG_SZ, value)

    def delete(self, name):
        w = self._w
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, RUN_KEY, 0, w.KEY_SET_VALUE) as key:
                w.DeleteValue(key, name)
        except FileNotFoundError:
            return False
        return True


def windowless_python(executable=None):
    """pythonw.exe next to the running interpreter (no console window at sign-in). Falls back to the interpreter."""
    exe = Path(executable or sys.executable)
    if exe.name.lower() == "pythonw.exe":
        return exe
    candidate = exe.with_name("pythonw.exe")
    return candidate if candidate.exists() else exe


def command_line(executable=None, script=None):
    """The exact text stored in the Run value."""
    return f'"{windowless_python(executable)}" "{Path(script or GUI_SCRIPT)}" {STARTUP_ARG}'


def status(reg=None, expected=None):
    """(ON | OFF | OTHER, current value or None)."""
    reg = reg or _make_reg()
    try:
        value = reg.get(VALUE_NAME)
    except OSError as e:
        raise StartupError("Windows did not let SAMMI read its startup setting.") from e
    if value is None:
        return OFF, None
    return (ON if value == (expected or command_line()) else OTHER), value


def enable(reg=None, value=None):
    reg = reg or _make_reg()
    try:
        reg.set(VALUE_NAME, value or command_line())
    except OSError as e:
        raise StartupError("Windows did not let SAMMI save its startup setting.") from e
    return True


def disable(reg=None):
    reg = reg or _make_reg()
    try:
        return reg.delete(VALUE_NAME)
    except OSError as e:
        raise StartupError("Windows did not let SAMMI remove its startup setting.") from e


def _make_reg():
    if sys.platform != "win32":
        raise StartupError("Starting with Windows needs Windows.")
    return _WinReg()


STATUS_TEXT = {
    ON: "SAMMI starts by itself when you sign in to Windows (hidden in the tray, listening after about 20 s).",
    OFF: "SAMMI does not start by itself when you sign in.",
    OTHER: "A 'SAMMI' startup entry exists but points to a different place. Switch it off and on again to fix it.",
}


def setup_cli(argv, ask=input, out=print, reg=None):
    """python sammi_gui.py --startup-setup on|off|status. Returns an exit code. A change needs an exact typed YES."""
    sub = (argv[0].lower() if argv else "status")
    if sub not in {"on", "off", "status"} or len(argv) > 1:
        out("Use: python sammi_gui.py --startup-setup on | off | status")
        return 2
    try:
        current, _value = status(reg)
        if sub == "status":
            out(STATUS_TEXT[current])
            return 0
        if sub == "on":
            out("This adds ONE entry for your Windows account only (no administrator rights):")
            out(f"  HKEY_CURRENT_USER\\{RUN_KEY}  value '{VALUE_NAME}' =")
            out(f"  {command_line()}")
            out("At sign-in SAMMI then starts hidden in the tray and starts listening for 'Hey SAMMI' after about 20 s.")
            question = "Type YES to switch it on: "
        else:
            if current == OFF:
                out(STATUS_TEXT[OFF])
                return 0
            out(f"This removes the '{VALUE_NAME}' entry from HKEY_CURRENT_USER\\{RUN_KEY} (nothing else changes).")
            question = "Type YES to switch it off: "
        try:
            answer = ask(question)
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer != EXACT_YES:
            out("Nothing was changed.")
            return 1
        if sub == "on":
            enable(reg)
        else:
            disable(reg)
        out(STATUS_TEXT[status(reg)[0]])
        return 0
    except StartupError as e:
        out(f"SAMMI: {e}")
        return 1
