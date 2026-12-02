"""
test_live_command_fixes.py -- 2026-12-01 fixes after Umer's live test (approved by Umer before the change):
  A. sentences: "to chrome and vs court side by side", "and put VS Code side by side", "minimize your tab",
     "minimize this window", "play intro song", "open media player and play intro song" ...
  B. app names the speech-to-text mishears: "open cloud" -> Claude, "vs court" -> Visual Studio Code
  C. desktop_control (fake Windows layer): side by side waits for a just-opened window, one app next to the front
     window, minimize SAMMI / the front window / a known app's windows; never the real layer outside the app
  D. the real core: an app with no window is OPENED first (normal gate + log), then both are arranged; a refused open
     arranges nothing; "minimize chrome" works for a Chrome that SAMMI did not open
  E. local songs: parse, search (depth, media types only, hidden / link / cloud skipped, best match), play (default
     player, checked again, never outside the app); the file name is printed, never spoken or sent to Gemini
  F. internet off: a short spoken "offline" answer (cached phrase), the [error] line still printed
  G. permissions: the two new developer-trusted ids, and nothing else changed level
Run: python test_live_command_fixes.py
Safe: every Windows call is a fake, nothing is launched or opened (starters are recorders), Gemini is a fake, every
data file lives in a temp folder (dexter_testkit).
"""

import os
import tempfile
import types
from pathlib import Path
from unittest import mock

import dexter_testkit as kit
from dexter_testkit import check, section

import brain as brain_module  # noqa: E402
import desktop_control as dc  # noqa: E402
import dexter  # noqa: E402
import local_songs as ls  # noqa: E402
import permissions as p  # noqa: E402
import tools  # noqa: E402
import windows_apps as wa  # noqa: E402

STATE = kit.FakeBrain.STATE
ME = os.getpid()


class FakeWin:
    """A fake Windows layer: rows = [(hwnd, pid, exe, title)] front to back; minimized = set of hwnds."""

    def __init__(self, rows=(), minimized=()):
        self.rows = list(rows)
        self.minimized = set(minimized)
        self.calls = []

    def windows(self):
        return [(h, exe, title) for h, _pid, exe, title in self.rows]

    def app_windows(self):
        return list(self.rows)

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
        return hwnd in self.minimized

    def minimize_window(self, hwnd):
        self.calls.append(("minimize", hwnd))
        self.minimized.add(hwnd)
        return True

    def key(self, vk, up=False):
        self.calls.append(("key", vk, up))

    def moved(self):
        return [c for c in self.calls if c[0] == "move"]


SAMMI_W = (5, ME, "python.exe", "SAMMI")
CHROME_W = (10, 111, "chrome.exe", "Shareh - YouTube - Google Chrome")
CODE_W = (20, 222, "code.exe", "hello.html - Visual Studio Code")
CLAUDE_W = (30, 333, "claude.exe", "Claude")
EXPLORER_W = (40, 444, "explorer.exe", "AI videos - File Explorer")
OTHER_W = (50, 555, "spotify.exe", "Spotify Premium")

# ---------------------------------------------------------------------------------------------------------------------
section("A. sentences")
for s, want in (
        ("to chrome and vs court side by side", ("side_by_side", "chrome", "vscode")),  # Umer's real transcript
        ("open vs code and chrome side by side", ("side_by_side", "vscode", "chrome")),
        ("open youtube and vs code side by side", ("side_by_side", "youtube", "vscode")),
        ("and put vs code side by side", ("side_by_side_one", "vscode")),
        ("put VS Code side by side", ("side_by_side_one", "vscode")),
        ("hey sammi put claude next to it", ("side_by_side_one", "claude")),
        ("minimize your tab", ("minimize", "sammi")), ("minimize yourself", ("minimize", "sammi")),
        ("sammi minimize your window", ("minimize", "sammi")), ("minimise sammi", ("minimize", "sammi")),
        ("minimize this window", ("minimize", dc.FRONT)), ("minimize it", ("minimize", dc.FRONT)),
        ("minimize", ("minimize", dc.FRONT)), ("hide this window", ("minimize", dc.FRONT)),
        ("tab minimize karo", ("minimize", dc.FRONT)), ("minimize the tab", ("minimize", dc.FRONT)),
        ("minimize chrome", ("minimize", "chrome")), ("chrome minimize karo", ("minimize", "chrome")),
        ("minimize vs code", ("minimize", "vscode")), ("minimize cloud", ("minimize", "claude")),
        # unchanged sentences keep their old meaning
        ("put chrome and vs code side by side", ("side_by_side", "chrome", "vscode")),
        ("hide everything", ("desktop", "show")), ("minimize everything", ("desktop", "show")),
        ("play", ("media", "play_pause")), ("next song", ("media", "next"))):
    check(f"parse {s!r}", dc.parse(s) == want, dc.parse(s))
