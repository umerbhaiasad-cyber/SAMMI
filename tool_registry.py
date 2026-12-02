"""
tool_registry.py -- Phase 1 "Brain" (2026-11-25): the ONE list of tools the AI model may ask SAMMI to run.

Provider-neutral on purpose (plain names + JSON schema): brain.py turns this list into Gemini's format today; a later
ChatGPT adapter turns the same list into OpenAI's format. This module runs nothing, sends nothing and imports no AI
library.

SECURITY: a tool call from the model is only a SUGGESTION. check_calls() accepts it only if the tool name is on this
list and every argument has the right type, is on the allowed values and is short plain text. If ANY call in an answer
is bad, NOTHING from that answer runs. What a good call may actually do is decided later by tool_executor.py and the
unchanged local rules (allow-lists, permission gate, action log, voice rules). There is deliberately NO tool for
privacy or permission settings, /forget, wake mode, connecting Gmail, deleting drafts or answering a question SAMMI
asked. send_draft (2026-11-26) only SHOWS the draft with a Send question: Umer's own click / typed yes sends it.
"""

import re
import unicodedata
from collections import namedtuple

import site_search  # Dexter plan Phase E (2026-11-27): the sites whose own search page SAMMI may open
import tools
import writing  # Dexter plan Phase C (2026-11-27): how SAMMI writes emails and messages

ToolCall = namedtuple("ToolCall", "name args")

MAX_CALLS = 4            # more actions than this in one answer -> nothing runs
MAX_TEXT = 300           # a normal argument (name, folder, search words, subject)
MAX_LONG_TEXT = 4000     # the email body (drafts.py applies the real, smaller limit)
MAX_NUMBER = 999999
_LONG_ARGS = frozenset({("write_email", "body")})


