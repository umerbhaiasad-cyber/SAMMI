"""
test_sammi_gui_bridge.py -- M11 (2026-11-25): the desktop GUI bridge (sammi_gui_bridge.py) and Windows startup
(sammi_startup.py), offline.
Proves: core output is sorted into conversation / status correctly; approval cards answer only their own question,
only after 0.5 s on screen, only with their fixed choices (no default answer, Enter answers nothing, closing = cancel);
typed confirmations need exactly YES (stricter than the core, never weaker); a typed command can never answer a card;
/mic stays terminal-only; Mute / Listen / typing / screen lock drive the accepted runtime through its existing
mechanisms (stop check, typed /wake on); shutdown never becomes a yes; the unchanged SammiRuntime runs on a worker thread
with the GUI as its interface, and every M1-M10 rule still holds with the REAL SammiSession (permission card, typed YES,
audit write-ahead, voice commands keep their voice restrictions); history stays in memory; Windows startup writes and
removes exactly one HKCU Run value after an exact typed YES; the GUI files make no network requests and show text as
plain text only; the accepted modules are byte-identical.
Run: python test_sammi_gui_bridge.py
Safe: brain, mic, Vosk, tools, the wake listener, the lock, the registry and app windows are fakes; data in temp folders;
nothing spoken aloud; no Qt, no Windows API, no network.
"""

import ast
import contextlib
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import types
from pathlib import Path
from unittest import mock


class _Blocker:
    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice", "PySide6", "shiboken6"}:
            raise ImportError(f"blocked in tests: {name}")
        return None


sys.meta_path.insert(0, _Blocker())

import action_log  # noqa: E402
import app_control  # noqa: E402
import drafts  # noqa: E402
import interaction as ix  # noqa: E402
import laptop_control  # noqa: E402
import memory  # noqa: E402
import permissions  # noqa: E402
import privacy_context  # noqa: E402
import settings  # noqa: E402

STATE = {"brain": [], "mic_calls": 0, "vosk_calls": 0, "closed": []}


class FakeBrain:
    def __init__(self, memory_text=""):
        self.thinking_warning, self.history, self.last_request = "", [], None

    def reply(self, text):
        STATE["brain"].append(text)
        return "Brain answer."

    def transcribe(self, _wav):
        raise AssertionError("cloud transcription must never be used")

    def speech_text(self, text):
        return text


def fake_mic_listen(brain):
    STATE["mic_calls"] += 1
    return ""


def fake_vosk():
    STATE["vosk_calls"] += 1
    return ""


fb = types.ModuleType("brain")
fb.Brain, fb.BrainError = FakeBrain, type("BrainError", (Exception,), {})
fm = types.ModuleType("mic")
fm.MicError = type("MicError", (Exception,), {})
fm.listen = fake_mic_listen
fm.allow_live_audio = lambda: None
fm.live_audio_allowed = lambda: True
fm.voice_to_command = lambda t: t
fm.set_transcriber = lambda fn: None
fv = types.ModuleType("vosk_confirmation")
fv.listen_for_confirmation = fake_vosk
ft = types.ModuleType("tools")
ft.APPS = {"chrome": {}}
ft.match_action = lambda t: None
ft.run_action = lambda a: (True, "opened")
ft.extract_app_name = lambda t: None
ft.validate_installed_target = lambda *a, **k: (False, "no", None)
ft.find_installed_app = lambda q: types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None, target=None, reason="no", candidates=())
ft.open_installed_app = lambda *a, **k: (False, "no")
sys.modules.update({"brain": fb, "mic": fm, "vosk_confirmation": fv, "tools": ft})

