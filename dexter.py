"""
dexter.py -- Dexter plan (2026-11-27 overnight run): the glue between SAMMI's core and the Dexter features.

sammi_core calls only two functions here, so the accepted routing order stays readable:
  handle_slash(core, session, text, from_voice) -> (message, screen_lines) | None   for /style /brief /city ...
  try_local(core, session, text, from_voice)    -> message | None                   fast local sentences (no Gemini)
and the tool executor calls the action helpers (weather_message, ...). `core` is the sammi_core module and `session`
the running SammiSession (passed in: no import cycle).

Phase B (greeting, style, morning brief, weather):
  "good morning sammi" / "wake up" / "I'm back" -> greeting by time of day in Umer's style (D1 mixed: "sir");
  in the morning, if the brief was not given today, the short morning brief instead (D2).
  "what's the weather" -> Open-Meteo for Umer's city (/city <name>, typed once).
  /style [mixed|sir|bro]   /brief [on|off|now]   /city <name>
Settings changes are typed only (a spoken /style etc. is refused, like every other setting).
"""

import datetime
import os
import re
import time

import contacts
import desktop_control
import dexter_state
import gmail_send
import greeting
import local_songs
import quick_actions
import reminders
import site_search
import store_apps
import tools
import weather
import web_lookup
import whatsapp
import writing

TOP_NEWS_URL = "https://news.google.com/rss?hl=en-{cc}&gl={cc}&ceid={cc}:en"
MSG_SETTING_BY_VOICE = "Settings can only be changed by typing, for example /style or /brief."
STYLE_HELP = "Use /style mixed, /style sir or /style bro."
BRIEF_HELP = "Use /brief now, /brief on or /brief off."
MSG_BRIEF_ON = "Okay, I will give you a short morning brief once a day."
MSG_BRIEF_OFF = "Okay, no morning brief."
MSG_CITY_SAVED = "Got it. Your city is {city}. Ask me about the weather any time."
MSG_SAVE_FAILED = "I could not save that setting."

_now = datetime.datetime.now  # replaced in tests


def state(session):
    st = getattr(session, "_dexter", None)
    if st is None:
        # Only the real app writes Umer's real settings file; any other program (tests, tools) keeps changes in memory
        # unless it points DEFAULT_PATH somewhere else (the Dexter tests use temp folders).
        real_file = dexter_state.DEFAULT_PATH == dexter_state.REAL_PATH
        st = dexter_state.DexterState(memory_only=real_file and not gmail_send.live_allowed())
        session._dexter = st
    return st


# ---- weather -----------------------------------------------------------------------------------------------------
def weather_line(session, fetch=None):
    """The spoken weather sentence for Umer's city, or None when there is no city / no answer."""
    st = state(session)
    if st.get("city") is None or st.get("lat") is None:
        return None
    w = weather.forecast(st.get("lat"), st.get("lon"), fetch=fetch)
    return weather.spoken(st.get("city"), w) if w else None


def weather_message(session, fetch=None):
    if state(session).get("city") is None:
        return weather.MSG_NO_CITY
    return weather_line(session, fetch) or weather.MSG_FAILED


# ---- morning brief -----------------------------------------------------------------------------------------------
def top_headlines(country, fetch=None):
    cc = country if isinstance(country, str) and re.fullmatch(r"[A-Z]{2}", country) else "US"
    try:
        return web_lookup.parse_feed((fetch or web_lookup._fetch)(TOP_NEWS_URL.format(cc=cc)), limit=3)
    except Exception:  # noqa: BLE001  no internet: the brief simply has no headline
        return []


def reminders_today(session, now):
    """Phase G fills this (today's reminders, short labels). [] until then / when there are none."""
    hook = getattr(session, "reminders_today", None)
    try:
        return list(hook(now)) if callable(hook) else []
    except Exception:  # noqa: BLE001
        return []


