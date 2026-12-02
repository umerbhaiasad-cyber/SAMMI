"""
test_dexter_personality.py -- Dexter plan Phase B (2026-11-27): greeting by time of day, style (D1), morning brief (D2),
weather (Open-Meteo), /style /brief /city.
Run: python test_dexter_personality.py
Safe: no network (weather and news fetches are fakes), Gemini is a fake, files in temp folders (dexter_testkit).
"""

import datetime
import random
import tempfile
from pathlib import Path
from unittest import mock

import dexter_testkit as kit
from dexter_testkit import check, section

import dexter  # noqa: E402
import dexter_state  # noqa: E402
import greeting  # noqa: E402
import interaction as ix  # noqa: E402
import weather  # noqa: E402

STATE = kit.FakeBrain.STATE
D = datetime.datetime
MORNING, EVENING, NIGHT = D(2026, 11, 27, 8, 15), D(2026, 11, 27, 19, 30), D(2026, 11, 27, 23, 50)

FORECAST = {"current": {"temperature_2m": 18.4, "weather_code": 0},
            "daily": {"temperature_2m_max": [24.2], "temperature_2m_min": [11.0], "precipitation_probability_max": [10]}}
RAINY = {"current": {"temperature_2m": 15.0, "weather_code": 63},
         "daily": {"temperature_2m_max": [17.0], "temperature_2m_min": [12.0], "precipitation_probability_max": [80]}}
GEO = {"results": [{"name": "Lahore", "latitude": 31.558, "longitude": 74.3507, "country_code": "PK"}]}
NEWS = ('<?xml version="1.0"?><rss><channel><item><title>Pakistan wins the series against England - Dawn</title>'
        '<link>https://news.example/1</link><source>Dawn</source></item></channel></rss>')

# ---------------------------------------------------------------------------------------------------------------------
section("A. greetings are recognised strictly")
for s in ("good morning sammi", "Good evening", "wake up", "Wake up SAMMI!", "I'm back", "hey sammi I'm home",
          "good night bro", "hello sammi good morning"):
    check(f"greeting: {s!r}", greeting.is_greeting(s))
for s in ("good morning, open chrome", "wake up at 7", "hello can you write an email", "say hello to ali",
          "", "good", "hello world program in python"):
    check(f"not a greeting: {s!r}", not greeting.is_greeting(s))
for s in ("hello", "hi", "hello there", "hey", "salam", "assalam o alaikum"):
    check(f"plain hello stays normal chat with Gemini (as before): {s!r}", not greeting.is_greeting(s))

section("B. greeting text by time of day and style")
rng = random.Random(1)
check("morning + mixed -> 'Good morning, sir.'", greeting.greeting_text(MORNING, "mixed", rng).startswith("Good morning, sir."))
check("evening + mixed", greeting.greeting_text(EVENING, "mixed", rng).startswith("Good evening, sir."))
check("night + mixed -> late-night line", greeting.greeting_text(NIGHT, "mixed", rng).startswith("Hey, sir."))
check("bro style", greeting.greeting_text(EVENING, "bro", rng).startswith("Hey, bro."))
check("sir style", ", sir." in greeting.greeting_text(MORNING, "sir", rng))
check("part_of_day edges", [greeting.part_of_day(D(2026, 1, 1, h)) for h in (4, 5, 12, 17, 22)]
      == ["night", "morning", "afternoon", "evening", "night"])

section("C. the morning brief text and when it is due")
text = greeting.brief_text(MORNING, "mixed", "In Lahore it's 18 degrees and clear now, up to 24 today",
                           "Pakistan wins the series", ["study at 9 AM"])
check("brief: time, weather, headline, reminder, 'sir'", text.startswith("Good morning, sir. It's 8:15 AM.")
      and "18 degrees" in text and "Top news: Pakistan wins the series." in text and "study at 9 AM" in text, text)
check("brief without weather / news still works", greeting.brief_text(MORNING) == "Good morning, sir. It's 8:15 AM.")
check("due once a day in the morning", greeting.brief_due(None, MORNING) and not greeting.brief_due("2026-11-27", MORNING))
check("not due in the evening or when off", not greeting.brief_due(None, EVENING) and not greeting.brief_due(None, MORNING, False))
check("headline loses its ' - Source' tail",
      greeting.headline_for_brief([("Pakistan wins the series against England - Dawn", "u", "")])
      == "Pakistan wins the series against England")

section("D. weather (fake Open-Meteo)")
city = weather.find_city("Lahore", fetch=lambda u: GEO)
check("find_city: name, country, coordinates", city == weather.City("Lahore", "PK", 31.558, 74.3507), city)
urls = []
weather.find_city("New York", fetch=lambda u: urls.append(u) or GEO)
check("only the city name goes to the geocoder", urls[0].endswith("name=New%20York")
      and urls[0].startswith("https://geocoding-api.open-meteo.com/"))
asked = []
check("a bad city name is refused before any request", weather.find_city("<script>", fetch=lambda u: asked.append(u) or GEO)
      is None and asked == [], asked)
check("no internet -> None", weather.find_city("Lahore", fetch=lambda u: (_ for _ in ()).throw(OSError())) is None)
w = weather.forecast(31.5, 74.3, fetch=lambda u: FORECAST)
check("forecast parsed", w == weather.Weather(18.4, 0, 24.2, 11.0, 10), w)
check("spoken weather", weather.spoken("Lahore", w) == "In Lahore it's 18 degrees and clear now, up to 24 today.")
check("rain -> umbrella hint", "umbrella" in weather.spoken("Lahore", weather.forecast(1, 1, fetch=lambda u: RAINY)))
check("a broken answer -> None", weather.forecast(1, 1, fetch=lambda u: {"x": 1}) is None)
for q in ("what's the weather", "mausam kaisa hai", "will it rain today", "how hot is it today", "weather"):
    check(f"weather question: {q!r}", weather.is_weather_question(q))