import sammi_core  # noqa: E402
import sammi_gui_bridge as gb  # noqa: E402
import sammi_runtime as rt  # noqa: E402
import sammi_startup as su  # noqa: E402
import voice  # noqa: E402
import wake  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = Path(tempfile.mkdtemp(prefix="sammi_gui_t_"))
O = wake.Outcome
S = rt.State
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def wait_for(predicate, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def new_bridge(state=None):
    clock = Clock()
    b = gb.GuiBridge(clock=clock)
    events = []
    b.set_listener(lambda e, p: events.append((e, p)))
    if state:
        b.on_runtime_state(state, "NONE")
    return b, clock, events


def ask_async(b, kind, prompt):
    box = {}

    def run():
        try:
            box["answer"] = b.on_ask(kind, prompt)
        except BaseException as e:  # noqa: BLE001
            box["error"] = e
    th = threading.Thread(target=run, daemon=True)
    th.start()
    if kind != ix.COMMAND or not b._submissions:
        wait_for(lambda: b.open_request() is not None or "answer" in box or "error" in box)
    return th, box


def finish(th, box, seconds=5.0):
    th.join(seconds)
    return box


# Exact prompts the accepted core uses (copied from sammi_core.py, so a changed prompt is noticed here)
P_PERMISSION = "SAMMI: Allow opening Notepad? (yes/no, /mic for voice, cancel): "
P_PERMISSION_TRUST = "SAMMI: Allow opening Spotify? (yes/no, /mic for voice, cancel; /trust to remember this app): "
P_YES_NO = "SAMMI: Forget all your notes? (yes/no): "
P_TYPED = "SAMMI: Remove all your saved app approvals? Developer trusted actions stay. Type YES to confirm: "
P_TYPED_DRAFT = "SAMMI: Delete draft 2 for good? It cannot be undone. Type yes to delete it, anything else keeps it: "

# ---------------------------------------------------------------------------------------------------- A. output
print("\n== A. core output -> conversation / status")
C = gb.classify_output
check("a spoken reply -> SAMMI, tag Spoken, prefix removed", C("SAMMI: Volume is at 40%.\n", ix.SPOKEN) == ("sammi", "spoken", "Volume is at 40%."))
check("screen-only text -> SAMMI, tag Screen only", C("SAMMI: Draft saved.\n", ix.SCREEN_ONLY) == ("sammi", "screen", "Draft saved."))
check("screen-only text without prefix keeps its text", C("  1. notes\n", ix.SCREEN_ONLY) == ("sammi", "screen", "  1. notes"))
check("a voice command after 'Hey SAMMI' -> You, tag Voice",
      C("Umer (voice after 'Hey SAMMI', turned into text on this laptop): take a screenshot\n", ix.SCREEN_ONLY) == ("you", "voice", "take a screenshot"))
check("runtime status lines are status, never conversation", C(f"{rt.STATUS_PREFIX} MUTED (you pressed a key)\n", ix.SCREEN_ONLY)[0] == "status")
check("the runtime's terminal help text is status (its key wording does not reach the conversation)", C(f"SAMMI: {rt.MSG_HELP}\n", ix.SCREEN_ONLY)[0] == "status")
check("the core's 'SAMMI online' banner is status", C("SAMMI online (text + voice). Type 'exit' to quit\n", ix.SCREEN_ONLY)[0] == "status")
check("the wake listener's own lines are status", C(gb.WAKE_LISTENING_TEXT + "\n", ix.SCREEN_ONLY)[0] == "status" and C(gb.WAKE_HEARD_TEXT, ix.SCREEN_ONLY)[0] == "status")
check("blank output is dropped", C("\n", ix.SCREEN_ONLY) is None and C("", ix.SPOKEN) is None)
check("the wake texts match wake.py exactly", gb.WAKE_LISTENING_TEXT == f"SAMMI: {wake.MSG_LISTENING}" and gb.WAKE_HEARD_TEXT == f"SAMMI: {wake.MSG_HEARD}")
check("M11 follow-up: its cue matches wake.py exactly and is status, not conversation",
      gb.WAKE_FOLLOW_UP_TEXT == f"SAMMI: {wake.MSG_FOLLOW_UP}" and C(gb.WAKE_FOLLOW_UP_TEXT, ix.SCREEN_ONLY)[0] == "status")
check("the quiet Mute / Listen confirmations are exactly the core's texts (no drift)",
      gb.QUIET_CONTROL_TEXTS == {wake.MSG_STOPPED, wake.MSG_STOPPED_CTRL_C, sammi_core.WAKE_ON})
check("they are status lines (tag quiet), never conversation", all(C(f"SAMMI: {t}\n", ix.SPOKEN) == ("status", "quiet", t) for t in gb.QUIET_CONTROL_TEXTS))
check("nothing else is quiet (e.g. 'Wake mode is off.' typed by Umer stays a spoken reply)", C(f"SAMMI: {sammi_core.WAKE_OFF}\n", ix.SPOKEN)[0] == "sammi")

print("\n== B. question text for the cards")
Q = gb.parse_question
check("permission prompt -> question only, no /trust", Q(ix.PERMISSION, P_PERMISSION) == ("Allow opening Notepad?", False))
check("permission prompt offering /trust -> can_trust", Q(ix.PERMISSION, P_PERMISSION_TRUST) == ("Allow opening Spotify?", True))
check("yes/no prompt -> question only", Q(ix.YES_NO, P_YES_NO) == ("Forget all your notes?", False))
check("typed YES prompt keeps its full text (the warning is never cut)", Q(ix.TYPED_YES, P_TYPED)[0] == P_TYPED[7:].rstrip().rstrip(":"))
check("draft delete prompt keeps its full text", Q(ix.TYPED_YES_NO_CANCEL, P_TYPED_DRAFT)[0].startswith("Delete draft 2 for good?"))
check("the card never offers /mic (D11-5: terminal only)", "/mic" not in Q(ix.PERMISSION, P_PERMISSION)[0])

print("\n== C. the window's state model (five approved orb states, driven by state only)")
V = gb.compute_view
check("LISTENING -> listening orb, 'Say Hey SAMMI', mic open, Mute button", (lambda v: (v["visual"], v["label"], v["mic"], v["mute_mode"]) == ("listening", "LISTENING", "Open", "mute"))(V(state="LISTENING")))
check("wake phrase heard -> 'Listening for your command'", "command" in V(state="LISTENING", wake_heard=True)["hint"])
check("M11 follow-up window -> listening orb, 'Say your next command (no Hey SAMMI needed)'",
      (lambda v: (v["visual"], v["hint"], v["act"]) == ("listening", "Say your next command (no “Hey SAMMI” needed)",
                                                         "Waiting for your next command"))(V(state="LISTENING", follow_up=True)))
check("...a follow-up never shows while muted or speaking",
      V(state="MUTED", follow_up=True)["visual"] == "muted" and V(state="LISTENING", follow_up=True, speaking=True)["visual"] == "speaking")
check("speaking -> speaking orb (any listening state), mic paused", (lambda v: (v["visual"], v["mic"]) == ("speaking", "Paused"))(V(state="LISTENING", speaking=True)))
check("a command being handled -> working orb", V(state="MUTED", phase="working")["visual"] == "working")
check("an open approval -> working orb, 'Waiting for your answer'", (lambda v: v["visual"] == "working" and "answer" in v["hint"])(V(state="MUTED", question_open=True)))
check("MUTED -> muted orb, Listen button, idle line 'Press Listen'", (lambda v: (v["visual"], v["mute_mode"]) == ("muted", "listen") and "Listen" in v["idle_line"])(V(state="MUTED", reason="USER_KEY")))
check("RECOVERING -> recovering orb, 'RECONNECTING', retry 'n of 3' and the wait", (lambda v: (v["visual"], v["label"], v["retry"]) == ("recovering", "RECONNECTING", "2 of 3") and "15 s" in v["hint"])(V(state="RECOVERING", attempts=2, delay=15)))
check("DISABLED -> muted orb, label DISABLED, the reason as hint, Listen button", (lambda v: (v["visual"], v["label"], v["mute_mode"]) == ("muted", "DISABLED", "listen") and "wake-word model is missing" in v["hint"])(V(state="DISABLED", reason="MODEL_MISSING")))
check("screen lock pause -> 'Paused while the screen is locked'", "locked" in V(state="MUTED", paused_by_lock=True)["hint"])
check("starting -> STARTING, READY chip, no typing yet", (lambda v: (v["label"], v["chip"], v["can_type"]) == ("STARTING", "READY", False))(V(state="INITIALIZING")))
check("FAILED / STOPPED -> no mute button, no typing", all(V(state=s)["mute_mode"] == "none" and not V(state=s)["can_type"] for s in ("FAILED", "STOPPED")))
check("every view uses one of the five approved orb states",
      all(V(state=s, phase=p, speaking=sp)["visual"] in gb.VISUALS for s in [x.value for x in S] for p in ("idle", "working") for sp in (False, True)))

# ---------------------------------------------------------------------------------------------------- D. cards
print("\n== D. approval cards: own question only, 0.5 s unlock, fixed choices, closing = cancel")
b, clock, ev = new_bridge("MUTED")
th, box = ask_async(b, ix.PERMISSION, P_PERMISSION)
card = b.open_request()
check("a PERMISSION question opens an approval card with Yes / No / Cancel (no /trust, no /mic)",
      card["card"] == "approval" and card["choices"] == ["yes", "no", "cancel"] and card["question"] == "Allow opening Notepad?")
check("the view says an answer is awaited (working orb)", b.view()["visual"] == "working")
check("before the card is shown nothing can answer it", b.answer_choice(card["id"], "yes") is False)
check("mark_shown for a different question is refused", b.mark_shown(card["id"] + 99) is False)
b.mark_shown(card["id"])
clock.t += 0.3
check("0.3 s after showing: the buttons are still locked", b.answer_choice(card["id"], "yes") is False)
clock.t += 0.25
check("a stale id (an earlier question) never answers this one", b.answer_choice(card["id"] - 1, "yes") is False)
check("/trust is refused when the core did not offer it", b.answer_choice(card["id"], "trust") is False)
check("free text is not a button choice", b.answer_choice(card["id"], "yes please") is False)
check("a typed confirmation cannot answer a button card", b.answer_typed(card["id"], "YES") is False)
check("a typed command cannot answer an approval card", b.submit_text("yes") == (False, "question_open"))
check("after 0.5 s: Yes answers the question", b.answer_choice(card["id"], "yes") is True)
box = finish(th, box)
check("the core receives exactly 'yes'", box.get("answer") == "yes", box)
check("a second click on the same card changes nothing", b.answer_choice(card["id"], "no") is False)
check("the decision is recorded in memory (Approvals view)", b.approvals[-1]["decision"] == "Allowed" and b.approvals[-1]["question"] == "Allow opening Notepad?")

b.begin_turn()
b.on_show("SAMMI: Notepad (C:\\Windows\\notepad.exe): 1 window will be asked to close.\n", ix.SCREEN_ONLY)
th, box = ask_async(b, ix.PERMISSION, P_PERMISSION)
check("the card carries what SAMMI showed just before the question (nothing approved without its preview)",
      "1 window will be asked to close" in b.open_request()["details"])
b.cancel_request(b.open_request()["id"])
finish(th, box)
b.end_turn()
for choice, expected in (("no", "no"), ("cancel", "cancel")):
    th, box = ask_async(b, ix.PERMISSION, P_PERMISSION)
    rid = b.open_request()["id"]
    b.mark_shown(rid)
    clock.t += 0.6
    b.answer_choice(rid, choice)
    check(f"PERMISSION button '{choice}' -> core gets '{expected}'", finish(th, box).get("answer") == expected)
th, box = ask_async(b, ix.PERMISSION, P_PERMISSION_TRUST)
rid = b.open_request()["id"]
check("a question offering /trust shows 'Always allow' (trust choice)", b.open_request()["choices"][-1] == "trust")
b.mark_shown(rid)
clock.t += 0.6
b.answer_choice(rid, "trust")
check("trust -> core gets '/trust' (remember this app, as typed in the terminal)", finish(th, box).get("answer") == "/trust")
th, box = ask_async(b, ix.PERMISSION, P_PERMISSION)
rid = b.open_request()["id"]
check("Cancel / Escape / closing the card works at once (never approves)", b.cancel_request(rid) is True)
check("closing a PERMISSION card -> 'cancel'", finish(th, box).get("answer") == "cancel")
th, box = ask_async(b, ix.YES_NO, P_YES_NO)
rid = b.open_request()["id"]
b.mark_shown(rid)
clock.t += 0.6
b.answer_choice(rid, "cancel")
check("YES_NO: Cancel -> 'no' (anything but yes is no)", finish(th, box).get("answer") == "no")
th, box = ask_async(b, ix.YES_NO, P_YES_NO)
rid = b.open_request()["id"]
b.cancel_request(rid)
check("YES_NO: closing the card -> 'no'", finish(th, box).get("answer") == "no")

print("\n== E. typed confirmations: exactly YES, typed only")
th, box = ask_async(b, ix.TYPED_YES, P_TYPED)
card = b.open_request()
rid = card["id"]
check("TYPED_YES opens the typed card (field + cancel, no Yes button)", card["card"] == "typed" and card["choices"] == ["typed", "cancel"])
check("a button can never answer a typed question", all(b.answer_choice(rid, c) is False for c in ("yes", "no", "cancel", "trust")))
b.mark_shown(rid)
clock.t += 0.2
check("typed YES before 0.5 s is refused", b.answer_typed(rid, "YES") is False)
clock.t += 0.4
check("'yes' (lower case) does not confirm", b.answer_typed(rid, "yes") is False)
check("'Yes' does not confirm", b.answer_typed(rid, "Yes") is False)
check("after the unlock a button still cannot answer the typed question (and nothing was answered)",
      all(b.answer_choice(rid, c) is False for c in ("yes", "no", "cancel", "trust")) and b.open_request() is not None
      and b._request.answer is None)
check("' YES' / 'YES ' / 'YES.' do not confirm", all(b.answer_typed(rid, t) is False for t in (" YES", "YES ", "YES.", "YESS", "")))
check("a voice-like transcript path does not exist: submit_text cannot answer it", b.submit_text("YES") == (False, "question_open"))
check("exactly 'YES' confirms", b.answer_typed(rid, "YES") is True)
check("the core receives exactly 'YES'", finish(th, box).get("answer") == "YES")
th, box = ask_async(b, ix.TYPED_YES, P_TYPED)
rid = b.open_request()["id"]
b.cancel_request(rid)
check("closing the typed card -> 'cancel' (the core keeps everything)", finish(th, box).get("answer") == "cancel")
th, box = ask_async(b, ix.TYPED_YES_NO_CANCEL, P_TYPED_DRAFT)
rid = b.open_request()["id"]
b.mark_shown(rid)
clock.t += 0.6
check("draft delete: lower-case 'yes' is refused by the GUI (exact YES only)", b.answer_typed(rid, "yes") is False)
b.cancel_request(rid)
check("draft delete: Cancel -> 'cancel' (draft kept)", finish(th, box).get("answer") == "cancel")
th, box = ask_async(b, ix.TYPED_YES_NO_CANCEL, P_TYPED_DRAFT)
rid = b.open_request()["id"]
b.mark_shown(rid)
clock.t += 0.6
b.answer_typed(rid, "YES")
check("draft delete: exact YES -> core gets 'YES'", finish(th, box).get("answer") == "YES")

print("\n== F. shutdown and a broken window never become a yes")
th, box = ask_async(b, ix.PERMISSION, P_PERMISSION)
b.shutdown()
box = finish(th, box)
check("quit while a card is open -> EOFError (= no answer), never a yes", isinstance(box.get("error"), EOFError), box)
try:
    b.on_ask(ix.YES_NO, P_YES_NO)
    refused = False
except EOFError:
    refused = True
check("a question asked while closing raises EOFError at once", refused)
check("the stop check is always True while closing (wake listening ends)", b.stop_requested() and b.stop_requested())
b2, clock2, _ = new_bridge("MUTED")
ix.set_ui(gb.GuiInterface(b2))
b2.close_ui()
ix.show("SAMMI: preview of what would be approved\n")
check("window gone: showing text fails (interaction records the output failure)", ix._output_failed is True)
try:
    ix.ask(ix.PERMISSION, P_PERMISSION)
    blocked = False
except EOFError:
    blocked = True
check("window gone: output fails, so interaction refuses the next question (nothing approved without its preview)", blocked)
ix.set_ui(None)
b3, _, _ = new_bridge("MUTED")
try:
    b3.on_ask("DEFAULT", "x")
    unknown = False
except ValueError:
    unknown = True
check("on_ask refuses an unknown kind (there is no default question)", unknown)

# ---------------------------------------------------------------------------------------------------- G. commands
print("\n== G. typed commands, quick actions, /mic, the queue")
b, clock, ev = new_bridge("MUTED")
th, box = ask_async(b, ix.COMMAND, "Umer: ")
check("a COMMAND question opens no card (the input bar answers it)", b.open_request()["card"] == "command" and b.view()["visual"] == "muted")
check("typing a command answers the 'Umer:' question", b.submit_text("hello") == (True, ""))
check("the core receives the text unchanged", finish(th, box).get("answer") == "hello")
check("the typed command is in the in-memory history, tagged Typed", b.history[-1] == {**b.history[-1], "role": "you", "tag": "typed", "text": "hello"})
check("/mic is refused locally (D11-5) and never reaches the core", b.submit_text("/mic") == (False, "mic") and not b._submissions)
check("/listen is refused the same way", b.submit_text("  /LISTEN ") == (False, "mic"))
check("the refusal explains where /mic works", b.history[-1]["text"] == gb.MSG_MIC_TERMINAL_ONLY)
check("an empty command is ignored", b.submit_text("   ") == (False, ""))
b.on_runtime_state("LISTENING", "NONE")
check("typing while LISTENING queues the command and asks the listener to stop (D11-7, typing mutes)",
      b.submit_text("what's the volume") == (True, "") and list(b._submissions) == ["what's the volume"] and b._stop_pending)
check("the stop check fires once (one-shot)", b.stop_requested() is True and b.stop_requested() is False)
b.on_runtime_state("MUTED", "USER_KEY")
th, box = ask_async(b, ix.COMMAND, "Umer: ")
check("the queued command answers the next 'Umer:' question at once", finish(th, box).get("answer") == "what's the volume")
b.on_runtime_state("MUTED", "USER_KEY")
for i in range(gb.MAX_PENDING_COMMANDS):
    b.submit_text(f"c{i}")
check("at most 3 commands wait while SAMMI is busy; more are refused", b.submit_text("one more") == (False, "busy"))
b._submissions.clear()

print("\n== H. Mute / Listen (two buttons, one meaning) and the stop check")
b, clock, ev = new_bridge("LISTENING")
check("Mute while LISTENING -> the stop check fires once", b.request_mute() is True and b.stop_requested() and not b.stop_requested())
b.on_runtime_state("RECOVERING", "MIC_LOST", 1, 5)
check("Mute while RECOVERING -> the retry wait stops (stays muted)", b.request_mute() is True and b.stop_requested())
b.on_runtime_state("MUTED", "USER_KEY")
check("Mute while MUTED does nothing", b.request_mute() is False and not b.stop_requested())
b.on_runtime_state("LISTENING", "NONE")
b.request_mute()
b.on_runtime_state("MUTED", "USER_KEY")
check("a stop that was not used is dropped when listening ends (never a stale stop later)", b.stop_requested() is False)
check("Listen while MUTED = typed '/wake on' (the only way to listen again)", b.request_listen() is True and list(b._submissions) == ["/wake on"])
check("Listen is not added twice", b.request_listen() is True and list(b._submissions) == ["/wake on"])
check("Listen leaves no 'Typed' message (it is a control, not a chat line)", not any(m["text"] == "/wake on" for m in b.history))
check("Mute after Listen removes the waiting /wake on", b.request_mute() is False and list(b._submissions) == [])
b.on_runtime_state("LISTENING", "NONE")
check("Listen while already LISTENING does nothing", b.request_listen() is False)
b.on_runtime_state("DISABLED", "MIC_LOST", 3, 0)
th, box = ask_async(b, ix.COMMAND, "Umer: ")
b.request_listen()
check("Listen while DISABLED answers the waiting 'Umer:' question with /wake on (try again)", finish(th, box).get("answer") == "/wake on")

print("\n== I. screen lock (D11-8): pause, and resume only if the lock paused it")
b, clock, ev = new_bridge("LISTENING")
b.on_session_lock()
check("lock while LISTENING -> stop requested, paused by lock", b.stop_requested() and b.paused_by_lock)
b.on_runtime_state("MUTED", "USER_KEY")
check("while locked the window says why it is muted", "locked" in b.view()["hint"])
b.on_session_unlock()
check("unlock -> /wake on queued (listening resumes) and the pause flag is cleared", list(b._submissions) == ["/wake on"] and not b.paused_by_lock)
b, clock, ev = new_bridge("MUTED")
b.on_session_lock()
b.on_session_unlock()
check("muted by Umer before the lock -> stays muted after unlock", list(b._submissions) == [] and not b.stop_requested())
b, clock, ev = new_bridge("LISTENING")
b.on_session_lock()
b.on_session_unlock()
check("lock + unlock before the pause happened -> no stale stop, keeps listening", not b.stop_requested() and list(b._submissions) == [])
b, clock, ev = new_bridge("DISABLED")
b.on_session_lock()
b.on_session_unlock()
check("DISABLED stays DISABLED (unlock never starts listening it did not stop)", list(b._submissions) == [])

# ---------------------------------------------------------------------------------------------------- J. glue
print("\n== J. runtime glue: interface, console host, session proxy, speaker")
b, clock, ev = new_bridge("MUTED")
ui = gb.GuiInterface(b)
check("GuiInterface is an interaction.UserInterface", isinstance(ui, ix.UserInterface))
opts = ui.wake_options()
check("wake_options gives the wake listener the window's output and stop check only", set(opts) == {"out", "keypressed"} and opts["keypressed"] == b.stop_requested)
ui.show("SAMMI: hi", kind=ix.SPOKEN)
check("show() reaches the conversation", b.history[-1]["text"] == "hi" and b.history[-1]["tag"] == "spoken")
opts["out"](gb.WAKE_HEARD_TEXT + "\n")
b.on_runtime_state("LISTENING", "NONE")
opts["out"](gb.WAKE_HEARD_TEXT + "\n")
check("the wake listener's 'heard' line updates the state model, not the conversation", b.view()["hint"].startswith("Listening for your command") and b.history[-1]["text"] == "hi")
opts["out"](gb.WAKE_FOLLOW_UP_TEXT + "\n")
check("M11: the follow-up cue updates the state model ('next command'), not the conversation",
      b.view()["hint"].startswith("Say your next command") and b.history[-1]["text"] == "hi")
opts["out"](gb.WAKE_LISTENING_TEXT + "\n")
check("...and the window goes back to 'Say Hey SAMMI' when the follow-up window ends",
      b.view()["hint"] == "Say “Hey SAMMI”" and not b.follow_up)
opts["out"](gb.WAKE_FOLLOW_UP_TEXT + "\n")
b.on_runtime_state("MUTED", "USER_KEY")
b.on_runtime_state("LISTENING", "NONE")
check("...Mute clears the follow-up state (Listen starts with 'Say Hey SAMMI')", b.view()["hint"] == "Say “Hey SAMMI”")
opts["out"](gb.WAKE_HEARD_TEXT + "\n")


class FakeSession:
    def __init__(self):
        self.ready, self.wake_mode, self.calls = True, {"on": False}, []

    def next_turn(self):
        self.calls.append("next")
        return None

    def handle_turn(self, text, source):
        self.calls.append(("handle", text, source))

    def close(self):
        self.calls.append("close")


fs = FakeSession()
proxy = gb.SessionProxy(fs, b)
proxy.wake_mode["on"] = True
seen = {}
fs.handle_turn = lambda t, s: seen.setdefault("phase", b.phase)
proxy.handle_turn("x", ix.TYPED)
check("SessionProxy forwards attributes (wake_mode, ready) to the ONE session", proxy.ready is True and fs.wake_mode["on"] is True)
check("while a command is handled the phase is 'working', afterwards 'idle'", seen.get("phase") == "working" and b.phase == "idle")
host = gb.RuntimeHost(b, core=types.SimpleNamespace(_speak=lambda s, u: seen.setdefault("speaking", b.speaking)))
b.on_show("SAMMI: hello\n", ix.SPOKEN)
host._speaker("hello", False)
check("the speaker hook marks SAMMI as speaking only while the default speaker runs", seen.get("speaking") is True and b.speaking is False)
said = []
host2 = gb.RuntimeHost(b, core=types.SimpleNamespace(_speak=lambda s, u: said.append(s)))
b.on_show(f"SAMMI: {sammi_core.WAKE_ON}\n", ix.SPOKEN)
host2._speaker(voice.fix_pronunciation(sammi_core.WAKE_ON), False)
check("a quiet confirmation shown just before is not spoken (also with its speech spelling 'Sammy')", said == [])
host2._speaker("another reply", False)
check("the quiet mark is used once: the next speech is spoken", said == ["another reply"])
b.on_show(f"SAMMI: {wake.MSG_STOPPED}\n", ix.SPOKEN)
b.on_show("SAMMI: Volume is at 50%.\n", ix.SPOKEN)
host2._speaker("Volume is at 50%.", False)
check("a quiet mark never silences a later ordinary reply (voice off case: the next shown reply clears it)", said[-1] == "Volume is at 50%.")

# ---------------------------------------------------------------------------------------------------- K. runtime
print("\n== K. the unchanged SammiRuntime on a worker thread (fake session)")


class FakeLock:
    def __init__(self):
        self.held_now, self.acquired, self.released = False, 0, 0

    def acquire(self):
        self.acquired += 1
        self.held_now = True
        return True

    def release(self):
        if self.held_now:
            self.released += 1
        self.held_now = False

    def held(self):
        return self.held_now


class ScriptSession:
    """next_turn behaves like the core: wake mode on -> the stop check decides; off -> ask the 'Umer:' question."""

    def __init__(self):
        self.ready, self.wake_mode, self.handled, self.closed, self.listens = True, {"on": False}, [], 0, 0

    def next_turn(self):
        if self.wake_mode["on"]:
            self.listens += 1
            kp = ix.wake_options()["keypressed"]
            end = time.monotonic() + 5
            while time.monotonic() < end:
                if kp():
                    self.wake_mode["on"] = False
                    self.wake_mode["last"] = (wake.STOPPED, wake.MSG_STOPPED)
                    return None
                time.sleep(0.01)
            self.wake_mode["last"] = (wake.NO_COMMAND, "")
            return None
        try:
            text = ix.ask(ix.COMMAND, "Umer: ")
        except (EOFError, KeyboardInterrupt):
            return sammi_core.EXIT
        if text.strip().lower() in {"exit", "quit"}:
            return sammi_core.EXIT
        return text, ix.TYPED

    def handle_turn(self, text, source):
        self.handled.append((text, source))
        if text == "/wake on":
            self.wake_mode["on"] = True

    def close(self):
        self.closed += 1


lock = FakeLock()
b, clock, ev = new_bridge()
sess = ScriptSession()
host = gb.RuntimeHost(b, runtime_factory=lambda **kw: rt.SammiRuntime(lock=lock, log=rt.RuntimeLog(path=None), **kw),
                      session_factory=lambda: sess, core=types.SimpleNamespace(set_speaker=lambda fn: None, _speak=lambda s, u: None))
host.start()
check("the runtime starts listening by itself and the window sees LISTENING", wait_for(lambda: b.state == "LISTENING"))
check("the runtime holds the single-instance lock", lock.held_now and lock.acquired == 1)
check("the session the runtime drives is the proxy around the ONE session", isinstance(host.runtime.session, gb.SessionProxy))
b.request_mute()
check("Mute -> the runtime goes MUTED (reason: a stop by Umer)", wait_for(lambda: b.state == "MUTED") and b.reason == "USER_KEY")
check("muted: no listener runs (the core asks the typed question instead)", wait_for(lambda: b.open_request() is not None and b.open_request()["card"] == "command"))
b.submit_text("hello there")
check("a typed command is handled by the session as TYPED", wait_for(lambda: ("hello there", ix.TYPED) in sess.handled))
b.request_listen()
check("Listen -> typed /wake on -> the runtime is LISTENING again", wait_for(lambda: b.state == "LISTENING") and ("/wake on", ix.TYPED) in sess.handled)
check("the window's view follows (listening orb, Mute button)", wait_for(lambda: b.view()["visual"] == "listening" and b.view()["mute_mode"] == "mute"))
stopped = host.stop(timeout=5)
check("quit: the runtime stops in time, STOPPED, exit code 0", stopped and host.runtime.state is S.STOPPED and host.runtime.exit_code == rt.EXIT_OK)
check("quit: the session was closed once and the lock released", sess.closed == 1 and lock.released == 1 and not lock.held_now)
check("the window was told the runtime finished", b.finished is not None and b.finished[0] == rt.EXIT_OK and b.view()["rt"] == "STOPPED")
check("the interaction layer is back to its default after the runtime ended", ix._current is None or isinstance(ix._current, ix.TerminalUI))

lock2 = FakeLock()
b, clock, ev = new_bridge()
sess = ScriptSession()
host = gb.RuntimeHost(b, runtime_factory=lambda **kw: rt.SammiRuntime(lock=lock2, log=rt.RuntimeLog(path=None), **kw),
                      session_factory=lambda: sess, core=types.SimpleNamespace(set_speaker=lambda fn: None, _speak=lambda s, u: None))
host.start()
wait_for(lambda: b.state == "LISTENING")
b.submit_text("exit")
check("typing exit -> the runtime stops normally (USER_EXIT) and the lock is released",
      wait_for(lambda: b.finished is not None) and b.finished[1] == "USER_EXIT" and not lock2.held_now)


class RefusingLock(FakeLock):
    def acquire(self):
        return False


b, clock, ev = new_bridge()
host = gb.RuntimeHost(b, runtime_factory=lambda **kw: rt.SammiRuntime(lock=RefusingLock(), log=rt.RuntimeLog(path=None), **kw),
                      session_factory=ScriptSession, core=types.SimpleNamespace(set_speaker=lambda fn: None, _speak=lambda s, u: None))
host.start()
check("a second SAMMI (console runtime already running) -> FAILED ALREADY_RUNNING, exit code 2",
      wait_for(lambda: b.finished is not None) and b.finished == (rt.EXIT_ALREADY_RUNNING, "ALREADY_RUNNING"))
check("...and the window shows why", any("already running" in m["text"] for m in b.history))

# ---------------------------------------------------------------------------------------------------- L. real core
print("\n== L. the REAL SammiSession through the GUI (every M1-M10 rule unchanged)")


def audit(action_id=None):
    p = DATA / "sammi_action_log.json"
    raw = None
    for _ in range(50):  # the runtime thread may be replacing the file right now (Windows sharing): read again
        if not p.exists():
            return []
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            break
        except (PermissionError, ValueError):
            time.sleep(0.02)
    if raw is None:
        return []
    rows = raw.get("entries", raw.get("actions", [])) if isinstance(raw, dict) else raw
    if action_id == "*":
        return [(r.get("action_id"), r.get("result")) for r in rows]
    return [r.get("result") for r in rows if action_id is None or r.get("action_id") == action_id]


SPOKEN = []


@contextlib.contextmanager
def real_core(wake_items):
    for p in DATA.glob("sammi_*.json"):
        p.unlink()
    STATE.update(brain=[], mic_calls=0, vosk_calls=0, closed=[])
    SPOKEN.clear()
    queue = list(wake_items)

    def fake_wake(**kw):
        if queue:
            item = queue.pop(0)
            return item(kw) if callable(item) else item
        end = time.monotonic() + 10
        while time.monotonic() < end:  # like the real listener: listen until the stop check fires
            if kw["keypressed"]():
                return O(wake.STOPPED, "", wake.MSG_STOPPED)
            time.sleep(0.01)
        return O(wake.STOPPED, "", wake.MSG_STOPPED)

    def close_windows(exe, t, w, p):
        STATE["closed"].append(list(t))
        return types.SimpleNamespace(requested=1, refused=0)
    with contextlib.ExitStack() as st:
        for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                          (action_log, "sammi_action_log.json"), (drafts, "sammi_drafts.json")):
            st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
        st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1", "SAMMI_VOICE": ""}))
        st.enter_context(mock.patch("builtins.input", side_effect=AssertionError("input() used directly")))
        st.enter_context(mock.patch.object(wake, "listen", side_effect=fake_wake))
        st.enter_context(mock.patch.object(sammi_core, "_speak", lambda s, u: SPOKEN.append(s)))
        st.enter_context(mock.patch.object(laptop_control, "volume_status", lambda: (True, "Volume is at 50%, not muted.")))
        st.enter_context(mock.patch.object(sammi_core, "_close_target", lambda n: ("Notepad", r"C:\Windows\notepad.exe", None)))
        st.enter_context(mock.patch.object(app_control, "find_app_windows", lambda exe, w, p: ([101], [])))
        st.enter_context(mock.patch.object(app_control, "close_app_windows", close_windows))
        st.enter_context(mock.patch.object(sammi_core, "_wait_until_gone", lambda targets, windows: []))
        st.enter_context(mock.patch.object(app_control, "app_close_message", lambda *a: "Closed Notepad."))
        voice._selected = ""
        sammi_core.voice_on = True
        lk = FakeLock()
        bb, ck, evs = new_bridge()
        ck.t = time.monotonic()
        bb._clock = time.monotonic  # real time for the 0.5 s unlock in this section
        hh = gb.RuntimeHost(bb, runtime_factory=lambda **kw: rt.SammiRuntime(lock=lk, log=rt.RuntimeLog(path=None), **kw))
        hh.start()
        try:
            yield bb, hh, lk
        finally:
            hh.stop(timeout=10)