def morning_brief(session, now=None, fetch_weather=None, fetch_news=None):
    now = now or _now()
    st = state(session)
    head = greeting.headline_for_brief(top_headlines(st.get("country"), fetch_news))
    return greeting.brief_text(now, st.get("style"), weather_line(session, fetch_weather), head,
                               reminders_today(session, now))


def maybe_morning_brief(session, now=None, fetch_weather=None, fetch_news=None):
    """The brief text when it is due today (and marks it as given), else None."""
    now = now or _now()
    st = state(session)
    if not greeting.brief_due(st.get("last_brief"), now, st.get("brief")):
        return None
    text = morning_brief(session, now, fetch_weather, fetch_news)
    st.set("last_brief", now.strftime("%Y-%m-%d"))
    return text


def greet(session, now=None, fetch_weather=None, fetch_news=None):
    now = now or _now()
    return maybe_morning_brief(session, now, fetch_weather, fetch_news) or greeting.greeting_text(
        now, state(session).get("style"))


# ---- slash commands ----------------------------------------------------------------------------------------------
def _set(session, key, value, done):
    ok, _note = state(session).set(key, value)
    return done if ok else MSG_SAVE_FAILED


def handle_slash(core, session, text, from_voice, find_city=None):
    """(message, screen_lines) for a Dexter /command, or None when the text is not one."""
    parts = str(text or "").split()
    if not parts:
        return None
    cmd, args = parts[0].lower(), [a.lower() for a in parts[1:]]
    st = state(session)
    if cmd == "/style":
        if not args:
            return f"Your style is {st.get('style')}. " + STYLE_HELP, []
        if from_voice:
            return MSG_SETTING_BY_VOICE, []
        if len(args) != 1 or args[0] not in dexter_state.STYLES:
            return STYLE_HELP, []
        return _set(session, "style", args[0], f"Okay, style set to {args[0]}."), []
    if cmd == "/brief":
        if not args or args == ["now"]:
            return morning_brief(session), []
        if from_voice:
            return MSG_SETTING_BY_VOICE, []
        if args == ["on"]:
            return _set(session, "brief", True, MSG_BRIEF_ON), []
        if args == ["off"]:
            return _set(session, "brief", False, MSG_BRIEF_OFF), []
        return BRIEF_HELP, []
    if cmd == "/city":
        if not args:
            city = st.get("city")
            return (f"Your city is {city}." if city else weather.MSG_NO_CITY), []
        if from_voice:
            return MSG_SETTING_BY_VOICE, []
        found = (find_city or weather.find_city)(" ".join(parts[1:]))
        if found is None:
            return weather.MSG_CITY_NOT_FOUND, []
        for key, value in (("city", found.name), ("lat", found.lat), ("lon", found.lon), ("country", found.country)):
            ok, _n = st.set(key, value)
            if not ok:
                return MSG_SAVE_FAILED, []
        return MSG_CITY_SAVED.format(city=found.name), [f"  City: {found.name} ({found.country or '?'}), "
                                                       f"{found.lat}, {found.lon} -- only this goes to Open-Meteo."]
    if cmd in ("/tips", "/reminders", "/reminder") and "G" not in PHASES:
        return None
    if cmd == "/tips":
        if not args:
            return f"Tips are {'on' if st.get('tips') else 'off'}. Use /tips on or /tips off.", []
        if from_voice:
            return MSG_SETTING_BY_VOICE, []
        if args in (["on"], ["off"]):
            return _set(session, "tips", args == ["on"], f"Okay, tips are {args[0]}."), []
        return "Use /tips on or /tips off.", []
    if cmd in ("/reminders", "/reminder"):
        return reminders.handle_command(text, reminder_book(session), _now())
    if cmd in ("/routine", "/routines") and "D" in PHASES:
        return handle_routine_command(session, text, from_voice)
    return None


# ---- Phase D / I: windows, media keys, volume, Store apps, music --------------------------------------------------
def _gate(core, session, action_id, label, run):
    _status, message = core.execute_with_permission({"action_id": action_id, "label": label, "run": run},
                                                    session.permission_store, session.action_log_store, session.brain)
    return message


