"""
test_laptop_control.py -- tests for laptop_control.py (Milestone 5.1, read-only volume).

Run:  python test_laptop_control.py
No audio device, no Windows audio API, no COM call and no network: readers and COM operations are fakes.
The real Windows read (Phase D1) is a separate, separately approved step.
"""

import sys

CTYPES_LOADED_BEFORE = "ctypes" in sys.modules  # recorded before laptop_control is imported

import ast  # noqa: E402
import math  # noqa: E402
import uuid  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

import laptop_control as lc  # noqa: E402

CTYPES_LOADED_BY_IMPORT = (not CTYPES_LOADED_BEFORE) and "ctypes" in sys.modules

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


# Windows SDK vtable order after IUnknown (Microsoft windows-rs bindings, generated from SDK metadata).
SDK_ENDPOINT_VOLUME = [
    "RegisterControlChangeNotify", "UnregisterControlChangeNotify", "GetChannelCount",
    "SetMasterVolumeLevel", "SetMasterVolumeLevelScalar", "GetMasterVolumeLevel", "GetMasterVolumeLevelScalar",
    "SetChannelVolumeLevel", "SetChannelVolumeLevelScalar", "GetChannelVolumeLevel", "GetChannelVolumeLevelScalar",
    "SetMute", "GetMute", "GetVolumeStepInfo", "VolumeStepUp", "VolumeStepDown", "QueryHardwareSupport", "GetVolumeRange",
]
SDK_ENUMERATOR = ["EnumAudioEndpoints", "GetDefaultAudioEndpoint", "GetDevice",
                  "RegisterEndpointNotificationCallback", "UnregisterEndpointNotificationCallback"]
SDK_DEVICE = ["Activate", "OpenPropertyStore", "GetId", "GetState"]
IUNKNOWN = ["QueryInterface", "AddRef", "Release"]
FULL = {
    "IAudioEndpointVolume": IUNKNOWN + SDK_ENDPOINT_VOLUME,
    "IMMDeviceEnumerator": IUNKNOWN + SDK_ENUMERATOR,
    "IMMDevice": IUNKNOWN + SDK_DEVICE,
}
EXPECTED_ALLOWED_NAMES = {
    "IAudioEndpointVolume": {"Release", "GetMasterVolumeLevelScalar", "GetMute"},
    "IMMDeviceEnumerator": {"Release", "GetDefaultAudioEndpoint"},
    "IMMDevice": {"Release", "Activate"},
}