def settle(bb):
    """Wait until the runtime is idle again (waiting at the 'Umer:' question or listening), so the action log is read
    only while nothing writes it. (Reading it WHILE the runtime replaces it makes Windows refuse the replace; the core
    then correctly fails closed -- which is the core's tested behaviour, not what these checks are about.)"""
    ok = wait_for(lambda: bb.phase == "idle" and not bb.speaking and (
        (bb.open_request() is not None and bb.open_request()["card"] == "command") or bb.state == "LISTENING"))
    time.sleep(0.05)
    return ok


def answer_card(bb, choice=None, typed=None, cancel=False):
    if not wait_for(lambda: bb.open_request() is not None and bb.open_request()["card"] != "command"):
        return None
    card = bb.open_request()
    bb.mark_shown(card["id"])
    if cancel:
        bb.cancel_request(card["id"])
        return card
    early = bb.answer_choice(card["id"], choice) if choice else bb.answer_typed(card["id"], typed)
    time.sleep(gb.UNLOCK_SECONDS + 0.05)
    ok = bb.answer_choice(card["id"], choice) if choice else bb.answer_typed(card["id"], typed)
    card["early"], card["ok"] = early, ok
    return card


with real_core([O(wake.COMMAND, "/volume", "")]) as (bb, hh, lk):
    check("real session: the GUI-hosted runtime starts listening by itself", wait_for(lambda: bb.state == "LISTENING"))
    check("the voice command shows as You · Voice and the reply as Spoken",
          wait_for(lambda: any(m["role"] == "you" and m["tag"] == "voice" and m["text"] == "/volume" for m in bb.history))
          and wait_for(lambda: any(m["tag"] == "spoken" and "Volume is at 50%" in m["text"] for m in bb.history)))
    check("the reply was spoken through the speaker hook", wait_for(lambda: any("50%" in s for s in SPOKEN)))
    settle(bb)
    check("a wake command ran through the normal audited path (PENDING then SUCCESS)",
          audit("read_volume:current") == ["PENDING", "SUCCESS"], audit("*"))
    check("runtime status lines stayed out of the conversation", not any("[SAMMI status]" in m["text"] for m in bb.history))
    bb.request_mute()
    check("Mute -> MUTED", wait_for(lambda: bb.state == "MUTED"))
    wait_for(lambda: bb.open_request() is not None)
    bb.submit_text("close notepad")
    card = answer_card(bb, choice="yes")
    check("a sensitive action opens the PERMISSION card (no /mic option, no trust)", card is not None and card["kind"] == ix.PERMISSION and "trust" not in card["choices"], card)
    check("the card's Yes was refused before 0.5 s and accepted after", card and card["early"] is False and card["ok"] is True)
    ran = wait_for(lambda: STATE["closed"] == [[101]])
    settle(bb)
    check("approved -> the action ran once; audit write-ahead PENDING then SUCCESS",
          ran and audit("app_close:notepad") == ["PENDING", "SUCCESS"], audit("*"))
    check("the sensitive approval used no voice path (no Vosk, no mic)", STATE["vosk_calls"] == 0 and STATE["mic_calls"] == 0)
    wait_for(lambda: bb.open_request() is not None and bb.open_request()["card"] == "command")
    bb.submit_text("close notepad")
    card = answer_card(bb, cancel=True)
    check("closing the card = cancel: nothing ran again", card is not None and wait_for(lambda: bb.phase == "idle") and STATE["closed"] == [[101]])
    wait_for(lambda: bb.open_request() is not None and bb.open_request()["card"] == "command")
    bb.submit_text("/permission-reset")
    card = answer_card(bb, typed="yes")
    check("a TYPED_YES question opens the typed card", card is not None and card["kind"] == ix.TYPED_YES)
    check("lower-case 'yes' never confirms in the GUI", card and card["ok"] is False)
    bb.cancel_request(card["id"])
    check("...and after cancel the core kept the approvals", wait_for(lambda: any("kept your saved approvals" in m["text"] for m in bb.history)))
    wait_for(lambda: bb.open_request() is not None and bb.open_request()["card"] == "command")
    bb.submit_text("/permission-reset")
    card = answer_card(bb, typed="YES")
    check("exact YES confirms the typed question", card and card["ok"] is True)
    settle(bb)
    check("the confirmed reset ran through the audit write-ahead (PENDING, then its outcome: nothing to reset = FAILED); "
          "the cancelled one wrote nothing", audit("permission_reset:all") == ["PENDING", "FAILED"]
          and any("have not approved anything yet" in m["text"] for m in bb.history), audit("*"))
    check("typing /mic in the GUI records nothing (terminal only)", bb.submit_text("/mic") == (False, "mic") and STATE["mic_calls"] == 0)
    bb.request_listen()
    check("Listen -> LISTENING through the core's typed /wake on", wait_for(lambda: bb.state == "LISTENING"))
    check("the core's reply to Listen (/wake on) is a status line in the window and is not spoken",
          wait_for(lambda: any(sammi_core.WAKE_ON in a["text"] for a in bb.activity))
          and not any(sammi_core.WAKE_ON in m["text"] for m in bb.history) and not any("Wake mode is on" in s for s in SPOKEN), SPOKEN)
    check("Mute's terminal-worded confirmation ('a key was pressed') was not spoken and is not in the conversation",
          not any("key was pressed" in s for s in SPOKEN) and not any("key was pressed" in m["text"] for m in bb.history))
    check("ordinary replies are still spoken (only the Mute / Listen confirmations are quiet)", any("50%" in s for s in SPOKEN))
