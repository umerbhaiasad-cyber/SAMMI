"""
writing.py -- Dexter plan Phase C (2026-11-27): intelligent writing for emails and messages.

Umer's example: "write an email for my mom wishing her happy birthday" must give a warm, detailed email, not a bare
"Happy birthday". This module holds:
  * WRITING_RULES -- how SAMMI writes (tone by recipient, 4-8 natural sentences, greeting + closing, Umer's details),
    given to the model with the write_email tool and with every rewrite;
  * parse_edit(text) -- a spoken or typed change to the LAST written text: "make it longer", "more emotional",
    "add that I'll come home on Sunday", "translate it to Urdu", "write it again". Local, no model call;
  * too_thin(body, request) -- a written email that is clearly too short for what was asked gets ONE expand pass;
  * rewrite(brain, kind, fields, instruction) -- ONE separate model request (brain.compose: no history, no tools, no
    personal context) that returns the changed text as JSON. Nothing is sent to anyone here: the caller shows the
    result and the normal Send question (a click) still decides.
Limits that stay (drafts.py, accepted M7): an email body is ONE paragraph (no line breaks) and at most 1500
characters; the subject at most 200.
"""

import json
import re
import time
import unicodedata

import drafts

EDIT_WINDOW_SECONDS = 15 * 60   # "make it longer" refers to an email / message written in the last 15 minutes
MAX_INSTRUCTION = 300
MAX_MESSAGE = 1000              # a WhatsApp message (the link carries it; kept short and readable)

WRITING_RULES = """
How SAMMI writes emails and messages for Umer:
- Write as Umer, in natural, warm, human English. Never robotic, never a template.
- Match the person: family (mom, dad, brother, sister) = loving and personal; friend = casual and friendly;
  teacher, boss, office or company = polite and clear; unknown = friendly and polite.
- An email has a greeting ("Dear Mom," / "Hi Ali," / "Dear Sir,"), 4 to 8 full sentences, and a closing with Umer's
  name ("Love, Umer" / "Best regards, Umer"). All of it is ONE paragraph with no line breaks.
- Use every detail Umer gave (names, days, places, reasons) and add natural, fitting warmth, for example for a
  birthday: wishes, what the person means to him, a hope for the year ahead. Never invent facts that matter
  (dates, money, promises, places) that he did not say.
- A WhatsApp message is shorter: 1 to 4 natural sentences, no subject, no "Dear", like a real text message.
- If Umer asks for short, keep it short. If he asks for Urdu, write in Urdu script.
- Subject: short and clear, at most 8 words (for example "Happy Birthday, Mom!").
""".strip()

MSG_NOTHING_TO_EDIT = ("There is no email or message from the last few minutes to change. Ask me to write one first.")
MSG_EDIT_FAILED = "I could not change it right now, so it is the same as before."

# ---- edit requests ----------------------------------------------------------------------------------------------
_LEAD = r"(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)[\s,]*)?(?:please\s+|can you\s+|could you\s+|now\s+|ok\s+|okay\s+)?"
_IT = r"(?:it|this|that|the (?:email|mail|message|text|whatsapp))"
_STYLE = (r"(?:a bit |a little |much |even |way )?(?:longer|shorter|more \w+(?: \w+)?|less \w+|warmer|sweeter|funnier|"
          r"simpler|nicer|softer|stronger|friendlier|politer|formal|informal|casual|professional|emotional|"
          r"detailed|brief|short|long)")
_PATTERNS = (
    re.compile(_LEAD + r"make " + _IT + r" " + _STYLE + r"(?:\s+please)?"),
    re.compile(_LEAD + r"(?:" + _STYLE + r")\s+please"),
    re.compile(_LEAD + r"(?:add|also say|also mention|mention|say|include|tell (?:her|him|them))\s+(?:that\s+)?.{3,}"),
    re.compile(_LEAD + r"(?:remove|take out|delete|drop)\s+(?:the part about\s+|the line about\s+|the bit about\s+)?.{3,}"
               r"\s+from\s+" + _IT),
    re.compile(_LEAD + r"change\s+.{2,}\s+to\s+.{1,}"),
    re.compile(_LEAD + r"(?:translate|write|rewrite)\s+" + _IT + r"\s+(?:in|into|to)\s+(?:urdu|roman urdu|english)"),
    re.compile(_LEAD + r"(?:rewrite|redo|write)\s+" + _IT + r"(?:\s+again)?(?:\s+please)?"),
    re.compile(_LEAD + r"(?:" + _IT + r"\s+)?(?:in|into|to)\s+(?:urdu|roman urdu)(?:\s+please)?"),
    re.compile(_LEAD + r"(?:urdu|english) (?:mein|me|main) (?:likho|likh do|kar do|karo)"),
    re.compile(_LEAD + r"(?:aur |zyada |thora |thoda )?(?:lamba|chota|chhota|pyara|emotional) (?:karo|kar do|likho)"),
)
# Words that show the sentence is a NEW request, not a change ("write an email to Ali", "add chrome to taskbar").
_NOT_EDIT = re.compile(r"\b(?:write an?|new (?:email|message)|email to|message to|send|open|youtube)\b")
# Objects that an email change never talks about: always a different request.
_NEVER_EDIT = re.compile(r"\b(?:folder|folders|file|files|taskbar|contact|contacts|reminder|reminders|remind|timer|"
                         r"alarm|playlist|volume|desktop|startup|favou?rites|routine|chrome|whatsapp chat)\b")
