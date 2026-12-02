"""
greeting.py -- Dexter plan Phase B (2026-11-27): greetings by time of day, Umer's style, the short morning brief.

  is_greeting("good morning sammi") -> True     ("wake up", "I'm back", "hello sammi", "assalam o alaikum" ...)
  greeting_text(now, style)          -> "Good evening, sir. What are we doing today?"
  brief_text(now, style, weather_line, headline, reminders_today) -> 2-3 short sentences, built HERE on the laptop
                                        (no AI request): time, weather, one headline, today's reminders.
Style (decision D1 "mixed", 2026-11-27): "sir" in greetings and the brief; normal friendly chat stays as it is.
"sir" = always formal, "bro" = friend style. Built from fixed text only; nothing is sent anywhere here.
"""

import random
import re

# Only the Dexter-style phrases are answered locally. A plain "hello" / "hi" / "salam" stays normal chat with Gemini,
# exactly as before (the accepted tests use "hello" as their plain-chat example).
GREETING_RE = re.compile(
    r"^(?:(?:hey|hi|hello|ok|okay)\s+)?(?:sammi|sammy|sami|semi)?[\s,]*"
    r"(?:good (?:morning|afternoon|evening|night)|wake up|wakey wakey|i'?m back|i am back|i'?m home|i am home)"
    r"(?:[\s,]+(?:sammi|sammy|sami|semi|buddy|bro|dude|friend|yaar))?[\s,.!]*$")


def _clean(text):
    return " ".join(re.sub(r"[^\w\s']", " ", str(text or "").lower()).split())


def is_greeting(text):
    t = _clean(text)
    return bool(t) and len(t.split()) <= 7 and bool(GREETING_RE.fullmatch(t))


def part_of_day(now):
    h = now.hour
    if 5 <= h < 12:
        return "morning"
    if 12 <= h < 17:
        return "afternoon"
    if 17 <= h < 22:
        return "evening"
    return "night"


def _who(style):
    return {"sir": "sir", "bro": "bro"}.get(style, "sir")  # mixed: "sir" in greetings (D1)


_FOLLOW = {
    "morning": ("What's the plan for today?", "Ready when you are.", "Let's make today a good one."),
    "afternoon": ("What are we doing now?", "How's the day going?", "Ready when you are."),
    "evening": ("What are we doing tonight?", "Good to have you back.", "What's next?"),
    "night": ("Still up? Don't stay too late.", "Late night session, huh?", "What do you need?"),
}


def greeting_text(now, style="mixed", rng=None):
    rng = rng or random
    part = part_of_day(now)
    who = _who(style)
    hello = {"morning": "Good morning", "afternoon": "Good afternoon", "evening": "Good evening",
             "night": "Hey"}[part]
    if style == "bro":
        hello = {"morning": "Morning", "afternoon": "Hey", "evening": "Hey", "night": "Yo"}[part]
    return f"{hello}, {who}. {rng.choice(_FOLLOW[part])}"


def time_words(now):
    h = now.hour % 12 or 12
    return f"{h}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}"


def brief_text(now, style="mixed", weather_line=None, headline=None, reminders_today=()):
    """The morning brief: 2-3 short sentences, fixed wording + the given facts."""
    who = _who(style)
    hello = "Morning" if style == "bro" else "Good morning" if part_of_day(now) == "morning" else "Hello"
    parts = [f"{hello}, {who}. It's {time_words(now)}."]
    if weather_line:
        parts.append(weather_line if weather_line.endswith(".") else weather_line + ".")
    if headline:
        parts.append(f"Top news: {headline.rstrip('.')}.")
    items = [r for r in reminders_today if r][:2]
    if items:
        parts.append("Today: " + " and ".join(items) + ".")
    return " ".join(parts)


def brief_due(last_brief_date, now, enabled=True):
    """True once a day, between 4 AM and 2 PM, when the brief is on and was not given today."""
    return bool(enabled) and 4 <= now.hour < 14 and last_brief_date != now.strftime("%Y-%m-%d")


def headline_for_brief(headlines):
    """A short first headline without the ' - Source' tail, or None."""
    for title, _url, _detail in headlines or ():
        title = re.sub(r"\s+-\s+[^-]{2,40}$", "", str(title)).strip()
        if 10 <= len(title) <= 140:
            return title
    return None