check("quit: STOPPED, lock released, exit code 0", hh.runtime.state is S.STOPPED and not lk.held_now and hh.runtime.exit_code == rt.EXIT_OK)


def spoken_command(text):
    return O(wake.COMMAND, text, "")


with real_core([spoken_command("/permission-reset")]) as (bb, hh, lk):
    check("a spoken command that needs a typed YES opens the typed card (voice never confirms it)",
          wait_for(lambda: bb.open_request() is not None and bb.open_request()["kind"] == ix.TYPED_YES))
    bb.cancel_request(bb.open_request()["id"])
    settle(bb)
    check("cancelled -> nothing removed (no reset in the audit log)", audit("permission_reset:all") == [], audit("*"))
with real_core([spoken_command("create folder x in docs")]) as (bb, hh, lk):
    check("a spoken file command is still refused (voice restrictions unchanged)",
          wait_for(lambda: any(sammi_core.MIC_FILE_REFUSAL in m["text"] for m in bb.history)))
with real_core([spoken_command("go to sleep")]) as (bb, hh, lk):
    check("a spoken 'go to sleep' mutes (USER_COMMAND)", wait_for(lambda: bb.state == "MUTED") and bb.reason == "USER_COMMAND")
with real_core([spoken_command("exit")]) as (bb, hh, lk):
    check("a spoken 'exit' never quits SAMMI (it explains instead)",
          wait_for(lambda: any("To quit SAMMI" in m["text"] for m in bb.history)) and bb.finished is None)
