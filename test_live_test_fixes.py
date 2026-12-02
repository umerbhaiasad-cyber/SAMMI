"""
test_live_test_fixes.py -- HANDOFF 49 (2026-11-28): the three problems from Umer's first live test of the Dexter build.
Run: python test_live_test_fixes.py   (the regression runner accepts only letters and _ in test names)
Safe: Gemini, Gmail, WhatsApp and the speaker are fakes; every file lives in a temp folder (dexter_testkit).

  A/B. contacts: a typed sentence as the name, /contacts rename (+ merge), "mom singhi" -> mom, honest local answer to
       "no its my mom number", the exact missing-name reply
  C.   WhatsApp: misheard "signed my mom's number saying hi" forms
  D.   Gemini can never say "I will remember that" (router rule + local filter)
  E.   the window: typing pauses listening and it comes back by itself after the typed command; Chat / Voice clicks
  F.   the real core: /voice on|off, one failed reply does not switch the voice off, the correction answer, the reply
       for "send my email to my mom singhi"
"""

import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

import dexter_testkit as kit
from dexter_testkit import check, section

import contacts  # noqa: E402
import interaction as ix  # noqa: E402
import tool_registry as reg  # noqa: E402
import whatsapp as wa  # noqa: E402

RouteReply = kit.RouteReply
STATE = kit.FakeBrain.STATE
MOM = "mom.test@example.com"
NUM = "+92 300 1234567"
TMP = Path(tempfile.mkdtemp(prefix="sammi_h49_t_"))

# ---------------------------------------------------------------------------------------------------------------------
section("A. contact names from a typed sentence, rename, lookups")
for raw, want in (("this is my mom email", "mom"), ("my mom number", "mom"), ("ali", "ali"), ("Ali Khan", "ali khan"),
                  ("its my mother's whatsapp number", "mother"), ("the teacher", "teacher"), ("my email", None),
                  ("this is it", None)):
    check(f"name_from_sentence({raw!r}) = {want!r}", contacts.name_from_sentence(raw) == want,
          contacts.name_from_sentence(raw))
book = contacts.ContactBook(TMP / "a.json")
ok, msg = book.add("this is my mom email", MOM)
check("'/contacts add this is my mom email ...' saves under 'mom'", ok and book.names() == ["mom"], (msg, book.names()))
check("the reply says the saved name and how to fix it",
      msg == contacts.MSG_SAVED.format(name="mom", what="email address") and "/contacts rename mom" in msg, msg)
ok, msg = book.add("ali", NUM)
check("ali's number: the reply names 'ali' clearly", ok and '"ali"' in msg and "/contacts rename ali" in msg, msg)
check("a name made only of filler words is refused", book.add("this is my number", NUM) == (False, contacts.MSG_BAD_NAME))
for spoken in ("mom singhi", "my mom singhi", "singhi mom", "ammi jaan"):
    check(f"misheard extra word: {spoken!r} finds mom", book.email_for(spoken) == ("mom", MOM), book.email_for(spoken))
check("two different family words inside: no guess", book.find("mom dad") == (None, None))
check("an unknown multi-word name is not guessed", book.find("ali khan") == (None, None))
check("display_name('mom singhi') = 'mom'", contacts.display_name("mom singhi") == "mom")
check("display_name('Ali Khan') = 'ali khan'", contacts.display_name("Ali Khan") == "ali khan")
check("recent_save: the last add", book.recent_save() == ("ali", "phone"))
check("recent_save: forgotten after 30 minutes", book.recent_save(clock=lambda: time.monotonic() + 31 * 60) is None)

section("B. /contacts rename and the honest correction answer")
rb = contacts.ContactBook(TMP / "b.json")
contacts.handle_command(f"/contacts add ali {NUM}", False, rb)
contacts.handle_command(f"/contacts add this is my mom email {MOM}", False, rb)
check("spoken /contacts rename is refused", contacts.handle_command("/contacts rename ali mom", True, rb)
      == (contacts.MSG_VOICE_REFUSAL, []) and rb.names() == ["ali", "mom"])
msg, _l = contacts.handle_command("/contacts rename ali mom", False, rb)
check("rename into an existing contact merges (no clash)", rb.names() == ["mom"]
      and rb.find("mom")[1] == {"email": MOM, "phone": "+923001234567"} and msg.startswith("Done:"), (msg, rb.names()))
