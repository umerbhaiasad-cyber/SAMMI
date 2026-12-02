"""
whatsapp.py -- Dexter plan Phase F (2026-11-27): WhatsApp messages and chats, through WhatsApp Desktop's own link.

  "open my chat with mom"                 -> whatsapp://send?phone=<mom's number>             (opens the chat only)
  "send a WhatsApp to Ali: I'm coming at 8" -> SAMMI writes the text (writing rules), shows it with Ali's number, and
                                             asks on a Send card. ONLY after Umer's click: the chat opens with the
                                             text ready (whatsapp://send?phone=...&text=...) and SAMMI presses Enter
                                             in the WhatsApp window (decision D5, 2026-11-27: "Send card + click").
Safety:
  * the number comes ONLY from Umer's contacts book (typed once with /contacts add); a spoken or AI-made number is
    never used;
  * the action is send_message:whatsapp, a SENSITIVE kind (permissions.py): asked every time, never remembered;
  * Enter is pressed only if the window in front is WhatsApp's own program (WhatsApp.Root.exe / WhatsApp.exe) and only
    once; otherwise SAMMI leaves the text ready and says so (it never presses Enter in another window);
  * nothing is read from WhatsApp, ever (there is no safe official way for a personal account).
Standard library only; the opener, the window check and the key press are injectable for tests.
"""

import re
import time
import unicodedata
import urllib.parse

MAX_TEXT = 900
_URL_RE = re.compile(r"whatsapp://send\?phone=[1-9][0-9]{7,14}(?:&text=[A-Za-z0-9%+._~\-]{1,6000})?")
WHATSAPP_EXES = ("whatsapp.root.exe", "whatsapp.exe")
SEND_ACTION = "send_message:whatsapp"
CHAT_ACTION = "whatsapp_chat:open"
WAIT_SECONDS = 8.0

MSG_NO_NUMBER = ("I don't have {name}'s WhatsApp number yet. Type it once with /contacts add {name} and the number "
                 "with the country code, like +92 300 1234567.")
MSG_NO_CONTACT = "Who should I send it to? Say the name of someone in your contacts."
MSG_SENT = "Sent on WhatsApp."
MSG_READY = "The message is ready in WhatsApp. Press Enter there to send it."
MSG_NOT_SENT = "Okay, I did not send it."
MSG_CHAT_OPEN = "Opening your chat with {name}."
MSG_FAILED = "WhatsApp did not open. Is WhatsApp Desktop installed and signed in?"
MSG_BAD_TEXT = "I could not prepare that message, so nothing was sent."