check("history and activity live in memory only (bounded deques, no file written by the bridge)",
      isinstance(bb.history, type(gb.collections.deque())) and bb.history.maxlen == gb.HISTORY_MAX and not list(DATA.glob("*history*")))

# ---------------------------------------------------------------------------------------------------- L2. local card
print("\n== L2. the window's own typed-YES card (Start with Windows) and the window preferences")
b, clock, ev = new_bridge("MUTED")
done = []
lid = b.open_local_confirm("Start SAMMI when you sign in?", lambda: done.append("applied"), "HKCU Run value 'SAMMI'")
card = [p for e, p in ev if e == "request"][-1]
check("the local card is a typed card with a negative id (never a core question id)", lid < 0 and card["card"] == "typed" and card.get("local") is True)
check("its details show exactly what would be written", card["details"] == "HKCU Run value 'SAMMI'")
check("a second local card cannot open on top", b.open_local_confirm("again?", lambda: None) is None)
check("before it is shown nothing is applied", b.answer_typed(lid, "YES") is False and done == [])
b.mark_shown(lid)
clock.t += 0.2
check("too early: refused", b.answer_typed(lid, "YES") is False and done == [])
clock.t += 0.4
check("lower-case yes: refused", b.answer_typed(lid, "yes") is False and done == [])
check("buttons cannot answer it", b.answer_choice(lid, "yes") is False and done == [])
check("exact YES after 0.5 s applies the change once", b.answer_typed(lid, "YES") is True and done == ["applied"])
check("...and closes the card", any(e == "request_closed" and p["id"] == lid for e, p in ev) and b._local is None)
check("answering again does nothing", b.answer_typed(lid, "YES") is False and done == ["applied"])
lid = b.open_local_confirm("Stop starting SAMMI?", lambda: done.append("removed"))
check("cancel closes it without applying", b.cancel_request(lid) is True and done == ["applied"] and b._local is None)
lid = b.open_local_confirm("Start SAMMI when you sign in?", lambda: done.append("late"))
th, box = ask_async(b, ix.PERMISSION, P_PERMISSION)
check("a core question closes the local card (the core always wins) and nothing is applied",
      b._local is None and any(e == "request_closed" and p["id"] == lid for e, p in ev) and "late" not in done)
