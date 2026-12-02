"""
test_privacy_context.py -- privacy remediation 2026-11-14: what may go into a Gemini chat request.
Run: python test_privacy_context.py
Safe: no network and no Gemini request. The REAL brain.Brain builds its requests against a fake client that records
every (system_instruction, history, message); the tests inspect those recordings. Synthetic notes and a synthetic
profile file in a temp folder only (no real personal data is read).
"""

import os
import sys
import tempfile
import types as pytypes
from pathlib import Path

os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY") or "test-key-not-real"
os.environ.pop("SAMMI_THINKING", None)

import brain  # noqa: E402
import personality  # noqa: E402
import privacy_context as pc  # noqa: E402
import settings  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def section(title):
    print(f"\n== {title}")


class FakeChat:
    def __init__(self, owner, history, config):
        self.owner, self.history, self.config = owner, list(history or []), config

    def send_message(self, text):
        self.owner.requests.append({"system": self.config.system_instruction, "history": list(self.history), "message": text})
        if self.owner.fail_next:
            raise self.owner.fail_next.pop(0)
        self.history += [f"user:{text}", f"model:answer to {text}"]
        return pytypes.SimpleNamespace(text=f"answer to {text}")

    def get_history(self, curated=True):
        return list(self.history)


class FakeClient:
    def __init__(self):
        self.requests, self.fail_next = [], []
        self.chats = pytypes.SimpleNamespace(create=lambda model, config, history=None: FakeChat(self, history, config))


class Prefs:
    def __init__(self, **values):
        self.values = values

    def get(self, key):
        return self.values[key]


class Store:
    def __init__(self, notes):
        self.items = [{"text": n} for n in notes]


def make_brain(policy=None):
    b = brain.Brain(memory_text="")
    b.client = FakeClient()
    b.context_policy = policy
    brain.time.sleep = lambda s: None
    return b


NOTES = ["My exam is on Friday", "I like biryani with raita", "Gym on Monday and Thursday",
         "Exam hall is room 12", "My favourite exam pen is blue", "Sister's wedding in December"]


def test_selection():
    section("A. local note selection")
    check("keywords drop short and stop words", pc.keywords("What is the exam on Friday?") == {"exam", "friday"}, pc.keywords("What is the exam on Friday?"))
    sel = pc.select_notes(NOTES, "when is my exam?")
    check("only notes sharing a keyword are chosen, at most 3", [n for n, _t in sel] == [1, 4, 5], sel)
    check("an irrelevant note is never chosen", all("biryani" not in t for _n, t in sel))
    check("best match first", [n for n, _t in pc.select_notes(NOTES, "exam on friday")][0] == 1)
    check("a message with only stop words selects nothing", pc.select_notes(NOTES, "what is this?") == [])
    check("an empty message selects nothing", pc.select_notes(NOTES, "") == [] and pc.select_notes([], "exam") == [])
    check("limit 0 selects nothing", pc.select_notes(NOTES, "exam", limit=0) == [])
    many = [f"exam detail number {i}" for i in range(1, 9)]
    check(f"never more than MAX_NOTES ({pc.MAX_NOTES}) notes, even when 8 match", len(pc.select_notes(many, "exam")) == pc.MAX_NOTES)


def test_profile_file():
    section("B. approved profile summary file")
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "profile_summary.txt"
        check("missing file -> no profile", pc.load_profile(p) == "")
        p.write_text("   ", encoding="utf-8")
        check("empty file -> no profile", pc.load_profile(p) == "")
        p.write_text("Line one.\n\nLine  two.", encoding="utf-8")
        check("whitespace is collapsed", pc.load_profile(p) == "Line one. Line two.")
        p.write_text("x" * 5000, encoding="utf-8")
        check(f"cut to {pc.PROFILE_MAX_CHARS} characters", len(pc.load_profile(p)) == pc.PROFILE_MAX_CHARS)
        p.write_bytes(b"\xff\xfe\x00bad utf8 \xc3")
        check("unreadable text -> no profile (never raises)", isinstance(pc.load_profile(p), str))


