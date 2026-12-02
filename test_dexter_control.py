"""
test_dexter_control.py -- Dexter plan Phases D, E, I (2026-11-27): windows side by side / maximize / switch, hide and
bring back everything, media keys, volume change (D3), Store apps (WhatsApp Desktop), new websites (D4), search inside
sites, "play my music" in VLC.
Run: python test_dexter_control.py
Safe: Windows calls, the browser, Explorer and VLC are fakes; Gemini is a fake; files in temp folders.
"""

from unittest import mock

import dexter_testkit as kit
from dexter_testkit import check, section

import desktop_control as dc  # noqa: E402
import dexter  # noqa: E402
import interaction as ix  # noqa: E402
import permissions as p  # noqa: E402
import quick_actions as qa  # noqa: E402
import site_search as ss  # noqa: E402
import store_apps  # noqa: E402
import tool_registry as reg  # noqa: E402
import tools  # noqa: E402

STATE = kit.FakeBrain.STATE


class FakeWin:
    def __init__(self, windows=()):
        self.list = list(windows)
        self.calls = []

    def windows(self):
        return list(self.list)

    def work_area(self):
        return (0, 0, 1920, 1040)

    def show(self, hwnd, cmd):
        self.calls.append(("show", hwnd, cmd))
        return True

    def move(self, hwnd, x, y, w, h):
        self.calls.append(("move", hwnd, x, y, w, h))
        return True

    def front(self, hwnd):
        self.calls.append(("front", hwnd))
        return True

    def is_minimized(self, hwnd):
        return hwnd == 30

    def key(self, vk, up=False):
        self.calls.append(("key", vk, up))


WINDOWS = [(10, "chrome.exe", "YouTube - Google Chrome"), (20, "code.exe", "main.py - Visual Studio Code"),
           (30, "whatsapp.root.exe", "WhatsApp"), (40, "notepad.exe", "")]

# ---------------------------------------------------------------------------------------------------------------------
section("A. window / media / volume sentences")
for s, want in (("put chrome and vs code side by side", ("side_by_side", "chrome", "vscode")),
                ("chrome and whatsapp side by side", ("side_by_side", "chrome", "whatsapp")),
                ("maximize chrome", ("maximize", "chrome")), ("make vs code full screen", ("maximize", "vscode")),
                ("switch to whatsapp", ("focus", "whatsapp")), ("hide everything", ("desktop", "show")),
                ("show desktop", ("desktop", "show")), ("bring everything back", ("desktop", "restore")),
                ("pause", ("media", "play_pause")), ("pause the music", ("media", "play_pause")),
                ("next song", ("media", "next")), ("previous track", ("media", "previous")), ("skip", ("media", "next")),
                ("volume up", ("volume", "up", None)), ("turn it down", ("volume", "down", None)),
                ("mute", ("volume", "mute", None)), ("unmute the sound", ("volume", "unmute", None)),
                ("set volume to 40", ("volume", "set", 40)), ("volume 70 percent", ("volume", "set", 70)),
                ("awaz kam karo", ("volume", "down", None)), ("hey sammi louder", ("volume", "up", None))):
    check(f"parse {s!r}", dc.parse(s) == want, dc.parse(s))
for s in ("play gta 6 trailer on youtube", "set volume to 150", "close chrome", "maximize my productivity",
          "what is the volume", "put spotify and chrome side by side", "chrome and chrome side by side",
          "open chrome", "next week remind me", ""):
    check(f"not a desktop command: {s!r}", dc.parse(s) is None, dc.parse(s))

section("B. what the Windows layer is asked to do (fake)")
w = FakeWin(WINDOWS)
ok, msg = dc.side_by_side("chrome", "vscode", win=w)
check("side by side: left and right halves of the work area", ok and ("move", 10, 0, 0, 960, 1040) in w.calls
      and ("move", 20, 960, 0, 960, 1040) in w.calls, w.calls)