def desktop_action(core, session, parsed):
    """Run one desktop_control.parse() result through the permission gate and the action log."""
    kind = parsed[0]
    if kind == "media":  # action names use '-' (permission ids allow no '_')
        return _gate(core, session, f"media_key:{parsed[1].replace('_', '-')}", "press a media key",
                     lambda: desktop_control.media(parsed[1]))
    if kind == "volume":
        action, value = parsed[1], parsed[2]
        reader = core.laptop_control.read_volume  # READ-ONLY: only to know the level before "set to N" / mute
        return _gate(core, session, f"volume_change:{action}", "change the volume",
                     lambda: desktop_control.volume(action, value, read=reader))
    if kind == "desktop":
        return _gate(core, session, f"desktop_view:{parsed[1]}", "hide or show all windows",
                     desktop_control.show_desktop if parsed[1] == "show" else desktop_control.restore_all)
    if kind == "maximize":
        return _gate(core, session, "window_arrange:maximize", f"maximize {desktop_control.label(parsed[1])}",
                     lambda: desktop_control.maximize(parsed[1]))
    if kind == "focus":
        return _gate(core, session, "window_arrange:focus", f"switch to {desktop_control.label(parsed[1])}",
                     lambda: desktop_control.focus(parsed[1]))
    if kind == "side_by_side":
        return side_by_side(core, session, parsed[1], parsed[2])
    if kind == "side_by_side_one":
        return side_by_side(core, session, parsed[1], None)
    if kind == "minimize":
        target = parsed[1]
        what = {"sammi": "minimize SAMMI's window", desktop_control.FRONT: "minimize the window in front"}.get(
            target, f"minimize {desktop_control.label(target)}")
        return _gate(core, session, "window_arrange:minimize", what, lambda: desktop_control.minimize(target))
    return None


# 2026-12-01 (Umer's live test: "open vs code and chrome side by side" said "I can't see a VS Code window"): an app in
# the sentence that has no window yet is OPENED first (the normal open path: same permission gate and action log), then
# SAMMI waits a few seconds for its window and arranges both.
OPEN_WAIT_S = 12.0


def _has_window(key):
    try:
        return desktop_control.find_window(key) is not None
    except desktop_control.NotHere:
        return True  # outside the real app nothing is opened; side_by_side itself answers MSG_NOT_HERE


def _open_for_layout(core, session, key):
    """Open a known app that has no window. Returns (started, message)."""
    run = core.tool_executor._Run(core, session, False, f"open {desktop_control.label(key)}")
    message = run.open_app({"name": desktop_control.label(key).lower()})
    return str(message or "").startswith("Opening "), message


def side_by_side(core, session, left_key, right_key):
    """Two apps (right_key given) or one app next to the window in front (right_key None)."""
    keys = [k for k in (left_key, right_key) if k]
    if right_key is not None and (left_key == right_key or not all(k in desktop_control.KNOWN_APPS for k in keys)):
        return desktop_control.MSG_UNKNOWN_APP
    opened = False
    for key in keys:
        if key in desktop_control.KNOWN_APPS and key != "sammi" and not _has_window(key):
            started, message = _open_for_layout(core, session, key)
            if not started:
                return message  # not found / refused / declined: that answer, nothing arranged
            opened = True
    wait = OPEN_WAIT_S if opened else 0.0
    if right_key is None:
        return _gate(core, session, "window_arrange:side-by-side", "put two windows side by side",
                     lambda: desktop_control.side_by_side_one(left_key, wait_s=wait))
    return _gate(core, session, "window_arrange:side-by-side", "put two windows side by side",
                 lambda: desktop_control.side_by_side(left_key, right_key, wait_s=wait))


def open_store_app(core, session, key):
    label = store_apps.STORE_APPS[key][0]
    return _gate(core, session, f"open_store_app:{key}", f"open {label}", lambda: store_apps.open_app(key))