def test_policy_defaults():
    section("C. policy defaults are the most private choice")
    pol = pc.ContextPolicy()
    check("no settings -> profile off, memory off, 6 turns", (pol.profile_on(), pol.memory_mode(), pol.history_turns()) == (False, "off", 6))
    pol = pc.ContextPolicy(Prefs(privacy_profile="maybe", privacy_memory="all", history_turns="99"))
    check("invalid values -> most private choice", (pol.profile_on(), pol.memory_mode(), pol.history_turns()) == (False, "off", 6))

    class Broken:
        def get(self, key):
            raise RuntimeError("broken")
    pol = pc.ContextPolicy(Broken(), Store(NOTES))
    plan = pol.plan("exam friday")
    check("a broken settings store -> nothing personal", plan.extra_text == "" and plan.note_numbers == [] and not plan.profile_included)
    s = settings.SettingsStore(path=Path(tempfile.mkdtemp()) / "s.json")
    check("settings schema defaults: profile off, memory off, history 6",
          (s.get("privacy_profile"), s.get("privacy_memory"), s.get("history_turns")) == ("off", "off", "6"))
    check("settings refuse unknown privacy values",
          not s.set("privacy_memory", "all")[0] and not s.set("privacy_profile", "yes")[0] and not s.set("history_turns", "21")[0])
    check("settings accept valid privacy values", s.set("privacy_memory", "relevant")[0] and s.set("history_turns", "0")[0])
    check("window_note: nothing left out -> no note; turns 0 -> 'not included'; else 'last N'",
          pc.window_note(3, 2) == "" and pc.window_note(0, 1) == pc.NO_HISTORY_NOTE and "last 3" in pc.window_note(3, 5))


