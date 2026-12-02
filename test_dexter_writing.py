"""
test_dexter_writing.py -- Dexter plan Phase C (2026-11-27): intelligent writing, edit by voice, contacts book.
Run: python test_dexter_writing.py
Safe: Gemini, Gmail and the speaker are fakes; every file lives in a temp folder (dexter_testkit).
"""

import json
import tempfile
from pathlib import Path

import dexter_testkit as kit
from dexter_testkit import check, section

import contacts  # noqa: E402
import drafts  # noqa: E402
import interaction as ix  # noqa: E402
import tool_registry as reg  # noqa: E402
import writing  # noqa: E402

RouteReply = kit.RouteReply
STATE = kit.FakeBrain.STATE
MOM = "mom.test@example.com"
WARM = ("Dear Mom, happy birthday! You are the best mother anyone could ask for, and I am so lucky to have you. "
        "Thank you for your love, your patience and every prayer you made for me. I hope this year brings you good "
        "health, lots of smiles and everything you wish for. I will call you tonight and I can't wait to celebrate "
        "with you soon. Love, Umer")

# ---------------------------------------------------------------------------------------------------------------------
section("A. contact names and numbers")
for raw, want in (("Mom", "mom"), ("my mom", "mom"), ("Mom's", "mom"), ("  ALI  ", "ali"), ("the teacher", "teacher"),
                  ("Ali Khan", "ali khan")):
    check(f"clean_name({raw!r}) = {want!r}", contacts.clean_name(raw) == want, contacts.clean_name(raw))
for raw in ("", "a" * 30, "ali@x.com", "<script>", None, "mom\x00"):
    check(f"bad name refused: {raw!r}", contacts.clean_name(raw) is None)
for raw, want in (("+92 300 1234567", "+923001234567"), ("+92-300-123-4567", "+923001234567"),
                  ("0092 300 1234567", "+923001234567"), ("+1 (415) 555-0100", "+14155550100")):
    check(f"clean_phone({raw!r})", contacts.clean_phone(raw) == want, contacts.clean_phone(raw))
for raw in ("03001234567", "300 1234567", "+0 300 1234567", "+92", "+92 300 1234567 999999999", "abc"):
    check(f"local / bad number refused: {raw!r}", contacts.clean_phone(raw) is None)

section("B. the contacts book file")
TMP = Path(tempfile.mkdtemp(prefix="sammi_contacts_t_"))
book = contacts.ContactBook(TMP / "c.json")
check("a new book is empty", book.names() == [] and book.warning == "")
ok, msg = book.add("mom", MOM)
check("add an email", ok and "mom" in msg, msg)
ok, msg = book.add("mom", "+92 300 1234567")
check("add a number to the same contact", ok and "WhatsApp number" in msg, msg)
ok, msg = book.add("ali", "03001234567")
check("a local number is refused with the country-code hint", not ok and msg == contacts.MSG_BAD_PHONE, msg)
ok, msg = book.add("ali", "not an address")
check("nonsense is refused", not ok)
ok, msg = book.add("ali", "ali@@x")
check("a bad email is refused by the drafts rule", not ok)
again = contacts.ContactBook(TMP / "c.json")
check("saved and read back", again.find("mom")[1] == {"email": MOM, "phone": "+923001234567"}, again.find("mom"))
for spoken in ("Mom", "my mother", "ammi", "Mama"):
    check(f"family word finds mom: {spoken!r}", again.email_for(spoken) == ("mom", MOM), again.email_for(spoken))
check("an unknown name finds nothing", again.find("tom") == (None, None))
ok, msg = again.remove("mom")
check("remove", ok and again.find("mom") == (None, None), msg)
(TMP / "bad.json").write_text("{not json", encoding="utf-8")
bad = contacts.ContactBook(TMP / "bad.json")
check("a damaged file: empty book + warning", bad.names() == [] and "damaged" in bad.warning)
ok, _m = bad.add("ali", "ali@example.com")
check("a damaged file is never overwritten", not ok and (TMP / "bad.json").read_text(encoding="utf-8") == "{not json")
(TMP / "evil.json").write_text(json.dumps({"version": 1, "contacts": {"x": {"email": "a@b.com\r\nBcc: z@z.com"}}}),
                               encoding="utf-8")
