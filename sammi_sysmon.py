"""
sammi_sysmon.py -- SAMMI Milestone 11 (2026-11-25): the read-only "This PC" numbers in the desktop app.

Approved approach (M11 decision on monitoring scope):
  * built-in Windows functions only, through ctypes (no new package, no WMI/PowerShell process, no network request):
      CPU         kernel32.GetSystemTimes (difference between two samples)
      Memory      kernel32.GlobalMemoryStatusEx
      Disk C:     kernel32.GetDiskFreeSpaceExW
      SAMMI       kernel32.GetProcessTimes + psapi K32GetProcessMemoryInfo (this process only)
      Internet    iphlpapi.GetNetworkConnectivityHint (what Windows already knows; SAMMI sends nothing)
      Battery     kernel32.GetSystemPowerStatus
      Signed in   wtsapi32.WTSQuerySessionInformationW(WTSSessionInfo).LogonTime (only the time is read)
  * the window samples every 2 s ONLY while it is visible (the timer stops when it is hidden in the tray);
  * the numbers are shown on screen only: never logged, stored or sent;
  * the tests run outside the offline runner (they need the real Windows functions):
    _testing\\m11_gui_20261125\\m11_sysmon_check.py
Every reader returns None when Windows does not answer; the window then shows a dash.
"""

import ctypes
import os
import sys
import time

if sys.platform == "win32":
    from ctypes import wintypes
else:  # pragma: no cover - SAMMI runs on Windows; this keeps the module importable elsewhere
    wintypes = None

HISTORY_POINTS = 30  # 30 samples x 2 s = the "CPU · last 60 s" trace
HOT_PERCENT = 85


class _FILETIME(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]

    def value(self):
        return (self.hi << 32) | self.lo


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32), ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64), ("ullTotalPageFile", ctypes.c_uint64),
                ("ullAvailPageFile", ctypes.c_uint64), ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64), ("ullAvailExtendedVirtual", ctypes.c_uint64)]


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_uint8), ("BatteryFlag", ctypes.c_uint8), ("BatteryLifePercent", ctypes.c_uint8),
                ("SystemStatusFlag", ctypes.c_uint8), ("BatteryLifeTime", ctypes.c_uint32),
                ("BatteryFullLifeTime", ctypes.c_uint32)]


class _NL_NETWORK_CONNECTIVITY_HINT(ctypes.Structure):
    _fields_ = [("ConnectivityLevel", ctypes.c_int), ("ConnectivityCost", ctypes.c_int),
                ("ApproachingDataLimit", ctypes.c_uint8), ("OverDataLimit", ctypes.c_uint8), ("Roaming", ctypes.c_uint8)]


class _WTSINFOW(ctypes.Structure):
    _fields_ = [("State", ctypes.c_int), ("SessionId", ctypes.c_uint32), ("IncomingBytes", ctypes.c_uint32),
                ("OutgoingBytes", ctypes.c_uint32), ("IncomingFrames", ctypes.c_uint32),
                ("OutgoingFrames", ctypes.c_uint32), ("IncomingCompressedBytes", ctypes.c_uint32),
                ("OutgoingCompressedBytes", ctypes.c_uint32), ("WinStationName", ctypes.c_wchar * 32),
                ("Domain", ctypes.c_wchar * 17), ("UserName", ctypes.c_wchar * 21), ("ConnectTime", ctypes.c_int64),
                ("DisconnectTime", ctypes.c_int64), ("LastInputTime", ctypes.c_int64), ("LogonTime", ctypes.c_int64),
                ("CurrentTime", ctypes.c_int64)]


CONNECTIVITY = {0: "Unknown", 1: "Offline", 2: "Local only", 3: "Online", 4: "Limited", 5: "Unknown"}


def _percent(part, whole):
    if not whole:
        return None
    return max(0.0, min(100.0, 100.0 * part / whole))


def format_duration(seconds):
    """'2 h 14 m' / '14 m' / '45 s'. None -> None."""
    if seconds is None or seconds < 0:
        return None
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes = rest // 60
    if seconds < 60:
        return f"{seconds} s"
    if hours >= 48:
        return f"{hours // 24} d {hours % 24} h"
    return f"{hours} h {minutes} m" if hours else f"{minutes} m"


def battery_text(ac, flag, percent):
    """GetSystemPowerStatus fields -> '76% · charging' / '76%' / 'No battery' / None."""
    if flag == 128:
        return "No battery"
    if flag == 255 or percent == 255:
        return "Plugged in" if ac == 1 else None
    charging = bool(flag & 8) or ac == 1
    return f"{percent}% \u00b7 charging" if charging and percent < 100 else (
        f"{percent}% \u00b7 plugged in" if ac == 1 else f"{percent}%")


