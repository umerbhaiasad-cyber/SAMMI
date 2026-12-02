"""
test_dexter_whatsapp.py -- Dexter plan Phases F and G (2026-11-27): WhatsApp chats and messages (Send card + click,
D5), reminders and timers, proactive tips (D6), "show me that article".
Run: python test_dexter_whatsapp.py
Safe: WhatsApp, the window check, the Enter key and the browser are fakes; Gemini is a fake; files in temp folders.
"""

import datetime
import tempfile
from pathlib import Path
from unittest import mock

import dexter_testkit as kit
from dexter_testkit import check, section

import contacts  # noqa: E402
import dexter  # noqa: E402
import interaction as ix  # noqa: E402
import permissions as p  # noqa: E402
import reminders as rm  # noqa: E402
import tool_registry as reg  # noqa: E402
import whatsapp as wa  # noqa: E402

STATE = kit.FakeBrain.STATE
D = datetime.datetime
NOW = D(2026, 11, 27, 10, 0, 0)
ALI = "+923001234567"

# ---------------------------------------------------------------------------------------------------------------------
section("A. WhatsApp links and sentences")
check("chat link", wa.link(ALI) == "whatsapp://send?phone=923001234567")
check("message link: text encoded", wa.link(ALI, "I'm coming at 8 & bringing food")
      == "whatsapp://send?phone=923001234567&text=I%27m%20coming%20at%208%20%26%20bringing%20food")
for bad in ("03001234567", "+0123", "abc", None):
    check(f"bad number refused: {bad!r}", wa.link(bad) is None)
check("a hidden control character in the text is refused", wa.link(ALI, "hi‮evil") is None)
check("a too long text is refused", wa.link(ALI, "x" * 1000) is None)
for s, want in (("open my chat with mom", ("chat", "mom")), ("chat with ali on whatsapp", ("chat", "ali")),
                ("send a whatsapp to ali that I'm coming at 8", ("send", "ali", "i'm coming at 8")),
                ("whatsapp ali saying running late", ("send", "ali", "running late")),
                ("message mom on whatsapp that I reached home", ("send", "mom", "i reached home")),
                ("send ali a whatsapp saying happy birthday", ("send", "ali", "happy birthday")),
                ("whatsapp to ali: see you at 5", ("send", "ali", "see you at 5"))):
    check(f"parse {s!r}", wa.parse(s) == want, wa.parse(s))
for s in ("open whatsapp", "what is whatsapp", "send an email to ali", ""):
    check(f"not a WhatsApp chat/send: {s!r}", wa.parse(s) is None, wa.parse(s))
check("sending is SENSITIVE (asked every time, never remembered)", p.decide(wa.SEND_ACTION).level == p.SENSITIVE
      and not p.decide(wa.SEND_ACTION).can_remember)
check("opening a chat is developer-trusted", p.decide(wa.CHAT_ACTION).level == p.TRUSTED)

section("B. after the click: Enter only in WhatsApp's own window")
opened, pressed = [], []
clock = iter(range(100)).__next__
ok, msg = wa.send_after_click(ALI, "Coming at 8!", opener=opened.append, foreground=lambda: "whatsapp.root.exe",
                              press=lambda: pressed.append(1), sleep=lambda s: None, clock=lambda: 0)
check("WhatsApp in front: Enter pressed once, 'Sent'", ok and msg == wa.MSG_SENT and pressed == [1]
      and opened == ["whatsapp://send?phone=923001234567&text=Coming%20at%208%21"], (ok, msg, opened))
pressed.clear()
t = {"v": 0.0}


def tick(_s):
    t["v"] += 1.0


ok, msg = wa.send_after_click(ALI, "Coming at 8!", opener=lambda u: None, foreground=lambda: "chrome.exe",
                              press=lambda: pressed.append(1), sleep=tick, clock=lambda: t["v"])
check("another window in front: NO key press, text left ready", not ok and msg == wa.MSG_READY and pressed == [])
fronts = iter(["whatsapp.root.exe", "chrome.exe", "chrome.exe", "chrome.exe"])
pressed.clear()
ok, msg = wa.send_after_click(ALI, "Coming at 8!", opener=lambda u: None, foreground=lambda: next(fronts, "chrome.exe"),
                              press=lambda: pressed.append(1), sleep=lambda s: None, clock=lambda: 0)