MUSIC_VERB = "PlayWithVLC"  # registered by VLC for folders (HKCR\Directory\shell\PlayWithVLC); no arguments from SAMMI
MSG_MUSIC = "Playing your music in VLC."
MSG_MUSIC_FOLDER = "VLC did not start, so I opened your Music folder."
MSG_NO_MUSIC = "I could not find your Music folder."
_W = r"(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)\s+)?(?:please\s+)?"
_MUSIC_RE = re.compile(_W + r"(?:(?:play|start|put on)\s+(?:my\s+|some\s+)?(?:music|songs|playlist)(?:\s+please)?|"
                       r"(?:mera\s+|meri\s+|mere\s+)?(?:music|gaane|songs)\s+(?:lagao|chalao|play karo|laga do|chala do))")


def is_music_request(text):
    t = " ".join(re.sub(r"[^\w\s]", " ", str(text or "").lower()).split())
    return bool(t) and bool(_MUSIC_RE.fullmatch(t))


def play_music(core, session, starter=None):
    path = quick_actions.standard_folder_path("music")
    if not path:
        return MSG_NO_MUSIC

    def run():
        if starter is None and not desktop_control._live():
            return False, desktop_control.MSG_NOT_HERE  # tests and tools never start VLC
        try:
            (starter or (lambda p: __import__("os").startfile(p, MUSIC_VERB)))(path)
            return True, MSG_MUSIC
        except OSError:
            ok, problem = quick_actions.open_folder_path(path)
            return ok, (MSG_MUSIC_FOLDER if ok else problem)
    return _gate(core, session, "play_music:vlc", "play your Music folder in VLC", run)


def play_local_song(core, session, text, finder=None, starter=None):
    """2026-12-01 (Umer: "open media player and play intro song"): a song FILE on this laptop with those words in its
    name, played with its default player. None when the sentence is not such a request or no file matches (then it
    goes on as before, e.g. a YouTube song). The file name is printed, never spoken or sent to Gemini."""
    request = local_songs.parse(text)
    if request is None:
        return None
    path = (finder or local_songs.find_song)(request[0])
    if path is None:
        return None
    core._out(f"  Song: {os.path.basename(path)}")
    return _gate(core, session, "play_song:local", "play a song file from your folders",
                 lambda: local_songs.play(path, starter=starter))


# ---- Phase E: search inside sites -----------------------------------------------------------------------------------
def search_site(core, session, key, query):
    if site_search.search_url(key, query) is None:
        return site_search.MSG_FAILED
    return _gate(core, session, f"site_search:{key}", f"search {site_search.SEARCH_SITES[key][0]}",
                 lambda: site_search.open_search(key, query))


# ---- Phase F: WhatsApp ---------------------------------------------------------------------------------------------
def whatsapp_chat(core, session, name):
    who, phone = core.contacts_book(session).phone_for(name)
    if not phone:
        return whatsapp.MSG_NO_NUMBER.format(name=who or contacts.display_name(name) or name)

    def run():
        ok, problem = whatsapp.open_chat(phone)
        return ok, (whatsapp.MSG_CHAT_OPEN.format(name=who) if ok else problem)
    return _gate(core, session, whatsapp.CHAT_ACTION, f"open your WhatsApp chat with {who}", run)


def remember_message(session, name, text):
    session.last_written = {"kind": "whatsapp", "name": name, "text": text, "at": time.monotonic()}


def whatsapp_send(core, session, name, text, write_from=None):
    """Show the message + the contact's number, ask on a Send card (send_message:whatsapp is SENSITIVE: asked every
    time), and only after the click open WhatsApp with the text and press Enter there. write_from: Umer's words to
    turn into a proper message first (writing rules)."""
    if not name:
        return whatsapp.MSG_NO_CONTACT
    who, phone = core.contacts_book(session).phone_for(name)
    if not phone:
        return whatsapp.MSG_NO_NUMBER.format(name=who or contacts.display_name(name) or name)
    if write_from:
        try:
            text = writing.write_message(session.brain, write_from, who) or text
        except core.BrainError as e:
            core._out(f"[error] {e}\n")
    text = whatsapp.clean_text(text)
    if text is None or whatsapp.link(phone, text) is None:
        return whatsapp.MSG_BAD_TEXT
    remember_message(session, who, text)
    core._out(f"  This exact WhatsApp message would be SENT to {who} ({phone}) after you click Send:")
    core._out(f"    {text}\n")
    shown = (phone, text)

    def run():
        if (phone, text) != shown:  # never anything other than what was shown
            return False, whatsapp.MSG_BAD_TEXT
        return whatsapp.send_after_click(phone, text)
    return _gate(core, session, whatsapp.SEND_ACTION, f"send this WhatsApp message to {who}", run)