check("side by side: spoken result", msg == "Chrome on the left, VS Code on the right.")
w = FakeWin(WINDOWS)
check("a missing window is reported, nothing moved", dc.side_by_side("chrome", "steam", win=w)
      == (False, dc.MSG_NO_WINDOW.format(label="Steam")) and not any(c[0] == "move" for c in w.calls))
check("a window without a title is never used", dc.find_window("notepad", win=FakeWin(WINDOWS)) is None)
w = FakeWin(WINDOWS)
check("maximize", dc.maximize("vscode", win=w)[0] and ("show", 20, dc.SW_MAXIMIZE) in w.calls)
w = FakeWin(WINDOWS)
check("switch to a minimized window restores it first", dc.focus("whatsapp", win=w)[0]
      and w.calls[:2] == [("show", 30, dc.SW_RESTORE), ("front", 30)], w.calls)
w = FakeWin()
check("hide everything = Win+D", dc.show_desktop(win=w)[0] and [c[1] for c in w.calls] == [dc.VK_LWIN, dc.VK_D, dc.VK_D, dc.VK_LWIN])
w = FakeWin()
check("bring back = Win+Shift+M", dc.restore_all(win=w)[0] and [c[1] for c in w.calls if not c[2]] == [dc.VK_LWIN, dc.VK_SHIFT, dc.VK_M])
w = FakeWin()
check("media next = one key press", dc.media("next", win=w) == (True, "Next one.") and w.calls == [("key", 0xB0, False), ("key", 0xB0, True)])
w = FakeWin()
check("volume up = 5 presses (10%)", dc.volume("up", win=w)[0] and len([c for c in w.calls if not c[2]]) == 5)
w = FakeWin()
check("volume set 40 from 60 = 10 presses down", dc.volume("set", 40, win=w, read=lambda: (60, False))[0]
      and len([c for c in w.calls if not c[2] and c[1] == dc.VK["down"]]) == 10)
w = FakeWin()
check("mute when already muted: no key press", dc.volume("mute", win=w, read=lambda: (50, True)) == (True, "It's already muted.")
      and w.calls == [])
check("set without a reader is refused", dc.volume("set", 40, win=FakeWin())[0] is False)
check("an unknown app is never arranged", dc.maximize("spotify", win=FakeWin(WINDOWS)) == (False, dc.MSG_UNKNOWN_APP))

section("B2. outside the real app the REAL Windows layers are never used")
check("no fake given: volume refuses, nothing pressed", dc._win is None and dc.volume("up") == (False, dc.MSG_NOT_HERE))
check("no fake given: side by side / media / hide refuse", dc.side_by_side("chrome", "vscode") == (False, dc.MSG_NOT_HERE)
      and dc.media("next") == (False, dc.MSG_NOT_HERE) and dc.show_desktop() == (False, dc.MSG_NOT_HERE))
check("no fake given: a Store app is not launched", store_apps.open_app("camera") == (False, dc.MSG_NOT_HERE))
check("no fake given: no browser is opened", ss.open_search("google", "cricket") == (False, dc.MSG_NOT_HERE))
import whatsapp as wa  # noqa: E402
check("no fake given: WhatsApp is not opened and Enter is never pressed",
      wa.open_chat("+923001234567") == (False, wa.MSG_FAILED) and wa._press_enter() is None)

section("C. Store apps")
check("WhatsApp is found by name", store_apps.find("whatsapp") == "whatsapp" and store_apps.find("Whats App") == "whatsapp")
check("risky Store apps are NOT on the list", not any(k in store_apps.STORE_APPS for k in ("terminal", "quick_assist", "power_automate")))
started = []
check("open: Windows' app list with the fixed id, nothing else", store_apps.open_app("whatsapp", starter=started.append)
      == (True, "Opening WhatsApp.") and started == ["shell:AppsFolder\\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"])


def fail(_t):
    raise OSError("no")


check("a launch failure is reported", store_apps.open_app("camera", starter=fail)[0] is False)
check("every Store app is developer-trusted, nothing more", all(p.decide(f"open_store_app:{k}").level == p.TRUSTED
                                                                for k in store_apps.STORE_APPS)
      and p.decide("open_store_app:terminal").level != p.TRUSTED)