check("a hand-edited address with a line break is refused", contacts.ContactBook(TMP / "evil.json").names() == [])
full = contacts.ContactBook(TMP / "full.json")
for i in range(contacts.MAX_CONTACTS):
    full.add(f"p{i}", f"p{i}@example.com")
check("at most 50 contacts", full.add("one more", "x@example.com") == (False, contacts.MSG_FULL))

section("C. /contacts command")
cbook = contacts.ContactBook(TMP / "cmd.json")
check("spoken /contacts is refused", contacts.handle_command("/contacts add mom a@b.com", True, cbook)
      == (contacts.MSG_VOICE_REFUSAL, []) and cbook.names() == [])
msg, _l = contacts.handle_command("/contacts add ali +92 300 1234567", False, cbook)
check("a number typed with spaces", cbook.phone_for("ali") == ("ali", "+923001234567"), (msg, cbook.find("ali")))
msg, _l = contacts.handle_command("/contacts add ali khan ali.k@example.com", False, cbook)
check("a two-word name with an email", cbook.email_for("ali khan") == ("ali khan", "ali.k@example.com"))
msg, lines = contacts.handle_command("/contacts", False, cbook)
check("list: on screen only, the spoken text has no address", msg == contacts.MSG_LISTED and "@" not in msg
      and any("ali.k@example.com" in line for line in lines))
check("help for a bad command", contacts.handle_command("/contacts blah", False, cbook)[0] == contacts.HELP)

# ---------------------------------------------------------------------------------------------------------------------
section("D. edit requests are recognised strictly")
for sentence in ("make it longer", "make it more emotional", "Hey SAMMI, make it a bit shorter", "make the email warmer",
                 "add that I'll come home on Sunday", "also mention that dad says hi", "translate it to urdu",
                 "write it in roman urdu", "rewrite it", "write it again please", "make it more formal please",
                 "change Sunday to Saturday", "urdu mein likho", "thora lamba karo", "remove the part about money from it"):
    check(f"edit: {sentence!r}", writing.parse_edit(sentence) is not None, writing.parse_edit(sentence))
for sentence in ("write an email to Ali about the match", "open chrome", "make a folder called work", "", "/draft show 1",
                 "what is the weather", "send it", "add chrome to my taskbar", "remind me at 9", "play it on youtube",
                 "it is longer than I thought"):
    check(f"not an edit: {sentence!r}", writing.parse_edit(sentence) is None, writing.parse_edit(sentence))

section("E. thin emails, JSON checks")
check("a bare 'Happy birthday' is too thin", writing.too_thin("Happy birthday Mom!", "write an email for my mom"))
check("the warm email is not thin", not writing.too_thin(WARM, "write an email for my mom"))
check("'short email' asked: never expanded", not writing.too_thin("Running late, sorry.", "write a short email to Ali"))
check("checked_email accepts the warm email", writing.checked_email({"subject": "Happy Birthday, Mom!", "body": WARM})
      == ("Happy Birthday, Mom!", WARM))
check("line breaks from the model are joined into one paragraph",
      writing.checked_email({"subject": "Hi", "body": "Dear Ali,\n\nSee you soon.\nUmer"}) == ("Hi", "Dear Ali, See you soon. Umer"))
check("a hidden control character is refused", writing.checked_email({"subject": "Hi", "body": "a‮b"}) is None)
check("a too long body is refused", writing.checked_email({"subject": "Hi", "body": "x" * 1600}) is None)
check("no body is refused", writing.checked_email({"subject": "Hi"}) is None)
check("garbage JSON gives None", writing._parse_json("not json") is None and writing._parse_json("[1]") is None)
check("JSON inside extra text is found", writing._parse_json('Sure: {"text": "hi"}') == {"text": "hi"})