_EDIT_WORDS = re.compile(r"\b(?:it|this|that|email|mail|message|text|longer|shorter|more|less|add|say|mention|"
                         r"include|change|translate|rewrite|redo|urdu|english|again|lamba|chota|chhota|pyara)\b")


def _clean(text):
    t = unicodedata.normalize("NFKC", str(text or "")).lower()
    t = re.sub(r"[^\w\s'@+.,-]", " ", t)
    return " ".join(t.replace(",", " ").split()).strip(" .")


def parse_edit(text):
    """The change instruction (Umer's own words, cleaned) if the sentence asks to change the last written text,
    else None. Strict: a new request ('write an email to Ali ...') is never an edit."""
    if not isinstance(text, str) or not text.strip() or text.strip().startswith("/") or len(text) > MAX_INSTRUCTION:
        return None
    t = _clean(text)
    if not t or not _EDIT_WORDS.search(t):
        return None
    lead_free = re.sub(r"^" + _LEAD, "", t)
    if _NEVER_EDIT.search(lead_free):
        return None
    if _NOT_EDIT.search(lead_free) and not lead_free.startswith(("add ", "also ", "mention ", "say ", "include ",
                                                                  "change ")):
        return None
    for pattern in _PATTERNS:
        if pattern.fullmatch(t):
            return lead_free or t
    return None


def fresh(last, now=None):
    """True when `last` (session.last_written) is recent enough to be changed by 'make it longer'."""
    if not isinstance(last, dict):
        return False
    return (now if now is not None else time.monotonic()) - last.get("at", 0) <= EDIT_WINDOW_SECONDS


# ---- thin emails get one expand pass ------------------------------------------------------------------------------
_WANTS_SHORT = re.compile(r"\b(?:short|brief|quick|one line|1 line|two lines|2 lines|chota|chhota|small)\b")


def sentence_count(text):
    return len([s for s in re.split(r"(?<=[.!?])\s+", str(text or "").strip()) if len(s.strip()) > 2])


def too_thin(body, request):
    """True when an email body is clearly too short for a normal request (fewer than 4 sentences or under 180
    characters) and Umer did not ask for a short one."""
    if _WANTS_SHORT.search(str(request or "").lower()):
        return False
    return sentence_count(body) < 4 or len(str(body or "")) < 180


# ---- the rewrite request ------------------------------------------------------------------------------------------
REWRITE_EMAIL = (WRITING_RULES + "\n\nYou change an email Umer already has. Apply his change exactly and keep "
                 "everything else that still fits. Answer ONLY with JSON: {\"subject\": \"...\", \"body\": \"...\"}. "
                 "The body is ONE paragraph, no line breaks, at most 1400 characters.")
REWRITE_MESSAGE = (WRITING_RULES + "\n\nYou change a WhatsApp message Umer already has. Apply his change exactly. "
                   "Answer ONLY with JSON: {\"text\": \"...\"}. At most 900 characters, no line breaks.")
EXPAND_EMAIL = (WRITING_RULES + "\n\nUmer asked for the email below, but it is too short. Write the full email from "
                "his request: greeting, 4 to 8 warm natural sentences, closing with his name. Answer ONLY with JSON: "
                "{\"subject\": \"...\", \"body\": \"...\"}. ONE paragraph, no line breaks, at most 1400 characters.")
WRITE_MESSAGE = (WRITING_RULES + "\n\nWrite the WhatsApp message Umer asks for. Answer ONLY with JSON: "
                 "{\"text\": \"...\"}. At most 900 characters, no line breaks.")


def _one_line(text, limit):
    value = " ".join(str(text or "").split())
    if not value or len(value) > limit:
        return None
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp") for ch in value):
        return None
    return value


def _parse_json(raw):
    raw = str(raw or "").strip()
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def checked_email(data, to_for_check=None):
    """(subject, body) from the model's JSON if both pass the drafts rules, else None."""
    if not isinstance(data, dict):
        return None
    subject = _one_line(data.get("subject", ""), drafts.MAX_SUBJECT) or ""
    body = _one_line(data.get("body", ""), drafts.MAX_BODY)
    if not body:
        return None
    if drafts.validate_fields(to_for_check or "someone@example.com", subject, body):
        return None
    return subject, body


def checked_message(data):
    if not isinstance(data, dict):
        return None
    return _one_line(data.get("text", ""), MAX_MESSAGE)


def _compose(brain, instructions, text):
    compose = getattr(brain, "compose", None)
    if not callable(compose):
        return None
    return _parse_json(compose(instructions, text, json_mode=True))


def rewrite_email(brain, subject, body, instruction, to=None):
    """(subject, body) changed as Umer asked, or None. Raises brain.BrainError from the request itself."""
    request = f"Umer's change: {instruction}\n\nThe email now:\nSubject: {subject}\nBody: {body}"
    return checked_email(_compose(brain, REWRITE_EMAIL, request), to)


def expand_email(brain, subject, body, user_request, to=None):
    request = f"Umer's request: {user_request}\n\nThe short email:\nSubject: {subject}\nBody: {body}"
    return checked_email(_compose(brain, EXPAND_EMAIL, request), to)


def rewrite_message(brain, text, instruction):
    request = f"Umer's change: {instruction}\n\nThe message now: {text}"
    return checked_message(_compose(brain, REWRITE_MESSAGE, request))


def write_message(brain, about, recipient=""):
    request = f"Umer wants to send a WhatsApp message{(' to ' + recipient) if recipient else ''}. He said: {about}"
    return checked_message(_compose(brain, WRITE_MESSAGE, request))