def _tool(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": list(required)}}


def _text(description=""):
    return {"type": "string", "description": description} if description else {"type": "string"}


def _choice(values, description=""):
    out = _text(description)
    out["enum"] = list(values)
    return out


_NUMBER = {"number": {"type": "integer"}}
# getattr: older tests replace tools.py with a small stand-in that has no lists (they never use the router).
_APPS = sorted(getattr(tools, "APPS", {}))
_SITES = sorted(getattr(tools, "SITES", {}))

TOOLS = (
    _tool("open_app", "Open an app on Umer's laptop.",
          {"name": _text("App name, for example: " + ", ".join(_APPS) + ".")}, ["name"]),
    _tool("open_site", "Open an approved website in the browser.",
          {"name": _choice(_SITES)}, ["name"]),
    _tool("window_control", "Minimize, restore (bring back) or close an app window.",
          {"action": _choice(("minimize", "restore", "close")),
           "app": _text("App name, for example chrome or notepad.")}, ["action", "app"]),
    _tool("volume_status", "Tell the current speaker volume (read only; cannot change it)."),
    _tool("take_screenshot", "Take a screenshot of the screen and save it on the laptop."),
    _tool("find_files", "Search for files by name in Umer's approved folders.",
          {"query": _text("Part of the file name."),
           "folder": _text("Folder name such as documents, desktop or downloads. Empty if Umer did not say.")},
          ["query"]),
    _tool("create_item", "Create a new empty text file or folder in an approved folder.",
          {"kind": _choice(("file", "folder")), "name": _text("The new name, exactly as Umer said it."),
           "folder": _text("Where to create it, such as documents or desktop. A subfolder goes after a backslash.")},
          ["kind", "name", "folder"]),
    _tool("move_or_rename", "Move one file to another approved folder, or rename it.",
          {"operation": _choice(("move", "rename")),
           "source": _text("Current file name exactly as Umer said it, including the extension if he said it."),
           "folder": _text("Folder the file is in now. A subfolder goes after a backslash."),
           "destination_folder": _text("For move: the new folder."),
           "new_name": _text("For rename: the new file name.")},
          ["operation", "source", "folder"]),
    _tool("trash_file", "Delete one file by moving it into SAMMI Trash (it is not erased and can be taken back).",
          {"name": _text("File name exactly as Umer said it, including the extension if he said it."),
           "folder": _text("Folder the file is in.")}, ["name", "folder"]),
    _tool("list_drafts", "List Umer's saved email drafts."),
    _tool("show_draft", "Show one saved email draft in full.", dict(_NUMBER), ["number"]),
    _tool("open_draft", "Open one saved draft in Umer's email app. It does not send it.", dict(_NUMBER), ["number"]),
    _tool("write_email", "Write a new email from Umer's words (typed or spoken). SAMMI shows it on screen, finds the "
          "address in Umer's own contacts book or asks him to type it, and sends it from his Gmail only after he "
          "clicks Send.",
          {"to": _text("Email address Umer gave. Empty if he gave none; never invent one."),
           "contact": _text("Who the email is for, exactly as Umer said it (for example: mom, Ali, my teacher). "
                            "Empty if he did not say."),
           "subject": _text("Short and clear, at most 8 words."),
           "body": _text("The COMPLETE email following SAMMI's writing rules: greeting, 4 to 8 warm natural "
                         "sentences, closing with Umer's name. One paragraph, no line breaks, at most 1400 "
                         "characters.")},
          ["subject", "body"]),
    _tool("send_draft", "Send one saved email draft from Umer's Gmail. SAMMI shows it first and sends it only after "
          "Umer clicks Send.", dict(_NUMBER), ["number"]),
    # 2026-11-26 (Umer, after the Dexter video)
    _tool("open_folder", "Open a folder in File Explorer so Umer can see it (it only shows the folder).",
          {"name": _text("desktop, documents, downloads, pictures, music, videos, or the name of a folder Umer "
                         "added himself.")}, ["name"]),
    _tool("play_youtube", "Find a video, song, trailer or channel on YouTube and play the best match in the browser.",
          {"query": _text("Short YouTube search words, for example: crimson desert official trailer."),
           "search_page": {"type": "boolean",
                           "description": "true only if Umer asked to SEE the search results instead of playing."}},
          ["query"]),
    _tool("web_answer", "Answer a question that needs fresh information from the internet: news, what is trending, "
          "scores, releases, prices, or a recommendation (what to watch, play, read, learn) based on what is popular "
          "now.", {"question": _text("The question, complete and in English.")}, ["question"]),
    # 2026-11-27 Dexter plan Phase B
    _tool("get_weather", "Tell today's weather in Umer's own city (he set it once with /city)."),
    # 2026-11-27 Dexter plan Phases D, E, I
    _tool("arrange_windows", "Arrange windows on the screen: put two apps side by side, maximize one, switch to one, "
          "hide all windows (show the desktop) or bring them all back.",
          {"action": _choice(("side_by_side", "maximize", "focus", "hide_all", "show_all")),
           "app": _text("The (first) app, for example chrome, vs code, whatsapp. Empty for hide_all / show_all."),
           "second_app": _text("For side_by_side: the app for the right half.")}, ["action"]),
    _tool("media_control", "Press the laptop's media keys: play or pause, next or previous song / video.",
          {"action": _choice(("play_pause", "next", "previous"))}, ["action"]),
    _tool("change_volume", "Change the laptop's speaker volume.",
          {"action": _choice(("up", "down", "mute", "unmute", "set")),
           "level": {"type": "integer", "description": "Only for set: the volume from 1 to 100."}}, ["action"]),
    _tool("play_music", "Play Umer's own Music folder in VLC (for 'play my music'). For a named song use play_youtube."),
    _tool("search_site", "Open a website's own search page for some words, or Google Maps directions to a place.",
          {"site": _choice(sorted(site_search.SEARCH_SITES)),
           "query": _text("The search words, or the place for directions.")}, ["site", "query"]),
    # 2026-11-27 Dexter plan Phases F, G
    _tool("send_whatsapp", "Send a WhatsApp message to someone in Umer's contacts book. SAMMI shows it and sends it "
          "only after Umer clicks Send.",
          {"contact": _text("Who it is for, exactly as Umer said it (mom, Ali ...)."),
           "message": _text("The message, written with SAMMI's writing rules: 1 to 4 natural sentences.")},
          ["contact", "message"]),
    _tool("open_whatsapp_chat", "Open Umer's WhatsApp chat with someone in his contacts book (no message).",
          {"contact": _text("Who, exactly as Umer said it.")}, ["contact"]),
    _tool("set_reminder", "Set a reminder or a timer on the laptop. SAMMI says it when it is due.",
          {"about": _text("What to remind about, in Umer's words (for a timer: 'timer')."),
           "minutes_from_now": {"type": "integer", "description": "For 'in N minutes / hours': the minutes from now."},
           "at_time": _text("For 'at 9 pm': the clock time as HH:MM in 24 hours."),
           "day": _choice(("today", "tomorrow"))}, ["about"]),
    # 2026-11-27 Dexter plan Phase D item 5
    _tool("run_routine", "Open one of Umer's saved routines (several apps, sites and folders at once), for example "
          "'study' for 'open my study setup'.", {"name": _text("The routine name Umer said.")}, ["name"]),
)

_BY_NAME = {t["name"]: t for t in TOOLS}

# Replaces the "Honesty:" part of personality.SYSTEM_PROMPT when tools are offered.
ROUTER_RULES = """
Honesty and tools:
- If you do not know something or cannot do it, say so directly. Never say you did something you did not do.
- You have tools for SAMMI's laptop actions. When Umer asks for one of these actions, call the tool instead of
  answering in words. If he asks for several actions, call several tools in the same turn.
- Only call a tool for a clear request in Umer's latest message. For normal chat and questions, just answer in words.
- To play a song, video, trailer or channel, call play_youtube with short search words (add "official trailer" for
  a trailer, "song" or "official audio" for music). "Show me the trailer" after talking about a game or movie means
  play_youtube with that title.
- To open or show a folder (desktop, documents, downloads, pictures, music, videos, or a folder Umer added), call
  open_folder. Opening only shows it on the screen.
- For questions that need fresh information (news, trending, latest releases, scores, prices) or a recommendation
  of what is popular now, call web_answer. For timeless facts and normal chat, answer yourself.
- For the weather today where Umer lives (rain, temperature, "should I take a jacket"), call get_weather. For the
  weather in another city, call web_answer.
- Windows, media and volume: arrange_windows (side by side, maximize, switch to, hide everything, bring it back),
  media_control (pause, next, previous) and change_volume (up, down, mute, unmute, or set a level).
- To search inside a website (Google, Daraz, Amazon, Wikipedia, Instagram ...) or get directions to a place, call
  search_site. SAMMI only opens the page; it never reads or posts on social media.
- "Play my music" means play_music; a named song, artist or video is play_youtube.
- WhatsApp: send_whatsapp (write the message for Umer; SAMMI shows it and he clicks Send) or open_whatsapp_chat. The
  number comes from his own contacts book: never ask for it and never write one.
- Reminders and timers: set_reminder, with minutes_from_now for "in 20 minutes" or at_time (24 hours) for "at 9 pm".
- "Open my <name> setup / routine / mode" means run_routine with that name.
- A caption, bio or post text (Instagram, Facebook, TikTok, WhatsApp status) is answered in words, written with the
  same writing rules (natural, warm, fitting); SAMMI never posts it.
- There is NO tool for websites that are not in the tool list, reading messages or social media posts, or privacy
  and permission settings. For those, say SAMMI cannot do it yet.
- Email works by voice and by typing. When Umer asks for an email and says what it is about, call write_email at once
  with a short, clear subject and body written from his words. Do NOT ask who it is for or for the address: SAMMI asks
  him to type the address on screen. Leave 'to' empty if he gave no address. Only if he gave no topic at all, ask one
  short question: what should the email say?
- Never say an email was sent. SAMMI sends it only after Umer clicks Send, and tells him itself.
- If Umer named the person ("my mom", "Ali", "my teacher"), put it in 'contact': SAMMI finds the address in his own
  contacts book. Write the body for that person (family = loving, teacher or office = polite, friend = casual).
- Never call a tool to answer a confirmation word such as "yes" on its own.
- You cannot save, remember, store or change anything yourself: not contacts, numbers, email addresses, notes or
  settings. Never say "I will remember", "I've saved", "noted" or "updated". If Umer tells you whose number or email
  something is, or corrects a contact ("no, that's my mom's number"), say you can't change contacts from chat and that
  he can type /contacts add <name> <email or +number>, or /contacts rename <old name> <new name>. For a note, he can
  type /remember <note>.

""".strip() + "\n\n" + writing.WRITING_RULES


NOT_CAUGHT = "Sorry, I didn't catch that."
# Added only when the latest message was SPOKEN (2026-11-25, after Umer's live test: the laptop's speech-to-text wrote
# "open youtube" as "o been you'd you" and Gemini joked about "gibberish").
SPOKEN_RULES = f"""
Spoken message:
- Umer's latest message was SPOKEN and turned into text on the laptop. Speech recognition often mishears words, for
  example "o been you'd you" for "open youtube" or "oben chrom" for "open chrome".
- If it clearly sounds like a request for one of the tools, call that tool.
- If you cannot tell what he meant, reply with exactly: {NOT_CAUGHT}
- Never joke about, quote or comment on garbled or strange text. It is a hearing mistake, not Umer's fault.
""".strip()


# HANDOFF 49 (2026-11-28): Gemini once answered "Alright, I will remember that!" to "no its my mom number", although it
# can save nothing. Whatever the model writes, a sentence that claims SAMMI saved / will remember / changed something
# is removed locally and replaced by the honest way to do it.
_FALSE_MEMORY_RE = re.compile(
    r"\b(?:i\s*(?:'ll|will|shall|am going to|'m going to)\s+(?:remember|keep (?:that|this|it) in mind|make a note|note|"
    r"save|store|update|change|add)|i\s*(?:'ve|have)\s+(?:saved|noted|stored|remembered|updated|changed|added|made a note)"
    r"|(?:i\s*)?(?:noted|saved|updated)\s*(?:it|that)?\s*[!.]|got it[,!.]?\s+(?:i'll|i will)\s+remember|"
    r"i\s+(?:won't|will not)\s+forget)", re.IGNORECASE)
MSG_CANNOT_SAVE = ("I can't save or change anything from chat. For a contact, type /contacts add <name> <email or "
                   "+number>, or /contacts rename <old name> <new name>; for a note, type /remember <note>.")


def honest_reply(text):
    """The model's chat answer without any sentence that falsely claims something was saved or will be remembered (the
    honest instruction is added instead). Unchanged when there is no such claim."""
    text = str(text or "")
    if not _FALSE_MEMORY_RE.search(text.replace("’", "'")):
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s for s in sentences if not _FALSE_MEMORY_RE.search(s.replace("’", "'"))]
    return " ".join(kept + [MSG_CANNOT_SAVE]).strip()