section("D. sites (D4) and search inside sites")
for key in ("instagram", "facebook", "whatsappweb", "twitter", "tiktok", "linkedin", "netflix", "chatgpt", "drive",
            "maps", "wikipedia", "amazon", "daraz"):
    check(f"site {key} is listed and developer-trusted", key in tools.SITES and p.decide(f"open_site:{key}").level == p.TRUSTED)
check("'open instagram' opens the site", (tools.match_action("open instagram") or {}).get("key") == "instagram")
check("'open whatsapp' is NOT the website (the Desktop app is meant)", tools.match_action("open whatsapp") is None)
check("'open whatsapp web' is the website", (tools.match_action("open whatsapp web") or {}).get("key") == "whatsappweb")
check("'open apps' / 'open my photos' are not new sites", tools.match_action("open apps") is None
      and tools.match_action("open my photos") is None)
check("every new action name passes the permission name rules (no underscores)",
      all(p.normalize_action_id(a) == a for a in p.DEV_TRUSTED))
check("'open google chrome' is still the Chrome app", tools.match_action("open google chrome")["key"] == "chrome")
for s, want in (("search cricket on google", ("google", "cricket")), ("search shoes on daraz", ("daraz", "shoes")),
                ("directions to lahore", ("directions", "lahore")), ("show me directions to the airport", ("directions", "the airport")),
                ("open cristiano's instagram", ("instagram", "cristiano")), ("daraz pe headphones search karo", ("daraz", "headphones")),
                ("look up python on wikipedia", ("wikipedia", "python")), ("find badshahi mosque on maps", ("maps", "badshahi mosque"))):
    check(f"site search {s!r}", ss.parse(s) == want, ss.parse(s))
for s in ("search cricket on youtube", "open instagram", "search my files for report", ""):
    check(f"not a site search: {s!r}", ss.parse(s) is None or ss.parse(s)[0] == "youtube" and False, ss.parse(s))
check("URL: encoded words after the fixed prefix", ss.search_url("daraz", "wireless headphones")
      == "https://www.daraz.pk/catalog/?q=wireless+headphones")
check("URL: tricks stay inside the query", ss.search_url("google", "a&b=c#d https://evil.example")
      .startswith("https://www.google.com/search?q=") and "&b=" not in ss.search_url("google", "a&b=c#d"))
check("URL: a line break just becomes a space", ss.search_url("google", "a\nb") == "https://www.google.com/search?q=a+b")
check("URL: hidden format characters refused, unknown site refused",
      ss.search_url("google", "a‮b") is None and ss.search_url("nope", "x") is None)
check("every search site is developer-trusted", all(p.decide(f"site_search:{k}").level == p.TRUSTED for k in ss.SEARCH_SITES))

section("E. the router offers the new tools")
names = {t["name"] for t in reg.TOOLS}
check("new tools", {"arrange_windows", "media_control", "change_volume", "search_site", "get_weather", "play_music"}
      <= names, names)
calls = reg.check_calls([("change_volume", {"action": "set", "level": 30})])
check("change_volume set 30 passes the check", calls and calls[0].args == {"action": "set", "level": 30}, calls)
check("a bad volume action is refused", reg.check_calls([("change_volume", {"action": "explode"})]) is None)
check("router: volume is no longer 'cannot do'", "changing the volume" not in reg.ROUTER_RULES)

# ---------------------------------------------------------------------------------------------------------------------
section("F. the real core (fake Windows, browser, VLC)")
FAKE = FakeWin(WINDOWS)
OPENED, STORE, MUSIC = [], [], []
real_search, real_store = ss.open_search, store_apps.open_app
PATCHES = ((dc, "_win", FAKE), (ss, "open_search", lambda k, q: real_search(k, q, opener=lambda u: OPENED.append(u) or True)),
           (store_apps, "open_app", lambda k: real_store(k, starter=STORE.append)),
           (dexter, "play_music", lambda core, session: dexter.__dict__["_real_play_music"](core, session, starter=MUSIC.append)),
           (qa, "_known_folder_path", lambda k: str(kit.DATA)),
           (qa, "open_folder_path", lambda path: (OPENED.append(path), (True, None))[1]))  # never a real Explorer