b.cancel_request(b.open_request()["id"])
finish(th, box)
th, box = ask_async(b, ix.PERMISSION, P_PERMISSION)
check("while a core question is open no local card opens", b.open_local_confirm("x?", lambda: None) is None)
b.cancel_request(b.open_request()["id"])
finish(th, box)
lid = b.open_local_confirm("Start SAMMI when you sign in?", lambda: done.append("hidden"))
check("hiding the window cancels the local card too (closing means cancel)", b.cancel_open_question() is True and "hidden" not in done)

pf = DATA / "prefs" / "sammi_gui_settings.json"
p = gb.GuiPrefs(pf)
check("window prefs: defaults (reduced motion off, monitoring on), no file needed", p.get("reduced_motion") is False and p.get("monitoring") is True and p.warning == "")
check("window prefs: a change is saved atomically", p.set("reduced_motion", True) and json.loads(pf.read_text(encoding="utf-8")) == {"reduced_motion": True, "monitoring": True})
check("window prefs: reloaded from the file", gb.GuiPrefs(pf).get("reduced_motion") is True)
check("window prefs: unknown keys and non-booleans are refused", p.set("cloud", True) is False and p.set("monitoring", "yes") is False)
pf.write_text("{broken", encoding="utf-8")
p2 = gb.GuiPrefs(pf)
check("window prefs: a damaged file never crashes (defaults + a warning)", p2.get("monitoring") is True and p2.warning != "")
pf.write_text(json.dumps({"reduced_motion": "yes", "monitoring": False, "extra": 1}), encoding="utf-8")
p3 = gb.GuiPrefs(pf)
check("window prefs: only valid booleans are taken from the file", p3.get("reduced_motion") is False and p3.get("monitoring") is False)

# ---------------------------------------------------------------------------------------------------- M. startup
print("\n== M. Windows startup (D11-4): one HKCU Run value, exact typed YES")


class FakeReg:
    def __init__(self, value=None, fail=False):
        self.value, self.fail, self.writes = value, fail, []

    def get(self, name):
        if self.fail:
            raise OSError("denied")
        assert name == su.VALUE_NAME
        return self.value

    def set(self, name, value):
        if self.fail:
            raise OSError("denied")
        self.writes.append(("set", name, value))
        self.value = value

    def delete(self, name):
        if self.fail:
            raise OSError("denied")
        self.writes.append(("delete", name))
        had, self.value = self.value is not None, None
        return had


cl = su.command_line(executable=r"C:\Py\python.exe", script=r"C:\SAMMI\sammi_gui.py")
check("the Run value starts the GUI windowless with --startup",
      cl in (r'"C:\Py\pythonw.exe" "C:\SAMMI\sammi_gui.py" --startup', r'"C:\Py\python.exe" "C:\SAMMI\sammi_gui.py" --startup'), cl)