for s in ("put spotify side by side", "put sammi side by side", "minimize spotify", "hide", "chrome and chrome side by side",
          "minimize my productivity", "open chrome", "side by side", "put it side by side", ""):
    check(f"not a desktop command: {s!r}", dc.parse(s) is None, dc.parse(s))
for s, want in (("play intro song", ("intro", False)), ("play intro", ("intro", False)),
                ("open media player and play intro song", ("intro", True)), ("intro song chalao", ("intro", False)),
                ("hey sammi play the intro song please", ("intro", False)), ("open vlc and play shareh", ("shareh", True)),
                ("play shareh by talha anjum", ("shareh by talha anjum", False))):
    check(f"song request {s!r}", ls.parse(s) == want, ls.parse(s))
for s in ("play", "play music", "play my music", "play next song", "play the song", "play something", "play it again",
          "play despacito on youtube", "play gta 6 trailer on you tube", "open chrome", "what is playing", ""):
    check(f"not a song request: {s!r}", ls.parse(s) is None, ls.parse(s))

# ---------------------------------------------------------------------------------------------------------------------
section("B. misheard app names")
ROWS = [("Claude", "Claude_pzs8sxrjxfjjc!Claude", None, None),
        ("Visual Studio Code", "Microsoft.VisualStudioCode", "C:\\Users\\Test\\AppData\\Local\\Programs\\Microsoft VS Code\\Code.exe", None),
        ("Media Player", "Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic", None, None)]
cat = wa.Catalog(reader=lambda: ROWS)
for spoken, want in (("cloud", "Claude"), ("clawed", "Claude"), ("claude", "Claude"), ("cloud app", "Claude"),
                     ("vs court", "Visual Studio Code"), ("vs code", "Visual Studio Code"), ("bs code", "Visual Studio Code")):
    f = cat.find(spoken)
    check(f"'{spoken}' -> {want}", f.ok and f.label == want, f)
check("an unknown word is still not found (nothing guessed)", cat.find("clown").status == "not_found")
check("the spoken name only maps to an app that IS in Windows' list", wa.Catalog(reader=lambda: ROWS[1:]).find("cloud").status == "not_found")
check("desktop names: 'cloud' / 'vs court' are the Claude / VS Code windows", dc.app_key("cloud") == "claude"
      and dc.app_key("vs court") == "vscode" and dc.app_key("Claude app") == "claude")
check("extract_app_name keeps the misheard name ('open cloud' -> 'cloud')", tools.extract_app_name("open cloud") == "cloud")

# ---------------------------------------------------------------------------------------------------------------------
section("C. desktop_control with a fake Windows layer")
w = FakeWin([SAMMI_W, CHROME_W, CODE_W])
check("youtube = a browser window whose title says YouTube", dc.find_window("youtube", w) == 10
      and dc.find_window("youtube", FakeWin([(10, 111, "chrome.exe", "Gmail - Google Chrome")])) is None)
check("claude window found by claude.exe", dc.find_window("claude", FakeWin([CLAUDE_W])) == 30)
check("a window without a title is never used (find, side by side, minimize)",
      dc.find_window("chrome", FakeWin([(12, 113, "chrome.exe", "")])) is None
      and dc.minimize("chrome", win=FakeWin([(12, 113, "chrome.exe", "")])) == (False, dc.MSG_NO_WINDOW.format(label="Chrome")))