def clean_text(text):
    if not isinstance(text, str):
        return None
    t = " ".join(unicodedata.normalize("NFKC", text).split())
    if not t or len(t) > MAX_TEXT or any(unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co") for ch in t):
        return None
    return t


def link(phone, text=None):
    """The checked whatsapp:// link, or None. phone like '+923001234567'."""
    digits = str(phone or "").lstrip("+")
    if not re.fullmatch(r"[1-9][0-9]{7,14}", digits):
        return None
    url = "whatsapp://send?phone=" + digits
    if text is not None:
        t = clean_text(text)
        if t is None:
            return None
        url += "&text=" + urllib.parse.quote(t, safe="")
    return url if _URL_RE.fullmatch(url) else None


def _default_opener(url):
    import os

    import desktop_control  # the real-app check: tests and tools never open WhatsApp or press keys
    if not desktop_control._live():
        raise OSError(desktop_control.MSG_NOT_HERE)
    os.startfile(url)


def _foreground_exe():
    """The program file name of the window in front (lower case), or ''."""
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(520)
            buf = ctypes.create_unicode_buffer(520)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return buf.value.rsplit("\\", 1)[-1].lower()
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # noqa: BLE001
        pass
    return ""


def _press_enter():
    import ctypes

    import desktop_control
    if not desktop_control._live():
        return  # never a real key press outside the real app
    user32 = ctypes.windll.user32
    user32.keybd_event(0x0D, 0, 0, 0)
    user32.keybd_event(0x0D, 0, 0x0002, 0)


def open_chat(phone, opener=None):
    url = link(phone)
    if url is None:
        return False, MSG_FAILED
    try:
        (opener or _default_opener)(url)
    except OSError:
        return False, MSG_FAILED
    return True, None


def send_after_click(phone, text, opener=None, foreground=None, press=None, sleep=time.sleep, clock=time.monotonic,
                     wait=WAIT_SECONDS):
    """Run ONLY after Umer's click on the Send card. Opens the chat with the text ready, waits until WhatsApp is the
    window in front (at most `wait` seconds) and presses Enter ONCE. (ok, message): ok True only when Enter was
    pressed in WhatsApp; otherwise the text is left ready and nothing is pressed."""
    url = link(phone, text)
    if url is None:
        return False, MSG_BAD_TEXT
    try:
        (opener or _default_opener)(url)
    except OSError:
        return False, MSG_FAILED
    foreground = foreground or _foreground_exe
    end = clock() + wait
    while clock() < end:
        if foreground() in WHATSAPP_EXES:
            sleep(1.2)  # the chat and the ready text need a moment to load
            if foreground() in WHATSAPP_EXES:
                (press or _press_enter)()
                return True, MSG_SENT
            break
        sleep(0.25)
    return False, MSG_READY


# ---- local parser ------------------------------------------------------------------------------------------------
_LEAD = r"(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)[\s,]*)?(?:please\s+|can you\s+|could you\s+)?"
# HANDOFF 49 (2026-11-28): the laptop's speech-to-text wrote "send my mom a WhatsApp saying hi" as "signed my mom's
# number saying hi". These forms are accepted only together with a contact name AND "saying/that ..." text; the number
# still comes only from the contacts book and nothing is sent without the click on Send.
_MISHEARD_SEND = r"(?:send|sent|signed|sign|sand|cent|sen|sending) "
_SAYING = r"(?:that |saying |and say |to say |says |say )"


def parse(text):
    """('chat', name) | ('send', name, words) | ('open_app',) | None. Strict."""
    raw = str(text or "")
    t = " ".join(unicodedata.normalize("NFKC", raw).lower().split())
    t = t.rstrip(" .!?")
    if not t or len(t) > 400:
        return None
    m = re.fullmatch(_LEAD + r"(?:open |show )?(?:my )?(?:whatsapp )?chat with ([a-z][a-z .\-]{0,23}?)(?: on whatsapp)?"
                     r"(?: please)?", t) or re.fullmatch(_LEAD + r"([a-z][a-z .\-]{0,23}?) (?:ki|ka|ke) (?:whatsapp )?chat "
                                                        r"(?:kholo|khol do|open karo)", t)
    if m:
        return ("chat", m.group(1).strip())
    m = re.fullmatch(_LEAD + r"(?:send (?:a |an )?)?(?:whatsapp|whats app|message|text|msg)(?: message)? (?:to )?"
                     r"([a-z][a-z .\-]{0,23}?)(?: on whatsapp)?[:,]? (?:that |saying |and say |to say |ke |ki )(.{2,})", t) or \
        re.fullmatch(_LEAD + r"(?:send )?([a-z][a-z .\-]{0,23}?) (?:a )?(?:whatsapp|whats app)(?: message)?[:,]? "
                     r"(?:that |saying |and say )(.{2,})", t) or \
        re.fullmatch(_LEAD + r"(?:send (?:a |an )?)?(?:whatsapp|whats app)(?: message)? to ([a-z][a-z .\-]{0,23}?)[:,] (.{2,})", t) or \
        re.fullmatch(_LEAD + _MISHEARD_SEND + r"(?:my )?([a-z][a-z .\-]{0,23}?)(?:'s|s)? (?:a |an )?"
                     r"(?:whatsapp|whats app|message|text|msg|number|note)(?: message)?[:,]? " + _SAYING + r"(.{2,})", t) or \
        re.fullmatch(_LEAD + r"(?:message|text|whatsapp|whats app) (?:to )?(?:my )?([a-z][a-z .\-]{0,23}?)[:,]? "
                     + _SAYING + r"(.{2,})", t)
    if m:
        return ("send", m.group(1).strip(), m.group(2).strip())
    return None
