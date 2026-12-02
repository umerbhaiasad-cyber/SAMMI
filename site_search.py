"""
site_search.py -- Dexter plan Phase E (2026-11-27): search inside websites by voice.

"search cricket on Google", "search shoes on Daraz", "directions to Lahore", "show me Cristiano on Instagram":
SAMMI opens the site's OWN search page for the words in the default browser, exactly like typing them into the site's
search box. Nothing is read from the page, nothing is posted, no account is touched (decision D4 + the plan's honest
limit: Instagram / Facebook / TikTok are only OPENED; Umer reads and posts himself).

Only the fixed templates below can be opened; the words are URL-encoded and the final address is checked against the
template's own prefix right before opening. Each site is a developer-trusted action site_search:<site> in
permissions.py. Standard library only.
"""

import re
import unicodedata
import urllib.parse
import webbrowser

# site key -> (label, spoken names, URL prefix the encoded words are appended to)
SEARCH_SITES = {
    "google": ("Google", ("google",), "https://www.google.com/search?q="),
    "youtube": ("YouTube", ("youtube", "you tube", "yt"), "https://www.youtube.com/results?search_query="),
    "daraz": ("Daraz", ("daraz",), "https://www.daraz.pk/catalog/?q="),
    "amazon": ("Amazon", ("amazon",), "https://www.amazon.com/s?k="),
    "wikipedia": ("Wikipedia", ("wikipedia", "wiki"), "https://en.wikipedia.org/w/index.php?search="),
    "maps": ("Google Maps", ("maps", "google maps", "map"), "https://www.google.com/maps/search/?api=1&query="),
    "directions": ("Google Maps", ("directions",), "https://www.google.com/maps/dir/?api=1&destination="),
    "instagram": ("Instagram", ("instagram", "insta"), "https://www.instagram.com/explore/search/keyword/?q="),
    "facebook": ("Facebook", ("facebook", "fb"), "https://www.facebook.com/search/top?q="),
    "twitter": ("X", ("twitter", "x", "x.com"), "https://x.com/search?q="),
    "tiktok": ("TikTok", ("tiktok", "tik tok"), "https://www.tiktok.com/search?q="),
    "linkedin": ("LinkedIn", ("linkedin", "linked in"), "https://www.linkedin.com/search/results/all/?keywords="),
    "netflix": ("Netflix", ("netflix",), "https://www.netflix.com/search?q="),
    "github": ("GitHub", ("github", "git hub"), "https://github.com/search?q="),
    "drive": ("Google Drive", ("google drive", "drive"), "https://drive.google.com/drive/search?q="),
    "chatgpt": ("ChatGPT", ("chatgpt", "chat gpt"), "https://chatgpt.com/?q="),
}
MAX_QUERY = 150
_SAFE_TAIL = re.compile(r"[A-Za-z0-9%+._~\-]{1,600}")

MSG_DONE = "Searching {label} for it."
MSG_DIRECTIONS = "Here are the directions on Google Maps."
MSG_FAILED = "I could not open that search."


def site_key(spoken):
    t = " ".join(re.sub(r"[^a-z0-9. ]", " ", str(spoken or "").lower()).split())
    t = re.sub(r"^(?:the|my)\s+", "", t)
    for key, (_label, names, _url) in SEARCH_SITES.items():
        if t == key or t in names:
            return key
    return None


def clean_query(query):
    if not isinstance(query, str):
        return None
    q = " ".join(unicodedata.normalize("NFKC", query).split()).strip(" .,!?")
    if not q or len(q) > MAX_QUERY or any(unicodedata.category(ch)[0] == "C" for ch in q):
        return None
    return q


def search_url(key, query):
    """The checked search address, or None."""
    if key not in SEARCH_SITES:
        return None
    q = clean_query(query)
    if q is None:
        return None
    prefix = SEARCH_SITES[key][2]
    tail = urllib.parse.quote_plus(q)
    url = prefix + tail
    if not url.startswith(prefix) or not _SAFE_TAIL.fullmatch(tail):
        return None
    return url


def open_search(key, query, opener=None):
    """(ok, message). Opens ONE checked search page in the default browser."""
    url = search_url(key, query)
    if url is None:
        return False, MSG_FAILED
    if opener is None:
        import desktop_control  # the real-app check (tests and tools never open a browser)
        if not desktop_control._live():
            return False, desktop_control.MSG_NOT_HERE
    try:
        ok = (opener or webbrowser.open)(url)
    except Exception:  # noqa: BLE001
        return False, MSG_FAILED
    if not ok:
        return False, MSG_FAILED
    return True, MSG_DIRECTIONS if key == "directions" else MSG_DONE.format(label=SEARCH_SITES[key][0])


# ---- local parser ------------------------------------------------------------------------------------------------
_LEAD = r"(?:(?:hey\s+)?(?:sammi|sammy|sami|semi)[\s,]*)?(?:please\s+|can you\s+|could you\s+)?"


def parse(text):
    """(site_key, query) for a clear 'search X on <site>' / 'directions to X' sentence, else None."""
    t = " ".join(re.sub(r"[^\w\s'.]", " ", str(text or "").lower()).split())
    if not t or len(t.split()) > 16:
        return None
    m = re.fullmatch(_LEAD + r"(?:show me |give me |get )?(?:the )?directions? (?:to|for) (.+?)(?: on (?:google )?maps)?"
                     r"(?: please)?", t) or re.fullmatch(_LEAD + r"(?:how (?:do i|to) get to|navigate to|take me to) (.+?)"
                                                         r"(?: please)?", t)
    if m:
        return ("directions", m.group(1))
    m = re.fullmatch(_LEAD + r"(?:search|search for|look up|find|google) (.+?) (?:on|in) ([a-z. ]{1,14}?)(?: please)?", t)
    if m and site_key(m.group(2)) and site_key(m.group(2)) != "youtube":
        return (site_key(m.group(2)), m.group(1))
    m = re.fullmatch(_LEAD + r"(?:show me |find |open )?([a-z. ]{1,14}?) (?:on|in) (?:the )?(?:maps|google maps)(?: please)?", t)
    if m:
        return ("maps", m.group(1))
    m = re.fullmatch(_LEAD + r"([a-z. ]{1,14}?) (?:pe|par|per|mein|main) (.+?) (?:search karo|search kar do|dhoondo|dhundo)"
                     r"(?: please)?", t)
    if m and site_key(m.group(1)) and site_key(m.group(1)) != "youtube":
        return (site_key(m.group(1)), m.group(2))
    m = re.fullmatch(_LEAD + r"(?:open |show me |show )?([a-z][a-z. ]{1,30}?)'?s? (instagram|facebook|tiktok|twitter|linkedin)"
                     r"(?: profile| page| account)?(?: please)?", t)
    if m and m.group(1) not in ("my", "the", "open", "show"):
        return (site_key(m.group(2)), m.group(1))
    return None