again = contacts.ContactBook(TMP / "b.json")
check("the merge is saved", again.find("ammi")[1] == {"email": MOM, "phone": "+923001234567"})
msg, _l = contacts.handle_command("/contacts rename mom to ammi", False, rb)
check("'rename <old> to <new>'", rb.names() == ["ammi"] and msg == contacts.MSG_RENAMED.format(old="mom", new="ammi"), msg)
contacts.handle_command("/contacts add bro +92 333 1112222", False, rb)
msg, _l = contacts.handle_command("/contacts rename bro ammi", False, rb)
check("a clash (two different numbers) changes nothing", rb.names() == ["ammi", "bro"] and "changed nothing" in msg, msg)
rb2 = contacts.ContactBook(TMP / "b2.json")
rb2.add("this is", "x@example.com") if False else None
rb2._items["this is my mom email"] = {"email": MOM}  # an entry saved by the old code (2026-11-28 live test)
rb2._save()
msg, _l = contacts.handle_command("/contacts rename this is my mom email mom", False, rb2)
check("an old multi-word name can be renamed without 'to'", rb2.names() == ["mom"], (msg, rb2.names()))
check("rename of an unknown name", contacts.handle_command("/contacts rename tom mom", False, rb2)[0]
      == contacts.MSG_NO_SUCH.format(name="tom"))
check("rename help", contacts.handle_command("/contacts rename", False, rb2)[0] == contacts.MSG_RENAME_HELP)
check("/contacts help names rename", "/contacts rename" in contacts.HELP)

cb = contacts.ContactBook(TMP / "c.json")
cb.add("ali", NUM)
for text in ("no its my mom number", "No, it's my mom's number", "that's my mom's number", "its my mother's number not ali",
             "it was my mom number"):
    reply = contacts.correction_reply(text, cb)
    check(f"correction {text!r}: local, honest, exact rename command",
          reply is not None and reply.startswith(contacts.MSG_CANNOT_CHANGE) and "/contacts rename ali " in reply, reply)
check("an email correction after a number was saved: the general help (no wrong guess)",
      "/contacts rename ali" not in contacts.correction_reply("this is my mom email", cb)
      and contacts.correction_reply("this is my mom email", cb).startswith(contacts.MSG_CANNOT_CHANGE))
for text in ("what is my mom number", "send my mom's number to ali", "its a good number", "hello", "/contacts",
             "open chrome", "that's not my number", "write an email to my mom", "this is the best phone number app"):
    check(f"not a correction: {text!r}", contacts.correction_reply(text, cb) is None, contacts.correction_reply(text, cb))
check("nothing in the book changed", cb.names() == ["ali"])

# ---------------------------------------------------------------------------------------------------------------------
section("C. WhatsApp: misheard send forms")
for text, want in (("signed my mom's number saying hi", ("send", "mom", "hi")),
                   ("sent my mom a message saying hi", ("send", "mom", "hi")),
                   ("send mom a text saying i'm coming", ("send", "mom", "i'm coming")),
                   ("message mom saying i am coming", ("send", "mom", "i am coming")),
                   ("text my brother saying call me", ("send", "brother", "call me")),
                   ("hey sammy signed ali a message that i'm late", ("send", "ali", "i'm late")),
                   ("send a whatsapp to ali that I'm coming at 8", ("send", "ali", "i'm coming at 8"))):
    got = wa.parse(text)
    norm = got and (got[0], contacts.clean_name(got[1]), got[2])
    check(f"parse({text!r})", norm == want, got)
for text in ("send my mom an email saying hi", "send mom a message", "signed the paper", "open chrome",
             "what's my mom's number", "sent you a message yesterday"):
    check(f"not a WhatsApp send: {text!r}", wa.parse(text) is None, wa.parse(text))

# ---------------------------------------------------------------------------------------------------------------------
section("D. never a false 'I will remember'")
check("router rule: cannot save / remember", "cannot save, remember" in reg.ROUTER_RULES
      and "/contacts rename" in reg.ROUTER_RULES and "Never say \"I will remember\"" in reg.ROUTER_RULES)
for text in ("Alright, I will remember that! Thanks for clearing it up.", "Got it, I'll keep that in mind.",
             "I've saved it.", "Noted!", "Sure, I’ll remember that your mom's number ends in 06.", "I won't forget."):
    out = reg.honest_reply(text)
    check(f"filtered: {text!r}", reg.MSG_CANNOT_SAVE in out and "remember that" not in out.replace(reg.MSG_CANNOT_SAVE, "")
          and "saved it" not in out and "keep that in mind" not in out, out)
check("the rest of the answer is kept", reg.honest_reply("Alright, I will remember that! Thanks for clearing it up.")
      .startswith("Thanks for clearing it up."))
for text in ("Paris is the capital of France.", "I can't remember everything, but here is a joke.",
             "Do you remember the song from last year?", ""):
    check(f"unchanged: {text!r}", reg.honest_reply(text) == text)

