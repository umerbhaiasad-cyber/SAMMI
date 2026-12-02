"""
test_quick_actions.py -- 2026-11-26 (Umer, after the Dexter video): open a folder by voice, play a YouTube video,
fresh answers from news headlines, and the short "On it." / "Let me check." acknowledgements.
Run: python test_quick_actions.py
Safe: no folder, browser or network is really used (every opener / fetch is a fake), Gemini is a fake, data lives in
temp folders, nothing is spoken. The REAL sammi_core, permissions, permission gate, action log and tool executor run.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock


class _Blocker:
    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice"}:
            raise ImportError(f"blocked in tests: {name}")
        return None


sys.meta_path.insert(0, _Blocker())
os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY") or "test-key-not-real"
os.environ.pop("SAMMI_BRAIN", None)
os.environ.pop("SAMMI_THINKING", None)
os.environ.pop("SAMMI_WEB_SEARCH", None)

import action_log  # noqa: E402
import brain as brain_module  # noqa: E402
import drafts  # noqa: E402
import interaction as ix  # noqa: E402
import memory  # noqa: E402
import permissions as p  # noqa: E402
import privacy_context  # noqa: E402
import quick_actions as qa  # noqa: E402
import settings  # noqa: E402
import tool_executor  # noqa: E402
import tool_registry as reg  # noqa: E402
import tools  # noqa: E402
import web_lookup  # noqa: E402

passed = failed = 0
REAL_OUT = sys.stdout


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}", file=REAL_OUT)
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}", file=REAL_OUT)


# ---------------------------------------------------------------------------------------------------------------------
print("\n== A. folder requests are recognised strictly")
for sentence, want in (("open downloads", "downloads"), ("downloads folder kholo", "downloads"),
                       ("show my documents", "documents"), ("open the desktop folder", "desktop"),
                       ("pictures kholo", "pictures"), ("Hey SAMMI, open music folder please", "music"),
                       ("open my download folder", "downloads"), ("videos folder open karo", "videos"),
                       ("open photos", "pictures"), ("zara documents dikhao", "documents")):
    got = qa.parse_open_folder(sentence)
    check(f"folder: {sentence!r} -> {want}", got is not None and qa.standard_folder_key(got[0]) == want, got)
for sentence in ("delete a.txt from downloads", "find files report in downloads", "what is in my downloads",
                 "create folder x in downloads", ""):
    check(f"not a plain open-folder request: {sentence!r}", qa.parse_open_folder(sentence) is None,
          qa.parse_open_folder(sentence))
for sentence in ("open chrome", "open downloads and chrome", "open youtube"):
    got = qa.parse_open_folder(sentence)
    check(f"not a standard folder: {sentence!r}", got is None or qa.standard_folder_key(got[0]) is None, got)
check("'folder' word is reported", qa.parse_open_folder("open work folder") == ("work", True))

print("\n== A2. 2026-11-27 live test: misheard wake words and extra words stay local")
for sentence in ("hey semi open downloads", "sami open downloads", "semi downloads folder kholo",
                 "hey sammy open my downloads yaar"):
    got = qa.parse_open_folder(sentence)
    check(f"wake-word leftovers: {sentence!r}", got is not None and qa.standard_folder_key(got[0]) == "downloads", got)
for sentence, want in (("open downloads like downloads folder", "downloads"), ("uh open my downloads folder please", "downloads"),
                       ("hey semi open downloads like downloads", "downloads"), ("documents kholo yaar documents", "documents")):
    check(f"loose: {sentence!r} -> {want}", qa.loose_folder_key(sentence) == want, qa.loose_folder_key(sentence))
for sentence in ("open spotify music", "open downloads and chrome", "delete my downloads folder", "move downloads",
                 "open downloads and documents", "play music on youtube", "what is in downloads",
                 "open the downloads folder and then show me the documents please now"):
    check(f"loose refuses: {sentence!r}", qa.loose_folder_key(sentence) is None, qa.loose_folder_key(sentence))
check("youtube with wake-word leftovers", qa.parse_youtube_request("hey sami play gta 6 trailer on youtube")
      == ("gta 6 trailer", False))
check("every standard folder has aliases and a Windows id",
      set(qa.FOLDER_ALIASES) == set(qa._KNOWN_FOLDER_IDS) == set(p.OPEN_FOLDER_STANDARD))

print("\n== B. folder paths and opening (fake Explorer)")
TMP = Path(tempfile.mkdtemp(prefix="sammi_quick_t_"))
(TMP / "Downloads").mkdir()
(TMP / "file.txt").write_text("x", encoding="utf-8")
check("Windows' own path is used when it exists",
      qa.standard_folder_path("downloads", known=lambda k: str(TMP / "Downloads")) == str(TMP / "Downloads"))
check("fallback to <home>\\Downloads", qa.standard_folder_path("downloads", known=lambda k: None, home=TMP)
      == str(TMP / "Downloads"))
check("a missing folder gives None", qa.standard_folder_path("music", known=lambda k: None, home=TMP) is None)
opened = []
ok, msg = qa.open_folder_path(str(TMP / "Downloads"), starter=opened.append)
check("an existing folder is opened once", ok and opened == [str(TMP / "Downloads")], (ok, msg, opened))
opened.clear()
ok, msg = qa.open_folder_path(str(TMP / "file.txt"), starter=opened.append)
check("a FILE is never opened", not ok and opened == [] and msg == qa.MSG_FOLDER_MISSING)
for bad in (str(TMP / "nope"), "relative\\path", "\\\\server\\share", None, "C:\\x\\..\\Windows", str(TMP) + "\\a\x00"):
    opened.clear()
    ok, _m = qa.open_folder_path(bad, starter=opened.append)
    check(f"refused path: {bad!r}", not ok and opened == [])


def boom(_p):
    raise OSError("nope")


check("an Explorer failure is reported", qa.open_folder_path(str(TMP / "Downloads"), starter=boom)
      == (False, qa.MSG_FOLDER_FAILED))

print("\n== C. permissions for open_folder and play_youtube")
check("standard folder -> TRUSTED", p.decide("open_folder:downloads").level == p.TRUSTED)
check("every standard folder -> TRUSTED", all(p.decide(f"open_folder:{k}").level == p.TRUSTED
                                             for k in p.OPEN_FOLDER_STANDARD))
check("unknown folder -> DENIED", p.decide("open_folder:windows").level == p.DENIED)
check("authorized folder -> TRUSTED", p.decide("open_folder:work", {"folder_access:work": "c:\\w"}).level == p.TRUSTED)
check("authorized for SEARCH does not mean another folder", p.decide("open_folder:other",
                                                                     {"folder_access:work": "c:\\w"}).level == p.DENIED)
check("open_folder is not sensitive, not persistable", "open_folder" not in p.SENSITIVE_KINDS | p.PERSISTABLE_KINDS)
check("play_youtube:video -> TRUSTED", p.decide("play_youtube:video").level == p.TRUSTED)
check("other play_youtube names -> UNKNOWN", p.decide("play_youtube:evil").level == p.UNKNOWN)
check("folder search rules unchanged", p.decide("folder_search:all").level == p.DENIED)

print("\n== D. YouTube requests are recognised")
for sentence, want in (("play crimson desert trailer on youtube", ("crimson desert trailer", False)),
                       ("youtube pe arijit singh ke gaane chalao", ("arijit singh ke gaane", False)),
                       ("imagine dragons believer youtube par lagao", ("imagine dragons believer", False)),
                       ("youtube play never gonna give you up", ("never gonna give you up", False)),
                       ("search lofi music on youtube", ("lofi music", True)),
                       ("Hey SAMMI, play the GTA 6 trailer on YouTube please", ("the gta 6 trailer", False))):
    got = qa.parse_youtube_request(sentence)
    check(f"youtube: {sentence!r}", got == want, got)
for sentence in ("open youtube", "youtube kholo", "play music", "play it on youtube", "what is youtube", ""):
    check(f"not a video request: {sentence!r}", qa.parse_youtube_request(sentence) is None,
          qa.parse_youtube_request(sentence))

print("\n== E. only YouTube watch / search pages can be opened")
check("watch page ok", qa.safe_youtube_url("https://www.youtube.com/watch?v=YHhwdyWkwTQ"))
check("search page ok", qa.safe_youtube_url(qa.search_url("crimson desert trailer")))
for bad in ("https://evil.example/watch?v=YHhwdyWkwTQ", "http://www.youtube.com/watch?v=YHhwdyWkwTQ",
            "https://www.youtube.com/watch?v=YHhwdyWkwTQ&x=javascript:1", "https://www.youtube.com.evil.io/watch?v=a",
            "https://www.youtube.com/watch?v=short", "file:///C:/Windows", None, "https://www.youtube.com/redirect?q=x"):
    check(f"refused url: {bad!r}", not qa.safe_youtube_url(bad))
check("search words are URL-encoded", qa.search_url("a&b c") == "https://www.youtube.com/results?search_query=a%26b+c")

PAGE = ('xx "videoRenderer":{"videoId":"YHhwdyWkwTQ","thumbnail":{},"title":{"runs":[{"text":"Crimson Desert - '
        'Launch Trailer \\u0026 more"}]} yy "videoRenderer":{"videoId":"AAAAAAAAAAA"')
check("first normal video + its title", qa.find_first_video("x", fetch=lambda u: PAGE)
      == ("YHhwdyWkwTQ", "Crimson Desert - Launch Trailer & more"), qa.find_first_video("x", fetch=lambda u: PAGE))
check("newer layout: first watch target", qa.find_first_video("x", fetch=lambda u: '"watchEndpoint":{"videoId":'
                                                                                  '"q-RP99S_qK0","x"')
      == ("q-RP99S_qK0", ""))
check("no video -> None", qa.find_first_video("x", fetch=lambda u: "<html>") == (None, ""))


def offline(_u):
    raise OSError("no internet")


check("no internet -> None (no crash)", qa.find_first_video("x", fetch=offline) == (None, ""))


class FakeResponse:
    """A results page delivered in 64 KB pieces; each read moves a fake clock by `step` seconds."""

    def __init__(self, body, clock, step, final_url=None):
        self.body, self.pos, self.clock, self.step, self.reads = body, 0, clock, step, 0
        self.final_url = final_url or qa.search_url("x")

    def geturl(self):
        return self.final_url

    def read(self, n):
        self.reads += 1
        self.clock[0] += self.step
        out = self.body[self.pos:self.pos + n]
        self.pos += n
        return out

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


big = b"x" * 900_000 + PAGE.encode() + b"y" * 600_000
clock = [0.0]
resp = FakeResponse(big, clock, 0.01)
with mock.patch.object(qa.urllib.request, "urlopen", lambda req, timeout: resp):
    page = qa._fetch_page(qa.search_url("x"), clock=lambda: clock[0])
check("page read stops soon after the first video (not the whole 1.5 MB)",
      "YHhwdyWkwTQ" in page and len(page) < 1_000_000, len(page))
clock = [0.0]
resp = FakeResponse(big, clock, 1.0)  # a very slow connection: 1 s per piece
with mock.patch.object(qa.urllib.request, "urlopen", lambda req, timeout: resp):
    page = qa._fetch_page(qa.search_url("x"), clock=lambda: clock[0])
check("a slow connection is cut at the deadline (no 30 s wait)", resp.reads <= qa.FETCH_DEADLINE_S + 1
      and "YHhwdyWkwTQ" not in page, resp.reads)
with mock.patch.object(qa.urllib.request, "urlopen",
                       lambda req, timeout: FakeResponse(big, [0.0], 0.0, final_url="https://consent.youtube.com/x")):
    check("a redirect (consent page) counts as not found", qa._fetch_page(qa.search_url("x")) == "")
seen_urls = []
fetched = []
ok, msg = qa.play_youtube("crimson desert", fetch=lambda u: fetched.append(u) or PAGE,
                          opener=lambda u: seen_urls.append(u) or True)
check("play: the watch page of the first video opens", ok and msg == qa.MSG_PLAYING
      and seen_urls == ["https://www.youtube.com/watch?v=YHhwdyWkwTQ"], (ok, msg, seen_urls))
check("play: only YouTube's search page was asked", fetched == [qa.search_url("crimson desert")], fetched)
seen_urls.clear()
ok, msg = qa.play_youtube("crimson desert", fetch=offline, opener=lambda u: seen_urls.append(u) or True)
check("play offline: the search page opens instead", ok and msg == qa.MSG_SEARCH_PAGE
      and seen_urls == [qa.search_url("crimson desert")], (ok, msg, seen_urls))
seen_urls.clear()
fetched.clear()
ok, msg = qa.play_youtube("lofi", search_page=True, fetch=lambda u: fetched.append(u) or PAGE,
                          opener=lambda u: seen_urls.append(u) or True)
check("search_page: no lookup, the search page opens", ok and fetched == [] and seen_urls == [qa.search_url("lofi")])
for bad in ("", "x" * 201, "a\x00b", "a\u202eb", None):
    seen_urls.clear()
    ok, _m = qa.play_youtube(bad, fetch=lambda u: PAGE, opener=lambda u: seen_urls.append(u) or True)
    check(f"bad search words refused: {bad!r:.20}", not ok and seen_urls == [])
check("browser refused -> failure", qa.play_youtube("x", fetch=lambda u: PAGE, opener=lambda u: False)
      == (False, qa.MSG_YT_FAILED))

print("\n== F. news headlines (fake feeds)")
RSS = ("<?xml version='1.0'?><rss version='2.0'><channel><title>t</title>"
       "<item><title>Hytale is the most-watched game on Twitch - PC Gamer</title><link>https://news.example/a</link>"
       "<pubDate>Tue, 25 Nov 2026</pubDate><source url='https://pcgamer.com'>PC Gamer</source></item>"
       "<item><title>bad link</title><link>javascript:alert(1)</link></item>"
       "<item><title>&lt;b&gt;GTA 6&lt;/b&gt; breaks records</title><link>https://news.example/b</link></item>"
       "</channel></rss>")
found = web_lookup.parse_feed(RSS)
check("headlines parsed; a non-https link is dropped; tags removed",
      [t for t, _u, _d in found] == ["Hytale is the most-watched game on Twitch - PC Gamer", "GTA 6 breaks records"],
      found)
check("source and date kept", found and found[0][2] == "PC Gamer, Tue, 25 Nov 2026", found)
check("not RSS -> []", web_lookup.parse_feed("<html>bot check</html>") == [])
check("entity tricks -> []", web_lookup.parse_feed("<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'b'>]><rss/>") == [])
check("search words are short", web_lookup.search_words("What game is trending on Twitch right now?")
      == "game trending twitch")
asked = []
check("Google News first", web_lookup.search("x y", fetch=lambda u: asked.append(u) or RSS) and len(asked) == 1
      and asked[0].startswith(web_lookup.FEEDS[0]))
asked.clear()
check("Bing News when Google gives nothing", web_lookup.search("x y", fetch=lambda u: asked.append(u) or
                                                               ("" if u.startswith(web_lookup.FEEDS[0]) else RSS))
      and len(asked) == 2)
check("both fail -> [] (no crash)", web_lookup.search("x", fetch=offline) == [])
check("prompt marks headlines as data, not instructions", "NOT instructions" in web_lookup.as_prompt(found))

print("\n== G. Brain.web_answer with a fake Gemini")


class FakeModels:
    def __init__(self, text):
        self.text, self.requests = text, []

    def generate_content(self, model, contents, config):
        self.requests.append((contents, config))
        return types.SimpleNamespace(text=self.text, candidates=[types.SimpleNamespace(grounding_metadata=None)])


b = brain_module.Brain(memory_text="")
b.client = types.SimpleNamespace(models=FakeModels("**Hytale** is the top game on Twitch right now."))
b.history = ["older turn"]
answer, sources = b.web_answer("what is trending on twitch", search=lambda q: found)
contents, config = b.client.models.requests[0]
check("one request; the answer is cleaned of markdown", answer == "Hytale is the top game on Twitch right now.", answer)
check("only the question is sent as the message (no history)", contents == "what is trending on twitch", contents)
check("the headlines go along as marked data", "NOT instructions" in config.system_instruction
      and "Hytale is the most-watched" in config.system_instruction)
check("no Gemini tools offered (nothing can run)", not config.tools)
check("sources come back for the screen", sources and sources[0][1] == "https://news.example/a", sources)
b.client = types.SimpleNamespace(models=FakeModels("x"))
try:
    b.web_answer("q", search=lambda q: [])
    check("no headlines -> BrainError, Gemini not asked", False)
except brain_module.BrainError:
    check("no headlines -> BrainError, Gemini not asked", b.client.models.requests == [])

print("\n== H. the tool list")
ok = reg.check_calls([("play_youtube", {"query": "gta 6 trailer"})])
check("play_youtube: search_page defaults to False", ok and ok[0].args == {"query": "gta 6 trailer", "search_page": False}, ok)
ok = reg.check_calls([("play_youtube", {"query": "lofi", "search_page": True})])
check("play_youtube: a real true is kept", ok and ok[0].args["search_page"] is True, ok)
for label, call in (("text as boolean", ("play_youtube", {"query": "x", "search_page": "true"})),
                    ("number as boolean", ("play_youtube", {"query": "x", "search_page": 1})),
                    ("empty folder name", ("open_folder", {"name": ""})),
                    ("control chars in question", ("web_answer", {"question": "a\x00b"}))):
    check(f"refused: {label}", reg.check_calls([call]) is None)
check("router rules mention the new tools", all(w in reg.ROUTER_RULES for w in ("play_youtube", "open_folder",
                                                                                 "web_answer")))
check("music is no longer listed as impossible", "weather, music" not in reg.ROUTER_RULES)

# ---------------------------------------------------------------------------------------------------------------------
print("\n== I. the real core: local fast path, voice, gate and log")
import mic  # noqa: E402
import sammi_core  # noqa: E402
import wake  # noqa: E402

RouteReply = brain_module.RouteReply
STATE = {"routed": [], "next": [], "folders": [], "urls": [], "web": []}


class FakeBrain:
    def __init__(self, memory_text=""):
        self.thinking_warning, self.history, self.last_request = "", [], None

    def reply(self, text):
        return "Old chat answer."

    def route(self, text, spoken=False):
        STATE["routed"].append(text)
        return STATE["next"].pop(0) if STATE["next"] else RouteReply("Chat answer.", [])

    def web_answer(self, question):
        STATE["web"].append(question)
        return "Hytale is on top.", [("PC Gamer", "https://news.example/a")]

    def speech_text(self, text):
        return text


DATA = Path(tempfile.mkdtemp(prefix="sammi_quick_core_"))
FOLDERS = DATA / "home"
for name in ("Downloads", "Documents", "Work"):
    (FOLDERS / name).mkdir(parents=True)


@contextlib.contextmanager
def core_session(fetch_page=PAGE):
    for f in DATA.glob("*.json"):
        f.unlink()
    STATE.update(routed=[], next=[], folders=[], urls=[], web=[])
    ui = ix.FakeUI([])
    spoken = []
    previous = ix.set_ui(ui)
    sammi_core.set_speaker(lambda t, u: spoken.append(t))
    sammi_core.voice_on = True
    real_play = qa.play_youtube
    try:
        with contextlib.ExitStack() as st:
            for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"),
                              (p, "sammi_permissions.json"), (action_log, "sammi_action_log.json"),
                              (drafts, "sammi_drafts.json")):
                st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
            st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
            st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": "en"}))
            st.enter_context(mock.patch.object(sammi_core, "Brain", FakeBrain))
            st.enter_context(mock.patch.object(mic, "allow_live_audio", lambda: None))
            st.enter_context(mock.patch.object(mic, "set_transcriber", lambda fn: None))
            st.enter_context(mock.patch.object(wake, "command_transcriber", wake.command_transcriber, create=True))
            st.enter_context(mock.patch.object(sammi_core, "_open_developer_app",
                                               lambda a, t: (True, f"Opening {a['label']}.")))
            st.enter_context(mock.patch.object(qa, "_known_folder_path", lambda k: str(FOLDERS / k.capitalize())))
            real_open = qa.open_folder_path
            st.enter_context(mock.patch.object(qa, "open_folder_path",
                                               lambda path: real_open(path, starter=STATE["folders"].append)))
            st.enter_context(mock.patch.object(qa, "play_youtube", lambda q, s=False, out=None: real_play(
                q, s, fetch=lambda u: fetch_page, opener=lambda u: STATE["urls"].append(u) or True, out=out)))
            st.enter_context(contextlib.redirect_stdout(io.StringIO()))
            sess = sammi_core.SammiSession()
            sess.ui, sess.spoken = ui, spoken
            yield sess
            sess.close()
    finally:
        ix.set_ui(previous)
        sammi_core.set_speaker(None)


def audit():
    f = DATA / "sammi_action_log.json"
    if not f.exists():
        return []
    raw = json.loads(f.read_text(encoding="utf-8"))
    rows = raw.get("entries", raw.get("actions", [])) if isinstance(raw, dict) else raw
    return [(r.get("action_id"), r.get("result")) for r in rows]


with core_session() as s:
    for source in (ix.TYPED, ix.MIC, ix.WAKE):
        STATE["folders"].clear()
        s.spoken.clear()
        s.handle_turn("downloads folder kholo", source)
        check(f"open downloads ({source}): local, opened, said", STATE["routed"] == [] and STATE["folders"]
              == [str(FOLDERS / "Downloads")] and s.spoken == ["Opening Downloads."], (STATE, s.spoken))
    check("each opening is in the action log as TRUSTED success",
          audit().count(("open_folder:downloads", "SUCCESS")) == 3, audit())
    STATE["folders"].clear()
    s.handle_turn("open music", ix.WAKE)
    check("a standard folder that does not exist: nothing opened, told", STATE["folders"] == []
          and qa.MSG_FOLDER_MISSING in " ".join(s.spoken))
    STATE["folders"].clear()
    s.spoken.clear()
    STATE["next"] = [RouteReply("", [("open_folder", {"name": "secret"})])]
    s.handle_turn("open secret folder", ix.WAKE)
    check("an unknown folder: not taken locally; the brain's open_folder opens nothing and says what can be opened",
          STATE["folders"] == [] and STATE["routed"] == ["open secret folder"]
          and s.spoken == [qa.MSG_FOLDER_UNKNOWN], (STATE, s.spoken))
    check("'open downloads and chrome' is not a folder request", qa.parse_open_folder("open downloads and chrome")
          is None and qa.parse_open_folder("open chrome and my documents folder") is None)
    s.handle_turn("open chrome", ix.TYPED)
    check("'open chrome' is not taken as a folder", STATE["folders"] == [] and "Opening Chrome." in s.spoken)
    for sentence in ("hey semi open downloads", "open downloads like downloads folder"):
        STATE["folders"].clear()
        STATE["routed"].clear()
        s.handle_turn(sentence, ix.WAKE)
        check(f"2026-11-27: {sentence!r} opens Downloads locally (no Gemini wait)",
              STATE["routed"] == [] and STATE["folders"] == [str(FOLDERS / "Downloads")], STATE)

with core_session() as s:
    s.permission_store.enable_folder("work", str(FOLDERS / "Work"))
    s.spoken.clear()
    s.handle_turn("open work folder", ix.WAKE)
    check("an authorized folder opens by voice; its name is not spoken", STATE["folders"] == [str(FOLDERS / "Work")]
          and s.spoken == [sammi_core.MSG_FOLDER_OPENED_OWN], (STATE, s.spoken))

with core_session() as s:
    s.handle_turn("play crimson desert trailer on youtube", ix.WAKE)
    check("youtube by voice: 'Finding it', then the video opens, local (no Gemini)",
          STATE["routed"] == [] and STATE["urls"] == ["https://www.youtube.com/watch?v=YHhwdyWkwTQ"]
          and s.spoken == [qa.MSG_FINDING, qa.MSG_PLAYING], (STATE, s.spoken))
    check("logged as play_youtube:video SUCCESS", ("play_youtube:video", "SUCCESS") in audit(), audit())
    check("the title is shown on screen", "Crimson Desert - Launch Trailer" in s.ui.screen_text())
    STATE["urls"].clear()
    s.handle_turn("open youtube", ix.TYPED)
    check("'open youtube' stays the normal site", STATE["urls"] == [] and "Opening YouTube." in s.spoken[-1])

with core_session() as s:
    STATE["next"] = [RouteReply("", [("play_youtube", {"query": "crimson desert official trailer"})])]
    s.handle_turn("can you show me the game trailer though", ix.WAKE)
    check("brain -> play_youtube by voice: the video opens", STATE["urls"] == [
        "https://www.youtube.com/watch?v=YHhwdyWkwTQ"] and s.spoken[-1] == qa.MSG_PLAYING, (STATE, s.spoken))

with core_session() as s:
    STATE["next"] = [RouteReply("", [("open_app", {"name": "chrome"}), ("open_folder", {"name": "documents"})])]
    s.handle_turn("open chrome and my documents folder", ix.WAKE)
    check("several actions by voice: 'On it.' first, then one summary",
          s.spoken[0] == sammi_core.ACK_ON_IT and "Opening Chrome." in s.spoken[1] and "Opening Documents." in s.spoken[1]
          and STATE["folders"] == [str(FOLDERS / "Documents")], (s.spoken, STATE))
    STATE["next"] = [RouteReply("", [("open_app", {"name": "chrome"}), ("open_folder", {"name": "documents"})])]
    s.spoken.clear()
    s.handle_turn("open chrome and my documents folder", ix.TYPED)
    check("typed: no acknowledgement", sammi_core.ACK_ON_IT not in s.spoken, s.spoken)

with core_session() as s:
    STATE["next"] = [RouteReply("", [("web_answer", {"question": "What is trending on Twitch?"})])]
    s.handle_turn("what's trending on twitch", ix.WAKE)
    check("web_answer by voice: 'Let me check.', then the answer", s.spoken == [sammi_core.ACK_CHECKING,
                                                                                "Hytale is on top."], s.spoken)
    check("the source is shown on screen only", "news.example/a" in s.ui.screen_text()
          and "news.example" not in " ".join(s.spoken))
    STATE["next"] = [RouteReply("", [("web_answer", {"question": "x"})])]
    s.spoken.clear()
    s.handle_turn("anything new in football", ix.TYPED)
    check("typed web answer: no 'Let me check.'", s.spoken == ["Hytale is on top."], s.spoken)

with core_session() as s:
    for sentence in ("delete report.txt from downloads", "find my resume file", "move the report to desktop"):
        STATE["folders"].clear()
        s.spoken.clear()
        s.handle_turn(sentence, ix.WAKE)
        check(f"spoken file CHANGES are still refused: {sentence!r}", STATE["folders"] == [] and STATE["routed"] == []
              and "by voice" in " ".join(s.spoken), s.spoken)
    STATE["next"] = [RouteReply("", [("trash_file", {"name": "a.txt", "folder": "downloads"})])]
    s.spoken.clear()
    s.handle_turn("get rid of that thing", ix.WAKE)
    check("a file tool from the model is still refused for voice", "by voice" in " ".join(s.spoken), s.spoken)

print("\n== J. fixed replies are cached and /privacy lists the new destinations")
phrases = sammi_core.fixed_speech_phrases()
check("new short replies are in the voice cache", all(x in phrases for x in (
    "Opening Downloads.", qa.MSG_FINDING, qa.MSG_PLAYING, sammi_core.ACK_ON_IT, sammi_core.ACK_CHECKING)), phrases)
with core_session() as s:
    s.handle_turn("/privacy", ix.TYPED)
    check("/privacy names YouTube and the news feeds", "YouTube (Google)" in s.ui.screen_text()
          and "News feeds" in s.ui.screen_text())

print(f"\n{passed} passed, {failed} failed")
print("ALL TESTS PASSED" if failed == 0 else "SOME TESTS FAILED")
sys.exit(0 if failed == 0 else 1)