w, clock = FakeWin([SAMMI_W, CHROME_W]), {"t": 0.0}


def fake_sleep(s):
    clock["t"] += s
    if clock["t"] >= 1.0 and CODE_W not in w.rows:
        w.rows.append(CODE_W)  # VS Code's window appears about 1 s after it was opened


ok, msg = dc.side_by_side("chrome", "vscode", win=w, wait_s=12, sleep=fake_sleep, clock=lambda: clock["t"])
check("side by side waits for a window that is just opening, then arranges both", ok and ("move", 10, 0, 0, 960, 1040) in w.calls
      and ("move", 20, 960, 0, 960, 1040) in w.calls and msg == "Chrome on the left, VS Code on the right.", (msg, w.calls))
check("...it looked again every 0.3 s and stopped as soon as the window was there", 1.0 <= clock["t"] < 1.5, clock)
w, clock = FakeWin([CHROME_W]), {"t": 0.0}
ok, msg = dc.side_by_side("chrome", "vscode", win=w, wait_s=2, sleep=lambda s: clock.__setitem__("t", clock["t"] + s),
                          clock=lambda: clock["t"])
check("a window that never comes: honest answer after the wait, nothing moved",
      (ok, msg) == (False, dc.MSG_NO_WINDOW.format(label="VS Code")) and w.moved() == [] and clock["t"] < 3)
w = FakeWin([CHROME_W])
check("without wait_s (the old call) nothing is waited for", dc.side_by_side("chrome", "vscode", win=w,
      sleep=lambda s: (_ for _ in ()).throw(AssertionError("slept")))[0] is False)
check("the same window twice is refused", dc.side_by_side("chrome", "youtube", win=FakeWin([CHROME_W]))
      == (False, dc.MSG_NO_OTHER_WINDOW.format(label="Chrome")))

w = FakeWin([SAMMI_W, CODE_W, CHROME_W, EXPLORER_W])  # VS Code just opened (in front), SAMMI above everything
ok, msg = dc.side_by_side_one("vscode", win=w)
check("one app: the front window that is not SAMMI and not VS Code on the left, VS Code on the right",
      ok and ("move", 10, 0, 0, 960, 1040) in w.calls and ("move", 20, 960, 0, 960, 1040) in w.calls
      and msg == "Chrome on the left, VS Code on the right." and not any(c[1] == 5 for c in w.calls), (msg, w.calls))
w = FakeWin([CODE_W, OTHER_W])
check("an unknown program in front is used, and named only as 'your other window'",
      dc.side_by_side_one("vscode", win=w) == (True, "Your other window on the left, VS Code on the right.") and ("move", 50, 0, 0, 960, 1040) in w.calls)
w = FakeWin([SAMMI_W, CODE_W])
check("no other window: says so, nothing moved", dc.side_by_side_one("vscode", win=w)
      == (False, dc.MSG_NO_OTHER_WINDOW.format(label="VS Code")) and w.moved() == [])
check("SAMMI itself is never 'put side by side'", dc.side_by_side_one("sammi", win=FakeWin([SAMMI_W, CHROME_W]))
      == (False, dc.MSG_UNKNOWN_APP))

w = FakeWin([SAMMI_W, (6, ME, "python.exe", "SAMMI - settings"), CHROME_W])
check("minimize SAMMI: only SAMMI's own windows (this process)", dc.minimize("sammi", win=w) == (True, dc.MSG_SELF_MINIMIZED)
      and w.calls == [("minimize", 5), ("minimize", 6)], w.calls)
check("minimize SAMMI with no SAMMI window: says so", dc.minimize("sammi", win=FakeWin([CHROME_W]))
      == (False, dc.MSG_NOTHING_TO_MINIMIZE))
