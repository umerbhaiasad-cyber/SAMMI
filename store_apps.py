"""
store_apps.py -- Dexter plan Phase D (2026-11-27): open Microsoft Store apps by voice (WhatsApp Desktop is one).

SAMMI's Start Menu lookup (tools.find_installed_app) reads .lnk files, and Store apps have none, so "open WhatsApp" did
not work. This module holds a FIXED list of useful Store apps (checked on Umer's laptop with Get-StartApps,
2026-11-27) and opens one through Windows' own app list: os.startfile("shell:AppsFolder\\<AppUserModelID>"). No
program path, no arguments, no command line. Apps that could change the system or give remote access (Terminal,
Quick Assist, Power Automate, Windows Backup, the Python manager) are deliberately NOT on the list.
Each entry is a developer-trusted action open_store_app:<key> (permissions.py), like the old open_app list.
"""

import os
import re
import sys

# key -> (label, spoken names, AppUserModelID)
STORE_APPS = {
    "whatsapp": ("WhatsApp", ("whatsapp", "whats app", "whatsapp desktop"), "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"),
    "camera": ("Camera", ("camera",), "Microsoft.WindowsCamera_8wekyb3d8bbwe!App"),
    "clock": ("Clock", ("clock", "alarms", "alarm clock"), "Microsoft.WindowsAlarms_8wekyb3d8bbwe!App"),
    # (Maps and TikTok are opened as websites -- tools.SITES -- so "open maps" / "open tiktok" mean one thing only.
    #  "photos" alone means the Pictures folder, so the Photos app needs "photos app".)
    "mediaplayer": ("Media Player", ("media player", "windows media player"), "Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic"),
    "store": ("Microsoft Store", ("microsoft store", "store", "app store"), "Microsoft.WindowsStore_8wekyb3d8bbwe!App"),
    "paint": ("Paint", ("paint", "ms paint"), "Microsoft.Paint_8wekyb3d8bbwe!App"),
    "photos": ("Photos", ("photos app", "windows photos"), "Microsoft.Windows.Photos_8wekyb3d8bbwe!App"),
    "snippingtool": ("Snipping Tool", ("snipping tool", "snip"), "Microsoft.ScreenSketch_8wekyb3d8bbwe!App"),
    "stickynotes": ("Sticky Notes", ("sticky notes",), "Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe!App"),
    "settings": ("Settings", ("settings", "windows settings"), "windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel"),
    "xbox": ("Xbox", ("xbox", "xbox app"), "Microsoft.GamingApp_8wekyb3d8bbwe!Microsoft.Xbox.App"),
    "weatherapp": ("Weather", ("weather app",), "Microsoft.BingWeather_8wekyb3d8bbwe!App"),
    "soundrecorder": ("Sound Recorder", ("sound recorder", "voice recorder", "recorder"), "Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe!App"),
    "todo": ("Microsoft To Do", ("to do", "todo", "microsoft to do"), "Microsoft.Todos_8wekyb3d8bbwe!App"),
    "phonelink": ("Phone Link", ("phone link", "your phone"), "Microsoft.YourPhone_8wekyb3d8bbwe!App"),
    "clipchamp": ("Clipchamp", ("clipchamp", "clip champ"), "Clipchamp.Clipchamp_yxz26nhyzhsrt!App"),
    "gamebar": ("Game Bar", ("game bar", "xbox game bar"), "Microsoft.XboxGamingOverlay_8wekyb3d8bbwe!App"),
}
_AUMID_RE = re.compile(r"^[A-Za-z0-9.\-]{3,80}_[a-z0-9]{13}![A-Za-z0-9.\-]{1,80}$")
assert all(_AUMID_RE.fullmatch(entry[2]) for entry in STORE_APPS.values())


def find(spoken):
    """The store app key for a spoken / typed name ('whatsapp', 'open whats app'), or None."""
    t = " ".join(re.sub(r"[^a-z0-9 ]", " ", str(spoken or "").lower()).split())
    t = re.sub(r"^(?:the|my)\s+", "", t)
    for form in (t, re.sub(r"\s+app$", "", t)):  # exact first ("whats app", "weather app"), then without " app"
        for key, (_label, names, _aumid) in STORE_APPS.items():
            if form and (form == key or form in names):
                return key
    return None


def launch_target(key):
    aumid = STORE_APPS[key][2]
    if not _AUMID_RE.fullmatch(aumid):
        raise ValueError("bad app id")
    return "shell:AppsFolder\\" + aumid


def open_app(key, starter=None):
    """(ok, message). Opens ONE listed Store app through Windows' app list."""
    if key not in STORE_APPS:
        return False, "That app is not on my list."
    label = STORE_APPS[key][0]
    if starter is None:
        import desktop_control  # the real-app check (tests and tools never launch anything)
        if sys.platform != "win32" or not desktop_control._live():
            return False, desktop_control.MSG_NOT_HERE
        starter = os.startfile
    try:
        starter(launch_target(key))
    except (OSError, ValueError):
        return False, f"{label} did not open. Is it installed?"
    return True, f"Opening {label}."