for q in ("what's the weather in london", "write an email about the weather and my trip to the mountains next week ok",
          "open chrome"):
    check(f"not a local weather question: {q!r}", not weather.is_weather_question(q))

section("E. the settings file")
TMP = Path(tempfile.mkdtemp(prefix="sammi_dexter_state_"))
st = dexter_state.DexterState(TMP / "d.json")
check("defaults follow D1/D2/D6", st.get("style") == "mixed" and st.get("brief") is True and st.get("tips") is True)
check("a bad value is refused", st.set("style", "boss")[0] is False and st.set("brief", "yes")[0] is False)
check("saved and read back", st.set("style", "bro")[0] and dexter_state.DexterState(TMP / "d.json").get("style") == "bro")
(TMP / "bad.json").write_text("{", encoding="utf-8")
bad = dexter_state.DexterState(TMP / "bad.json")
check("damaged file: defaults, never overwritten", bad.get("style") == "mixed" and bad.set("style", "sir")[0] is False
      and (TMP / "bad.json").read_text(encoding="utf-8") == "{")
check("routines are checked", st.set("routines", {"study": ["app:chrome", "folder:documents"]})[0]
      and not st.set("routines", {"x": ["run:cmd"]})[0])

# ---------------------------------------------------------------------------------------------------------------------
section("F. the real core")
PATCHES = ((weather, "_fetch_json", lambda u: GEO if "geocoding" in u else FORECAST),
           (dexter.web_lookup, "_fetch", lambda u: NEWS))

with kit.core_session(extra_patches=PATCHES) as s:
    with mock.patch.object(dexter, "_now", lambda: EVENING):
        s.handle_turn("good evening sammi", ix.WAKE)
    check("a spoken greeting is answered locally in the 'sir' style (no Gemini)",
          STATE["routed"] == [] and s.spoken[-1].startswith("Good evening, sir."), (STATE["routed"], s.spoken))
    s.handle_turn("what's the weather", ix.WAKE)
    check("weather with no city: asks to type /city", s.spoken[-1] == weather.MSG_NO_CITY and STATE["routed"] == [])
    s.handle_turn("/city Lahore", ix.WAKE)
    check("a spoken /city is refused", s.spoken[-1] == dexter.MSG_SETTING_BY_VOICE)
    s.handle_turn("/city Lahore", ix.TYPED)
    check("typed /city saves the city", s.spoken[-1] == dexter.MSG_CITY_SAVED.format(city="Lahore"))
    s.handle_turn("mausam kaisa hai", ix.WAKE)
    check("weather by voice for the saved city", s.spoken[-1] == "In Lahore it's 18 degrees and clear now, up to 24 today.")
    s.handle_turn("/style bro", ix.TYPED)
    with mock.patch.object(dexter, "_now", lambda: EVENING):
        s.handle_turn("I'm back", ix.WAKE)
    check("after /style bro the greeting says bro", s.spoken[-1].startswith("Hey, bro."), s.spoken[-1])
    s.handle_turn("/style boss", ix.TYPED)
    check("a bad style is refused with help", s.spoken[-1] == dexter.STYLE_HELP)
    s.handle_turn("/style sir", ix.WAKE)
    check("a spoken style change is refused", s.spoken[-1] == dexter.MSG_SETTING_BY_VOICE)

with kit.core_session(extra_patches=PATCHES) as s:
    s.handle_turn("/city Lahore", ix.TYPED)
    with mock.patch.object(dexter, "_now", lambda: MORNING):
        s.handle_turn("good morning sammi", ix.WAKE)
        first = s.spoken[-1]
        s.handle_turn("good morning sammi", ix.WAKE)
        second = s.spoken[-1]
    check("the first morning greeting is the brief (time, weather, headline)", first.startswith("Good morning, sir. It's 8:15 AM.")
          and "18 degrees" in first and "Pakistan wins the series against England" in first, first)
    check("the second one the same day is a normal greeting", second.startswith("Good morning, sir.") and "Top news" not in second)
    check("the brief needed no Gemini request", STATE["routed"] == [])
    s.handle_turn("/brief off", ix.TYPED)
    check("/brief off", s.spoken[-1] == dexter.MSG_BRIEF_OFF and dexter.state(s).get("brief") is False)
    with mock.patch.object(dexter, "_now", lambda: MORNING):
        check("auto brief: nothing when off", dexter.maybe_morning_brief(s, MORNING.replace(day=28)) is None)
    s.handle_turn("/brief", ix.WAKE)
    check("/brief (now) works by voice too", "It's" in s.spoken[-1])

with kit.core_session(answers=["exit"], extra_patches=PATCHES) as s:
    import threading  # noqa: E402
    import sammi_core  # noqa: E402
    check("next_turn() in a test program: EXIT, and the announcer thread is NOT started", s.next_turn() is sammi_core.EXIT
          and not any(t.name == "sammi-dexter-announcer" for t in threading.enumerate()))
    check("auto brief helper: due once", dexter.maybe_morning_brief(s, MORNING) is not None
          and dexter.maybe_morning_brief(s, MORNING) is None)

section("G. outside the real app Umer's real settings file is never written")
REAL = TMP / "real_sammi_dexter.json"


class Bare:
    pass


with mock.patch.object(dexter_state, "DEFAULT_PATH", REAL), mock.patch.object(dexter_state, "REAL_PATH", REAL):
    bare = Bare()
    dexter.state(bare).set("style", "bro")
    check("a change is kept for this run only, no file written", dexter.state(bare).get("style") == "bro"
          and not REAL.exists())

kit.finish("Dexter personality")
