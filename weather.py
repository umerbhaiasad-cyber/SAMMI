"""
weather.py -- Dexter plan Phase B (2026-11-27): the weather for Umer's city, from Open-Meteo (free, no key, no
account). Only the CITY NAME (once, to find it) and then its coordinates are sent; nothing about Umer.
  find_city("Lahore")  -> City(name, country_code, lat, lon) via geocoding-api.open-meteo.com
  forecast(lat, lon)   -> Weather(now_c, code, high_c, low_c, rain_chance) via api.open-meteo.com
  spoken(city, weather) -> "In Lahore it's 18 degrees and clear now, up to 24 today, 10 percent chance of rain."
Standard library only. Network calls are injectable (tests never touch the internet). Never raises: problems give None.
"""

import json
import re
import unicodedata
import urllib.parse
import urllib.request
from collections import namedtuple

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&format=json&name="
FORECAST_URL = ("https://api.open-meteo.com/v1/forecast?current=temperature_2m,weather_code"
                "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                "&timezone=auto&forecast_days=1&latitude={lat}&longitude={lon}")
TIMEOUT_S = 4.0
MAX_BYTES = 200_000

City = namedtuple("City", "name country lat lon")
Weather = namedtuple("Weather", "now code high low rain")

MSG_NO_CITY = "I don't know your city yet. Type /city and your city name once, for example /city Lahore."
MSG_FAILED = "I could not get the weather right now."
MSG_CITY_NOT_FOUND = "I could not find that city. Try the English name, for example /city Lahore."

# WMO weather codes (Open-Meteo docs) -> short spoken words
_CODES = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy",
          51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
          61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
          71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers",
          82: "heavy rain showers", 85: "snow showers", 86: "snow showers", 95: "thunderstorms",
          96: "thunderstorms with hail", 99: "thunderstorms with hail"}


def clean_city(text):
    if not isinstance(text, str):
        return None
    t = " ".join(unicodedata.normalize("NFKC", text).split()).strip(" .,")
    if not t or len(t) > 60 or not re.fullmatch(r"[^\W\d_][\w .'\-]*", t):
        return None
    return t


def _fetch_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "SAMMI-desktop-assistant"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310  fixed https host
        return json.loads(response.read(MAX_BYTES).decode("utf-8", "replace"))


def find_city(name, fetch=None):
    city = clean_city(name)
    if city is None:
        return None
    try:
        data = (fetch or _fetch_json)(GEOCODE_URL + urllib.parse.quote(city))
        hit = (data.get("results") or [None])[0]
        lat, lon = float(hit["latitude"]), float(hit["longitude"])
        label = clean_city(str(hit.get("name") or city)) or city
        country = str(hit.get("country_code") or "").upper()
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        return City(label, country if re.fullmatch(r"[A-Z]{2}", country) else None, round(lat, 4), round(lon, 4))
    except Exception:  # noqa: BLE001  no internet, odd answer
        return None


def forecast(lat, lon, fetch=None):
    try:
        data = (fetch or _fetch_json)(FORECAST_URL.format(lat=float(lat), lon=float(lon)))
        cur, day = data["current"], data["daily"]
        rain = (day.get("precipitation_probability_max") or [None])[0]
        return Weather(float(cur["temperature_2m"]), int(cur["weather_code"]), float(day["temperature_2m_max"][0]),
                       float(day["temperature_2m_min"][0]), None if rain is None else int(rain))
    except Exception:  # noqa: BLE001
        return None


def describe(code):
    return _CODES.get(code, "mixed weather")


def spoken(city, w):
    """One or two short sentences for the voice."""
    text = f"In {city} it's {round(w.now)} degrees and {describe(w.code)} now, up to {round(w.high)} today"
    if w.rain is not None and w.rain >= 30:
        text += f", with a {w.rain} percent chance of rain. Maybe take an umbrella."
    else:
        text += "."
    return text


_WEATHER_Q = re.compile(r"\b(?:weather|mausam|temperature|how hot|how cold|is it (?:going to )?rain|will it rain|"
                        r"barish|forecast)\b")


def is_weather_question(text):
    """A short, plain weather question ("what's the weather", "mausam kaisa hai", "will it rain today")."""
    t = " ".join(re.sub(r"[^\w\s']", " ", str(text or "").lower()).split())
    return bool(t) and len(t.split()) <= 10 and bool(_WEATHER_Q.search(t)) and not re.search(
        r"\b(?:in|at|for) (?!my city|here|today|tomorrow|the morning|the evening)[a-z]{3,}", t)