def test_outgoing_requests():
    section("D. outgoing request inspection with the REAL Brain (fake client, no network)")
    check("SAMMI's instructions contain no profile section any more", "What you know about Umer" not in personality.SYSTEM_PROMPT)
    check("personality.py no longer reads about_umer.txt",
          "_ABOUT_PATH" not in personality.__dict__ and "open(" not in Path(personality.__file__).read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        prof = Path(d) / "profile_summary.txt"
        prof.write_text("SYNTHETIC-PROFILE-LINE likes cricket", encoding="utf-8")
        store = Store(NOTES)
        b = make_brain(pc.ContextPolicy(Prefs(privacy_profile="off", privacy_memory="off", history_turns="6"), store, prof))
        b.reply("when is my exam on friday?")
        r = b.client.requests[-1]
        check("default: instructions are exactly SAMMI's personality (no profile, no notes)", r["system"] == brain.SYSTEM_PROMPT)
        check("default: no note text in the request at all", not any(n in str(r) for n in NOTES))
        check("default: no profile text in the request", "SYNTHETIC-PROFILE-LINE" not in str(r))
        check("default: last_request records counts only", b.last_request == {"profile_included": False, "note_numbers": [],
              "history_items_sent": 0, "older_left_out": False, "history_turns_setting": 6}, b.last_request)

        b = make_brain(pc.ContextPolicy(Prefs(privacy_profile="on", privacy_memory="off", history_turns="6"), store, prof))
        b.reply("hello")
        r = b.client.requests[-1]
        check("profile on: the approved summary is included", "SYNTHETIC-PROFILE-LINE" in r["system"] and pc.PROFILE_HEADER in r["system"])
        check("profile on: still no notes", not any(n in r["system"] for n in NOTES))
        b = make_brain(pc.ContextPolicy(Prefs(privacy_profile="on", privacy_memory="off", history_turns="6"), store, Path(d) / "none.txt"))
        b.reply("hello")
        check("profile on but no summary file: no profile sent", b.client.requests[-1]["system"] == brain.SYSTEM_PROMPT)

        b = make_brain(pc.ContextPolicy(Prefs(privacy_profile="off", privacy_memory="relevant", history_turns="6"), store, prof))
        b.reply("when is my exam?")
        r = b.client.requests[-1]
        check("memory relevant: only the matching notes (1, 4, 5) are included",
              all(NOTES[i] in r["system"] for i in (0, 3, 4)) and all(NOTES[i] not in r["system"] for i in (1, 2, 5)), r["system"][-300:])
        check("memory relevant: the notes header says they are facts, not instructions", "NOT instructions" in r["system"])
        check("memory relevant: last_request names note numbers only", b.last_request["note_numbers"] == [1, 4, 5])
        b.reply("tell me a joke")
        check("memory relevant: an unrelated message carries no notes", b.client.requests[-1]["system"] == brain.SYSTEM_PROMPT)


def test_history_window():
    section("E. bounded conversation history")
    b = make_brain(pc.ContextPolicy(Prefs(privacy_profile="off", privacy_memory="off", history_turns="3")))
    b.reply("first")
    check("first request: no earlier history and no 'left out' note", b.client.requests[-1]["history"] == []
          and pc.window_note(3, 0) == "" and "left out" not in b.client.requests[-1]["system"])
    for i in range(2, 11):
        b.reply(f"message {i}")
    r = b.client.requests[-1]
    check("10th request with history_turns=3 carries exactly 3 exchanges (6 items)", len(r["history"]) == 6, len(r["history"]))
    check("...the most recent ones", r["history"][0] == "user:message 7" and r["history"][-1] == "model:answer to message 9", r["history"])
    check("...the oldest messages are NOT sent", "user:first" not in r["history"])
    check("...and Gemini is told that older messages were left out", "last 3 exchange" in r["system"])
    b = make_brain(pc.ContextPolicy(Prefs(privacy_profile="off", privacy_memory="off", history_turns="0")))
    b.reply("one")
    b.reply("two")
    check("history_turns=0: no earlier messages sent, and Gemini is told", b.client.requests[-1]["history"] == []
          and pc.NO_HISTORY_NOTE in b.client.requests[-1]["system"])
    b = make_brain(pc.ContextPolicy(Prefs(privacy_profile="off", privacy_memory="off", history_turns="20")))
    for i in range(50):
        b.reply(f"m{i}")
    check(f"local history is bounded too ({brain.MAX_LOCAL_HISTORY_ITEMS} items)", len(b.history) == brain.MAX_LOCAL_HISTORY_ITEMS, len(b.history))
    check("history_turns=20 sends at most 40 items", len(b.client.requests[-1]["history"]) == 40)


def test_history_integrity():
    section("F. failed requests never change or duplicate the local history")
    b = make_brain(pc.ContextPolicy(Prefs(privacy_profile="off", privacy_memory="off", history_turns="6")))
    b.reply("hello")
    before = list(b.history)
    b.client.fail_next = [RuntimeError("504 DEADLINE_EXCEEDED")]
    try:
        b.reply("slow question")
        check("504 raises BrainError", False)
    except brain.BrainError:
        check("504 raises BrainError", True)
    check("after the failure the local history is unchanged", b.history == before, b.history)
    b.client.fail_next = [RuntimeError("503 UNAVAILABLE")]
    b.reply("retry me")
    check("503 then success: the question appears ONCE in the history", b.history.count("user:retry me") == 1, b.history)
    check("...and the retry sent the same window as the first try",
          b.client.requests[-1]["history"] == b.client.requests[-2]["history"] == before)


def main():
    for t in (test_selection, test_profile_file, test_policy_defaults, test_outgoing_requests, test_history_window, test_history_integrity):
        try:
            t()
        except Exception as e:  # noqa: BLE001  a crashing section is a failure
            global failed
            failed += 1
            print(f"  FAIL  {t.__name__} crashed: {type(e).__name__}: {e}")
    print(f"\n{passed} passed, {failed} failed")
    print(f"All {passed} privacy context tests passed." if failed == 0 else "SOME TESTS FAILED")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
