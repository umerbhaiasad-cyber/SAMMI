"""
test_sammi_shortcut.py -- Dexter plan Phase A (2026-11-27): SAMMI's shortcut, icon and taskbar identity.
Run: python test_sammi_shortcut.py
Safe: no shortcut is really written (the Windows shell is a fake with temp folders), no Windows API is called (the
identity setter is a fake), nothing is drawn (the icon renderer is a fake, except reading the committed gui\\sammi.ico).
"""

import ast
import sys
import tempfile
from pathlib import Path

import sammi_shortcut as sc
import sammi_startup

HERE = Path(__file__).resolve().parent
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


class FakeShell:
    """Start Menu and Desktop are temp folders; a shortcut is a dict in memory, keyed by its path."""

    def __init__(self, root):
        self.dirs = {"start_menu": Path(root) / "Programs", "desktop": Path(root) / "Desktop"}
        self.links = {}
        self.writes, self.removes = [], []
        self.fail = None

    def folder(self, place):
        if self.fail == "folder":
            raise OSError("no folder")
        return self.dirs[place]

    def write(self, path, spec):
        if self.fail == "write":
            raise OSError("denied")
        self.writes.append(Path(path))
        self.links[Path(path)] = dict(spec)

    def read(self, path):
        if self.fail == "read":
            raise OSError("denied")
        found = self.links.get(Path(path))
        return dict(found) if found is not None else None

    def remove(self, path):
        self.removes.append(Path(path))
        del self.links[Path(path)]


tmp = tempfile.TemporaryDirectory()
ICON = Path(tmp.name) / "icon.ico"
ICON.write_bytes(b"x")
SPEC = sc.link_spec(executable=r"C:\Py\python.exe", script=r"C:\SAMMI\sammi_gui.py")
SPEC["icon"] = str(ICON)

# ---------------------------------------------------------------------------------------------------- A. what the shortcut holds
print("== A. the shortcut's contents")
real = sc.link_spec()
check("identity is exactly SAMMI.Desktop", sc.APP_ID == "SAMMI.Desktop" and real["app_id"] == "SAMMI.Desktop")
check("target is the windowless Python (no console window)", real["target"] == str(sammi_startup.windowless_python()))
check("arguments: only the quoted sammi_gui.py path (no --startup: a click shows the window)",
      real["arguments"] == f'"{HERE / "sammi_gui.py"}"' and "--startup" not in real["arguments"], real["arguments"])
check("starts in SAMMI's folder", real["workdir"] == str(HERE))
check("icon is gui\\sammi.ico in SAMMI's folder", real["icon"] == str(HERE / "gui" / "sammi.ico"))
check("file name is SAMMI.lnk (Windows search finds 'SAMMI')", sc.LINK_NAME == "SAMMI.lnk")
check("pythonw is chosen next to python.exe when it exists",
      sc.link_spec(executable=sys.executable)["target"] == str(sammi_startup.windowless_python(sys.executable)))

# ---------------------------------------------------------------------------------------------------- B. create / status / remove
print("\n== B. create, status, remove")
sh = FakeShell(tmp.name)
check("status before: both places not there", sc.status(sh, SPEC) == {"start_menu": sc.OFF, "desktop": sc.OFF})
written = sc.create(sh, SPEC)
check("create writes exactly two files: Start Menu\\Programs\\SAMMI.lnk and Desktop\\SAMMI.lnk",
      sorted(map(str, written)) == sorted([str(sh.dirs["start_menu"] / "SAMMI.lnk"), str(sh.dirs["desktop"] / "SAMMI.lnk")])
      and len(sh.writes) == 2, written)
check("every written shortcut carries the full spec (identity included)", all(sh.links[p] == SPEC for p in written))
check("status after: both present", sc.status(sh, SPEC) == {"start_menu": sc.ON, "desktop": sc.ON})
case = dict(SPEC, target=SPEC["target"].upper())
sh.links[written[0]] = case
check("status ignores letter case in paths (Windows paths)", sc.status(sh, SPEC)["start_menu"] == sc.ON)
sh.links[written[0]] = dict(SPEC, app_id="Other.App")
check("a SAMMI.lnk with another identity is 'other'", sc.status(sh, SPEC)["start_menu"] == sc.OTHER)
sh.links[written[0]] = dict(SPEC, target=r"D:\old\pythonw.exe")
check("a SAMMI.lnk pointing to a moved folder is 'other'", sc.status(sh, SPEC)["start_menu"] == sc.OTHER)
sh.links[written[0]] = dict(SPEC, arguments='"C:\\SAMMI\\sammi_gui.py" --startup')
check("different arguments are 'other'", sc.status(sh, SPEC)["start_menu"] == sc.OTHER)
sc.create(sh, SPEC)
check("create again repairs it", sc.status(sh, SPEC) == {"start_menu": sc.ON, "desktop": sc.ON})
foreign = dict(SPEC, app_id="Someone.Else")
sh.links[written[1]] = foreign
removed = sc.remove(sh)
check("remove deletes only SAMMI's own shortcut", removed == [written[0]] and sh.removes == [written[0]], removed)
check("a foreign SAMMI.lnk (other identity) is left alone", sh.links.get(written[1]) == foreign)
check("remove with nothing of SAMMI's deletes nothing", sc.remove(sh) == [] and len(sh.removes) == 1)

sh2 = FakeShell(tmp.name)
try:
    sc.create(sh2, dict(SPEC, icon=str(Path(tmp.name) / "missing.ico")))
    ok = False
except sc.ShortcutError as e:
    ok = "icon" in str(e)