def edit_message(core, session, instruction):
    last = session.last_written
    try:
        changed = writing.rewrite_message(session.brain, last["text"], instruction)
    except core.BrainError as e:
        core._out(f"[error] {e}\n")
        changed = None
    if not changed:
        return writing.MSG_EDIT_FAILED
    return whatsapp_send(core, session, last["name"], changed)


# ---- Phase G: reminders, "show me that article", tips -----------------------------------------------------------------
def reminder_book(session):
    book = getattr(session, "_reminders", None)
    if book is None:
        book = reminders.ReminderBook()
        session._reminders = book
    return book


def set_reminder(core, session, due, label, kind, now=None):
    now = now or _now()
    book = reminder_book(session)

    def run():
        return book.add(due, label, kind, now)
    return _gate(core, session, f"set_reminder:{kind}", "set a reminder on this laptop", run)


def due_announcements(session, now=None, first=False):
    """Spoken lines for reminders that are due now (first=True: those missed while SAMMI was off are 'late')."""
    now = now or _now()
    return [reminders.spoken_due(item, late=first and item["due"] < (now - datetime.timedelta(minutes=2)).strftime(
        reminders.TIME_FMT)) for item in reminder_book(session).take_due(now)]


_SOURCE_RE = re.compile(r"^(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)[\s,]*)?(?:please\s+)?(?:open|show(?: me)?|read)\s+"
                        r"(?:that|the|this)\s+(?:article|source|link|news|story)(?:\s+please)?$")
_NTH_RE = re.compile(r"^(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)[\s,]*)?(?:please\s+)?(?:open|show(?: me)?)\s+the\s+"
                     r"(first|second|third|1st|2nd|3rd)\s+(?:one|article|link|source|story)(?:\s+please)?$")


def parse_source_request(text):
    t = " ".join(re.sub(r"[^\w\s]", " ", str(text or "").lower()).split())
    if _SOURCE_RE.fullmatch(t):
        return 0
    m = _NTH_RE.fullmatch(t)
    if m:
        return {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2}[m.group(1)]
    return None


def open_source(core, session, index, opener=None):
    sources = list(getattr(session, "last_sources", None) or [])
    if not sources or index >= len(sources):
        return "I have no article from my last answer to open."
    title, url = sources[index]
    if not (isinstance(url, str) and url.startswith("https://") and len(url) <= 300 and url.isprintable()
            and " " not in url):
        return "That link does not look safe, so I did not open it."
    core._out(f"  Opening: {title}  {url}")

    def run():
        if opener is None and not desktop_control._live():
            return False, desktop_control.MSG_NOT_HERE  # tests and tools never open a browser
        try:
            ok = (opener or __import__("webbrowser").open)(url)
        except Exception:  # noqa: BLE001
            ok = False
        return bool(ok), ("Opening the article." if ok else "The browser did not open it.")
    return _gate(core, session, "open_source:link", "open a link from SAMMI's last answer", run)


TIP_GAP_SECONDS = 10 * 60  # D6: at most one tip every 10 minutes
TIPS_OUTSIDE_APP = False
TIPS = (
    "Tip: you can say 'put Chrome and VS Code side by side'.",
    "Tip: say 'remind me in 20 minutes to take a break', and I will.",
    "Tip: after I write an email, say 'make it longer' or 'add that ...' to change it.",
    "Tip: say 'hide everything' to clear the screen, and 'bring everything back' after.",
    "Tip: say 'search shoes on Daraz' or 'directions to Lahore'.",
    "Tip: type /contacts add mom and her email once, then just say 'email my mom'.",
    "Tip: say 'pause' or 'next song' while music plays.",
    "Tip: say 'what's the weather' after you type /city once.",
)


