"""
test_dexter_gui.py -- Dexter plan Phase H (2026-11-27): status chips, Voice / Chat mode, "Tap to talk", Settings rows
(style, morning brief, tips, city), and opening SAMMI's own links from the window.
Run: python test_dexter_gui.py
Safe: no window is opened (Qt is not started), no browser, no microphone; Gemini is a fake; files in temp folders.
"""

import re
from pathlib import Path

import dexter_testkit as kit
from dexter_testkit import check, section

import dexter_gui as dg  # noqa: E402
import dexter_state  # noqa: E402
import interaction as ix  # noqa: E402
import wake  # noqa: E402

HERE = Path(__file__).resolve().parent
QML = {p.name: p.read_text(encoding="utf-8") for p in (HERE / "gui" / "qml").glob("*.qml")}
GUI = (HERE / "sammi_gui.py").read_text(encoding="utf-8")

# ---------------------------------------------------------------------------------------------------------------------
section("A. SAMMI's own links (the window never opens addresses itself)")
check("a news Source line", dg.link_in("  Source: PC Gamer  https://news.example/a") == "https://news.example/a")
check("a YouTube line", dg.link_in("  YouTube: Crimson Desert - Launch Trailer  (https://www.youtube.com/watch?v=YHhwdyWkwTQ)")
      == "https://www.youtube.com/watch?v=YHhwdyWkwTQ")
check("the last link line wins", dg.link_in("  Source: a  https://a.example/1\n  Source: b  https://b.example/2")
      == "https://b.example/2")
for text in ("SAMMI: visit https://evil.example now", "Source: no indent https://x.example", "  Source: x  http://plain.example",
             "  Source: x  javascript:alert(1)", "  Source: x  https://a b.example", "", None,
             "  Source: x  https://x.example/\"onclick"):
    check(f"not a SAMMI link: {text!r}", dg.link_in(text) is None, dg.link_in(text))

section("B. status chips")
chips = dg.status_chips({"mic": "Open", "mute_mode": "mute"}, True, False, "Jenny", True)
check("six chips in order", [c["name"] for c in chips] == ["Brain", "Mic", "Gmail", "Internet", "Voice", "Wake"])
check("values", [c["value"] for c in chips] == ["Gemini", "Open", "Off", "Online", "Jenny", "On"], chips)
check("good flags", [c["good"] for c in chips] == [True, True, False, True, True, True])
check("no key / offline / muted", [c["value"] for c in dg.status_chips({"mute_mode": "listen"}, False, True, "", False)]
      == ["No key", "—", "Connected", "Offline", "Off", "Off"])
check("never raises on odd input", len(dg.status_chips(None, None, None, None, None)) == 6)

section("C. settings page values and commands")
st = dexter_state.DexterState(kit.DATA / "gui_state.json")
check("defaults", dg.dexter_settings(st) == {"style": "mixed", "brief": True, "tips": True, "city": "", "chat_mode": False})
check("style buttons send the typed command", dg.style_command("Bro") == "/style bro" and dg.style_command("boss") is None)

section("D. the window files")
main, settings, conv = QML.get("Main.qml", ""), QML.get("SettingsView.qml", ""), QML.get("Conversation.qml", "")
check("top bar: status chips from the backend", "sammi.chips" in main)
check("top bar: Voice / Chat mode switch", "sammi.setChatMode(" in main and "sammi.chatMode" in main)
check("dock: Tap to talk and Open link", "backend.tapToTalk()" in conv and "backend.openLastLink()" in conv
      and "backend.lastLink" in conv)
check("settings: style, morning brief, tips, city rows", all(w in settings for w in ("Your style", "Morning brief",
                                                                                     "Tips", "Weather city")))
check("still no web address and no URL opening in any QML file (M11 rule)",
      not any(re.search(r"https?://|XMLHttpRequest|openUrlExternally|WebView|WebEngine", t) for t in QML.values()))
check("sammi_gui: links are opened only through dexter_gui.link_in", "dexter_gui.link_in(" in GUI
      and "def openLastLink" in GUI)
check("sammi_gui: Tap to talk arms wake's follow-up window and asks for /wake on through the bridge",
      'wake._follow_up["talk"] = True' in GUI and "bridge.request_listen()" in GUI)

# ---------------------------------------------------------------------------------------------------------------------
section("E. the real core: /wake on after Tap to talk says 'Go ahead'")
import sammi_core  # noqa: E402

with kit.core_session() as s:
    wake._follow_up["talk"] = True
    s.handle_turn("/wake on", ix.TYPED)
    check("after Tap to talk: wake on + a short 'Go ahead' (no long instructions)", s.wake_mode["on"] is True
          and s.spoken[-1] == sammi_core.WAKE_TALK and "talk" not in wake._follow_up, s.spoken)
    s.handle_turn("/wake off", ix.TYPED)
    s.handle_turn("/wake on", ix.TYPED)
    check("a normal /wake on keeps the old message", s.spoken[-1].startswith("Wake mode is on. Say 'Hey Sam")
          and sammi_core.WAKE_ON.startswith("Wake mode is on. Say 'Hey SAMMI'"), s.spoken[-1])
    wake._follow_up["talk"] = True
    s.handle_turn("/wake on", ix.WAKE)
    check("a SPOKEN /wake on is still refused (the talk flag changes nothing)", s.spoken[-1] == sammi_core.WAKE_VOICE_REFUSAL)
    wake._follow_up.pop("talk", None)

kit.finish("Dexter GUI")