w = FakeWin([SAMMI_W, CHROME_W, CODE_W])
check("minimize this window: the front window that is not SAMMI", dc.minimize(dc.FRONT, win=w) == (True, "Minimized Chrome.")
      and w.calls == [("minimize", 10)], w.calls)
check("...again: the next one (an already minimized window is skipped)", dc.minimize(dc.FRONT, win=w) == (True, "Minimized VS Code.")
      and w.calls[-1] == ("minimize", 20))
check("...an unknown program: 'the window', its title is never spoken", dc.minimize(dc.FRONT, win=FakeWin([SAMMI_W, OTHER_W]))
      == (True, "Minimized the window."))
check("...nothing but SAMMI: says so, SAMMI is not minimized", dc.minimize(dc.FRONT, win=FakeWin([SAMMI_W]))
      == (False, dc.MSG_NOTHING_TO_MINIMIZE))
w = FakeWin([SAMMI_W, (11, 112, "chrome.exe", "Gmail - Google Chrome"), CHROME_W, CODE_W])
check("minimize chrome: every open Chrome window, nothing else", dc.minimize("chrome", win=w) == (True, "Minimized Chrome.")
      and w.calls == [("minimize", 11), ("minimize", 10)], w.calls)
check("minimize an app with no window: honest answer", dc.minimize("claude", win=FakeWin([CHROME_W]))
      == (False, dc.MSG_NO_WINDOW.format(label="Claude")))
check("minimize an unknown app: refused", dc.minimize("spotify", win=FakeWin([OTHER_W])) == (False, dc.MSG_UNKNOWN_APP))
check("minimize never closes: no close / key call at all", all(c[0] == "minimize" for c in w.calls))

check("outside the real app: nothing is minimized or arranged (no fake given)", dc._win is None
      and dc.minimize("sammi") == (False, dc.MSG_NOT_HERE) and dc.minimize(dc.FRONT) == (False, dc.MSG_NOT_HERE)
      and dc.side_by_side_one("vscode") == (False, dc.MSG_NOT_HERE)
      and dc.side_by_side("chrome", "vscode", wait_s=5) == (False, dc.MSG_NOT_HERE))

# ---------------------------------------------------------------------------------------------------------------------
section("D. the real core")


def with_win(fake):
    return (dc, "_win", fake)


def opener_adding(fake, row):
    def open_dev(action, tracker):
        if row not in fake.rows:
            fake.rows.insert(0, row)
        return True, f"Opening {action['label']}."
    return open_dev


import sammi_core  # noqa: E402  (after the testkit's blocker)

fake = FakeWin([SAMMI_W, CODE_W])
with kit.core_session(extra_patches=[with_win(fake), (sammi_core, "_open_developer_app", opener_adding(fake, CHROME_W))]) as s:
    s.handle_turn("open vs code and chrome side by side", kit.ix.WAKE)
    check("Chrome had no window: it is opened first, then both are arranged",
          s.spoken[-1] == "VS Code on the left, Chrome on the right." and ("move", 20, 0, 0, 960, 1040) in fake.calls
          and ("move", 10, 960, 0, 960, 1040) in fake.calls, (s.spoken, fake.calls))
    check("logged: open_app:chrome, then window_arrange:side-by-side; Gemini never asked",
          ("open_app:chrome", "SUCCESS") in kit.audit() and ("window_arrange:side-by-side", "SUCCESS") in kit.audit()
          and STATE["routed"] == [], kit.audit())

fake = FakeWin([SAMMI_W, CHROME_W, CODE_W])
opened = []
with kit.core_session(extra_patches=[with_win(fake), (sammi_core, "_open_developer_app",
                                                      lambda a, t: (opened.append(a["key"]), (True, "x"))[1])]) as s:
    s.handle_turn("to chrome and vs court side by side", kit.ix.WAKE)
    check("both already open: nothing is opened, Umer's misheard sentence arranges Chrome and VS Code",
          opened == [] and s.spoken[-1] == "Chrome on the left, VS Code on the right.", (opened, s.spoken))