def maybe_tip(session, now_s=None):
    """One short tip after a successful local action, at most one every 10 minutes, only when tips are on (D6), and
    only in the real app (TIPS_OUTSIDE_APP is for the tests: the accepted tests expect exactly the old replies)."""
    if not (TIPS_OUTSIDE_APP or desktop_control._live()):
        return None
    if "G" not in PHASES or not state(session).get("tips"):
        return None
    now_s = time.monotonic() if now_s is None else now_s
    last = getattr(session, "_last_tip_at", None)
    if last is not None and now_s - last < TIP_GAP_SECONDS:
        return None
    index = getattr(session, "_tip_index", 0)
    session._tip_index = index + 1
    session._last_tip_at = now_s
    return TIPS[index % len(TIPS)]


# ---- local fast sentences ----------------------------------------------------------------------------------------
def _store_app_in(text):
    """A Store app key for a plain 'open <store app>' sentence, else None. getattr: older tests replace tools.py with a
    small stand-in that has no extract_app_name / match_action (the core guards it the same way)."""
    extract = getattr(tools, "extract_app_name", None)
    name = extract(text) if callable(extract) else None
    return store_apps.find(name) if name else None


def _listed_app_or_site(text):
    match = getattr(tools, "match_action", None)
    return match(text) if callable(match) else None


# The phases switched on in this build. The overnight run (2026-11-27) switches each phase on only after its own tests
# and full chain pass; a phase that fails is switched off here again (its code stays, unused).
PHASES = frozenset({"B", "D", "E", "I", "F", "G"})
_MY_REMINDERS = re.compile(r"^(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)\s+)?(?:what are|show(?: me)?|list|read)\s+my\s+"
                           r"(?:reminders|timers)(?:\s+please)?$|^my reminders$")


def try_local(core, session, text, from_voice):
    """A message for a sentence SAMMI answers locally (no Gemini), or None."""
    if "B" in PHASES:
        if greeting.is_greeting(text):
            return greet(session)
        if weather.is_weather_question(text):
            return weather_message(session)
    if "D" in PHASES:
        parsed = desktop_control.parse(text)
        if parsed is not None:
            return desktop_action(core, session, parsed)
    if "E" in PHASES:
        found = site_search.parse(text)
        if found is not None and site_search.search_url(*found) is not None:
            return search_site(core, session, *found)
    if "I" in PHASES and is_music_request(text):
        return play_music(core, session)
    if "I" in PHASES:
        song = play_local_song(core, session, text)
        if song is not None:
            return song
    if "F" in PHASES:
        wa = whatsapp.parse(text)
        if wa is not None:
            if wa[0] == "chat":
                return whatsapp_chat(core, session, wa[1])
            return whatsapp_send(core, session, wa[1], wa[2], write_from=wa[2])
    if "D" in PHASES:
        routine = parse_routine_request(text)
        if routine is not None and routine in (state(session).get("routines") or {}):
            return run_routine(core, session, routine, from_voice)
        if is_close_games(text):
            return close_all_games(core, session)
        key = _store_app_in(text)
        if key is not None and _listed_app_or_site(text) is None:
            return open_store_app(core, session, key)
    if "G" in PHASES:
        now = _now()
        rem = reminders.parse(text, now)
        if rem is not None:
            due, label, kind = rem
            if kind == "error":
                return label
            return set_reminder(core, session, due, label, kind, now)
        index = parse_source_request(text)
        if index is not None:
            return open_source(core, session, index)
        if _MY_REMINDERS.fullmatch(" ".join(re.sub(r"[^\w\s]", " ", str(text or "").lower()).split())):
            message, lines = reminders.handle_command("/reminders", reminder_book(session), now)
            for line in lines:
                core._out(line)
            return message
    return None


