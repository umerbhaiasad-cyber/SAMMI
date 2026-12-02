"""
urdu_commands.py -- 2026-12-02 (Umer's "last job" list, approved with "start"): Roman Urdu commands and stop words.

1. normalize(text): a WHOLE Roman Urdu command in Urdu word order -> the English command SAMMI already understands,
   so every existing rule (permission gate, action log, voice rules) applies unchanged:
     "vs code ki window ko minimize kar do" -> "minimize vs code"      "ye window minimize kar do" -> "minimize this window"
     "chrome kholo" / "vs code khol do"     -> "open chrome"            "ye band kar do" -> "close this window"
     "awaz kam karo" -> "volume down"        "screenshot lo" -> "take a screenshot"
   Only a full match is rewritten; any other sentence comes back unchanged (Gemini still understands Urdu itself).
2. is_stop(text): "stop", "ruk jao", "bas karo", "chup", "rehne do" ... said as the command itself: SAMMI does nothing
   and says nothing (barge_in.py stops a reply that is being spoken).
Pure functions: nothing runs, nothing is sent or written.
"""

import re

# + how the English speech model wrote Umer's "kar do" / "karo" (2026-12-02 recordings): kurtu, kurdo, gardo, garo ...
_DO = (r"(?:kar do|karo|kardo|kar den|kar dein|kar dijiye|kar dein please|kro|krdo|kar do na|kar de|karde"
       r"|kurtu|kurdo|kurdu|kardu|kar du|kartu|karto|gardo|garo|girdo)")
# "ye window" is often written "a window" by the English model
_THIS = r"(?:ye|yeh|ya|yah|a|is|isko|isse|ise|iss|issko|us|usko|use|ise wali|ye wali|yeh wali)"
_WIN = r"(?:window|windows|tab|app|screen|wali window)"
_BIT = r"(?: (?:thodi|thori|thora|thoda|zara|bohat|bahut|aur))?"  # "awaaz thodi kam karo"
_OF = r"(?: (?:ki|ka|ke|wali|wala))?"
_KO = r"(?: ko)?"
_LEAD = r"(?:(?:hey )?(?:sammy|sammi|sami|samy|sammie) )?(?:please |zara |jaldi )?"
_END = r"(?: (?:please|na|jaldi|zara))?"

_RULES = (
    # minimize: the front window / an app's windows
    (re.compile(_LEAD + r"(?:" + _THIS + r"(?: " + _WIN + r")?|" + _WIN + r")" + _KO
                + r" (?:minimi[sz]e|chhota|chota|choti|neeche) " + _DO + _END), lambda m: "minimize this window"),
    (re.compile(_LEAD + r"(?:minimi[sz]e) " + _DO + _END), lambda m: "minimize this window"),
    (re.compile(_LEAD + r"(.{2,30}?)" + _OF + r"(?: " + _WIN + r")?" + _KO
                + r" (?:minimi[sz]e|chhota|chota|choti) " + _DO + _END), lambda m: f"minimize {m.group(1)}"),
    # maximize
    (re.compile(_LEAD + r"(?:" + _THIS + r"(?: " + _WIN + r")?|" + _WIN + r")" + _KO
                + r" (?:maximi[sz]e|bara|bada|bari|full screen|poori screen pe) " + _DO + _END),
     lambda m: None),  # the window in front cannot be maximized by name: left to the normal path
    (re.compile(_LEAD + r"(.{2,30}?)" + _OF + r"(?: " + _WIN + r")?" + _KO
                + r" (?:maximi[sz]e|bara|bada|full screen) " + _DO + _END), lambda m: f"maximize {m.group(1)}"),
    # close (always asks Umer first: app_control's close rule)
    (re.compile(_LEAD + r"(?:" + _THIS + r"(?: " + _WIN + r")?|" + _WIN + r")" + _KO + r" (?:band|close) " + _DO + _END),
     lambda m: "close this window"),
    (re.compile(_LEAD + r"(.{2,30}?)" + _OF + r"(?: " + _WIN + r")?" + _KO + r" (?:band|close) " + _DO + _END),
     lambda m: f"close {m.group(1)}"),
    # open
    (re.compile(_LEAD + r"(.{2,30}?)" + _KO + r" (?:kholo|khol do|kholdo|khol den|khol dein|khol dijiye|open karo"
                r"|open kar do|open kardo|start karo|start kar do|chalu karo|chalu kar do)" + _END),
     lambda m: f"open {m.group(1)}"),
    # volume
    (re.compile(_LEAD + r"(?:volume|awaz|aawaz|awaaz|aawaaz|sound)" + _KO + _BIT
                + r" (?:kam|halki|dheemi|dheere|neeche|low) " + _DO + _END), lambda m: "volume down"),
    (re.compile(_LEAD + r"(?:volume|awaz|aawaz|awaaz|aawaaz|sound)" + _KO + _BIT
                + r" (?:tez|zyada|ziada|barha|bada|oonchi|unchi|upar|high|full) " + _DO + _END), lambda m: "volume up"),
    (re.compile(_LEAD + r"(?:volume|awaz|aawaz|awaaz|aawaaz|sound)" + _KO + r" (?:band|mute) " + _DO + _END),
     lambda m: "mute"),
    # screenshot
    (re.compile(_LEAD + r"(?:(?:mera|meri|mere|ek|aik|is ka|iska) )?(?:screenshot|screen shot)"
                r"(?: (?:lo|le lo|lelo|lena|le lein|le len|kheencho|khencho|lo na))"
                + _END), lambda m: "take a screenshot"),
)
# Words that can never be an app name in "<name> kholo" / "<name> band karo" (the sentence is left as it was)
_NOT_A_NAME = re.compile(r"\b(?:pe|par|per|mein|main|gana|gaana|song|video|music|awaz|aawaz|volume|light|fan|"
                         r"darwaza|batti)\b")