check("pythonw.exe is used when it exists next to the interpreter", su.windowless_python().name.lower() in ("pythonw.exe", Path(sys.executable).name.lower()))
check("the key is the current user's Run key only (no machine-wide change)", su.RUN_KEY == r"Software\Microsoft\Windows\CurrentVersion\Run" and "HKEY_LOCAL_MACHINE" not in Path(su.__file__).read_text(encoding="utf-8"))
r = FakeReg()
check("status: off", su.status(r) == (su.OFF, None))
su.enable(r)
check("enable writes exactly one value named SAMMI", r.writes == [("set", "SAMMI", su.command_line())] and su.status(r)[0] == su.ON)
check("a SAMMI value pointing elsewhere is reported as OTHER", su.status(FakeReg(r'"x.exe" old.py'))[0] == su.OTHER)
su.disable(r)
check("disable deletes exactly that value", r.writes[-1] == ("delete", "SAMMI") and su.status(r)[0] == su.OFF)
try:
    su.status(FakeReg(fail=True))
    read_err = ""
except su.StartupError as e:
    read_err = str(e)
check("a read failure raises StartupError with fixed text (no system details)", read_err == "Windows did not let SAMMI read its startup setting.")
try:
    su.enable(FakeReg(fail=True))
    err = ""
except su.StartupError as e:
    err = str(e)
check("a write failure raises StartupError with fixed text", err == "Windows did not let SAMMI save its startup setting.")


def cli(args, answer, reg):
    out = []
    code = su.setup_cli(args, ask=lambda q: (out.append(q), answer)[1], out=out.append, reg=reg)
    return code, out


r = FakeReg()
code, out = cli(["on"], "YES", r)
check("CLI on + exact YES -> enabled (shows what it writes first)", code == 0 and su.status(r)[0] == su.ON and any(su.RUN_KEY in line for line in out))
for wrong in ("yes", "Yes", " YES", "y", ""):
    r2 = FakeReg()
    code, out = cli(["on"], wrong, r2)
    if not (code == 1 and r2.writes == [] and "Nothing was changed." in out):
        break
check("CLI on + anything but exact YES -> nothing written", code == 1 and r2.writes == [])
r3 = FakeReg()
code, out = cli(["on"], "﻿YES", r3)
check("an invisible character before YES (e.g. a byte-order mark) is not exactly YES -> nothing written", code == 1 and r3.writes == [])
r4 = FakeReg()
code, out = cli(["on"], "YES\n", r4)
check("anything after YES is not exactly YES -> nothing written", code == 1 and r4.writes == [])
code, out = cli(["off"], "no", r)
check("CLI off + no -> still on", code == 1 and su.status(r)[0] == su.ON)
code, out = cli(["off"], "YES", r)
check("CLI off + YES -> removed", code == 0 and su.status(r)[0] == su.OFF)
code, out = cli(["status"], "", r)
check("CLI status asks nothing and changes nothing", code == 0 and len(out) == 1 and r.writes[-1] == ("delete", "SAMMI"))
code, out = cli(["sideways"], "YES", r)
check("CLI with an unknown word changes nothing", code == 2)
code = su.setup_cli(["on"], ask=lambda q: (_ for _ in ()).throw(EOFError), out=lambda *a: None, reg=FakeReg())
check("CLI without an answer (EOF) changes nothing", code == 1)

