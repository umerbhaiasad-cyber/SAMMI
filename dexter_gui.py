"""
dexter_gui.py -- Dexter plan Phase H (2026-11-27): the plain-Python parts of the new desktop-window features, so they
can be tested without Qt. sammi_gui.py uses them.

  status_chips(...)   -> the row of status chips at the top: Brain, Mic, Gmail, Internet, Voice, Wake
  link_in(text)       -> the ONE https link inside a line SAMMI printed itself ("  Source: <title>  https://..." from a
                         news feed, "  YouTube: <title>  (https://www.youtube.com/...)", "  Opening: ..."), or None.
                         The window never opens web addresses itself (accepted M11 rule: no openUrlExternally in QML);
                         a click asks Python, which opens only such a checked link in the default browser.
  dexter_settings(state) -> what the Settings page shows for style / brief / tips / city / chat mode.
"""

import re

_SAMMI_LINK_LINE = re.compile(r"^\s{2}(?:Source|YouTube|Opening): .{0,200}?\(?(https://[^\s()<>\"']{4,300})\)?\s*$")
_SAFE_URL = re.compile(r"https://[A-Za-z0-9.\-]{3,100}(?:/[A-Za-z0-9\-._~%!$&'*+,;=:@/?#\[\]]*)?")


def link_in(text):
    """The https link of the LAST SAMMI-made link line in `text`, or None."""
    found = None
    for line in str(text or "").splitlines():
        m = _SAMMI_LINK_LINE.match(line)
        if m and _SAFE_URL.fullmatch(m.group(1)):
            found = m.group(1)
    return found


def status_chips(view, gemini_key_present, gmail_connected, voice_engine, internet):
    """[{"name", "value", "good"}] in display order. Never raises."""
    view = view if isinstance(view, dict) else {}
    mic = str(view.get("mic") or "")
    listening = view.get("mute_mode") == "mute"
    return [
        {"name": "Brain", "value": "Gemini" if gemini_key_present else "No key", "good": bool(gemini_key_present)},
        {"name": "Mic", "value": mic or "—", "good": mic.lower() in ("open", "listening", "ready")},
        {"name": "Gmail", "value": "Connected" if gmail_connected else "Off", "good": bool(gmail_connected)},
        {"name": "Internet", "value": "Online" if internet else "Offline" if internet is False else "—",
         "good": bool(internet)},
        {"name": "Voice", "value": voice_engine or "Off", "good": bool(voice_engine)},
        {"name": "Wake", "value": "On" if listening else "Off", "good": listening},
    ]


def dexter_settings(state):
    """A plain dict for the Settings page (QML reads it)."""
    def get(key, default=None):
        try:
            return state.get(key)
        except Exception:  # noqa: BLE001
            return default
    return {"style": get("style", "mixed") or "mixed", "brief": bool(get("brief", True)), "tips": bool(get("tips", True)),
            "city": get("city") or "", "chat_mode": bool(get("chat_mode", False))}


STYLE_COMMANDS = {"mixed": "/style mixed", "sir": "/style sir", "bro": "/style bro"}


def style_command(name):
    """The typed command a Settings click sends (the same typed rule as everywhere), or None."""
    return STYLE_COMMANDS.get(str(name or "").lower())