# 2026-12-02 live test: the English command model writes Umer's "kholo" as "polo" / "holo" / "kolo" ... ("youtube
# polo" then played a YouTube video about polo). "<name> polo" -> "open <name>", but ONLY when <name> is an app or site
# SAMMI knows (tools.match_action), so "marco polo" stays as it was.
_KHOLO_HEARD = re.compile(r"(.{2,30}?) (?:polo|holo|kolo|colo|khulo|kollo|pholo|cola|kohlo|kholo|khol do|ko lo|polo do"
                          r"|kol do|col do|hollow|polu|kolu)")


def _is_known_app(name):
    try:
        import desktop_control
        import tools
        return tools.match_action(f"open {name}") is not None or desktop_control.app_key(name) is not None
    except Exception:  # noqa: BLE001
        return False


def normalize(text):
    """The English command for a whole Roman Urdu command, else the text unchanged."""
    raw = str(text or "")
    if raw.startswith("/"):
        return raw
    t = " ".join(re.sub(r"[^a-z0-9' ]+", " ", raw.lower()).split())
    if not t or len(t.split()) > 12:
        return raw
    m = _KHOLO_HEARD.fullmatch(_LEAD_NAME.sub("", t + " ").strip())
    if m and _is_known_app(m.group(1)):
        return f"open {m.group(1)}"
    for pattern, build in _RULES:
        m = pattern.fullmatch(t)
        if not m:
            continue
        if m.groups() and (_NOT_A_NAME.search(m.group(1) or "") or (m.group(1) or "").split()[0] in
                           {"ye", "yeh", "is", "isko", "ise", "us", "usko", "window", "tab"}):
            continue  # not an app name: a later rule (e.g. volume) may still fit
        out = build(m)
        return out if out else raw
    return raw


STOP_WORDS = frozenset({
    "stop", "stop it", "stop stop", "please stop", "okay stop", "ok stop", "stop please", "stop talking", "be quiet",
    "quiet", "shut up", "enough", "cancel", "cancel it", "never mind", "nevermind", "leave it", "forget it",
    "ruk jao", "ruko", "ruk ja", "rook jao", "bas", "bas karo", "bas kar do", "bus karo", "bas bas", "chup",
    "chup karo", "chup ho jao", "chup kar jao", "khamosh", "rehne do", "rehnay do", "chhoro", "chodo", "chhor do",
    "chod do", "band karo", "band kar do", "mat karo", "nahi", "nahin", "no stop",
    # 2026-12-02: as the English model wrote them for Umer's own recordings (eval_run1.json)
    "chup garo", "chip garo", "chub garo", "chip gado", "baskarto", "bascardo", "baskardo", "basco", "bas cardo",
    "look jao", "look job", "chuk", "chook", "semiestrop", "semi stop",
})
_LEAD_NAME = re.compile(r"^(?:(?:hey|he|hay|hi|ok|okay) )?(?:sammy|sammi|sami|samy|sammie|semmy|semi|samich|saming) ")


def is_stop(text):
    """True when the whole command is a stop word ("stop", "SAMMI stop", "ruk jao", "bas karo", "chup") -- English or
    Roman Urdu. Pure."""
    t = " ".join(re.sub(r"[^a-z' ]+", " ", str(text or "").lower()).split())
    t = _LEAD_NAME.sub("", t + " ").strip()
    return t in STOP_WORDS