# ---------------------------------------------------------------------------------------------------------------------
section("E. the window: typing pauses listening, then listening comes back")
import sammi_gui_bridge as gb  # noqa: E402


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def bridge(state="LISTENING"):
    clock = Clock()
    b = gb.GuiBridge(clock=clock)
    b.set_listener(lambda e, p: None)
    b.on_runtime_state(state, "NONE")
    return b, clock


def take(b):
    """The runtime reads the next typed command (what on_ask does when a submission is waiting)."""
    with b._cond:
        return b._submissions.popleft() if b._submissions else None


b, clock = bridge()
check("typing starts while LISTENING: listening pauses (D11-7)", b.pause_for_typing() is True and b.stop_requested())
b.on_runtime_state("MUTED", "USER_KEY")
b.begin_turn()
b.end_turn()
check("no resume before a command was sent", list(b._submissions) == [])
b.submit_text("open chrome")
check("the typed command waits", take(b) == "open chrome")
b.begin_turn()
b.end_turn()
check("after the typed command: listening comes back by itself (/wake on, internal)",
      list(b._submissions) == [gb.WAKE_ON_COMMAND] and not any(m["text"] == "/wake on" for m in b.history))
check("...and the window says so", any("Listening again" in a.get("text", "") for a in b.activity))
take(b)
b.on_runtime_state("LISTENING", "NONE")
b.begin_turn()
b.end_turn()
check("only once", list(b._submissions) == [])

b, clock = bridge()
check("a command sent while LISTENING (paste + Enter): pauses", b.submit_text("what's the time") == (True, "")
      and b.stop_requested())
b.on_runtime_state("MUTED", "USER_KEY")
take(b)
b.begin_turn()
b.end_turn()
check("...and resumes after it", list(b._submissions) == [gb.WAKE_ON_COMMAND])

b, clock = bridge()
b.pause_for_typing()
b.on_runtime_state("MUTED", "USER_KEY")
b.request_mute()  # Umer pressed Mute
b.submit_text("hello")
take(b)
b.begin_turn()
b.end_turn()
check("an explicit Mute stays muted", list(b._submissions) == [])

b, clock = bridge()
b.resume_after_typing = False  # Chat mode
b.pause_for_typing()
b.on_runtime_state("MUTED", "USER_KEY")
b.submit_text("hello")
take(b)
b.begin_turn()
b.end_turn()
check("Chat mode: listening stays off", list(b._submissions) == [])

b, clock = bridge()
b.pause_for_typing()
b.on_runtime_state("MUTED", "USER_KEY")
b.submit_text("/wake off")
take(b)
b.begin_turn()
b.end_turn()
check("a typed /wake command: Umer controls listening himself", list(b._submissions) == [])

b, clock = bridge()
b.pause_for_typing()
b.on_runtime_state("MUTED", "USER_KEY")
b.submit_text("open chrome")
b.submit_text("open notepad")
take(b)
b.begin_turn()
b.end_turn()
check("another typed command still waiting: no resume yet", list(b._submissions) == ["open notepad"])
take(b)
b.begin_turn()
b.end_turn()
check("...resume after the last one", list(b._submissions) == [gb.WAKE_ON_COMMAND])

b, clock = bridge()
b.pause_for_typing()
b.on_runtime_state("MUTED", "USER_KEY")
b.submit_text("open chrome")
take(b)
b.on_session_lock()
b.begin_turn()
b.end_turn()
check("screen locked: no resume", list(b._submissions) == [])

b, clock = bridge()
b.request_mute()  # Chat mode click: stop asked ...
check("Voice right after Chat: the stop that has not happened yet is withdrawn", b.keep_listening() is True
      and b.stop_requested() is False)
b, clock = bridge()
b.request_mute()
b.stop_requested()  # ... the listener already took it
b.keep_listening()
b.on_runtime_state("MUTED", "USER_KEY")
check("...and if the listener had already stopped, it listens again", list(b._submissions) == [gb.WAKE_ON_COMMAND])
b, clock = bridge()
b.keep_listening()
clock.t += 5
b.on_runtime_state("MUTED", "USER_KEY")
check("a later Mute (after 2 s) is never undone", list(b._submissions) == [])
b, clock = bridge("MUTED")
check("keep_listening while MUTED does nothing (request_listen is used)", b.keep_listening() is False)

GUI = (Path(__file__).resolve().parent / "sammi_gui.py").read_text(encoding="utf-8")
check("Chat / Voice buttons use the exact /voice off and /voice on (never the toggle)",
      'submit_text("/voice off", internal=True)' in GUI and 'submit_text("/voice on", internal=True)' in GUI
      and 'submit_text("/voice", internal=True)' not in GUI)