class OneShot:
    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def compose(self, instructions, text, json_mode=False):
        self.asked.append((instructions, text, json_mode))
        return self.answer


b = OneShot(json.dumps({"subject": "Happy Birthday, Mom!", "body": WARM + " I will be home on Sunday."}))
got = writing.rewrite_email(b, "Happy Birthday", WARM, "add that I'll come home on Sunday", to=MOM)
check("rewrite: the change comes back checked", got is not None and got[1].endswith("home on Sunday."), got)
check("rewrite: JSON mode, writing rules, Umer's change and the text are sent",
      b.asked[0][2] is True and "How SAMMI writes" in b.asked[0][0] and "Sunday" in b.asked[0][1] and WARM in b.asked[0][1])
check("rewrite: the ADDRESS is never sent to the model", MOM not in b.asked[0][1] and MOM not in b.asked[0][0])
check("rewrite: a brain without compose gives None", writing.rewrite_email(object(), "s", "b", "x") is None)
check("message: checked text", writing.write_message(OneShot('{"text": "Coming at 8!"}'), "I am coming at 8", "Ali")
      == "Coming at 8!")

section("F. the router knows contacts and the writing rules")
names = {t["name"]: t for t in reg.TOOLS}
check("write_email has an optional 'contact'", "contact" in names["write_email"]["parameters"]["properties"]
      and "contact" not in names["write_email"]["parameters"]["required"])
calls = reg.check_calls([("write_email", {"subject": "Hi", "body": "Hello", "contact": "mom"})])
check("a call with a contact passes the check", calls and calls[0].args["contact"] == "mom", calls)
check("the writing rules are in the router rules", "How SAMMI writes" in reg.ROUTER_RULES)
check("the old 'do not ask for the address' rule is kept word for word",
      " Do NOT ask who it is for or for the address: SAMMI asks\n  him to type the address on screen." in reg.ROUTER_RULES)

# ---------------------------------------------------------------------------------------------------------------------
section("G. the real core: Umer's mom birthday example")
import sammi_core  # noqa: E402


def add_mom(s):
    msg, _l = contacts.handle_command(f"/contacts add mom {MOM}", False, s.contacts_book())
    return msg


with kit.core_session(answers=["yes"], gmail=True) as s:
    s.handle_turn(f"/contacts add mom {MOM}", ix.TYPED)
    check("/contacts add typed: saved", s.contacts_book().email_for("mom") == ("mom", MOM), s.spoken)
    STATE["next"] = [RouteReply("", [("write_email", {"to": "", "contact": "my mom", "subject": "Happy Birthday, Mom!",
                                                      "body": WARM})])]
    s.handle_turn("write an email for my mom wishing her happy birthday", ix.WAKE)
    screen = s.ui.screen_text()
    check("by voice: mom's typed address is used and the full email is shown before sending",
          MOM in screen and WARM in screen, screen[-600:])
    check("the Send question was asked (a click), then the email was sent to mom",
          len(s.ui.questions(ix.PERMISSION)) == 1 and s.sent == [(MOM, "Happy Birthday, Mom!", WARM)], s.sent)
    check("the email text and the address are never spoken", not any(MOM in t or "best mother" in t for t in s.spoken),
          s.spoken)
    check("the address is not in the action log", MOM not in kit.audit_text() and "best mother" not in kit.audit_text())
    check("Gemini never got the address", not any(MOM in t for t in STATE["routed"]))

with kit.core_session(answers=["no"], gmail=True) as s:
    add_mom(s)
    STATE["next"] = [RouteReply("", [("write_email", {"to": "", "contact": "ammi", "subject": "Hi", "body": WARM})])]
    s.handle_turn("ammi ko email likho happy birthday", ix.WAKE)
    check("'no' on the Send card: nothing sent", s.sent == [])