# ---- Phase D item 5: routines ("open my study setup") and "close all games" ----------------------------------------
ROUTINE_HELP = ("Use /routine add <name>: <app>, <site>, <folder> ... (for example /routine add study: chrome, vs code, "
                "documents, youtube), /routine to see them, or /routine remove <name>.")
MSG_ROUTINE_NONE = "You have no routines yet. " + ROUTINE_HELP
MSG_ROUTINE_UNKNOWN = "I don't have a routine called {name}. Type /routine to see yours."
MSG_ROUTINE_ITEM = "I don't know '{item}'. A routine can open listed apps, websites, Store apps, installed apps and folders."
_ROUTINE_RE = re.compile(r"^(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)\s+)?(?:please\s+)?(?:open|start|launch|run|begin)\s+"
                         r"(?:my\s+|the\s+)?([a-z0-9][a-z0-9 \-]{0,23}?)\s+(?:setup|routine|mode)(?:\s+please)?$|"
                         r"^([a-z0-9][a-z0-9 \-]{0,23}?)\s+(?:setup|routine|mode)\s+(?:on|kholo|start karo|chalao)$")


def resolve_routine_item(item, session):
    """'app:chrome' / 'site:youtube' / 'store:whatsapp' / 'folder:documents' / 'installed:<start menu name>', or None."""
    name = " ".join(re.sub(r"[^a-z0-9 .+\-]", " ", str(item or "").lower()).split())
    name = re.sub(r"^(?:my|the)\s+", "", name)
    if not name:
        return None
    for kind, table in (("app", tools.APPS), ("site", tools.SITES)):
        for key, info in (table or {}).items():
            if name == key or name in info.get("aliases", ()):
                return f"{kind}:{key}"
    key = store_apps.find(name)
    if key:
        return f"store:{key}"
    key = quick_actions.standard_folder_key(name)
    if key:
        return f"folder:{key}"
    folder = name[:-len(" folder")] if name.endswith(" folder") else name
    if folder in session.permission_store.folders():
        return f"folder:{folder}"
    finder = getattr(tools, "find_installed_app", None)
    found = finder(name) if callable(finder) else None
    if found is not None and found.status == "ok":
        return f"installed:{found.action_id.split(':', 1)[1]}"
    try:  # 2026-11-28: an app from Windows' own app list (run_routine opens it by this name through open_app)
        import windows_apps
        win = windows_apps.find(name)
    except Exception:  # noqa: BLE001
        win = None
    if win is not None and win.status == "ok":
        return f"installed:{win.action_id.split(':', 1)[1]}"
    return None


def handle_routine_command(session, text, from_voice):
    parts = str(text or "").strip().split(None, 2)
    st = state(session)
    routines = st.get("routines") or {}
    if len(parts) == 1:
        if not routines:
            return MSG_ROUTINE_NONE, []
        lines = ["  Your routines (say 'open my <name> setup'):"] + [
            f"    {n}: " + ", ".join(s.split(":", 1)[1] for s in steps) for n, steps in sorted(routines.items())]
        return "Your routines are on the screen.", lines
    if from_voice:
        return MSG_SETTING_BY_VOICE, []
    sub = parts[1].lower()
    rest = parts[2] if len(parts) > 2 else ""
    if sub == "remove" and rest:
        name = " ".join(rest.lower().split())
        if name not in routines:
            return MSG_ROUTINE_UNKNOWN.format(name=name), []
        routines.pop(name)
        return _set(session, "routines", routines, f"Okay, the {name} routine is removed."), []
    if sub == "add" and ":" in rest:
        name, _, items = rest.partition(":")
        name = " ".join(name.lower().split())
        if not re.fullmatch(r"[a-z0-9][a-z0-9 \-]{0,23}", name or ""):
            return "A routine name is 1 to 24 letters or numbers.", []
        raw = [i for i in re.split(r",|\band\b", items) if i.strip()]
        if not 1 <= len(raw) <= dexter_state.MAX_ROUTINE_STEPS:
            return f"A routine has 1 to {dexter_state.MAX_ROUTINE_STEPS} things.", []
        steps = []
        for item in raw:
            step = resolve_routine_item(item, session)
            if step is None:
                return MSG_ROUTINE_ITEM.format(item=item.strip()), []
            steps.append(step)
        if name not in routines and len(routines) >= dexter_state.MAX_ROUTINES:
            return f"You already have {dexter_state.MAX_ROUTINES} routines. Remove one first.", []
        routines[name] = steps
        return _set(session, "routines", routines, f"Saved. Say 'open my {name} setup' to open all of it."), []
    return ROUTINE_HELP, []