def test_lazy_import_and_source():
    section("A. lazy COM import and module contents")
    if CTYPES_LOADED_BEFORE:
        skip("importing laptop_control does not load ctypes", "ctypes was already loaded before the import")
    else:
        check("importing laptop_control does not load ctypes", not CTYPES_LOADED_BY_IMPORT)
    check("importing laptop_control does not load comtypes", "comtypes" not in sys.modules)
    tree = ast.parse(Path(lc.__file__).read_text(encoding="utf-8"))
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add((node.module or "").split(".")[0])
    check("module-level imports are only math, sys, types", top_imports == {"math", "sys", "types"}, str(top_imports))
    all_imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            all_imports |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            all_imports.add((node.module or "").split(".")[0])
    check("no comtypes / pycaw / win32 / subprocess / os / winreg / webbrowser / socket import anywhere",
          not all_imports & {"comtypes", "pycaw", "win32api", "win32com", "pythoncom", "subprocess", "os", "winreg", "webbrowser", "socket"},
          str(all_imports))
    inner = {}
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for node in ast.walk(fn):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        inner.setdefault(a.name, set()).add(fn.name)
    check("ctypes is imported only inside _windows_reader()", inner.get("ctypes") == {"_windows_reader"}, str(inner))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} \
        | {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    setter_words = [w for w in names if w.startswith(("Set", "set_")) or "VolumeStep" in w or "SetMute" in w]
    check("no identifier names a setter or volume step (secondary check; the real guard is section E)",
          setter_words == [], str(setter_words))


def test_triggers():
    section("B. triggers")
    for text in ["/volume", "volume status", "what's the volume?", "whats the volume", "what's the volume",
                 "  /VOLUME  ", "Volume Status", "What\u2019s the volume?", "WHATS THE VOLUME?", "volume   status.",
                 "what's the volume!", "whats the volume?"]:
        check(f"matches {text!r}", lc.is_volume_query(text))
    for text in ["volume up", "volume down", "set volume 50", "mute", "unmute", "volume", "status",
                 "what's the volume of a sphere?", "volume status please", "/volume 50", "/volumes", "/voice",
                 "volume badha do", "awaaz kam karo", "", "   ", None, 42, "what is the volume"]:
        check(f"does not match {text!r}", not lc.is_volume_query(text))
    for text in ["/volume 50", "/volume up", "/VOLUME mute", "/volume set 10"]:
        check(f"'/volume <args>' is recognised for the local read-only answer: {text!r}", lc.is_volume_command_with_args(text))
    for text in ["/volume", "/volume?", "volume status", "/voice 2", "/volumes 5", None]:
        check(f"not '/volume <args>': {text!r}", not lc.is_volume_command_with_args(text))
    check("the trigger set is exactly the four approved phrases",
          lc.VOLUME_TRIGGERS == {"/volume", "volume status", "what's the volume", "whats the volume"})


def test_values_and_messages():
    section("C. values and messages")
    for scalar, want in [(0.0, 0), (1.0, 100), (0.37, 37), (0.374, 37), (0.376, 38), (0.004, 0), (0.006, 1),
                         (0.999, 100), (0, 0), (1, 100), (0.5, 50), (-0.0000001, 0), (1.0000001, 100)]:
        check(f"to_percent({scalar}) == {want}", lc.to_percent(scalar) == want, str(lc.to_percent(scalar)))
    for bad in [float("nan"), float("inf"), -float("inf"), -0.1, 1.5, "50", None, True, False, [0.5], 2]:
        check(f"to_percent({bad!r}) is refused", raises(lc.VolumeReadError, lc.to_percent, bad))
    for value, want in [(0, False), (1, True), (-1, True), (True, True), (False, False)]:
        check(f"to_muted({value!r}) == {want}", lc.to_muted(value) is want)
    for bad in [None, "yes", 0.0, [1]]:
        check(f"to_muted({bad!r}) is refused", raises(lc.VolumeReadError, lc.to_muted, bad))
    check("message when not muted", lc.format_volume_message(45, False) == "Volume is at 45%, not muted.")
    check("message when muted", lc.format_volume_message(45, True) == "Volume is at 45%, and the sound is muted.")
    check("VolumeReadError always carries the fixed text", str(lc.VolumeReadError(-5)) == lc.MSG_FAILED and lc.VolumeReadError(-5).code == -5)


def test_read_with_fake_readers():
    section("D. read_volume / volume_status with fake readers")
    check("normal", lc.volume_status(lambda: (0.37, 0)) == (True, "Volume is at 37%, not muted."))
    check("muted", lc.volume_status(lambda: (0.8, 1)) == (True, "Volume is at 80%, and the sound is muted."))
    check("silent and muted", lc.volume_status(lambda: (0.0, True)) == (True, "Volume is at 0%, and the sound is muted."))
    check("full", lc.volume_status(lambda: (1.0, False)) == (True, "Volume is at 100%, not muted."))
    check("read_volume returns (percent, muted)", lc.read_volume(lambda: (0.25, 0)) == (25, False))
    for label, reader in [
        ("NaN level", lambda: (math.nan, 0)), ("level above 1", lambda: (1.2, 0)), ("level below 0", lambda: (-0.2, 0)),
        ("text level", lambda: ("37", 0)), ("None mute", lambda: (0.3, None)), ("one value", lambda: (0.3,)),
        ("three values", lambda: (0.3, 0, 1)), ("not a tuple", lambda: [0.3, 0]), ("None", lambda: None),
    ]:
        check(f"invalid reader result ({label}) -> fixed failure", lc.volume_status(reader) == (False, lc.MSG_FAILED))

    def secret_error():
        raise RuntimeError(r"HRESULT 0x80070490 at C:\Users\Umer\secret.txt token=abc")
    ok, msg = lc.volume_status(secret_error)
    check("reader exception -> fixed failure message", (ok, msg) == (False, lc.MSG_FAILED))
    check("no exception text leaks into the message", "secret" not in msg and "0x8007" not in msg and "Umer" not in msg)
    check("read_volume turns any reader exception into VolumeReadError", raises(lc.VolumeReadError, lc.read_volume, secret_error))

    def hresult_error():
        raise lc.VolumeReadError(-2147023728)
    check("VolumeReadError from the reader -> fixed failure", lc.volume_status(hresult_error) == (False, lc.MSG_FAILED))

    def interrupted():
        raise KeyboardInterrupt
    check("Ctrl+C is not swallowed (main.py decides)", raises(KeyboardInterrupt, lc.volume_status, interrupted))
    used = []

    def fake_windows_reader():
        used.append("windows")
        return (0.5, 0)
    with mock.patch.object(lc, "_windows_reader", fake_windows_reader):
        status = lc.volume_status()
        level = lc.read_volume()
    check("with no reader given, read_volume and volume_status really call _windows_reader",
          used == ["windows", "windows"] and status == (True, "Volume is at 50%, not muted.") and level == (50, False), str(used))


class TrapCtypes:
    """Any use of this 'ctypes' module is recorded and refused."""

    def __init__(self):
        self.touched = []

    def __getattr__(self, name):
        self.touched.append(name)
        raise AssertionError(f"ctypes.{name} used")


def test_read_only_door():
    section("E. the read-only door: only listed vtable positions can ever be called")
    for iface, names in FULL.items():
        allowed = {i for i, n in enumerate(names) if n in EXPECTED_ALLOWED_NAMES[iface]}
        check(f"{iface}: READ_ONLY_SLOTS equals the SDK positions of {sorted(EXPECTED_ALLOWED_NAMES[iface])}",
              set(lc.READ_ONLY_SLOTS[iface]) == allowed, f"{sorted(lc.READ_ONLY_SLOTS[iface])} vs {sorted(allowed)}")
        for slot, name in enumerate(names):
            if slot in allowed:
                check(f"{iface}[{slot}] {name} allowed", not raises(lc.ReadOnlyViolation, lc.check_slot, iface, slot))
            else:
                check(f"{iface}[{slot}] {name} refused", raises(lc.ReadOnlyViolation, lc.check_slot, iface, slot))
        for slot in (len(names), 99, -1):
            check(f"{iface}: position {slot} (past the end / negative) refused", raises(lc.ReadOnlyViolation, lc.check_slot, iface, slot))
    setters = [(i, n) for i, n in enumerate(FULL["IAudioEndpointVolume"]) if n.startswith("Set") or n.startswith("VolumeStep")]
    check("every setter / volume-step position of IAudioEndpointVolume is refused (5 Set + 2 VolumeStep)",
          len(setters) == 7 and all(raises(lc.ReadOnlyViolation, lc.check_slot, "IAudioEndpointVolume", i) for i, _ in setters),
          str(setters))
    for iface, slot in [("IUnknown", 2), ("ISimpleAudioVolume", 9), ("", 9), (None, 9)]:
        check(f"unknown interface {iface!r} refused", raises(lc.ReadOnlyViolation, lc.check_slot, iface, slot))
    for slot in ["9", 9.0, True, None]:
        check(f"non-integer position {slot!r} refused", raises(lc.ReadOnlyViolation, lc.check_slot, "IAudioEndpointVolume", slot))
    def change_slots():
        lc.READ_ONLY_SLOTS["IAudioEndpointVolume"] = frozenset({14})  # 14 = SetMute

    check("READ_ONLY_SLOTS cannot be changed at run time", raises(TypeError, change_slots))
    check("...and it still refuses SetMute afterwards", raises(lc.ReadOnlyViolation, lc.check_slot, "IAudioEndpointVolume", 14))
    check("its position sets cannot be changed at run time", all(isinstance(v, frozenset) for v in lc.READ_ONLY_SLOTS.values()))

    trap = TrapCtypes()
    for slot in (6, 7, 14, 17, 18):
        check(f"_vtable_call refuses setter position {slot} BEFORE using ctypes",
              raises(lc.ReadOnlyViolation, lc._vtable_call, trap, "IAudioEndpointVolume", 12345, slot, None, ()))
    check("...and ctypes was never touched for refused positions", trap.touched == [], str(trap.touched))
    check("_vtable_call with an allowed position but a null object fails safely without ctypes",
          raises(lc.VolumeReadError, lc._vtable_call, trap, "IAudioEndpointVolume", None, lc.SLOT_GET_MUTE, None, ()) and trap.touched == [])


class FakeOps:
    """Fake COM operations. Only the eight operations read_default_endpoint may use exist;
    asking for anything else (a setter, say) fails the test."""

    ALLOWED = {"initialize", "uninitialize", "create_enumerator", "get_default_endpoint",
               "activate_endpoint_volume", "get_master_scalar", "get_mute", "release"}

    def __init__(self, fail_at=None, init_result=True, scalar=0.42, mute=0, release_fails=False, uninit_fails=False,
                 fail_exc=None, release_interrupt=None, uninit_interrupt=False):
        self.calls = []
        self.fail_at = fail_at
        self.init_result = init_result
        self.scalar = scalar
        self.mute = mute
        self.release_fails = release_fails
        self.uninit_fails = uninit_fails
        self.fail_exc = fail_exc                    # the exact exception object to raise at fail_at
        self.release_interrupt = release_interrupt  # interface whose Release raises KeyboardInterrupt
        self.uninit_interrupt = uninit_interrupt    # CoUninitialize raises KeyboardInterrupt

    def __getattr__(self, name):
        raise AssertionError(f"read_default_endpoint asked for a non-allowed operation: {name}")

    def _step(self, name, value, *args):
        self.calls.append((name,) + args)
        if self.fail_at == name:
            raise self.fail_exc if self.fail_exc is not None else lc.VolumeReadError(-1)
        return value

    def initialize(self):
        return self._step("initialize", self.init_result)

    def uninitialize(self):
        self.calls.append(("uninitialize",))
        if self.uninit_interrupt:
            raise KeyboardInterrupt
        if self.uninit_fails:
            raise OSError("uninit failed")

    def create_enumerator(self):
        return self._step("create_enumerator", "ENUM")

    def get_default_endpoint(self, enumerator):
        return self._step("get_default_endpoint", "DEVICE", enumerator)

    def activate_endpoint_volume(self, device):
        return self._step("activate_endpoint_volume", "VOLUME", device)

    def get_master_scalar(self, vol):
        return self._step("get_master_scalar", self.scalar, vol)

    def get_mute(self, vol):
        return self._step("get_mute", self.mute, vol)

    def release(self, interface, obj):
        self.calls.append(("release", interface, obj))
        if self.release_interrupt == interface:
            raise KeyboardInterrupt
        if self.release_fails:
            raise OSError("release failed")


def test_orchestration():
    section("F. the read sequence (fake COM operations)")
    ops = FakeOps()
    check("returns (scalar, mute)", lc.read_default_endpoint(ops) == (0.42, 0))
    check("exact order: init, enumerator, default endpoint, activate, level, mute, release x3 (reverse), uninit",
          ops.calls == [("initialize",), ("create_enumerator",), ("get_default_endpoint", "ENUM"),
                        ("activate_endpoint_volume", "DEVICE"), ("get_master_scalar", "VOLUME"), ("get_mute", "VOLUME"),
                        ("release", "IAudioEndpointVolume", "VOLUME"), ("release", "IMMDevice", "DEVICE"),
                        ("release", "IMMDeviceEnumerator", "ENUM"), ("uninitialize",)], str(ops.calls))
    acquired_before = {"create_enumerator": [], "get_default_endpoint": ["IMMDeviceEnumerator"],
                       "activate_endpoint_volume": ["IMMDevice", "IMMDeviceEnumerator"],
                       "get_master_scalar": ["IAudioEndpointVolume", "IMMDevice", "IMMDeviceEnumerator"],
                       "get_mute": ["IAudioEndpointVolume", "IMMDevice", "IMMDeviceEnumerator"]}
    for stage, released in acquired_before.items():
        ops = FakeOps(fail_at=stage)
        ok = raises(lc.VolumeReadError, lc.read_default_endpoint, ops)
        got = [c[1] for c in ops.calls if c[0] == "release"]
        check(f"failure at {stage}: error raised, everything acquired is released in reverse, COM uninitialised",
              ok and got == released and ops.calls[-1] == ("uninitialize",), str(ops.calls))
    ops = FakeOps(fail_at="initialize")
    check("COM init failure: nothing else is called", raises(lc.VolumeReadError, lc.read_default_endpoint, ops) and ops.calls == [("initialize",)])
    ops = FakeOps(init_result=False)
    lc.read_default_endpoint(ops)
    check("COM already initialised in another mode: no CoUninitialize", ("uninitialize",) not in ops.calls)
    ops = FakeOps(release_fails=True)
    check("a failing Release does not hide the result", lc.read_default_endpoint(ops) == (0.42, 0) and ops.calls[-1] == ("uninitialize",))
    ops = FakeOps(uninit_fails=True)
    check("a failing CoUninitialize does not hide the result", lc.read_default_endpoint(ops) == (0.42, 0))
    ops = FakeOps(scalar=0.66, mute=1)
    check("end to end through read_volume with fake ops", lc.volume_status(lambda: lc.read_default_endpoint(ops)) == (True, "Volume is at 66%, and the sound is muted."))

    # L2: interruptions during cleanup
    all_releases = [("release", "IAudioEndpointVolume", "VOLUME"), ("release", "IMMDevice", "DEVICE"),
                    ("release", "IMMDeviceEnumerator", "ENUM")]

    def cleanup_calls(o):
        return [c for c in o.calls if c[0] in ("release", "uninitialize")]
    ops = FakeOps(release_interrupt="IAudioEndpointVolume")
    got_ki = raises(KeyboardInterrupt, lc.read_default_endpoint, ops)
    check("Ctrl+C in the first Release (read succeeded): the other Releases and CoUninitialize still run, then Ctrl+C is re-raised",
          got_ki and cleanup_calls(ops) == all_releases + [("uninitialize",)], str(ops.calls))
    ops = FakeOps(release_interrupt="IMMDevice")
    got_ki = raises(KeyboardInterrupt, lc.read_default_endpoint, ops)
    check("Ctrl+C in a middle Release: cleanup still completes, Ctrl+C re-raised",
          got_ki and cleanup_calls(ops) == all_releases + [("uninitialize",)], str(ops.calls))
    ops = FakeOps(uninit_interrupt=True)
    got_ki = raises(KeyboardInterrupt, lc.read_default_endpoint, ops)
    check("Ctrl+C in CoUninitialize (read succeeded): all Releases done first, Ctrl+C re-raised",
          got_ki and cleanup_calls(ops) == all_releases + [("uninitialize",)], str(ops.calls))
    original = lc.VolumeReadError(-77)
    ops = FakeOps(fail_at="get_mute", fail_exc=original, release_interrupt="IMMDevice", uninit_interrupt=True)
    try:
        lc.read_default_endpoint(ops)
        caught = None
    except BaseException as e:  # noqa: BLE001
        caught = e
    check("read failed AND cleanup interrupted: the ORIGINAL exception object propagates unchanged",
          caught is original and caught.code == -77, repr(caught))
    check("...and every Release and CoUninitialize was still attempted", cleanup_calls(ops) == all_releases + [("uninitialize",)], str(ops.calls))
    first_ki = KeyboardInterrupt("first")
    ops = FakeOps(fail_at="get_master_scalar", fail_exc=first_ki, release_interrupt="IAudioEndpointVolume")
    try:
        lc.read_default_endpoint(ops)
        caught = None
    except BaseException as e:  # noqa: BLE001
        caught = e
    check("Ctrl+C during the read plus Ctrl+C during cleanup: the first Ctrl+C (same object) propagates",
          caught is first_ki and cleanup_calls(ops) == all_releases + [("uninitialize",)], repr(caught))
    ops = FakeOps(init_result=False, release_interrupt="IMMDeviceEnumerator")
    got_ki = raises(KeyboardInterrupt, lc.read_default_endpoint, ops)
    check("COM not ours (no CoUninitialize) + Ctrl+C in a Release: all Releases done, no CoUninitialize, Ctrl+C re-raised",
          got_ki and cleanup_calls(ops) == all_releases, str(ops.calls))
    ops = FakeOps(release_interrupt="IMMDevice")
    check("through volume_status a cleanup Ctrl+C is not turned into a normal failure", raises(KeyboardInterrupt, lc.volume_status, lambda: lc.read_default_endpoint(ops)))


def test_windows_reader_guard():
    section("G. the Windows reader")
    with mock.patch.object(lc.sys, "platform", "linux"):
        check("not Windows -> VolumeReadError, nothing loaded", raises(lc.VolumeReadError, lc._windows_reader))
        check("not Windows -> volume_status gives the fixed failure", lc.volume_status() == (False, lc.MSG_FAILED))
    if CTYPES_LOADED_BEFORE:
        skip("the non-Windows path did not load ctypes", "ctypes was already loaded")
    else:
        check("the non-Windows path did not load ctypes", "ctypes" not in sys.modules)
    check("SDK GUIDs and constants",
          (lc.CLSID_MMDEVICE_ENUMERATOR, lc.IID_IMMDEVICE_ENUMERATOR, lc.IID_IAUDIO_ENDPOINT_VOLUME) ==
          ("{BCDE0395-E52F-467C-8E3D-C4579291692E}", "{A95664D2-9614-4F35-A746-DE8DB63617E6}", "{5CDF2C82-841E-4546-9722-0CF74078229A}")
          and (lc.E_RENDER, lc.E_MULTIMEDIA, lc.CLSCTX_ALL, lc.CLSCTX_INPROC_SERVER, lc.COINIT_APARTMENTTHREADED) == (0, 1, 23, 1, 2)
          and lc.RPC_E_CHANGED_MODE == -2147417850)


def test_ctypes_ops_use_only_read_slots():
    section("H. real ctypes operations ask only for read-only positions (vtable calls replaced by a recorder)")
    import ctypes  # object creation only below; no foreign function is called

    calls = []

    def recorder(ct, interface, obj, slot, restype, argtypes, *args):
        lc.check_slot(interface, slot)  # the real door's check, kept
        calls.append((interface, slot, args))
        for a in args:  # fill the out-parameters like Windows would
            target = getattr(a, "_obj", None)
            if isinstance(target, ct.c_void_p):
                target.value = 0x1000 + slot
            elif isinstance(target, ct.c_float):
                target.value = 0.25
            elif isinstance(target, ct.c_int):
                target.value = 1
        return 0

    ops = lc._CtypesComOps(ctypes)
    with mock.patch.object(lc, "_vtable_call", recorder):
        enum = ctypes.c_void_p(0x500)
        dev = ops.get_default_endpoint(enum)
        vol = ops.activate_endpoint_volume(dev)
        level = ops.get_master_scalar(vol)
        muted = ops.get_mute(vol)
        ops.release("IAudioEndpointVolume", vol)
    slots = [(c[0], c[1]) for c in calls]
    check("positions used: enumerator 4, device 3, volume 9 and 15, release 2",
          slots == [("IMMDeviceEnumerator", 4), ("IMMDevice", 3), ("IAudioEndpointVolume", 9),
                    ("IAudioEndpointVolume", 15), ("IAudioEndpointVolume", 2)], str(slots))
    check("GetDefaultAudioEndpoint asks for eRender (0) and eMultimedia (1)", calls[0][2][:2] == (0, 1))
    iid_struct = calls[1][2][0]._obj
    check("Activate asks for IAudioEndpointVolume's IID",
          bytes(iid_struct) == uuid.UUID(lc.IID_IAUDIO_ENDPOINT_VOLUME).bytes_le)
    check("Activate uses CLSCTX_ALL (23) and no activation parameters", calls[1][2][1] == 23 and calls[1][2][2] is None)
    check("level and mute are read back", level == 0.25 and muted == 1)
    check("no COM library was loaded and nothing was initialised in this test", ops._ole32 is None)

    def failing(ct, interface, obj, slot, restype, argtypes, *args):
        return -2147023728  # HRESULT_FROM_WIN32(ERROR_NOT_FOUND): no playback device
    with mock.patch.object(lc, "_vtable_call", failing):
        check("a failed HRESULT becomes VolumeReadError (no device)", raises(lc.VolumeReadError, ops.get_default_endpoint, ctypes.c_void_p(0x500)))
    guid = lc._guid(ctypes, lc.CLSID_MMDEVICE_ENUMERATOR)
    check("GUID structure layout matches the Windows GUID",
          guid.Data1 == 0xBCDE0395 and guid.Data2 == 0xE52F and guid.Data3 == 0x467C and bytes(guid.Data4) == bytes.fromhex("8E3DC4579291692E"))


def test_vtable_call_arithmetic():
    section("I. the REAL _vtable_call on a fake vtable in memory (entries are recorded, never called)")
    import ctypes

    class RecordingCtypes:
        """Real ctypes for memory reads; WINFUNCTYPE replaced so no function pointer is ever called."""

        def __init__(self):
            self.prototypes = []   # (restype, argtypes)
            self.entries = []      # addresses that would have been called
            self.calls = []        # arguments the call would have received

        def __getattr__(self, name):
            return getattr(ctypes, name)

        def WINFUNCTYPE(self, restype, *argtypes):  # noqa: N802  (same name as ctypes)
            self.prototypes.append((restype, argtypes))

            def bind(entry):
                self.entries.append(entry)

                def fake_call(*args):
                    self.calls.append(args)
                    return 0
                return fake_call
            return bind

    def fake_object(n_entries, zero_entry=None, null_vtable=False):
        """A fake COM object: its first pointer points at a table of fake method addresses."""
        table = (ctypes.c_void_p * n_entries)(*[0x7F000000 + i * 0x10 for i in range(n_entries)])
        if zero_entry is not None:
            table[zero_entry] = None
        head = ctypes.c_void_p(None if null_vtable else ctypes.addressof(table))
        obj = ctypes.c_void_p(ctypes.addressof(head))
        return obj, table, head  # keep table/head alive while obj is used

    cases = [("IAudioEndpointVolume", 21, lc.SLOT_GET_MASTER_VOLUME_LEVEL_SCALAR, "GetMasterVolumeLevelScalar"),
             ("IAudioEndpointVolume", 21, lc.SLOT_GET_MUTE, "GetMute"),
             ("IAudioEndpointVolume", 21, lc.SLOT_RELEASE, "Release"),
             ("IMMDeviceEnumerator", 8, lc.SLOT_GET_DEFAULT_AUDIO_ENDPOINT, "GetDefaultAudioEndpoint"),
             ("IMMDeviceEnumerator", 8, lc.SLOT_RELEASE, "Release"),
             ("IMMDevice", 7, lc.SLOT_ACTIVATE, "Activate"),
             ("IMMDevice", 7, lc.SLOT_RELEASE, "Release")]
    for iface, size, slot, name in cases:
        ct = RecordingCtypes()
        obj, table, _head = fake_object(size)
        result = lc._vtable_call(ct, iface, obj, slot, ctypes.c_long, (ctypes.c_int,), 1234)
        check(f"{iface}: slot {slot} ({name}) reads table entry {slot} = base + {slot} x pointer size",
              ct.entries == [0x7F000000 + slot * 0x10] and FULL[iface][slot] == name, str([hex(e) for e in ct.entries]))
        check(f"{iface}: slot {slot} prototype is (restype, this pointer, declared args) and the call gets (this, args)",
              ct.prototypes == [(ctypes.c_long, (ctypes.c_void_p, ctypes.c_int))] and len(ct.calls) == 1
              and ct.calls[0][0] is obj and ct.calls[0][1:] == (1234,) and result == 0, str(ct.prototypes))
    ct = RecordingCtypes()
    obj, table, _head = fake_object(21)
    lc._vtable_call(ct, "IAudioEndpointVolume", obj.value, lc.SLOT_GET_MUTE, ctypes.c_long, ())
    check("a plain integer object address works the same way", ct.entries == [0x7F000000 + 15 * 0x10])
    for slot in (6, 7, 10, 11, 14, 17, 18):
        ct = RecordingCtypes()
        obj, table, _head = fake_object(21)
        refused = raises(lc.ReadOnlyViolation, lc._vtable_call, ct, "IAudioEndpointVolume", obj, slot, ctypes.c_long, ())
        check(f"setter slot {slot} ({FULL['IAudioEndpointVolume'][slot]}) on a real fake vtable: refused, no entry read, no prototype made",
              refused and ct.entries == [] and ct.prototypes == [])
    ct = RecordingCtypes()
    obj, table, _head = fake_object(21, null_vtable=True)
    check("NULL vtable pointer -> VolumeReadError, nothing bound",
          raises(lc.VolumeReadError, lc._vtable_call, ct, "IAudioEndpointVolume", obj, 15, ctypes.c_long, ()) and ct.entries == [])
    ct = RecordingCtypes()
    obj, table, _head = fake_object(21, zero_entry=15)
    check("NULL method entry -> VolumeReadError, nothing bound",
          raises(lc.VolumeReadError, lc._vtable_call, ct, "IAudioEndpointVolume", obj, 15, ctypes.c_long, ()) and ct.entries == [])


def main():
    for test in (test_lazy_import_and_source, test_triggers, test_values_and_messages, test_read_with_fake_readers,
                 test_read_only_door, test_orchestration, test_windows_reader_guard, test_ctypes_ops_use_only_read_slots,
                 test_vtable_call_arithmetic):
        test()
    print(f"\n{passed} passed, {failed} failed, {skipped} skipped")
    if failed:
        raise SystemExit(1)
    print(f"All {passed} laptop_control tests passed.")


if __name__ == "__main__":
    main()