check("WhatsApp first, then another window takes the front before Enter: NO key press", not ok and pressed == [], (ok, msg))


def no_app(_u):
    raise OSError("no handler")


check("WhatsApp missing: failure, nothing pressed", wa.send_after_click(ALI, "x", opener=no_app, press=lambda: 1 / 0)[0] is False)

section("C. reminders: parsing")
for s, due, label in (("remind me at 9 to study", NOW.replace(hour=21), "study"),
                      ("remind me at 11 am to call the bank", NOW.replace(hour=11), "call the bank"),
                      ("remind me in 20 minutes to take a break", NOW + datetime.timedelta(minutes=20), "take a break"),
                      ("remind me tomorrow at 8 am to pay the bill", (NOW + datetime.timedelta(days=1)).replace(hour=8), "pay the bill"),
                      ("remind me to drink water in 1 hour", NOW + datetime.timedelta(hours=1), "drink water"),
                      ("remind me at 9:30 pm that the match starts", NOW.replace(hour=21, minute=30), "the match starts")):
    got = rm.parse(s, NOW)
    check(f"reminder {s!r}", got is not None and got[0] == due and got[1] == label and got[2] == "reminder", got)
for s, minutes in (("set a timer for 10 minutes", 10), ("timer 5 minutes", 5), ("set a 30 second timer", 0.5)):
    got = rm.parse(s, NOW)
    check(f"timer {s!r}", got is not None and got[2] == "timer" and got[0] == NOW + datetime.timedelta(minutes=minutes), got)
check("a time that passed today -> 'say tomorrow'", rm.parse("remind me at 9 am to study", NOW) == (None, rm.MSG_PAST, "error"))
for s in ("remind me", "what time is it", "timer", "remind me at 25 to x", "remind me in 9 days to x", ""):
    check(f"not a reminder: {s!r}", rm.parse(s, NOW) is None, rm.parse(s, NOW))
check("when_words", rm.when_words(NOW + datetime.timedelta(minutes=20), NOW) == "in 20 minutes"
      and rm.when_words(NOW.replace(hour=21), NOW) == "at 9:00 PM")

section("D. reminders: the book")
TMP = Path(tempfile.mkdtemp(prefix="sammi_rem_t_"))
book = rm.ReminderBook(TMP / "r.json")
ok, msg = book.add(NOW + datetime.timedelta(minutes=20), "take a break", "reminder", NOW)
check("add", ok and msg == "Okay, I'll remind you in 20 minutes.", msg)
book.add(NOW.replace(hour=21), "study", "reminder", NOW)
check("today's labels for the morning brief", book.today_labels(NOW) == ["take a break at 10:20 AM", "study at 9:00 PM"])
check("nothing due yet", book.take_due(NOW) == [])
again = rm.ReminderBook(TMP / "r.json")
check("saved: survives a restart", [i["label"] for i in again.items()] == ["take a break", "study"])
due = again.take_due(NOW + datetime.timedelta(minutes=21))
check("due one is taken once", [i["label"] for i in due] == ["take a break"] and again.take_due(NOW + datetime.timedelta(minutes=22)) == [])
check("spoken", rm.spoken_due(due[0]) == "Reminder: take a break." and "While I was off" in rm.spoken_due(due[0], late=True))
check("more than 7 days ahead refused", book.add(NOW + datetime.timedelta(days=8), "x", "reminder", NOW) == (False, rm.MSG_TOO_FAR))
(TMP / "bad.json").write_text("[", encoding="utf-8")
check("damaged file: empty, never overwritten", rm.ReminderBook(TMP / "bad.json").add(NOW + datetime.timedelta(hours=1), "x", "reminder", NOW)[0] is False
      and (TMP / "bad.json").read_text(encoding="utf-8") == "[")

section("E. router tools")
names = {t["name"] for t in reg.TOOLS}
check("new tools", {"send_whatsapp", "open_whatsapp_chat", "set_reminder"} <= names, names)
check("router: reminders are no longer 'cannot do'", "alarms, timers, reminders" not in reg.ROUTER_RULES)
check("set_reminder minutes passes", reg.check_calls([("set_reminder", {"about": "tea", "minutes_from_now": 15})]) is not None)

# ---------------------------------------------------------------------------------------------------------------------
section("F. the real core: WhatsApp with the Send card")
SENT = []
PATCHES = ((wa, "send_after_click", lambda phone, text: (SENT.append((phone, text)) or (True, wa.MSG_SENT))),
           (wa, "open_chat", lambda phone: (SENT.append((phone, None)) or (True, None))))