def parse_routine_request(text):
    t = " ".join(re.sub(r"[^\w\s\-]", " ", str(text or "").lower()).split())
    m = _ROUTINE_RE.fullmatch(t)
    return (m.group(1) or m.group(2)).strip() if m else None


def run_routine(core, session, name, from_voice):
    routines = state(session).get("routines") or {}
    steps = routines.get(" ".join(str(name or "").lower().split()))
    if not steps:
        return MSG_ROUTINE_UNKNOWN.format(name=name)
    if from_voice:
        core.say(core.ACK_ON_IT, session.brain)
    run = core.tool_executor._Run(core, session, from_voice, f"open my {name} setup")
    messages = []
    for step in steps:
        kind, _, value = step.partition(":")
        message = run.open_folder({"name": value}) if kind == "folder" else run.open_app({"name": value})
        if message and message not in messages:
            messages.append(message)
    return " ".join(messages)


GAME_NAMES = ("call of duty modern warfare 2", "counter-strike 1.6", "steam")
_GAMES_RE = re.compile(r"^(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)\s+)?(?:please\s+)?(?:close|quit|exit|band karo)\s+"
                       r"(?:all\s+)?(?:the\s+|my\s+)?games(?:\s+please)?$|^(?:sab\s+)?games?\s+band\s+karo$")
MSG_NO_GAMES = "No game that I can close is open."


def is_close_games(text):
    return bool(_GAMES_RE.fullmatch(" ".join(re.sub(r"[^\w\s]", " ", str(text or "").lower()).split())))


def close_all_games(core, session):
    """Close every open game window SAMMI can identify safely, one confirmation per game (app_close is SENSITIVE:
    asked every time). Games whose program fails the M4 checks (Steam, Counter-Strike 1.6 on this laptop) are named."""
    tracker = session.app_tracker
    replies, refused = [], []
    for name in GAME_NAMES:
        label, exe, refusal = core._close_target(name)
        if exe is None:
            if refusal:
                refused.append(label)
            continue
        try:
            targets, busy = core.app_control.find_app_windows(exe, tracker.windows, tracker.processes)
        except Exception:  # noqa: BLE001
            continue
        if targets or busy:
            reply = core.handle_app_close(name, tracker, session.permission_store, session.action_log_store,
                                          session.brain)
            if reply:
                replies.append(reply)
    text = " ".join(replies) or MSG_NO_GAMES
    if refused:
        text += (" I can't close " + " and ".join(refused) + " myself, because their program did not pass my safety "
                 "check.")
    return text


def fixed_phrases():
    """Dexter's own fixed short replies, cached as audio by the voice warm-up (Phase K). Never chat text."""
    store = [f"Opening {entry[0]}." for entry in store_apps.STORE_APPS.values()]
    return store + list(desktop_control.MEDIA_DONE.values()) + [
        "Volume up.", "Volume down.", "Muted.", "Sound is on.", "Everything is hidden.", "Everything is back.",
        "Go ahead.", MSG_MUSIC, site_search.MSG_DIRECTIONS, whatsapp.MSG_SENT,
        desktop_control.MSG_SELF_MINIMIZED, local_songs.MSG_PLAYING]  # 2026-12-01


def after_open(core, session, status):
    """Phase G: one short tip after an app / site opened (at most one every 10 minutes, D6)."""
    if status == "success":
        tip = maybe_tip(session)
        if tip:
            core.say(tip, session.brain)