class SystemMonitor:
    """Call sample() every 2 s while the window is visible. Holds only the last numbers and a 30-point CPU trace in
    memory. Every Windows call is made lazily and fails soft (None)."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._k32 = self._psapi = self._iphlp = self._wts = None
        self._last_sys = None  # (idle, kernel, user)
        self._last_proc = None  # (process 100ns total, monotonic seconds)
        self._cpus = os.cpu_count() or 1
        self.history = []
        if sys.platform == "win32":
            self._load()

    def _load(self):
        try:
            self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._k32.GetCurrentProcess.restype = wintypes.HANDLE
            self._k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(_FILETIME)] * 4
            self._k32.GetSystemTimes.argtypes = [ctypes.POINTER(_FILETIME)] * 3
            self._k32.GetDiskFreeSpaceExW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_uint64),
                                                      ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64)]
            self._k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
            self._k32.GetSystemPowerStatus.argtypes = [ctypes.POINTER(_SYSTEM_POWER_STATUS)]
        except Exception:  # noqa: BLE001
            self._k32 = None
        try:
            self._psapi = ctypes.WinDLL("psapi", use_last_error=True)
            self._psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
                                                         wintypes.DWORD]
        except Exception:  # noqa: BLE001
            self._psapi = None
        try:
            self._iphlp = ctypes.WinDLL("iphlpapi", use_last_error=True)
            self._iphlp.GetNetworkConnectivityHint.argtypes = [ctypes.POINTER(_NL_NETWORK_CONNECTIVITY_HINT)]
            self._iphlp.GetNetworkConnectivityHint.restype = ctypes.c_ulong
        except Exception:  # noqa: BLE001  (older Windows: the function is missing)
            self._iphlp = None
        try:
            self._wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
            self._wts.WTSQuerySessionInformationW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_int,
                                                              ctypes.POINTER(ctypes.c_void_p),
                                                              ctypes.POINTER(wintypes.DWORD)]
            self._wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        except Exception:  # noqa: BLE001
            self._wts = None

    # -- single readings ------------------------------------------------------------------------------------------
    def cpu_percent(self):
        if self._k32 is None:
            return None
        idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
        if not self._k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        now = (idle.value(), kernel.value(), user.value())
        last, self._last_sys = self._last_sys, now
        if last is None:
            return None
        d_idle, d_kernel, d_user = (now[i] - last[i] for i in range(3))
        total = d_kernel + d_user  # kernel time includes idle time
        return _percent(total - d_idle, total)

    def memory(self):
        if self._k32 is None:
            return None
        ms = _MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if not self._k32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            return None
        used = ms.ullTotalPhys - ms.ullAvailPhys
        return {"percent": _percent(used, ms.ullTotalPhys), "used_gb": used / 2 ** 30, "total_gb": ms.ullTotalPhys / 2 ** 30}

    def disk_c(self):
        if self._k32 is None:
            return None
        free, total, total_free = ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64()
        if not self._k32.GetDiskFreeSpaceExW("C:\\", ctypes.byref(free), ctypes.byref(total), ctypes.byref(total_free)):
            return None
        return _percent(total.value - total_free.value, total.value)

    def self_usage(self):
        """(CPU % of the whole computer, working set MB) for this process only."""
        if self._k32 is None:
            return None, None
        proc = self._k32.GetCurrentProcess()
        cpu = None
        c, e, k, u = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
        if self._k32.GetProcessTimes(proc, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
            now = (k.value() + u.value(), self._clock())
            last, self._last_proc = self._last_proc, now
            if last is not None and now[1] > last[1]:
                cpu = max(0.0, min(100.0, (now[0] - last[0]) / 1e7 / (now[1] - last[1]) / self._cpus * 100.0))
        mem = None
        if self._psapi is not None:
            pmc = _PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS)
            if self._psapi.GetProcessMemoryInfo(proc, ctypes.byref(pmc), pmc.cb):
                mem = pmc.WorkingSetSize / 2 ** 20
        return cpu, mem

    def internet(self):
        if self._iphlp is None:
            return None
        hint = _NL_NETWORK_CONNECTIVITY_HINT()
        try:
            if self._iphlp.GetNetworkConnectivityHint(ctypes.byref(hint)) != 0:
                return None
        except Exception:  # noqa: BLE001
            return None
        return CONNECTIVITY.get(hint.ConnectivityLevel, "Unknown")

    def battery(self):
        if self._k32 is None:
            return None
        ps = _SYSTEM_POWER_STATUS()
        if not self._k32.GetSystemPowerStatus(ctypes.byref(ps)):
            return None
        return battery_text(ps.ACLineStatus, ps.BatteryFlag, ps.BatteryLifePercent)

    def signed_in_seconds(self):
        """Seconds since this Windows session signed in (only the logon time is read; nothing else is kept)."""
        if self._wts is None:
            return None
        buf, size = ctypes.c_void_p(), wintypes.DWORD()
        WTS_CURRENT_SESSION, WTS_SESSION_INFO = 0xFFFFFFFF, 24
        try:
            if not self._wts.WTSQuerySessionInformationW(None, WTS_CURRENT_SESSION, WTS_SESSION_INFO,
                                                         ctypes.byref(buf), ctypes.byref(size)):
                return None
            try:
                if size.value < ctypes.sizeof(_WTSINFOW):
                    return None
                info = ctypes.cast(buf, ctypes.POINTER(_WTSINFOW)).contents
                logon, current = info.LogonTime, info.CurrentTime
            finally:
                self._wts.WTSFreeMemory(buf)
        except Exception:  # noqa: BLE001
            return None
        if logon <= 0 or current <= logon:
            return None
        return (current - logon) / 1e7

    # -- one sample for the window --------------------------------------------------------------------------------
    def sample(self):
        cpu = self.cpu_percent()
        if cpu is not None:
            self.history.append(round(cpu, 1))
            del self.history[:-HISTORY_POINTS]
        mem = self.memory()
        disk = self.disk_c()
        self_cpu, self_mem = self.self_usage()
        return {
            "cpu": None if cpu is None else round(cpu),
            "ram": None if mem is None or mem["percent"] is None else round(mem["percent"]),
            "disk": None if disk is None else round(disk),
            "self_cpu": None if self_cpu is None else round(self_cpu, 1),
            "self_mem": None if self_mem is None else round(self_mem),
            "internet": self.internet(),
            "battery": self.battery(),
            "uptime": format_duration(self.signed_in_seconds()),
            "history": list(self.history),
        }