with kit.core_session(answers=["yes"], extra_patches=PATCHES) as s:
    s.handle_turn(f"/contacts add ali {ALI}", ix.TYPED)
    STATE["compose_next"] = [{"text": "Hey Ali, I'm coming at 8!"}]
    s.handle_turn("send a whatsapp to ali that I'm coming at 8", ix.WAKE)
    check("by voice: written, shown with the number, Send card asked, then sent",
          SENT == [(ALI, "Hey Ali, I'm coming at 8!")] and len(s.ui.questions(ix.PERMISSION)) == 1
          and "Hey Ali, I'm coming at 8!" in s.ui.screen_text() and ALI in s.ui.screen_text(), (SENT, s.spoken))
    check("the message text and number are never spoken", not any("coming at 8" in t or ALI in t for t in s.spoken), s.spoken)
    check("logged as send_message:whatsapp (SENSITIVE) without the text", ("send_message:whatsapp", "SUCCESS") in kit.audit()
          and "coming at 8" not in kit.audit_text() and ALI not in kit.audit_text())
    check("Gemini never got the number", not any(ALI in c[1] for c in STATE["composed"]))

with kit.core_session(answers=["no"], extra_patches=PATCHES) as s:
    SENT.clear()
    contacts.handle_command(f"/contacts add ali {ALI}", False, s.contacts_book())
    STATE["compose_next"] = [{"text": "Running late, sorry!"}]
    s.handle_turn("whatsapp ali saying running late", ix.WAKE)
    check("'no' on the Send card: nothing sent", SENT == [] and ("send_message:whatsapp", "DENIED") in kit.audit())
    STATE["compose_next"] = [{"text": "Running about 15 minutes late, really sorry!"}]
    s.ui.answers.append("yes")
    s.handle_turn("make it more detailed", ix.WAKE)
    check("'make it more detailed' changes the message and asks again", SENT == [(ALI, "Running about 15 minutes late, really sorry!")]
          and len(s.ui.questions(ix.PERMISSION)) == 2, SENT)

with kit.core_session(extra_patches=PATCHES) as s:
    SENT.clear()
    s.handle_turn("send a whatsapp to tom that hi", ix.WAKE)
    check("no number in the book: nothing sent, told how to add it", SENT == [] and "/contacts add tom" in s.spoken[-1])
    contacts.handle_command(f"/contacts add mom {ALI}", False, s.contacts_book())
    s.handle_turn("open my chat with ammi", ix.WAKE)
    check("open a chat (no text) by voice", SENT == [(ALI, None)] and s.spoken[-1] == wa.MSG_CHAT_OPEN.format(name="mom"))

with kit.core_session(answers=["yes"], extra_patches=PATCHES) as s:
    SENT.clear()
    contacts.handle_command(f"/contacts add ali {ALI}", False, s.contacts_book())
    STATE["next"] = [kit.RouteReply("", [("send_whatsapp", {"contact": "ali", "message": "Bro I'm 10 minutes late, sorry!"})])]
    s.handle_turn("tell ali on whatsapp I'm running a bit late", ix.WAKE)
    check("the brain's send_whatsapp: shown, Send card, then sent with the BOOK's number",
          SENT == [(ALI, "Bro I'm 10 minutes late, sorry!")] and len(s.ui.questions(ix.PERMISSION)) == 1, SENT)
    STATE["next"] = [kit.RouteReply("", [("send_whatsapp", {"contact": "+923331112222", "message": "hi"})])]
    s.handle_turn("whatsapp this number hi", ix.WAKE)
    check("a number in place of a contact name is never used", len(SENT) == 1 and "/contacts add" in s.spoken[-1], s.spoken)

with kit.core_session() as s:
    with mock.patch.object(dexter, "_now", lambda: NOW):
        STATE["next"] = [kit.RouteReply("", [("set_reminder", {"about": "check the oven", "minutes_from_now": 15})])]
        s.handle_turn("can you ping me about the oven in a quarter hour", ix.WAKE)
        check("the brain's set_reminder (minutes)", s.spoken[-1] == "Okay, I'll remind you in 15 minutes.", s.spoken)
        STATE["next"] = [kit.RouteReply("", [("set_reminder", {"about": "call dad", "at_time": "21:30"})])]
        s.handle_turn("I need to call dad tonight at half nine", ix.WAKE)
        check("the brain's set_reminder (clock time)", s.spoken[-1] == "Okay, I'll remind you at 9:30 PM.", s.spoken)
        STATE["next"] = [kit.RouteReply("", [("set_reminder", {"about": "x", "at_time": "08:00"})])]
        s.handle_turn("remind me at eight this morning", ix.WAKE)
        check("a passed time from the brain is refused", s.spoken[-1] == rm.MSG_PAST, s.spoken)

