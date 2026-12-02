"""
laptop_control.py -- Milestone 5.1: READ the laptop's volume and mute state. Nothing else.

What it does:
  - is_volume_query(text): is this one of the volume triggers?  (/volume, volume status,
    what's the volume?, whats the volume)
  - volume_status(): (ok, message) such as "Volume is at 45%, not muted."  main.py will run it
    through the permission gate as the trusted action "read_volume:current" (Phase B, not yet wired).

READ-ONLY, enforced by the execution path (not by naming conventions):
  - Windows' volume interface (IAudioEndpointVolume) also contains setter methods. This module never
    declares them. The ONLY function that turns a COM vtable position into a callable function is
    _vtable_call(), and it refuses every position that is not in READ_ONLY_SLOTS before it touches
    ctypes. READ_ONLY_SLOTS lists: Release, GetDefaultAudioEndpoint, Activate,
    GetMasterVolumeLevelScalar and GetMute. No other position can be called from this module.
  - No setters, no volume steps, no device changes, no notifications are registered.

Windows definitions (verified 2026-11-10 against Microsoft's SDK-generated windows-rs bindings
`Win32/mmdeviceapi` and `Win32/endpointvolume`, and the Microsoft Learn API pages):
  IMMDeviceEnumerator  (after IUnknown) 0 EnumAudioEndpoints, 1 GetDefaultAudioEndpoint, ...
  IMMDevice            (after IUnknown) 0 Activate, 1 OpenPropertyStore, 2 GetId, 3 GetState
  IAudioEndpointVolume (after IUnknown) 6 GetMasterVolumeLevelScalar(float*), 12 GetMute(BOOL*)
  IUnknown occupies vtable positions 0-2 (QueryInterface, AddRef, Release), so the absolute
  positions are +3: GetDefaultAudioEndpoint 4, Activate 3, GetMasterVolumeLevelScalar 9, GetMute 15.

COM is touched lazily: ctypes is imported only inside _windows_reader(), when the volume is really read.
Importing this module loads nothing native and needs no audio device.
"""

import math
import sys
from types import MappingProxyType

# ---- triggers ----------------------------------------------------------------------------
VOLUME_TRIGGERS = frozenset({"/volume", "volume status", "what's the volume", "whats the volume"})

MSG_FAILED = "I couldn't read the volume right now."
MSG_READ_ONLY = "I can only read the volume. Use /volume, 'volume status' or 'what's the volume?'."

# ---- Windows SDK constants (see the module docstring for the sources) ----------------------
CLSID_MMDEVICE_ENUMERATOR = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"
IID_IMMDEVICE_ENUMERATOR = "{A95664D2-9614-4F35-A746-DE8DB63617E6}"
IID_IAUDIO_ENDPOINT_VOLUME = "{5CDF2C82-841E-4546-9722-0CF74078229A}"
E_RENDER = 0          # EDataFlow.eRender: playback devices
E_MULTIMEDIA = 1      # ERole.eMultimedia: the default device for music/movies/general playback
CLSCTX_INPROC_SERVER = 1
CLSCTX_ALL = 23       # SDK value (INPROC_SERVER | INPROC_HANDLER | LOCAL_SERVER | REMOTE_SERVER)
COINIT_APARTMENTTHREADED = 0x2
S_OK = 0
S_FALSE = 1
RPC_E_CHANGED_MODE = -2147417850  # 0x80010106: COM already initialised differently on this thread

# The only vtable positions this module may ever call. Absolute positions (IUnknown = 0..2).
SLOT_RELEASE = 2
SLOT_GET_DEFAULT_AUDIO_ENDPOINT = 4
SLOT_ACTIVATE = 3
SLOT_GET_MASTER_VOLUME_LEVEL_SCALAR = 9
SLOT_GET_MUTE = 15
READ_ONLY_SLOTS = MappingProxyType({
    "IMMDeviceEnumerator": frozenset({SLOT_RELEASE, SLOT_GET_DEFAULT_AUDIO_ENDPOINT}),
    "IMMDevice": frozenset({SLOT_RELEASE, SLOT_ACTIVATE}),
    "IAudioEndpointVolume": frozenset({SLOT_RELEASE, SLOT_GET_MASTER_VOLUME_LEVEL_SCALAR, SLOT_GET_MUTE}),
})


class VolumeReadError(Exception):
    """Reading failed. The message is always fixed text; `code` may hold an HRESULT for diagnostics."""

    def __init__(self, code=None):
        super().__init__(MSG_FAILED)
        self.code = code


class ReadOnlyViolation(Exception):
    """A vtable position outside READ_ONLY_SLOTS was requested. Raised before anything is called."""