dexter._real_play_music = dexter.play_music
with kit.core_session(extra_patches=PATCHES) as s:
    s.handle_turn("put chrome and vs code side by side", ix.WAKE)
    check("side by side by voice: local, logged TRUSTED", STATE["routed"] == [] and s.spoken[-1] == "Chrome on the left, VS Code on the right."
          and ("window_arrange:side-by-side", "SUCCESS") in kit.audit(), (s.spoken, kit.audit()))
    FAKE.calls.clear()
    s.handle_turn("volume up", ix.WAKE)
    check("volume up by voice (D3): key presses, logged", s.spoken[-1] == "Volume up." and ("volume_change:up", "SUCCESS") in kit.audit())
    s.handle_turn("next song", ix.WAKE)
    check("next song", s.spoken[-1] == "Next one." and ("media_key:next", "SUCCESS") in kit.audit())
    s.handle_turn("hide everything", ix.WAKE)
    check("hide everything", s.spoken[-1] == "Everything is hidden.")
    s.handle_turn("open whatsapp", ix.WAKE)
    check("open WhatsApp (Store app) by voice", STORE == ["shell:AppsFolder\\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"]
          and s.spoken[-1] == "Opening WhatsApp." and ("open_store_app:whatsapp", "SUCCESS") in kit.audit(), s.spoken)
    STORE.clear()
    STATE["next"] = [kit.RouteReply("", [("open_app", {"name": "whatsapp"})])]
    s.handle_turn("could you get whatsapp up for me real quick", ix.WAKE)
    check("the brain's open_app with a Store app name opens the Store app", STORE and s.spoken[-1] == "Opening WhatsApp.",
          (STORE, s.spoken))
    STATE["routed"].clear()
    s.handle_turn("search shoes on daraz", ix.WAKE)
    check("search on Daraz opens Daraz's own search page", OPENED[-1] == "https://www.daraz.pk/catalog/?q=shoes"
          and s.spoken[-1] == "Searching Daraz for it.")
    s.handle_turn("directions to lahore", ix.WAKE)
    check("directions", OPENED[-1].startswith("https://www.google.com/maps/dir/?api=1&destination=lahore")
          and s.spoken[-1] == ss.MSG_DIRECTIONS)
    s.handle_turn("play my music", ix.WAKE)
    check("play my music -> Music folder with VLC's folder verb", MUSIC == [str(kit.DATA)] and s.spoken[-1] == dexter.MSG_MUSIC
          and ("play_music:vlc", "SUCCESS") in kit.audit(), (MUSIC, s.spoken))
    s.handle_turn("open instagram", ix.WAKE)
    check("open instagram (new approved site)", s.spoken[-1] == "Opening Instagram.")
    check("none of these needed Gemini", STATE["routed"] == [], STATE["routed"])
    STATE["next"] = [kit.RouteReply("", [("arrange_windows", {"action": "side_by_side", "app": "whatsapp", "second_app": "chrome"})])]
    s.handle_turn("can you put whatsapp next to chrome so I see both", ix.WAKE)
    check("the brain's arrange_windows runs the same action", s.spoken[-1] == "WhatsApp on the left, Chrome on the right.", s.spoken)
    STATE["next"] = [kit.RouteReply("", [("change_volume", {"action": "set", "level": 30})])]
    with mock.patch.object(kit.p, "DEFAULT_PATH", kit.p.DEFAULT_PATH):
        import laptop_control
        with mock.patch.object(laptop_control, "read_volume", lambda reader=None: (50, False)):
            s.handle_turn("make it a bit quieter, like thirty", ix.WAKE)
    check("the brain's change_volume set 30", s.spoken[-1] == "Volume set to about 30 percent.", s.spoken)