fake = FakeWin([SAMMI_W, CHROME_W])
NOT_FOUND = types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None, target=None,
                                  reason="I could not find an app with that name on this laptop.", entry=None, candidates=[])
with kit.core_session(extra_patches=[with_win(fake), (sammi_core, "find_app", lambda n: ("installed", NOT_FOUND))]) as s:
    s.handle_turn("put chrome and claude side by side", kit.ix.WAKE)
    check("an app that cannot be opened: that answer, nothing arranged, no side-by-side action",
          s.spoken[-1] == NOT_FOUND.reason and fake.moved() == [] and
          not any(a == "window_arrange:side-by-side" for a, _r in kit.audit()), (s.spoken, kit.audit()))

YT_W = (60, 666, "chrome.exe", "YouTube - Google Chrome")
fake = FakeWin([SAMMI_W, (11, 112, "chrome.exe", "Gmail - Google Chrome"), CODE_W])
with kit.core_session(extra_patches=[with_win(fake), (sammi_core, "_open_developer_app", opener_adding(fake, YT_W))]) as s:
    s.handle_turn("open youtube and vs code side by side", kit.ix.WAKE)
    check("'open youtube and vs code side by side': YouTube is opened (open_site:youtube), then YouTube left, VS Code right",
          s.spoken[-1] == "YouTube on the left, VS Code on the right." and ("move", 60, 0, 0, 960, 1040) in fake.calls
          and ("move", 20, 960, 0, 960, 1040) in fake.calls and ("open_site:youtube", "SUCCESS") in kit.audit()
          and STATE["routed"] == [], (s.spoken, fake.calls))

fake = FakeWin([SAMMI_W, CHROME_W, CODE_W])
with kit.core_session(extra_patches=[with_win(fake)]) as s:
    s.handle_turn("and put vs code side by side", kit.ix.WAKE)
    check("'and put VS Code side by side' after 'open youtube': YouTube (Chrome) left, VS Code right",
          s.spoken[-1] == "Chrome on the left, VS Code on the right." and ("move", 10, 0, 0, 960, 1040) in fake.calls, (s.spoken, fake.calls))

fake = FakeWin([SAMMI_W, CHROME_W])
with kit.core_session(extra_patches=[with_win(fake)]) as s:
    s.handle_turn("minimize chrome", kit.ix.WAKE)
    check("'minimize chrome' for a Chrome SAMMI did not open: minimized, no question, logged window_arrange:minimize",
          fake.calls == [("minimize", 10)] and s.spoken[-1] == "Minimized Chrome." and s.ui.questions() == []
          and ("window_arrange:minimize", "SUCCESS") in kit.audit(), (fake.calls, s.spoken, kit.audit()))
    s.handle_turn("minimize your tab", kit.ix.WAKE)
    check("'minimize your tab': SAMMI's own window", fake.calls[-1] == ("minimize", 5) and s.spoken[-1] == dc.MSG_SELF_MINIMIZED)
    s.handle_turn("restore chrome", kit.ix.TYPED)
    check("restore keeps the M5.3 rule (only windows SAMMI opened)", "I can only restore" in kit.audit_text()
          and fake.calls[-1] == ("minimize", 5))
    check("Gemini never asked", STATE["routed"] == [])
fake = FakeWin([SAMMI_W])
with kit.core_session(extra_patches=[with_win(fake)]) as s:
    s.handle_turn("minimize chrome", kit.ix.TYPED)
    check("no Chrome window open: honest answer, nothing touched", s.spoken[-1] == dc.MSG_NO_WINDOW.format(label="Chrome")
          and fake.calls == [])
with kit.core_session() as s:
    s.handle_turn("minimize chrome", kit.ix.TYPED)
    check("outside the real app the M5.3 refusal stays exactly as before", "I can only minimize" in s.spoken[-1], s.spoken)

# ---------------------------------------------------------------------------------------------------------------------
section("E. local songs")
TMP = Path(tempfile.mkdtemp(prefix="sammi_songs_t_"))
music, downloads, desktop = TMP / "Music", TMP / "Downloads", TMP / "Desktop"
for d in (music / "Albums" / "Old", downloads, desktop / "a" / "b" / "c" / "d"):
    d.mkdir(parents=True, exist_ok=True)