def router_instructions(system_prompt, spoken=False):
    """SAMMI's personality with the old 'Honesty:' section (which says SAMMI cannot do anything) replaced."""
    text = system_prompt.split("Honesty:")[0].strip() + "\n\n" + ROUTER_RULES
    return text + "\n\n" + SPOKEN_RULES if spoken else text


def _plain_text(value, limit, multiline):
    """The cleaned text, or None if it is not short plain text."""
    if not isinstance(value, str) or len(value) > limit:
        return None
    if multiline:
        value = " ".join(value.split())
    value = value.strip()
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp") for ch in value):
        return None
    return value


def _check_one(name, args):
    """A ToolCall with cleaned arguments (every optional one present, '' if not given), or None."""
    spec = _BY_NAME.get(name) if isinstance(name, str) else None
    if spec is None:
        return None
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return None
    properties, required = spec["parameters"]["properties"], spec["parameters"]["required"]
    if any(key not in properties for key in args):
        return None
    clean = {}
    for key, rule in properties.items():
        value = args.get(key)
        if rule["type"] == "boolean":  # 2026-11-26 (play_youtube.search_page): a real true/false only
            if value is None:
                value = False
            if type(value) is not bool:
                return None
        elif rule["type"] == "integer":
            if value is None and key not in required:  # 2026-11-27 (change_volume.level): optional; 0 = not given
                clean[key] = 0
                continue
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            if type(value) is not int or not 1 <= value <= MAX_NUMBER:
                return None
        else:
            if value is None:
                value = ""
            long = (name, key) in _LONG_ARGS
            value = _plain_text(value, MAX_LONG_TEXT if long else MAX_TEXT, long)
            if value is None:
                return None
            if "enum" in rule and (value or key in required):
                value = value.lower()
                if value not in rule["enum"]:
                    return None
            if key in required and not value:
                return None
        clean[key] = value
    return ToolCall(name, clean)


def check_calls(raw_calls):
    """[(name, args), ...] from the model -> a list of ToolCall (exact duplicates removed), or None if ANY call is
    bad or there are too many: then nothing may run."""
    if not raw_calls or len(raw_calls) > MAX_CALLS:
        return None
    out = []
    for name, args in raw_calls:
        call = _check_one(name, args)
        if call is None:
            return None
        if call not in out:  # an action is never repeated automatically
            out.append(call)
    return out