section("G. routines ('open my study setup') and 'close all games'")
for s_, want in (("open my study setup", "study"), ("start study mode", "study"), ("hey sammi open the gaming routine", "gaming"),
                 ("study setup kholo", "study")):
    check(f"routine request {s_!r}", dexter.parse_routine_request(s_) == want, dexter.parse_routine_request(s_))
check("not a routine request", dexter.parse_routine_request("open chrome") is None)
for s_ in ("close all games", "close my games", "games band karo"):
    check(f"close games {s_!r}", dexter.is_close_games(s_))
check("'close chrome' is not 'close all games'", not dexter.is_close_games("close chrome"))
with kit.core_session(extra_patches=PATCHES) as s:
    s.handle_turn("/routine add study: chrome, youtube, documents, whatsapp", ix.WAKE)
    check("a spoken /routine add is refused", s.spoken[-1] == dexter.MSG_SETTING_BY_VOICE)
    s.handle_turn("/routine add study: chrome, youtube, documents, whatsapp", ix.TYPED)
    check("typed /routine add saves the resolved steps", dexter.state(s).get("routines") == {
        "study": ["app:chrome", "site:youtube", "folder:documents", "store:whatsapp"]}, dexter.state(s).get("routines"))
    s.handle_turn("/routine add bad: chrome, flux capacitor", ix.TYPED)
    check("an unknown item is refused, nothing saved", "flux capacitor" in s.spoken[-1]
          and "bad" not in dexter.state(s).get("routines"))
    STORE.clear()
    STATE["routed"].clear()
    s.spoken.clear()
    s.handle_turn("open my study setup", ix.WAKE)
    check("'open my study setup' by voice: 'On it.', then every part opens through the gate (no Gemini)",
          s.spoken[0] == "On it." and "Opening Chrome." in s.spoken[1] and "Opening YouTube." in s.spoken[1]
          and "Opening Documents." in s.spoken[1] and "Opening WhatsApp." in s.spoken[1] and STORE
          and STATE["routed"] == [], s.spoken)
    s.handle_turn("/routine", ix.TYPED)
    check("/routine lists on screen", "study: chrome, youtube, documents, whatsapp" in s.ui.screen_text())
    s.handle_turn("open my gym setup", ix.WAKE)
    check("an unknown routine is not taken locally (normal handling)", STATE["routed"] == ["open my gym setup"], STATE["routed"])
    s.handle_turn("/routine remove study", ix.TYPED)
    check("/routine remove", dexter.state(s).get("routines") == {})

import sammi_core  # noqa: E402
CLOSED = []
targets_by_exe = {"c:\\games\\iw4sp.exe": ([1], [])}
GAME_PATCHES = PATCHES + (
    (sammi_core, "_close_target", lambda name: {"call of duty modern warfare 2": ("Call of Duty MW2", "c:\\games\\iw4sp.exe", None),
                                                "counter-strike 1.6": ("Counter-Strike 1.6", None, "refused"),
                                                "steam": ("Steam", None, "refused")}.get(name, (name, None, None))),
    (sammi_core.app_control, "find_app_windows", lambda exe, w, p: targets_by_exe.get(exe, ([], []))),
    # like the real one: None (= not an app SAMMI can identify) for any other name, e.g. "all games"
    (sammi_core, "handle_app_close", lambda name, *a: (CLOSED.append(name) or "I closed Call of Duty MW2.")
     if name in dexter.GAME_NAMES else None))
with kit.core_session(extra_patches=GAME_PATCHES) as s:
    s.handle_turn("close all games", ix.WAKE)
    check("close all games: the open, safely identified game goes through the close path (asks there)",
          CLOSED == ["call of duty modern warfare 2"] and s.spoken[-1].startswith("I closed Call of Duty MW2."), (CLOSED, s.spoken))
    check("...and the games SAMMI cannot close safely are named honestly", "Counter-Strike 1.6 and Steam" in s.spoken[-1])
    targets_by_exe.clear()
    CLOSED.clear()
    s.handle_turn("close all games", ix.WAKE)
    check("no game open: nothing closed, said so", CLOSED == [] and s.spoken[-1].startswith(dexter.MSG_NO_GAMES))

kit.finish("Dexter control")