(music / "36. INTRO.mp3").write_bytes(b"x")
(music / "Albums" / "Old" / "intro remix extended.mp3").write_bytes(b"x")
(downloads / "intro.exe").write_bytes(b"x")          # never a program
(downloads / "intro.lnk").write_bytes(b"x")          # never a shortcut
(downloads / "Intro Video.mp4").write_bytes(b"x")
(desktop / "a" / "b" / "c" / "d" / "deep intro.mp3").write_bytes(b"x")  # deeper than 3 folders
(downloads / "Shareh - Talha Anjum.m4a").write_bytes(b"x")
ROOTS = [("music", str(music)), ("videos", None), ("downloads", str(downloads)), ("desktop", str(desktop))]
check("best match: fewest extra words, Music first", ls.find_song("intro", roots=ROOTS) == str(music / "36. INTRO.mp3"))
check("words in any order / case", ls.find_song("talha anjum shareh", roots=ROOTS) == str(downloads / "Shareh - Talha Anjum.m4a"))
check("a program or shortcut with the name is never chosen; nothing found -> None",
      ls.find_song("intro", roots=[("downloads", str(downloads))]) == str(downloads / "Intro Video.mp4")
      and ls.find_song("despacito", roots=ROOTS) is None)
check("deeper than 3 folders is not searched", ls.find_song("deep intro", roots=ROOTS) is None)
check("a missing folder is skipped", ls.find_song("intro", roots=[("music", str(TMP / "nope"))]) is None)
hidden = TMP / "Hidden"
hidden.mkdir(exist_ok=True)
(hidden / "intro hidden.mp3").write_bytes(b"x")
real_bad = ls._bad_attrs
with mock.patch.object(ls, "_bad_attrs", lambda st: real_bad(st) or st.st_size == 7):
    (hidden / "intro cloud.mp3").write_bytes(b"1234567")
    check("hidden / system / link / cloud placeholder files are skipped (attribute check)",
          ls.find_song("cloud", roots=[("music", str(hidden))]) is None and not ls.file_ok(str(hidden / "intro cloud.mp3")))
ticks = {"t": 0.0}
check("the search stops after its time budget", ls.find_song("intro", roots=ROOTS,
      clock=lambda: ticks.__setitem__("t", ticks["t"] + 5) or ticks["t"]) is None)
started = []
check("play: opened with its default player through the starter only",
      ls.play(str(music / "36. INTRO.mp3"), starter=started.append) == (True, ls.MSG_PLAYING) and started == [str(music / "36. INTRO.mp3")])
check("play: checked again right before (gone / not media -> refused, nothing opened)",
      ls.play(str(music / "gone.mp3"), starter=started.append) == (False, ls.MSG_FAILED)
      and ls.play(str(downloads / "intro.exe"), starter=started.append) == (False, ls.MSG_FAILED) and len(started) == 1)
check("play: outside the real app nothing is opened", ls.play(str(music / "36. INTRO.mp3")) == (False, dc.MSG_NOT_HERE))

with kit.core_session(extra_patches=[(ls, "find_song", lambda q: str(music / "36. INTRO.mp3") if q == "intro" else None),
                                     (ls, "play", lambda path, starter=None: (started.append(path), (True, ls.MSG_PLAYING))[1])]) as s:
    started.clear()
    out = []
    with mock.patch.object(sammi_core, "_out", lambda *a, **k: out.append(" ".join(map(str, a)))):
        s.handle_turn("open media player and play intro song", kit.ix.WAKE)
    check("'open media player and play intro song': that file is played, no Gemini",
          started == [str(music / "36. INTRO.mp3")] and s.spoken[-1] == ls.MSG_PLAYING and STATE["routed"] == [], (started, s.spoken))
    check("the file name is printed on the screen, never spoken", any("36. INTRO.mp3" in line for line in out)
          and not any("INTRO" in t for t in s.spoken), (out, s.spoken))
    check("logged as play_song:local (trusted, no question)", ("play_song:local", "SUCCESS") in kit.audit() and s.ui.questions() == [])
    s.handle_turn("play despacito", kit.ix.WAKE)
    check("no such file: the sentence goes on as before (the brain decides, e.g. YouTube)", STATE["routed"] == ["play despacito"],
          STATE["routed"])
    check("no song file name ever reached Gemini", not any("INTRO" in r for r in STATE["routed"]))