check("typing uses pause_for_typing (not Mute)", "bridge.pause_for_typing()" in GUI)
check("Chat mode switches the resume off", "bridge.resume_after_typing = not on" in GUI)
QML = (Path(__file__).resolve().parent / "gui" / "qml" / "Conversation.qml").read_text(encoding="utf-8")
check("the hint under the box tells the new behaviour", "it comes back after your command" in QML)

# ---------------------------------------------------------------------------------------------------------------------
section("F. the real core")
import sammi_core  # noqa: E402
import voice  # noqa: E402

with kit.core_session() as s:
    s.handle_turn("/voice off", ix.TYPED)
    check("/voice off: off", sammi_core.voice_on is False)
    s.handle_turn("/voice off", ix.TYPED)
    check("/voice off twice: still off (exact, not a toggle)", sammi_core.voice_on is False)
    s.handle_turn("/voice on", ix.TYPED)
    s.handle_turn("/voice on", ix.TYPED)
    check("/voice on twice: on", sammi_core.voice_on is True)
    s.handle_turn("/voice", ix.TYPED)
    check("/voice alone still toggles", sammi_core.voice_on is False)
    s.handle_turn("/voice", ix.TYPED)

    def broken(_t, _u):
        raise voice.VoiceError("speech failed (test)")
    sammi_core.set_speaker(broken)
    sammi_core._voice_failures["n"] = 0
    sammi_core.say("one", s.brain)
    check("one failed reply: the voice stays on", sammi_core.voice_on is True and "Voice stays on" in s.ui.screen_text())
    sammi_core.say("two", s.brain)
    check("two failed replies: still on", sammi_core.voice_on is True)
    sammi_core.say("three", s.brain)
    check(f"{sammi_core.VOICE_MAX_FAILURES} failures in a row: off, with the reason", sammi_core.voice_on is False
          and "Voice turned off" in s.ui.screen_text())
    sammi_core.set_speaker(lambda t, u: s.spoken.append(t))
    s.handle_turn("/voice on", ix.TYPED)
    sammi_core._voice_failures["n"] = 2
    sammi_core.say("works", s.brain)
    check("a reply that works resets the count", sammi_core._voice_failures["n"] == 0 and s.spoken[-1] == "works")

with kit.core_session() as s:
    s.handle_turn(f"/contacts add ali {NUM}", ix.TYPED)
    check("typed add: the reply names the saved name", s.spoken[-1].startswith('Saved ali\'s WhatsApp number under the name "ali"'),
          s.spoken[-1])
    routed = len(STATE["routed"])
    s.handle_turn("no its my mom number", ix.TYPED)
    check("'no its my mom number': answered locally, never sent to Gemini", len(STATE["routed"]) == routed
          and s.spoken[-1] == contacts.MSG_FIX_LAST.format(what="number", last="ali", who="mom"), s.spoken[-1])
    s.handle_turn("that's my mom's number", ix.WAKE)
    check("the same by voice", s.spoken[-1].startswith(contacts.MSG_CANNOT_CHANGE) and len(STATE["routed"]) == routed)
    check("the book is unchanged", s.contacts_book().names() == ["ali"])
    STATE["next"] = [RouteReply("Alright, I will remember that! Thanks for clearing it up.", [])]
    s.handle_turn("my sister's birthday is in june", ix.TYPED)
    check("a Gemini chat answer that claims to remember is corrected on the spot",
          "will remember" not in s.spoken[-1] and reg.MSG_CANNOT_SAVE in s.spoken[-1], s.spoken[-1])
    s.handle_turn("/contacts rename ali mom", ix.TYPED)
    check("typed rename", s.contacts_book().names() == ["mom"], s.spoken[-1])

with kit.core_session() as s:
    s.handle_turn(f"/contacts add mom {NUM}", ix.TYPED)
    STATE["next"] = [RouteReply("", [("write_email", {"to": "", "subject": "Hi", "body": "Hi Mom, just saying hi. Love, Umer",
                                                      "contact": "mom singhi"})])]
    STATE["compose_next"] = [{"subject": "Hi", "body": "Hi Mom, I just wanted to say hi and that I love you. Love, Umer"}]
    s.handle_turn("send my email to my mom singhi", ix.WAKE)
    check("'my mom singhi' without an email: the reply names 'mom' and the exact command",
          "I don't have mom's email address yet" in s.spoken[-1] and "/contacts add mom" in s.spoken[-1]
          and "singhi" not in s.spoken[-1], s.spoken[-1])

with kit.core_session(extra_patches=((wa, "send_after_click", lambda phone, text: (True, wa.MSG_SENT)),)) as s:
    s.handle_turn("signed my mom's number saying hi", ix.WAKE)
    check("misheard WhatsApp to mom with no number: told exactly how to add it",
          s.spoken[-1] == wa.MSG_NO_NUMBER.format(name="mom"), s.spoken)

kit.finish("HANDOFF 49 fix")