# ---- text --------------------------------------------------------------------------------
def normalize_command(text):
    """Lower case, curly apostrophes made straight, single spaces, no trailing ? . ! """
    if not isinstance(text, str):
        return ""
    t = text.replace(chr(0x2019), "'").replace(chr(0x2018), "'").lower()  # curly apostrophes
    t = " ".join(t.split())
    return t.rstrip("?.! ").strip()


def is_volume_query(text):
    return normalize_command(text) in VOLUME_TRIGGERS


def is_volume_command_with_args(text):
    """'/volume <anything>' -- answered locally with MSG_READ_ONLY; never a setter, never Gemini."""
    t = normalize_command(text)
    return t.startswith("/volume ") and t != "/volume"


def to_percent(scalar):
    """0.0-1.0 (as documented for GetMasterVolumeLevelScalar) -> 0-100, rounded half up."""
    if isinstance(scalar, bool) or not isinstance(scalar, (int, float)):
        raise VolumeReadError()
    value = float(scalar)
    if not math.isfinite(value) or value < -1e-6 or value > 1.0 + 1e-6:
        raise VolumeReadError()
    return max(0, min(100, int(value * 100 + 0.5)))


def to_muted(value):
    """GetMute gives a Windows BOOL: 0 = not muted, anything else = muted."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value != 0
    raise VolumeReadError()


def format_volume_message(percent, muted):
    if muted:
        return f"Volume is at {percent}%, and the sound is muted."
    return f"Volume is at {percent}%, not muted."


# ---- the public read ---------------------------------------------------------------------
def read_volume(reader=None):
    """Return (percent, muted). `reader()` must return (scalar, mute). Raises VolumeReadError."""
    reader = reader or _windows_reader
    try:
        result = reader()
    except VolumeReadError:
        raise
    except Exception as e:  # noqa: BLE001  never pass raw error text on
        raise VolumeReadError() from e
    if not isinstance(result, tuple) or len(result) != 2:
        raise VolumeReadError()
    scalar, mute = result
    return to_percent(scalar), to_muted(mute)


def volume_status(reader=None):
    """The action callback for main.py: (ok, message). Never raises an ordinary exception."""
    try:
        percent, muted = read_volume(reader)
    except VolumeReadError:
        return False, MSG_FAILED
    return True, format_volume_message(percent, muted)


# ---- the read-only door to COM -----------------------------------------------------------
def check_slot(interface, slot):
    """Raise ReadOnlyViolation unless (interface, slot) is in READ_ONLY_SLOTS."""
    allowed = READ_ONLY_SLOTS.get(interface)
    if allowed is None or isinstance(slot, bool) or not isinstance(slot, int) or slot not in allowed:
        raise ReadOnlyViolation(f"vtable position {slot!r} of {interface!r} is not a read-only method")


def _vtable_call(ct, interface, obj, slot, restype, argtypes, *args):
    """Call method number `slot` of COM object `obj`. The permission check comes FIRST, before ctypes
    is used at all; this is the only place in the module where a vtable entry becomes callable."""
    check_slot(interface, slot)
    if not obj:
        raise VolumeReadError()
    address = obj.value if hasattr(obj, "value") else obj
    vtable = ct.c_void_p.from_address(address).value
    if not vtable:
        raise VolumeReadError()
    entry = ct.c_void_p.from_address(vtable + slot * ct.sizeof(ct.c_void_p)).value
    if not entry:
        raise VolumeReadError()
    prototype = ct.WINFUNCTYPE(restype, ct.c_void_p, *argtypes)
    return prototype(entry)(obj, *args)


def _guid(ct, text):
    """A Windows GUID structure from '{XXXXXXXX-...}' text."""
    import uuid

    class GUID(ct.Structure):
        _fields_ = [("Data1", ct.c_uint32), ("Data2", ct.c_uint16), ("Data3", ct.c_uint16), ("Data4", ct.c_ubyte * 8)]

    return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


class _CtypesComOps:
    """The real Windows operations. Every interface method goes through _vtable_call()."""

    def __init__(self, ct):
        self.ct = ct
        self._ole32 = None

    def _ole(self):
        if self._ole32 is None:
            ct = self.ct
            ole32 = ct.WinDLL("ole32")
            ole32.CoInitializeEx.argtypes = [ct.c_void_p, ct.c_ulong]
            ole32.CoInitializeEx.restype = ct.c_long
            ole32.CoCreateInstance.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_ulong, ct.c_void_p, ct.c_void_p]
            ole32.CoCreateInstance.restype = ct.c_long
            ole32.CoUninitialize.argtypes = []
            ole32.CoUninitialize.restype = None
            self._ole32 = ole32
        return self._ole32

    def initialize(self):
        """True if this call initialised COM (so uninitialize() must follow); False if COM was already
        initialised in another mode on this thread. Any other failure raises."""
        hr = self._ole().CoInitializeEx(None, COINIT_APARTMENTTHREADED)
        if hr in (S_OK, S_FALSE):
            return True
        if hr == RPC_E_CHANGED_MODE:
            return False
        raise VolumeReadError(hr)

    def uninitialize(self):
        self._ole().CoUninitialize()

    def create_enumerator(self):
        ct = self.ct
        out = ct.c_void_p()
        clsid, iid = _guid(ct, CLSID_MMDEVICE_ENUMERATOR), _guid(ct, IID_IMMDEVICE_ENUMERATOR)
        hr = self._ole().CoCreateInstance(ct.byref(clsid), None, CLSCTX_INPROC_SERVER, ct.byref(iid), ct.byref(out))
        if hr < 0 or not out.value:
            raise VolumeReadError(hr)
        return out

    def get_default_endpoint(self, enumerator):
        ct = self.ct
        out = ct.c_void_p()
        hr = _vtable_call(ct, "IMMDeviceEnumerator", enumerator, SLOT_GET_DEFAULT_AUDIO_ENDPOINT, ct.c_long,
                          (ct.c_int, ct.c_int, ct.POINTER(ct.c_void_p)), E_RENDER, E_MULTIMEDIA, ct.byref(out))
        if hr < 0 or not out.value:
            raise VolumeReadError(hr)
        return out

    def activate_endpoint_volume(self, device):
        ct = self.ct
        out = ct.c_void_p()
        iid = _guid(ct, IID_IAUDIO_ENDPOINT_VOLUME)
        hr = _vtable_call(ct, "IMMDevice", device, SLOT_ACTIVATE, ct.c_long,
                          (ct.c_void_p, ct.c_ulong, ct.c_void_p, ct.POINTER(ct.c_void_p)),
                          ct.byref(iid), CLSCTX_ALL, None, ct.byref(out))
        if hr < 0 or not out.value:
            raise VolumeReadError(hr)
        return out

    def get_master_scalar(self, endpoint_volume):
        ct = self.ct
        level = ct.c_float()
        hr = _vtable_call(ct, "IAudioEndpointVolume", endpoint_volume, SLOT_GET_MASTER_VOLUME_LEVEL_SCALAR,
                          ct.c_long, (ct.POINTER(ct.c_float),), ct.byref(level))
        if hr < 0:
            raise VolumeReadError(hr)
        return float(level.value)

    def get_mute(self, endpoint_volume):
        ct = self.ct
        muted = ct.c_int()
        hr = _vtable_call(ct, "IAudioEndpointVolume", endpoint_volume, SLOT_GET_MUTE,
                          ct.c_long, (ct.POINTER(ct.c_int),), ct.byref(muted))
        if hr < 0:
            raise VolumeReadError(hr)
        return int(muted.value)

    def release(self, interface, obj):
        _vtable_call(self.ct, interface, obj, SLOT_RELEASE, self.ct.c_ulong, ())


def read_default_endpoint(ops):
    """The whole read, in order, with every acquired COM object released (also after errors).
    Returns (scalar, mute). `ops` provides exactly the read-only operations used below."""
    initialized = ops.initialize()
    acquired = []  # (interface, object), released in reverse order
    body_error = None
    try:
        enumerator = ops.create_enumerator()
        acquired.append(("IMMDeviceEnumerator", enumerator))
        device = ops.get_default_endpoint(enumerator)
        acquired.append(("IMMDevice", device))
        endpoint_volume = ops.activate_endpoint_volume(device)
        acquired.append(("IAudioEndpointVolume", endpoint_volume))
        scalar = ops.get_master_scalar(endpoint_volume)
        mute = ops.get_mute(endpoint_volume)
        return scalar, mute
    except BaseException as e:  # remembered only so cleanup cannot replace it; re-raised unchanged
        body_error = e
        raise
    finally:
        # Every Release and the CoUninitialize are always attempted, even if one of them is interrupted
        # (for example by Ctrl+C). An ordinary error in cleanup is ignored. The first interruption seen in
        # cleanup is re-raised after cleanup has finished -- unless the read itself already failed, in which
        # case that original exception propagates unchanged and the cleanup interruption is dropped.
        interrupted = None
        for interface, obj in reversed(acquired):
            try:
                ops.release(interface, obj)
            except Exception:  # noqa: BLE001  a failed Release must not hide the result or the error
                pass
            except BaseException as e:  # noqa: BLE001  e.g. KeyboardInterrupt: finish cleanup first
                interrupted = interrupted or e
        if initialized:
            try:
                ops.uninitialize()
            except Exception:  # noqa: BLE001  same reason as above
                pass
            except BaseException as e:  # noqa: BLE001
                interrupted = interrupted or e
        if interrupted is not None and body_error is None:
            raise interrupted


def _windows_reader():
    """The real reader: (scalar, mute) of the default playback device. Windows only.
    ctypes is imported here, not at module level."""
    if sys.platform != "win32":
        raise VolumeReadError()
    import ctypes

    return read_default_endpoint(_CtypesComOps(ctypes))