# ---------------------------------------------------------------------------------------------------------------------
section("F. internet off")
OFFLINE = brain_module.BrainError("No answer from Gemini: I could not reach Gemini (no connection). Check the internet and "
                                  "try again. [[Errno 11001] getaddrinfo failed]")


def route_raising(error):
    def route(self, text, spoken=False):
        STATE["routed"].append(text)
        raise error
    return route


played = []
with kit.core_session(extra_patches=[(kit.FakeBrain, "route", route_raising(OFFLINE)),
                                     (ls, "find_song", lambda q: str(music / "36. INTRO.mp3") if q == "intro" else None),
                                     (ls, "play", lambda path, starter=None: (played.append(path), (True, ls.MSG_PLAYING))[1])]) as s:
    out = []
    with mock.patch.object(sammi_core, "_out", lambda *a, **k: out.append(" ".join(map(str, a)))):
        s.handle_turn("what is the capital of france", kit.ix.WAKE)
    check("offline: a short spoken answer", s.spoken[-1:] == [sammi_core.MSG_OFFLINE], s.spoken)
    check("...and the [error] line is still printed as before", any("[error] No answer from Gemini" in o for o in out), out)
    s.handle_turn("play intro song", kit.ix.WAKE)
    check("offline: a local song still plays (no Gemini needed)", played == [str(music / "36. INTRO.mp3")]
          and s.spoken[-1] == ls.MSG_PLAYING and STATE["routed"] == ["what is the capital of france"], (played, STATE["routed"]))
    s.handle_turn("play despacito", kit.ix.WAKE)
    check("offline: a song that is not on the laptop -> Gemini cannot be reached -> the offline answer",
          s.spoken[-1:] == [sammi_core.MSG_OFFLINE])
with kit.core_session(extra_patches=[(kit.FakeBrain, "route", route_raising(brain_module.BrainError("No answer from Gemini: busy")))]) as s:
    s.handle_turn("what is the capital of france", kit.ix.WAKE)
    check("another Gemini error (busy, timeout): unchanged, nothing new spoken", sammi_core.MSG_OFFLINE not in s.spoken, s.spoken)
check("the offline sentence is short enough to be cached as audio while online",
      sammi_core.MSG_OFFLINE in sammi_core.fixed_speech_phrases() and len(sammi_core.MSG_OFFLINE) <= 80)
check("the new fixed replies are cached too", dc.MSG_SELF_MINIMIZED in dexter.fixed_phrases() and ls.MSG_PLAYING in dexter.fixed_phrases())
check("is_offline_error only for 'no connection'", sammi_core.is_offline_error(OFFLINE)
      and not sammi_core.is_offline_error(brain_module.BrainError("No answer from Gemini: Gemini is busy (503/429)")))

# ---------------------------------------------------------------------------------------------------------------------
section("G. permissions")
check("window_arrange:minimize and play_song:local are developer-trusted",
      p.decide("window_arrange:minimize").level == p.TRUSTED and p.decide("play_song:local").level == p.TRUSTED)
check("other names of these kinds are NOT trusted", p.decide("window_arrange:close").level != p.TRUSTED
      and p.decide("play_song:any").level != p.TRUSTED)
check("closing stays SENSITIVE, minimize of SAMMI-owned windows unchanged", p.decide("app_close:chrome").level == p.SENSITIVE
      and p.decide("window_minimize:chrome").level == p.TRUSTED)

kit.finish("December 1 fix")