section("G. the real core: reminders, tips, article")
with kit.core_session() as s:
    with mock.patch.object(dexter, "_now", lambda: NOW):
        s.handle_turn("remind me in 20 minutes to take a break", ix.WAKE)
    check("reminder by voice: set, local, logged", s.spoken[-1] == "Okay, I'll remind you in 20 minutes."
          and STATE["routed"] == [] and ("set_reminder:reminder", "SUCCESS") in kit.audit(), s.spoken)
    check("due later: announced once", dexter.due_announcements(s, NOW + datetime.timedelta(minutes=21))
          == ["Reminder: take a break."] and dexter.due_announcements(s, NOW + datetime.timedelta(minutes=22)) == [])
    with mock.patch.object(dexter, "_now", lambda: NOW):
        s.handle_turn("remind me at 9 to study", ix.WAKE)
        check("missed while off -> 'While I was off'", dexter.due_announcements(s, NOW.replace(hour=23), first=True)
              == ["While I was off, you had a reminder: study."])
        s.handle_turn("/reminders", ix.WAKE)
    check("/reminders by voice: on screen", s.spoken[-1] == rm.MSG_NONE)
    check("tips are never spoken outside the real app (the accepted tests expect the old replies)",
          dexter.maybe_tip(s, 0.0) is None)
    with mock.patch.object(dexter, "TIPS_OUTSIDE_APP", True):
        check("tips: one, then quiet for 10 minutes", dexter.maybe_tip(s, 0.0) is not None and dexter.maybe_tip(s, 60.0) is None
              and dexter.maybe_tip(s, 601.0) is not None)
        s._last_tip_at = None
        s.spoken.clear()
        s.handle_turn("open chrome", ix.WAKE)
        check("a tip follows a successful 'open chrome'", s.spoken[0] == "Opening Chrome." and len(s.spoken) == 2
              and s.spoken[1].startswith("Tip:"), s.spoken)
        s.handle_turn("/tips off", ix.TYPED)
        check("/tips off: no tip at all", dexter.maybe_tip(s, 99999.0) is None)
    s.handle_turn("/tips on", ix.WAKE)
    check("a spoken /tips change is refused", s.spoken[-1] == dexter.MSG_SETTING_BY_VOICE)
    s.handle_turn("what's trending in gaming", ix.WAKE)  # brain chat (fake) -> no sources
    STATE["next"] = [kit.RouteReply("", [("web_answer", {"question": "what's trending in gaming"})])]
    s.handle_turn("what's trending in gaming today", ix.WAKE)
    OPEN = []
    import desktop_control  # noqa: E402  (the real-app check; here the browser is a fake, so it is simulated)
    with mock.patch("webbrowser.open", lambda u: OPEN.append(u) or True), \
         mock.patch.object(desktop_control, "_live", lambda: True):
        s.handle_turn("show me that article", ix.WAKE)
    check("'show me that article' opens the source of the last answer", OPEN == ["https://news.example/a"]
          and ("open_source:link", "SUCCESS") in kit.audit(), (OPEN, s.spoken))
    s.last_sources = [("evil", "http://evil.example/x"), ("js", "javascript:alert(1)")]
    OPEN.clear()
    with mock.patch("webbrowser.open", lambda u: OPEN.append(u) or True), \
         mock.patch.object(desktop_control, "_live", lambda: True):
        s.handle_turn("open the first one", ix.WAKE)
        s.handle_turn("open the second one", ix.WAKE)
    check("a source that is not https is never opened", OPEN == [] and "does not look safe" in s.spoken[-1], s.spoken)
    s.handle_turn("what are my reminders", ix.WAKE)
    check("'what are my reminders' by voice: listed on screen", s.spoken[-1] in (rm.MSG_LISTED, rm.MSG_NONE), s.spoken[-1])

kit.finish("Dexter WhatsApp and reminders")