check("create refuses without the icon file and writes nothing", ok and sh2.writes == [])
for mode, call in (("write", lambda s: sc.create(s, SPEC)), ("read", lambda s: sc.status(s, SPEC)),
                   ("folder", lambda s: sc.status(s, SPEC)), ("read", lambda s: sc.remove(s))):
    s3 = FakeShell(tmp.name)
    s3.fail = mode
    try:
        call(s3)
        msg = None
    except sc.ShortcutError as e:
        msg = str(e)
    check(f"a Windows '{mode}' failure becomes a fixed message without paths ({mode})",
          msg is not None and tmp.name not in msg and "\\" not in msg, msg)

# ---------------------------------------------------------------------------------------------------- C. the identity setter
print("\n== C. the taskbar identity")
seen = []
check("set_process_app_id passes exactly SAMMI.Desktop and reports success",
      sc.set_process_app_id(lambda v: seen.append(v.value) or 0) is True and seen == ["SAMMI.Desktop"])
check("a failing Windows call reports False (never raises)", sc.set_process_app_id(lambda v: 0x80004005) is False)


def boom(_v):
    raise OSError("no shell32")


check("an exception is swallowed (only the taskbar icon would differ)", sc.set_process_app_id(boom) is False)

# ---------------------------------------------------------------------------------------------------- D. the icon file
print("\n== D. the icon file")
PNG = b"\x89PNG\r\n\x1a\n"
fake = {s: PNG + bytes([s % 256]) * s for s in (16, 32, 256)}
raw = sc.ico_bytes(fake)
parsed = sc.parse_ico(raw)
check("ico_bytes / parse_ico round trip (256 stored as 0 and read back as 256)",
      [(w, h, d) for w, h, d in parsed] == [(s, s, fake[s]) for s in (16, 32, 256)] and raw[6 + 32] == 0)
for bad in (b"\x00\x00\x02\x00\x01\x00" + b"\x00" * 16, b"\x00\x00\x01\x00\x00\x00"):
    try:
        sc.parse_ico(bad)
        ok = False
    except Exception:  # noqa: BLE001  ValueError or struct.error: either way, not accepted
        ok = True
    check("parse_ico refuses a non-icon", ok)
out_ico = Path(tmp.name) / "built.ico"
n = sc.build_icon(out_ico, render=lambda s: PNG + b"s" * s)
check("build_icon writes every size", n == out_ico.stat().st_size
      and [w for w, _h, _d in sc.parse_ico(out_ico.read_bytes())] == list(sc.ICON_SIZES))
committed = HERE / "gui" / "sammi.ico"
check("gui\\sammi.ico exists", committed.is_file())
images = sc.parse_ico(committed.read_bytes()) if committed.is_file() else []
check("gui\\sammi.ico holds all sizes 16..256, each a real PNG",
      [w for w, _h, _d in images] == list(sc.ICON_SIZES) and all(d.startswith(PNG) for _w, _h, d in images),
      [(w, len(d)) for w, _h, d in images])

# ---------------------------------------------------------------------------------------------------- E. command line
print("\n== E. command line")
lines = []
sh4 = FakeShell(tmp.name)
check("unknown word -> exit 2, nothing written", sc.main(["sideways"], out=lines.append, shell=sh4) == 2 and sh4.writes == [])
check("extra words -> exit 2", sc.main(["create", "now"], out=lines.append, shell=sh4) == 2 and sh4.writes == [])
lines.clear()
check("status writes nothing", sc.main(["status"], out=lines.append, shell=sh4) == 0 and sh4.writes == [] and len(lines) == 2, lines)
sh5 = FakeShell(tmp.name)
sh5.fail = "write"
lines.clear()
check("a failure prints the fixed message, exit 1", sc.main(["create"], out=lines.append, shell=sh5) == 1
      and lines and lines[-1].startswith("SAMMI: "), lines)

# ---------------------------------------------------------------------------------------------------- F. static rules
print("\n== F. static rules")
src = (HERE / "sammi_shortcut.py").read_text(encoding="utf-8")
tree = ast.parse(src)
imports = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | \
          {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
check("sammi_shortcut.py: no network, cloud, audio or registry module",
      not (imports & {"socket", "urllib", "http", "requests", "google", "brain", "sounddevice", "winreg", "subprocess",
                      "smtplib", "ssl", "edge_tts"}), imports)
check("sammi_shortcut.py: no web address", "http://" not in src and "https://" not in src)
writes = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
          and n.func.attr in ("Save", "write_bytes", "remove", "unlink", "rmtree", "rename", "replace")]
check("only these writing calls exist: the shortcut Save, the icon write, the guarded remove and the shell's delete",
      sorted(w.func.attr for w in writes) == ["Save", "remove", "remove", "write_bytes"], [w.func.attr for w in writes])
remove_fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "remove")
check("remove() deletes only after checking the shortcut's identity",
      "found.get(\"app_id\") == APP_ID" in ast.get_source_segment(src, remove_fn))
gui_src = (HERE / "sammi_gui.py").read_text(encoding="utf-8")
i_id, i_app = gui_src.find("sammi_shortcut.set_process_app_id()"), gui_src.find("app = QApplication(")
check("sammi_gui.py sets the identity before the application / any window is created", 0 < i_id < i_app, (i_id, i_app))
check("sammi_gui.py never writes shortcuts by itself (only the identity)",
      "sammi_shortcut.create" not in gui_src and "sammi_shortcut.remove" not in gui_src)
check("the shortcut and the startup entry start the same program (sammi_gui.py)",
      sc.GUI_SCRIPT == sammi_startup.GUI_SCRIPT)

tmp.cleanup()
print(f"\n{passed} passed, {failed} failed")
print("ALL TESTS PASSED" if failed == 0 else "SOME TESTS FAILED")
sys.exit(0 if failed == 0 else 1)