with kit.core_session(gmail=True) as s:
    STATE["next"] = [RouteReply("", [("write_email", {"to": "", "contact": "dad", "subject": "Hi Dad", "body": WARM})])]
    s.handle_turn("email my dad", ix.WAKE)
    check("an unknown contact: the email waits for a typed address and the hint names /contacts add",
          s.pending_email is not None and "/contacts add" in s.spoken[-1], s.spoken)

with kit.core_session(gmail=False) as s:
    STATE["next"] = [RouteReply("", [("write_email", {"to": "", "contact": "", "subject": "Happy birthday",
                                                      "body": "Happy birthday Mom!"})])]
    STATE["compose_next"] = [{"subject": "Happy Birthday, Mom!", "body": WARM}]
    s.handle_turn("write an email for my mom wishing her happy birthday", ix.TYPED)
    check("a bare 'Happy birthday' gets ONE expand pass and the warm version is used",
          len(STATE["composed"]) == 1 and s.pending_email == ("Happy Birthday, Mom!", WARM), s.pending_email)
    check("the expand request carries Umer's words, not personal data", "wishing her happy birthday" in STATE["composed"][0][1])

    section("H. edit by voice and by typing")
    STATE["compose_next"] = [{"subject": "Happy Birthday, Mom!", "body": WARM + " I will come home on Sunday."}]
    s.handle_turn("add that I'll come home on Sunday", ix.WAKE)
    check("spoken edit: the waiting email is changed and shown, nothing sent",
          s.pending_email[1].endswith("on Sunday.") and "on Sunday." in s.ui.screen_text(), s.pending_email)
    check("spoken edit: no Gemini router call was needed", STATE["routed"] == ["write an email for my mom wishing her happy birthday"])
    STATE["compose_next"] = [{"subject": "Happy Birthday, Mom!", "body": WARM + " Extra love."}]
    s.handle_turn("make it more emotional", ix.TYPED)
    check("typed edit keeps the waiting email (not dropped)", s.pending_email is not None
          and s.pending_email[1].endswith("Extra love."), s.pending_email)
    STATE["compose_next"] = [kit.brain_module.BrainError("busy")]
    s.handle_turn("make it shorter", ix.TYPED)
    check("a failed rewrite keeps the email as it was", s.pending_email[1].endswith("Extra love.")
          and s.spoken[-1] == writing.MSG_EDIT_FAILED, s.spoken[-1])
    s.handle_turn(MOM, ix.TYPED)
    check("the typed address then saves the CHANGED email as a draft", any(d.body.endswith("Extra love.")
          for d in s.draft_box["store"].list()))

with kit.core_session(answers=["no", "yes"], gmail=True) as s:
    add_mom(s)
    STATE["next"] = [RouteReply("", [("write_email", {"to": "", "contact": "mom", "subject": "Hi Mom", "body": WARM})])]
    s.handle_turn("email mom happy birthday", ix.WAKE)
    STATE["compose_next"] = [{"subject": "Hi Mom", "body": WARM + " Shorter now."}]
    s.handle_turn("make it shorter", ix.WAKE)
    check("an edit after the Send card: shown again with a NEW Send question; sent only on that click",
          len(s.ui.questions(ix.PERMISSION)) == 2 and s.sent == [(MOM, "Hi Mom", WARM + " Shorter now.")], s.sent)

with kit.core_session() as s:
    s.handle_turn("make it longer", ix.WAKE)
    check("'make it longer' with nothing written goes to the brain as normal chat", STATE["routed"] == ["make it longer"])
    s.handle_turn("/contacts add mom a@b.com", ix.WAKE)
    check("spoken /contacts add is refused, nothing saved", s.spoken[-1] == contacts.MSG_VOICE_REFUSAL
          and s.contacts_book().names() == [])
    s.handle_turn("/contacts", ix.TYPED)
    check("typed /contacts with an empty book", s.spoken[-1] == contacts.MSG_NONE)

kit.finish("Dexter writing")