# ---------------------------------------------------------------------------------------------------- N. static rules
print("\n== N. architecture and safety rules (static)")
gui_py = ["sammi_gui_bridge.py", "sammi_startup.py", "sammi_sysmon.py", "sammi_gui.py"]
for name in gui_py:
    src = (HERE / name).read_text(encoding="utf-8")
    tree = ast.parse(src)
    imports = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | \
              {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    check(f"{name}: no network, cloud, audio or HTTP module", not (imports & {"socket", "urllib", "http", "requests", "google", "brain", "sounddevice",
                                                                          "vosk", "vosk_confirmation", "mic", "local_asr", "smtplib", "ssl", "edge_tts"}), imports)
    check(f"{name}: no QtNetwork access manager / web view (local pipe only)",
          not any(s in src for s in ("QNetworkAccessManager", "QtWebEngine", "QWebSocket", "QTcpSocket", "QUdpSocket", "http://", "https://")))
bridge_tree = ast.parse((HERE / "sammi_gui_bridge.py").read_text(encoding="utf-8"))
bridge_calls = {n.func.id for n in ast.walk(bridge_tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
check("the bridge calls neither print() nor input()", not ({"print", "input"} & bridge_calls))
check("the bridge has no command handling of its own (no permission / action-log / tools / file import)",
      not ({"permissions", "action_log", "tools", "file_move", "file_manager", "file_create", "drafts", "memory"}
           & {a.name for n in ast.walk(bridge_tree) if isinstance(n, ast.Import) for a in n.names}))
core_attrs = {n.attr for n in ast.walk(bridge_tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in ("core", "sammi_core")}
check("the bridge uses only the core's session class, its speaker hook and its default speaker (no handler calls)",
      core_attrs <= {"SammiSession", "_speak", "set_speaker"}, core_attrs)
qml_dir = HERE / "gui" / "qml"
qml_files = sorted(qml_dir.glob("*.qml"))
check("the QML files exist", len(qml_files) >= 5, [p.name for p in qml_files])
all_qml = {p.name: p.read_text(encoding="utf-8") for p in qml_files}
check("QML: no remote URL, no XMLHttpRequest, no external link opening",
      not any(re.search(r"https?://|XMLHttpRequest|openUrlExternally|WebView|WebEngine", t) for t in all_qml.values()),
      [n for n, t in all_qml.items() if re.search(r"https?://|XMLHttpRequest|openUrlExternally", t)])
raw_text = {n: len(re.findall(r"(?m)^\s*Text\s*\{", t)) for n, t in all_qml.items() if n != "PlainText.qml"}
check("QML: every text element is PlainText (no rich text, no remote images)", all(v == 0 for v in raw_text.values()), raw_text)
check("QML: PlainText forces Text.PlainText", "textFormat: Text.PlainText" in all_qml.get("PlainText.qml", ""))
check("QML: text inputs never accept rich text (TextInput only; any TextEdit must be plain)",
      all(not re.search(r"\bTextEdit\s*\{", t) or "textFormat: TextEdit.PlainText" in t for t in all_qml.values())
      and all("TextInput {" in all_qml[n] for n in ("Conversation.qml", "TypedYesCard.qml")))
cards = {n: t for n, t in all_qml.items() if n in ("ApprovalCard.qml", "TypedYesCard.qml")}
check("approval / typed cards exist", set(cards) == {"ApprovalCard.qml", "TypedYesCard.qml"}, list(cards))
check("cards: Enter never answers (no onAccepted / Keys.onReturnPressed / Keys.onEnterPressed answering)",
      not any(re.search(r"onAccepted|onReturnPressed|onEnterPressed", t) for t in cards.values()))
check("cards: the 0.5 s unlock is built in", all("unlock" in t for t in cards.values()))
check("typed card: Confirm only for exactly 'YES'", '=== "YES"' in cards.get("TypedYesCard.qml", ""))
check("cards: every new question restarts the lock and calls markShown (no reused unlock)",
      all("shownId" in t and "unlocked = false" in t and "markShown(request.id)" in t for t in cards.values()))
main_qml = all_qml.get("Main.qml", "")
check("Main.qml: one loader per card type (a question is never shown on the wrong card)",
      'card === "approval"' in main_qml and 'card === "typed"' in main_qml and "sourceComponent: win.openRequest" not in main_qml)
check("Main.qml: closing the window hides it (D11-12), it never quits SAMMI by itself", "close.accepted = false" in main_qml and "sammi.hideWindow()" in main_qml)
check("the orb is driven only by the state model (no audio / level input anywhere in the QML)",
      not any(re.search(r"(?i)audioLevel|micLevel|rms|amplitude|QtMultimedia", t) for t in all_qml.values()))
check("Images in QML load only bundled/local sources", not any(re.search(r'source:\s*"(?!qrc:|image://|\.\./|[A-Za-z_]+\.)', t) for t in all_qml.values() if "Image" in t))
fonts = sorted(p.name for p in (HERE / "gui" / "fonts").glob("*.ttf"))
check("fonts are bundled locally (Michroma, Chakra Petch, Sora, Manrope, JetBrains Mono)",
      all(any(f.startswith(x) for f in fonts) for x in ("Michroma", "ChakraPetch", "Sora", "Manrope", "JetBrainsMono")), fonts)
check("each bundled font family ships its licence (OFL)", len(list((HERE / "gui" / "fonts").glob("OFL-*.txt"))) == 5)
accepted = {
    "sammi_runtime.py": "EEFD710DE36EDA3B84F0C627C5EE29D371F8EFAC44C9569B489BF93C1367A46A",
    "main.py": "415719764E1DEEF472B6CFAD12A751B1A845367A8FB49123364B1308CDC22F43",
    "interaction.py": "BD6C6C7C0AA72505451C82077AF8B120F7051475A4CCEA804266D3F6BC90B9CD",
    "mic.py": "40A6C0144FF4CB941F6C74F7499D5F4D37B61C995BFBF53E2A09207A0A8DA2CC",
    "vosk_confirmation.py": "9FAA14F74034DC2198437D34789CC0A6BE80EE78D3A103CF00F9AA8BFF37F873",
    # 2026-11-26 (Umer, Dexter video): + open_folder kind and play_youtube:video (test_quick_actions.py C). M10: 360FA3FE..1217
    # 2026-11-27 Dexter plan Phases D/E/I (D3/D4 approved by Umer): + developer-trusted sites, site search, Store apps,
    # window arrange, media / volume keys, music (test_dexter_control.py). Before: 3F3E3086..3432. Phases F/G (+ WhatsApp
    # chat, reminders, open_source; test_dexter_whatsapp.py): 07BC4F8B..7552 before.
    # 2026-11-28 open-all-apps (Umer: "open my vs code" failed; test_windows_apps.py D): + the open_windows_app kind
    # (asked once, tied to "<app id>|<program>"). Before: 42082228..3EE1.
    # 2026-12-01 (Umer's live test, approved by him; test_live_command_fixes.py G): + window_arrange:minimize and play_song:local
    # (developer-trusted). Before: 2A710C3F..4BC1.
    "permissions.py": "EF3827B84667E4F433F17F1E3BA38C4FBDB994B8FAA3234A64E1FF0CDDC4CDAB",
    "action_log.py": "ECCEBD78C68EB168F9C6151D1EE967CCE7DAF0BC571CAB55A63FD814AEB640F4",
    "file_move.py": "1A71F791ADFE02AA92B0C4609781E970374D4E57003A37B864291C55357677D2",
}
for name, digest in accepted.items():
    check(f"{name} is byte-identical to its accepted M10 hash (M11 changed no accepted module)",
          hashlib.sha256((HERE / name).read_bytes()).hexdigest().upper() == digest)
# M11 voice fix (2026-11-25, requested by Umer after his live test): the two speech modules changed on purpose and are
# pinned to their new hashes (M10 hashes: wake.py EF41EF16..EEBE0, local_asr.py 44965C65..8AB2). See test_wake.py J and
# test_local_asr.py A3. Changed again for the M11 smooth-conversation fix (2026-11-25, Umer's screen recording: one-breath
# commands + the follow-up window; test_wake.py K, test_local_asr.py E). Voice-fix hashes before it: wake.py 3008E46D..DEDE,
# local_asr.py 47602EF2..3966. wake.py changed once more for the M11 pause fix (2026-11-25: 10 s after "Hey SAMMI", never
# "no command"; test_wake.py L); smooth-conversation hash before it: BC20C10C..C1AA.
# 2026-11-26: wake.py changed once more (30 s commands, 8 s in a very loud room; test_wake.py L), then the pause after
# SAMMI speaks went from 1.0 s to 0.4 s (smoothness). Before: 9CD2DD2B..004B, then 8D95EC70..C2A6.
# Then (same day) the smart end-of-turn hooks (turn_end.py, test_turn_end.py). 0.4 s hash before it: CFA80F03..61BD.
# 2026-11-28 HANDOFF 49 (Umer: "Hey SAMMI must be said again and again"; measured on his own recordings, see
# _testing\h49_fix_20261128): wake window every 0.3 s + "Hey SAMMI" alone in the follow-up window (wake.py, test_wake.py)
# and his measured wake forms (local_asr.WAKE_NEAR_RE, test_local_asr.py). Before: wake.py 56F62484..7DF4,
# local_asr.py 607546B7..C860.
# 2026-12-01 (Umer: "Haan, laga ke test karo"; test_urdu_ears.py H): wake.py gained the optional second_ear hook for
# the Urdu second ear (urdu_ears.py). Before: 16ABEC93..8E53.
# 2026-12-02 (Umer's "last job" list, "start"; test_last_job.py A/B/F): wake.py -- no follow-up without the name, no
# command from noise without speech (VAD), junk text, after_wake for the Urdu ear; local_asr.py -- the bare name
# "SAMMI <command>". Before: wake.py EEC0AB62..DE8F, local_asr.py BCC880FE..6004.
voice_fix = {"wake.py": "3FB6C9207940DF99D706EA466769ED505F5F2EC622E839CF11A365EED71E7F8B",
             "local_asr.py": "96043EA6E6DD9C313F92423E092AB6332516B04D2599D1E0B55496C43986F45C"}  # Ears update 2026-11-25 (Canary for commands); before: 338EAD8A..1BD2
for name, digest in voice_fix.items():
    check(f"{name} is byte-identical to its M11 voice-fix hash (no other change)",
          hashlib.sha256((HERE / name).read_bytes()).hexdigest().upper() == digest)

# Phase 1 "Brain" (2026-11-25, approved by Umer): these two accepted modules changed on purpose (tool router; see
# test_brain_router.py). M10 hashes before it: sammi_core.py 593BD54B..04BF, brain.py AA288098..A85F.
# 2026-11-26 (Umer: Gmail sending + email by voice; then one-click screenshot switch-on; then the voice-cache warm-up;
# then the laptop voice "Jenny"): sammi_core.py changed again. Phase 1 hash before: CDF40971..E6FC; Gmail: 6B36CDA2..0A0E;
# screenshot: A8CCAF88..D144; voice cache: 4A278BBA..70CC; Jenny: 6FA344D0..B29F (then smart end-of-turn + "SAMMI stop").
# 2026-11-26 night (Umer, Dexter video: folders by voice, YouTube videos, news answers, "On it."; test_quick_actions.py):
# turn-stop hashes before it: sammi_core.py 74F9EB9B..33AE, brain.py 1987D618..7C20. 2026-11-27 (misheard folder
# commands stay local): sammi_core.py E16D676B..862D before.
# 2026-11-27 Dexter plan overnight run (Umer: "all remaining phases"; test_dexter_*.py): Phase C (contacts, edit by voice,
# brain.compose): sammi_core.py 49CA7F10..28C4 and brain.py CE079AAB..8751 before. Phase B (dexter.py hooks, say lock,
# announcer): sammi_core.py 3EC2896E..80F7 before. Phases F/G (tip after an app opens): B3AC269F..BACFB before.
# Phases H/K ("Go ahead" after Tap to talk, Gemini warm-up, Dexter fixed phrases): 7D3FAD05..34E0 before.
# 2026-11-28 HANDOFF 49 (Umer's first live test; test_live_test_fixes.py): /voice on|off, a failed reply no longer switches the
# voice off at once, the local contact-correction answer, no false "I will remember". Before: 77A4941E..A6B6.
# 2026-11-28 open-all-apps (Umer: "open my vs code" failed; test_windows_apps.py F): find_app() / open_windows_app() and
# the background read of Windows' app list. Before: 8FB260F7..6CB9.
# 2026-12-01 (Umer's live test, approved by him; test_live_command_fixes.py D/F): "minimize <known app>" for any open window
# (minimize only; restore / close keep M5.3), and a spoken "offline" answer when Gemini cannot be reached. Before:
# 47F347C3..ABDC.
# 2026-12-01 evening (approved by Umer; test_urdu_ears.py I): installs the Urdu second ear in the real app. Before:
# 3D096D71..8B94.
# 2026-12-02 (Umer's "last job" list, "start"; test_last_job.py C/D/E/G): stop for the whole command, Roman Urdu
# commands, close the front app (asks every time), the command cue. Before: A1FC082E..6244.
phase1 = {"sammi_core.py": "9698454C744F8B3AF75025FFF9C78F264E013F146342EA4B57656270E9D906FF",
          "brain.py": "75175D80B0C1D1E6E679CF1EC60CF2D91866F065A35D36234ED84428856DBACD"}
for name, digest in phase1.items():
    check(f"{name} is byte-identical to its Phase 1 hash (no other change)",
          hashlib.sha256((HERE / name).read_bytes()).hexdigest().upper() == digest)

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} SAMMI GUI bridge tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
