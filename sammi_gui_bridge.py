"""
sammi_gui_bridge.py -- SAMMI Milestone 11 (2026-11-25): the GUI BRIDGE between the accepted background runtime
(sammi_runtime.SammiRuntime, unchanged) and the desktop window (sammi_gui.py + gui/qml, Qt).

This module is pure Python (no Qt import), so every rule in it is tested offline (test_sammi_gui_bridge.py).

How the desktop app hosts SAMMI (architecture, D11-1 / D11-3):
  * The ONE SammiRuntime runs unchanged in a worker thread. It is built only through its public, injectable
    constructor arguments: a session factory (the real SammiSession, wrapped by SessionProxy to see when a command
    is being handled), the GUI instead of the console window (GuiConsoleHost: every state change reaches the GUI),
    and the console check (the visible presentation is the window). The single-instance lock, the diagnostics log,
    the bounded microphone retries and the shutdown order are the accepted M10 ones.
  * The GUI is an interaction.UserInterface (GuiInterface): show() puts text into the conversation, ask() shows a
    card and BLOCKS the worker until Umer answers, wake_options() gives the wake listener its output and its stop
    check (Mute, typing, screen lock, quit). The core and every M1-M10 rule are untouched: permissions, the audit
    write-ahead order, typed YES never by voice, the wake phrase never an approval, SCREEN_ONLY never spoken.
  * Speaking is seen through the documented speaker hook (sammi_core.set_speaker); the orb is driven ONLY by these
    state facts -- never by microphone audio (D11-10).

Safety rules built in here (each one is tested):
  * Approval cards answer ONLY the question they were opened for (request ids; a late click never answers the next
    question), and only after the card was shown for UNLOCK_SECONDS (0.5 s). There is no default answer: Enter never
    answers anything, closing a card is CANCEL.
  * Buttons can answer only YES_NO and PERMISSION questions, with a fixed set of choices. TYPED_YES and
    TYPED_YES_NO_CANCEL can be confirmed only by typing exactly "YES" (stricter than the core, never weaker).
    The wake listener cannot run while a question is open (the runtime is single-threaded), so voice can never
    answer a typed question.
  * A typed command can never answer an approval card: commands are refused while a card is open.
  * /mic and /listen stay terminal-only (D11-5): the GUI refuses them locally; nothing is recorded.
  * Shutting down never turns an open question into a yes: it raises EOFError (= "no answer", which every caller
    treats as cancel/keep).
  * Chat history and activity are kept in memory only (D11-9), bounded, and never written anywhere.
"""

import collections
import itertools
import json
import os
import tempfile
import threading
import time
from pathlib import Path

import interaction
import sammi_runtime as rt

UNLOCK_SECONDS = 0.5  # approval buttons and typed confirmations unlock after this long on screen
MAX_PENDING_COMMANDS = 3  # commands typed while SAMMI is busy wait in this queue (oldest first)
HISTORY_MAX = 500  # conversation messages kept in memory (never on disk)
ACTIVITY_MAX = 300
APPROVALS_MAX = 50
DETAILS_MAX_CHARS = 4000  # screen text shown with a question (its preview), in the card
WAIT_SLICE = 0.25  # the worker re-checks for shutdown at least this often while a question is open

BUTTON_KINDS = frozenset({interaction.YES_NO, interaction.PERMISSION})
TYPED_KINDS = frozenset({interaction.TYPED_YES, interaction.TYPED_YES_NO_CANCEL})
EXACT_YES = "YES"
WAKE_ON_COMMAND = "/wake on"
MIC_COMMANDS = frozenset({"/mic", "/listen"})
MSG_MIC_TERMINAL_ONLY = ("The /mic recorder works only in the terminal program (python main.py), because it stops "
                         "with a key in a console window. Here, say “Hey SAMMI” or type your command.")

# The core's fixed texts that are status, not conversation (they keep their terminal wording in the core)
WAKE_LISTENING_TEXT = "SAMMI: Listening for 'Hey SAMMI' on this laptop... (press any key to stop)"
WAKE_HEARD_TEXT = "SAMMI: Yes? Listening for your command..."
WAKE_FOLLOW_UP_TEXT = "SAMMI: Still listening for your next command (no need to say 'Hey SAMMI')..."
VOICE_WAKE_PREFIX = "Umer (voice after 'Hey SAMMI', turned into text on this laptop): "
VOICE_MIC_PREFIX = "Umer (voice, turned into text on this laptop): "
ONLINE_PREFIX = "SAMMI online (text + voice)."
HELP_TEXT = f"SAMMI: {rt.MSG_HELP}"
# The core's confirmations of Mute / Listen keep their terminal wording ("a key was pressed", "press any key"). In
# the window Umer pressed the button himself and the state readout already shows the change, so these three fixed
# texts are status lines here and are NOT spoken (the GUI only removes speech, it never adds any). Kept identical to
# wake.MSG_STOPPED, wake.MSG_STOPPED_CTRL_C and sammi_core.WAKE_ON (the tests compare them).
QUIET_CONTROL_TEXTS = frozenset({
    "Wake mode stopped because a key was pressed. Type /wake on to listen again.",
    "Wake mode stopped (Ctrl+C). Type /wake on to listen again.",
    "Wake mode is on. Say 'Hey SAMMI', then your command. Press any key to stop.",
})

# Runtime states shown with the five approved orb states (D11-10: from the state model only)
VISUALS = ("listening", "speaking", "working", "muted", "recovering")
STARTING_STATES = frozenset({"STARTING", "INITIALIZING", "READY"})
ENDED_STATES = frozenset({"FAILED", "STOPPING", "STOPPED"})


# ---------------------------------------------------------------------------------------------------- pure helpers
def classify_output(text, kind):
    """One piece of core output -> (role, tag, text). role: 'you' | 'sammi' | 'status'; tag: 'voice' | 'typed' |
    'spoken' | 'screen' | ''. Returns None for empty output. Pure function (tested)."""
    text = str(text).rstrip("\n").strip("\n")
    if not text.strip():
        return None
    if text.startswith(rt.STATUS_PREFIX):
        return ("status", "", text[len(rt.STATUS_PREFIX):].strip())
    if text == HELP_TEXT or text.startswith(ONLINE_PREFIX):
        return ("status", "", text)
    if text in (WAKE_LISTENING_TEXT, WAKE_HEARD_TEXT, WAKE_FOLLOW_UP_TEXT):
        return ("status", "", text[len("SAMMI: "):])
    if text.startswith("SAMMI: ") and text[len("SAMMI: "):] in QUIET_CONTROL_TEXTS:
        return ("status", "quiet", text[len("SAMMI: "):])
    for prefix in (VOICE_WAKE_PREFIX, VOICE_MIC_PREFIX):
        if text.startswith(prefix):
            return ("you", "voice", text[len(prefix):])
    body = text[len("SAMMI: "):] if text.startswith("SAMMI: ") else text
    return ("sammi", "spoken" if kind == interaction.SPOKEN else "screen", body)


def parse_question(kind, prompt):
    """The card text for one ask(). Returns (question, can_trust). The core's prompt keeps its terminal form; the
    card shows the question itself (the answer hint is replaced by buttons / a typed field)."""
    text = str(prompt).strip()
    if text.startswith("SAMMI: "):
        text = text[len("SAMMI: "):]
    can_trust = False
    if kind in BUTTON_KINDS:
        cut = text.rfind(" (yes/no")
        if cut != -1:
            can_trust = "/trust to remember" in text[cut:]
            text = text[:cut]
    text = text.rstrip().rstrip(":").rstrip()
    return text, can_trust


def compute_view(*, state="STARTING", reason="NONE", attempts=0, delay=0, max_attempts=len(rt.RETRY_DELAYS),
                 phase="idle", speaking=False, wake_heard=False, paused_by_lock=False, question_open=False,
                 starting_delay=0, follow_up=False):
    """The window's state model -> everything the window shows about it. Pure function (tested).
    visual is one of the five approved orb states."""
    why = rt.REASON_TEXT.get(reason, "")
    why_cap = (why[:1].upper() + why[1:]) if why else ""
    busy = phase == "working" or question_open
    retry = f"{attempts if state in ('RECOVERING', 'DISABLED') else 0} of {max_attempts}"
    view = {"rt": state, "reason": reason, "retry": retry, "chip": state if state not in STARTING_STATES else "READY"}

    if speaking and state not in ENDED_STATES:
        visual, label, hint, act = "speaking", "SPEAKING", "Reading the reply aloud", "Speaking reply"
    elif busy and state not in ENDED_STATES:
        visual, label = "working", "WORKING"
        hint = "Waiting for your answer" if question_open else "Working on it…"
        act = "Waiting for your approval" if question_open else "Running a command"
    elif state == "LISTENING":
        visual, label = "listening", "LISTENING"
        if follow_up and not wake_heard:  # M11 follow-up: the next command needs no wake phrase
            hint, act = "Say your next command (no “Hey SAMMI” needed)", "Waiting for your next command"
        else:
            hint = "Listening for your command…" if wake_heard else "Say “Hey SAMMI”"
            act = "Hearing your command" if wake_heard else "Waiting for wake word"
    elif state == "RECOVERING":
        visual, label = "recovering", "RECONNECTING"
        hint = f"Microphone retry {attempts} of {max_attempts} in {delay} s"
        act = "Reopening microphone"
    elif state == "MUTED":
        visual, label = "muted", "MUTED"
        if paused_by_lock:
            hint, act = "Paused while the screen is locked", "Paused: screen locked"
        else:
            hint = "Microphone closed"
            act = "Muted by your command" if reason == "USER_COMMAND" else "Muted by you"
    elif state == "DISABLED":
        visual, label, hint, act = "muted", "DISABLED", why_cap or "Listening is off", "Listening disabled"
    elif state in STARTING_STATES:
        visual, label = "working", "STARTING"
        hint = f"Starting after sign-in in {starting_delay} s" if starting_delay else "Starting SAMMI…"
        act = "Starting up"
    elif state == "FAILED":
        visual, label, hint, act = "muted", "FAILED", why_cap or "SAMMI stopped", "Stopped after a problem"
    else:  # STOPPING / STOPPED
        visual, label = "muted", ("STOPPING" if state == "STOPPING" else "STOPPED")
        hint, act = "SAMMI is not running", "Stopped"

    if state == "LISTENING" and phase == "idle" and not speaking:
        mic = "Open"
    elif state == "LISTENING":
        mic = "Paused"
    elif state == "RECOVERING":
        mic = "Retrying"
    else:
        mic = "Closed"

    if state == "LISTENING":
        idle_line = "Say “Hey SAMMI”, or type below."
    elif state == "MUTED":
        idle_line = ("Listening is paused while the screen is locked." if paused_by_lock
                     else "Listening is off. Press Listen or type /wake on.")
    elif state == "DISABLED":
        idle_line = f"Listening is off: {why or 'a problem'}. Press Listen to try again."
    elif state == "RECOVERING":
        idle_line = f"Microphone problem: {why or 'unknown'}. Trying again in {delay} seconds."
    elif state in STARTING_STATES:
        idle_line = "Starting SAMMI…"
    elif state == "FAILED":
        idle_line = f"SAMMI stopped: {why or 'a problem'}."
    else:
        idle_line = "SAMMI has stopped."

    if state in ("LISTENING", "RECOVERING"):
        mute_mode = "mute"
    elif state in ("MUTED", "DISABLED"):
        mute_mode = "listen"
    else:
        mute_mode = "none"
    view.update(visual=visual, label=label, hint=hint, act=act, mic=mic, idle_line=idle_line, mute_mode=mute_mode,
                can_type=state not in ENDED_STATES and state not in STARTING_STATES)
    return view


# ---------------------------------------------------------------------------------------------------- the request
class Request:
    """One open question from the core (any ask() kind). Answered at most once."""

    def __init__(self, request_id, kind, prompt, created):
        self.id = request_id
        self.kind = kind
        self.prompt = prompt
        self.created = created
        self.shown_at = None  # set when the window really displayed the card
        self.answer = None
        self.question, self.can_trust = parse_question(kind, prompt)
        self.details = ""

    def card(self):
        if self.kind in BUTTON_KINDS:
            choices = ["yes", "no", "cancel"] + (["trust"] if self.can_trust else [])
            card = "approval"
        elif self.kind in TYPED_KINDS:
            choices, card = ["typed", "cancel"], "typed"
        else:
            choices, card = [], "command"
        return {"id": self.id, "kind": self.kind, "card": card, "question": self.question, "details": self.details,
                "choices": choices, "unlock_ms": int(UNLOCK_SECONDS * 1000)}


# ---------------------------------------------------------------------------------------------------- the bridge
class GuiBridge:
    """Shared state between the runtime's worker thread and the window. Every method is thread-safe. The window
    registers ONE listener (set_listener) that receives (event, payload) from any thread; the Qt side turns it into
    queued signals. `clock` is replaceable in tests."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._cond = threading.Condition()
        self._listener = None
        self._ids = itertools.count(1)
        self._local_ids = itertools.count(1)
        self._request = None
        self._local = None  # the window's own typed-YES question (e.g. Start with Windows); never a core question
        self._submissions = collections.deque()
        self._stop_pending = False
        self._shutting = False
        self._closed_ui = False
        self._paused_by_lock = False
        self._locked = False
        self._quiet_speech = False
        # HANDOFF 49 (2026-11-28, Umer: "Hey SAMMI must be said again and again"): typing still pauses listening (D11-7),
        # but listening now comes back by itself after the typed command is done -- before, it stayed off until Listen
        # was pressed, so every "Hey SAMMI" after a typed command was ignored. Off in Chat mode (resume_after_typing).
        self.resume_after_typing = True
        self._listen_after_stop = None  # keep_listening(): until when a just-taken stop is undone
        self._typing_pause = False  # typing paused the listening
        self._typed_since_pause = False  # ...and a typed command was sent since then
        self._turn_lines = []
        self.state = "STARTING"
        self.reason = "NONE"
        self.attempts = 0
        self.delay = 0
        self.max_attempts = len(rt.RETRY_DELAYS)
        self.phase = "idle"
        self.speaking = False
        self.wake_heard = False
        self.follow_up = False  # M11: the wake listener is in its follow-up window
        self.starting_delay = 0
        self.finished = None  # (exit_code, reason) once the runtime has stopped
        self.history = collections.deque(maxlen=HISTORY_MAX)
        self.activity = collections.deque(maxlen=ACTIVITY_MAX)
        self.approvals = collections.deque(maxlen=APPROVALS_MAX)

    # -- listener ----------------------------------------------------------------------------------------------
    def set_listener(self, fn):
        self._listener = fn if callable(fn) else None

    def _notify(self, event, payload):
        fn = self._listener
        if fn is None:
            return
        try:
            fn(event, payload)
        except Exception:  # noqa: BLE001  a window problem never breaks the runtime thread
            pass

    def _view_locked(self):
        return compute_view(state=self.state, reason=self.reason, attempts=self.attempts, delay=self.delay,
                            max_attempts=self.max_attempts, phase=self.phase, speaking=self.speaking,
                            wake_heard=self.wake_heard, paused_by_lock=self._paused_by_lock,
                            question_open=self._request is not None and self._request.kind != interaction.COMMAND,
                            starting_delay=self.starting_delay, follow_up=self.follow_up)

    def view(self):
        with self._cond:
            return self._view_locked()

    def _push_view(self):
        self._notify("view", self.view())

    # -- runtime side (worker thread) ---------------------------------------------------------------------------
    def on_runtime_state(self, state, reason, attempts=0, delay=0, max_attempts=None):
        """Called by GuiConsoleHost for EVERY runtime state change (the runtime's single _enter())."""
        with self._cond:
            self.state, self.reason = str(state), str(reason)
            self.attempts, self.delay = int(attempts or 0), int(delay or 0)
            if max_attempts:
                self.max_attempts = int(max_attempts)
            if self.state != "LISTENING":
                self.wake_heard = self.follow_up = False
            if self.state not in ("LISTENING", "RECOVERING"):
                self._stop_pending = False  # a stop is meaningful only while listening (never a stale stop later)
            if self.state != "MUTED" and self.state not in ("LISTENING", "RECOVERING"):
                self._paused_by_lock = False
            self._add_activity_locked("state", f"{self.state}" + (f" ({reason})" if reason not in ("NONE", "") else ""))
            until, self._listen_after_stop = self._listen_after_stop, None
            resume = (until is not None and self.state == "MUTED" and self.reason == "USER_KEY"
                      and self._clock() <= until and not self._shutting)
        if resume:
            self.submit_text(WAKE_ON_COMMAND, internal=True)
        self._push_view()

    def on_show(self, text, kind):
        """GuiInterface.show(): core output -> conversation / status."""
        if self._closed_ui:
            raise RuntimeError("the window is closed")  # interaction.show() then blocks the next question (EOFError)
        item = classify_output(text, kind)
        if item is None:
            return
        role, tag, body = item
        with self._cond:
            if kind == interaction.SPOKEN:
                # say() always shows its text right before it speaks it: remember whether that speech is one of the
                # quiet Mute / Listen confirmations (robust to the speech text's own spelling, e.g. SAMMI -> Sammy)
                self._quiet_speech = tag == "quiet"
            if role == "status":
                self._add_activity_locked("status", body)
                return
            if self.phase == "working" and role == "sammi":
                self._turn_lines.append(body)
            message = self._add_message_locked(role, tag, body)
        self._notify("message", message)

    def on_wake_out(self, text):
        """The wake listener's own output (wake_options()['out'])."""
        if self._closed_ui:
            raise RuntimeError("the window is closed")
        clean = str(text).strip()
        message = None
        with self._cond:
            if clean == WAKE_LISTENING_TEXT:
                self.wake_heard = self.follow_up = False
            elif clean == WAKE_HEARD_TEXT:
                self.wake_heard, self.follow_up = True, False
            elif clean == WAKE_FOLLOW_UP_TEXT:  # M11 follow-up: listening for the next command without the wake phrase
                self.wake_heard, self.follow_up = False, True
            elif clean:
                message = self._add_message_locked("sammi", "screen", clean[7:] if clean.startswith("SAMMI: ") else clean)
        if message is not None:
            self._notify("message", message)
            return
        self._push_view()

    def on_ask(self, kind, prompt):
        """GuiInterface.ask(): BLOCKS the worker until the window answers. EOFError = no answer (shutdown)."""
        if kind not in interaction.ASK_KINDS:
            raise ValueError(f"unknown question kind: {kind!r}")
        with self._cond:
            if self._shutting or self._closed_ui:
                raise EOFError("SAMMI is closing")
            if kind == interaction.COMMAND and self._submissions:
                return self._submissions.popleft()
            local = None
            if kind != interaction.COMMAND and self._local is not None:
                local, self._local = self._local, None  # a core question always wins; the window's own card closes
            request = Request(next(self._ids), kind, prompt, self._clock())
            if kind != interaction.COMMAND:
                details = "\n".join(self._turn_lines)
                request.details = details[-DETAILS_MAX_CHARS:]
            self._request = request
            card = request.card()
        if local is not None:
            self._notify("request_closed", {"id": local.id})
        self._notify("request", card)
        self._push_view()
        try:
            with self._cond:
                while request.answer is None and not self._shutting:
                    self._cond.wait(WAIT_SLICE)
                answer = request.answer
        finally:
            with self._cond:
                if self._request is request:
                    self._request = None
            self._notify("request_closed", {"id": request.id})
            self._push_view()
        if answer is None:
            raise EOFError("SAMMI is closing")
        return answer

    def begin_turn(self):
        with self._cond:
            self.phase = "working"
            self._turn_lines = []
        self._push_view()

    def end_turn(self):
        resume = False
        with self._cond:
            self.phase = "idle"
            self._turn_lines = []
            if (self._typing_pause and self._typed_since_pause and self.resume_after_typing and self.state == "MUTED"
                    and not self._submissions and self._request is None and not self._locked and not self._shutting
                    and self.finished is None):
                self._typing_pause = self._typed_since_pause = False
                self._add_activity_locked("status", "Listening again after your typed command")
                resume = True
        if resume:
            self.submit_text(WAKE_ON_COMMAND, internal=True)
        self._push_view()

    def take_quiet_speech(self):
        """True (once) when the speech about to start is a quiet Mute / Listen confirmation."""
        with self._cond:
            quiet, self._quiet_speech = self._quiet_speech, False
            return quiet

    def set_speaking(self, on):
        with self._cond:
            self.speaking = bool(on)
        self._push_view()

    def stop_requested(self):
        """The wake listener's and the retry wait's stop check (polled ~50x per second). One-shot for Umer's stops;
        always True while SAMMI is closing."""
        with self._cond:
            if self._shutting:
                return True
            if self._stop_pending:
                self._stop_pending = False
                return True
            return False

    def on_runtime_finished(self, exit_code, reason):
        with self._cond:
            self.finished = (exit_code, reason)
            self._request = None
            if self.state not in ENDED_STATES:
                self.state = "STOPPED"  # the runtime always ends STOPPED (sammi_runtime._shutdown)
            self.phase, self.speaking = "idle", False
        self._notify("finished", {"exit_code": exit_code, "reason": reason})
        self._push_view()

    # -- window side (GUI thread) -------------------------------------------------------------------------------
    def submit_text(self, text, *, internal=False):
        """Umer typed a command (or a quick action sent one). Returns (accepted, note)."""
        raw = "" if text is None else str(text)
        clean = raw.strip()
        if not clean:
            return False, ""
        if clean.lower() in MIC_COMMANDS:  # D11-5: /mic stays terminal-only; nothing is recorded here
            with self._cond:
                notice = self._add_message_locked("sammi", "screen", MSG_MIC_TERMINAL_ONLY)
            self._notify("message", notice)
            return False, "mic"
        with self._cond:
            if self._shutting or self.finished is not None:
                return False, "closing"
            request = self._request
            if request is not None and request.kind != interaction.COMMAND:
                return False, "question_open"  # a typed command can never answer an approval card
            if request is None and len(self._submissions) >= MAX_PENDING_COMMANDS:
                return False, "busy"
            message = None if internal else self._add_message_locked("you", "typed", clean)
            if request is not None:
                request.answer = raw
                self._cond.notify_all()
            else:
                self._submissions.append(raw)
                if not internal and self.state in ("LISTENING", "RECOVERING"):
                    self._stop_pending = True  # D11-7 (M10 behaviour): typing pauses listening until Listen
                    self._typing_pause = True  # HANDOFF 49: ... or until the typed command is done (end_turn)
                if not internal:
                    self._typed_since_pause = True
                    if clean.split(" ", 1)[0].lower() == "/wake":
                        self._typing_pause = False  # Umer controls listening himself
        if message is not None:
            self._notify("message", message)
        return True, ""

    def request_mute(self):
        """The Mute button (either of the two) / tray Mute: stop listening (the runtime goes MUTED)."""
        with self._cond:
            self._typing_pause = self._typed_since_pause = False  # an explicit Mute stays muted
            self._listen_after_stop = None
            self._submissions = collections.deque(s for s in self._submissions if s != WAKE_ON_COMMAND)
            if self.state in ("LISTENING", "RECOVERING"):
                self._stop_pending = True
                return True
        return False

    def keep_listening(self):
        """Voice mode chosen right after Chat mode: a stop that has not happened yet is withdrawn (HANDOFF 49: two quick
        clicks once left listening off until Listen was pressed). True when listening simply goes on."""
        with self._cond:
            if self.state in ("LISTENING", "RECOVERING") and not self._shutting:
                self._stop_pending = False
                # the listener may already have taken the stop: if MUTED (by a key) follows within 2 s, listen again
                self._listen_after_stop = self._clock() + 2.0
                return True
            return False

    def pause_for_typing(self):
        """Umer started typing in the command box: listening pauses (D11-7) and, unlike a Mute, comes back by itself
        after the typed command (HANDOFF 49). True when listening was running."""
        with self._cond:
            if self.state not in ("LISTENING", "RECOVERING"):
                return False
            self._stop_pending = True
            self._typing_pause = True
            self._typed_since_pause = False
            self._listen_after_stop = None
            return True

    def request_listen(self):
        """The Listen button: exactly what Umer would type in the terminal -- /wake on (typed only, never by voice)."""
        with self._cond:
            if self.state not in ("MUTED", "DISABLED"):
                return False
            self._stop_pending = False
            self._paused_by_lock = False
            if WAKE_ON_COMMAND in self._submissions:
                return True
        accepted, _note = self.submit_text(WAKE_ON_COMMAND, internal=True)
        return accepted

    def mark_shown(self, request_id):
        """The window displayed the card for this question; its buttons unlock UNLOCK_SECONDS later."""
        with self._cond:
            request = self._local if self._local is not None and self._local.id == request_id else self._request
            if request is None or request.id != request_id:
                return False
            if request.shown_at is None:
                request.shown_at = self._clock()
            return True

    # -- the window's own typed-YES question (not a core question; same card, same rules) -------------------------
    def open_local_confirm(self, question, on_confirm, details=""):
        """Open a typed-YES card for a change the window itself makes (Start with Windows). Returns its id (negative,
        so it can never be confused with a core question) or None while a core question is open."""
        with self._cond:
            if self._request is not None and self._request.kind != interaction.COMMAND:
                return None
            if self._local is not None:
                return None
            request = Request(-next(self._local_ids), interaction.TYPED_YES, f"SAMMI: {question}", self._clock())
            request.details = details
            request.on_confirm = on_confirm
            self._local = request
            card = request.card()
            card["local"] = True
        self._notify("request", card)
        return request.id

    def _local_answerable_locked(self, request_id):
        request = self._local
        if request is None or request.id != request_id:
            return None
        if request.shown_at is None or self._clock() - request.shown_at < UNLOCK_SECONDS:
            return None
        return request

    def _close_local(self, request, decision):
        with self._cond:
            if self._local is request:
                self._local = None
            self._record_decision_locked(request, decision)
        self._notify("request_closed", {"id": request.id})

    def _answerable_locked(self, request_id, kinds):
        request = self._request
        if request is None or request.id != request_id or request.kind not in kinds or request.answer is not None:
            return None
        if request.shown_at is None or self._clock() - request.shown_at < UNLOCK_SECONDS:
            return None  # not shown yet, or too early: nothing is approved before it could be read
        return request

    def answer_choice(self, request_id, choice):
        """A button on an approval card (YES_NO / PERMISSION only). Returns True when it answered the question."""
        with self._cond:
            request = self._answerable_locked(request_id, BUTTON_KINDS)
            if request is None:
                return False
            allowed = {"yes", "no", "cancel"} | ({"trust"} if request.can_trust else set())
            if choice not in allowed:
                return False
            if request.kind == interaction.PERMISSION:
                answer = {"yes": "yes", "no": "no", "cancel": "cancel", "trust": "/trust"}[choice]
            else:  # YES_NO: anything that is not yes is no
                answer = "yes" if choice == "yes" else "no"
            request.answer = answer
            self._record_decision_locked(request, {"yes": "Allowed", "no": "Denied", "cancel": "Cancelled",
                                                   "trust": "Always allowed (this app)"}[choice])
            self._cond.notify_all()
            return True

    def answer_typed(self, request_id, text):
        """The typed confirmation card (TYPED_YES / TYPED_YES_NO_CANCEL): only exactly 'YES' confirms."""
        with self._cond:
            local = self._local_answerable_locked(request_id)
        if local is not None:
            if text != EXACT_YES:
                return False
            self._close_local(local, "Confirmed with typed YES")
            try:
                local.on_confirm()
            except Exception:  # noqa: BLE001  the change failed; the window shows the result it reads back
                pass
            return True
        with self._cond:
            request = self._answerable_locked(request_id, TYPED_KINDS)
            if request is None or text != EXACT_YES:
                return False
            request.answer = EXACT_YES
            self._record_decision_locked(request, "Confirmed with typed YES")
            self._cond.notify_all()
            return True

    def cancel_request(self, request_id):
        """Cancel button, Escape or closing the card: always allowed (it never approves anything)."""
        with self._cond:
            local = self._local if self._local is not None and self._local.id == request_id else None
        if local is not None:
            self._close_local(local, "Cancelled")
            return True
        with self._cond:
            request = self._request
            if request is None or request.id != request_id or request.kind == interaction.COMMAND:
                return False
            if request.answer is not None:
                return False
            request.answer = "no" if request.kind == interaction.YES_NO else "cancel"
            self._record_decision_locked(request, "Cancelled")
            self._cond.notify_all()
            return True

    def cancel_open_question(self):
        """The window is hidden or quitting while a card is open: cancel it (closing means CANCEL)."""
        with self._cond:
            local_id = self._local.id if self._local is not None else None
            request = self._request
            request_id = request.id if request is not None and request.kind != interaction.COMMAND else None
        cancelled = False
        if local_id is not None:
            cancelled = self.cancel_request(local_id) or cancelled
        if request_id is not None:
            cancelled = self.cancel_request(request_id) or cancelled
        return cancelled

    def on_session_lock(self):
        """D11-8: Windows locked the screen. Listening pauses; it resumes on unlock only if the lock paused it."""
        with self._cond:
            self._locked = True
            if self.state in ("LISTENING", "RECOVERING"):
                self._paused_by_lock = True
                self._stop_pending = True
                self._add_activity_locked("status", "Screen locked: listening paused")
        self._push_view()

    def on_session_unlock(self):
        resume = False
        with self._cond:
            self._locked = False
            if self._paused_by_lock:
                self._paused_by_lock = False
                if self.state == "MUTED":
                    resume = True
                elif self.state in ("LISTENING", "RECOVERING"):
                    self._stop_pending = False  # the pause had not happened yet: simply keep listening
        if resume:
            with self._cond:
                self._add_activity_locked("status", "Screen unlocked: listening resumes")
            self.submit_text(WAKE_ON_COMMAND, internal=True)
        self._push_view()

    @property
    def paused_by_lock(self):
        with self._cond:
            return self._paused_by_lock

    def open_request(self):
        with self._cond:
            return self._request.card() if self._request is not None else None

    def shutdown(self):
        """Quit: the wake listener and the retry wait stop, an open question ends WITHOUT an answer (EOFError)."""
        with self._cond:
            self._shutting = True
            self._submissions.clear()
            self._cond.notify_all()

    def close_ui(self):
        """The window is gone: output fails from now on (interaction then refuses the next question)."""
        with self._cond:
            self._closed_ui = True
        self.shutdown()

    def set_starting_delay(self, seconds):
        with self._cond:
            self.starting_delay = max(0, int(seconds))
        self._push_view()

    # -- memory-only records ------------------------------------------------------------------------------------
    def _add_message_locked(self, role, tag, text):
        message = {"role": role, "tag": tag, "text": text, "time": time.strftime("%H:%M")}
        self.history.append(message)
        return message

    def _add_activity_locked(self, kind, text):
        entry = {"kind": kind, "text": text, "time": time.strftime("%H:%M:%S")}
        self.activity.append(entry)
        self._notify("activity", entry)

    def _record_decision_locked(self, request, decision):
        entry = {"time": time.strftime("%H:%M"), "question": request.question, "decision": decision,
                 "kind": request.kind}
        self.approvals.append(entry)
        self._notify("decision", entry)


# ---------------------------------------------------------------------------------------------------- runtime glue
class GuiInterface(interaction.UserInterface):
    """interaction.UserInterface for the desktop window (D11-6). Every method is called on the runtime thread."""

    def __init__(self, bridge):
        self._bridge = bridge

    def show(self, *args, sep=" ", end="\n", flush=False, kind=interaction.SCREEN_ONLY):
        self._bridge.on_show(sep.join(str(a) for a in args) + end, kind)

    def ask(self, kind, prompt):
        return self._bridge.on_ask(kind, prompt)

    def wake_options(self):
        return {"out": self._bridge.on_wake_out, "keypressed": self._bridge.stop_requested}


class GuiConsoleHost:
    """Takes the place of the M10 console window (sammi_runtime.ConsoleHost has the same four methods). The runtime
    calls set_title() from its single state-change point, so every state change reaches the window."""

    def __init__(self, bridge):
        self._bridge = bridge
        self.runtime = None
        self.on_end = None

    def set_title(self, text):
        runtime = self.runtime
        if runtime is None:
            return False
        delays = getattr(runtime, "_delays", rt.RETRY_DELAYS)
        attempts = getattr(runtime, "_attempts", 0)
        delay = delays[attempts - 1] if runtime.state is rt.State.RECOVERING and 0 < attempts <= len(delays) else 0
        self._bridge.on_runtime_state(runtime.state.value, runtime.reason, attempts, delay, len(delays))
        return True

    def restore_title(self):
        return None

    def install(self, on_end):
        self.on_end = on_end
        return True

    def uninstall(self):
        self.on_end = None

    def session_ending(self, event_name):
        """Windows is logging off / shutting down: the runtime's own handler logs it and releases the lock first."""
        handler = self.on_end
        if handler is not None and event_name in ("CLOSE", "LOGOFF", "SHUTDOWN"):
            try:
                handler(event_name)
            except Exception:  # noqa: BLE001
                pass


class SessionProxy:
    """Wraps the ONE SammiSession: forwards everything unchanged and tells the bridge when a command is handled."""

    def __init__(self, session, bridge):
        object.__setattr__(self, "_session", session)
        object.__setattr__(self, "_bridge", bridge)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_session"), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_session"), name, value)

    def next_turn(self):
        return object.__getattribute__(self, "_session").next_turn()

    def handle_turn(self, text, source):
        bridge = object.__getattribute__(self, "_bridge")
        bridge.begin_turn()
        try:
            return object.__getattribute__(self, "_session").handle_turn(text, source)
        finally:
            bridge.end_turn()

    def close(self):
        return object.__getattribute__(self, "_session").close()


class RuntimeHost:
    """Starts the unchanged SammiRuntime on a worker thread with the GUI as its interface, and stops it."""

    def __init__(self, bridge, *, runtime_factory=None, session_factory=None, core=None):
        self.bridge = bridge
        self.console = GuiConsoleHost(bridge)
        self.runtime = None
        self.thread = None
        self._runtime_factory = runtime_factory or rt.SammiRuntime
        self._session_factory = session_factory
        self._core = core

    def _core_module(self):
        if self._core is None:
            import sammi_core
            self._core = sammi_core
        return self._core

    def _speaker(self, spoken, urdu):
        """The documented speaker hook (D6): the default Edge TTS speaker, plus 'SAMMI is speaking' for the orb.
        The three Mute / Listen confirmations (QUIET_CONTROL_TEXTS) are not spoken in the window."""
        if self.bridge.take_quiet_speech():
            return
        core = self._core_module()
        self.bridge.set_speaking(True)
        try:
            core._speak(spoken, urdu)
        finally:
            self.bridge.set_speaking(False)

    def _make_session(self):
        factory = self._session_factory or self._core_module().SammiSession
        return SessionProxy(factory(), self.bridge)

    def start(self):
        if self.thread is not None:
            return False
        self.runtime = self._runtime_factory(session_factory=self._make_session, console=self.console,
                                             console_check=lambda: True)
        self.console.runtime = self.runtime
        self.thread = threading.Thread(target=self._run, name="SAMMI-runtime", daemon=True)
        self.thread.start()
        return True

    def _run(self):
        core = self._core_module()
        code, reason = rt.EXIT_FAILED, "FATAL_ERROR"
        previous = interaction.set_ui(GuiInterface(self.bridge))
        set_speaker = getattr(core, "set_speaker", None)
        if callable(set_speaker):
            set_speaker(self._speaker)
        try:
            code = self.runtime.run()
            reason = self.runtime.reason
        finally:
            if callable(set_speaker):
                set_speaker(None)
            interaction.set_ui(previous)
            self.bridge.on_runtime_finished(code, reason)

    def stop(self, timeout=10.0):
        """Ask the runtime to stop and wait up to `timeout` seconds. True = it finished (lock released)."""
        self.bridge.shutdown()
        if self.thread is None:
            return True
        self.thread.join(timeout)
        return not self.thread.is_alive()

    def session_ending(self, event_name):
        self.console.session_ending(event_name)


# ---------------------------------------------------------------------------------------------------- window prefs
class GuiPrefs:
    """The window's own two preferences (sammi_gui_settings.json next to SAMMI): reduced motion and This PC
    monitoring. Only these two booleans are ever read or written; anything else in the file is ignored. A damaged file
    never crashes SAMMI (defaults are used). Written atomically. Nothing personal is stored here."""

    DEFAULTS = {"reduced_motion": False, "monitoring": True}
    DEFAULT_PATH = Path(__file__).resolve().parent / "sammi_gui_settings.json"

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else self.DEFAULT_PATH
        self.values = dict(self.DEFAULTS)
        self.warning = ""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            self.warning = "The window settings file could not be read; the defaults are used."
            return
        if isinstance(raw, dict):
            for key in self.DEFAULTS:
                if isinstance(raw.get(key), bool):
                    self.values[key] = raw[key]

    def get(self, key):
        return self.values[key]

    def set(self, key, value):
        """Returns True when the new value was saved (the value is used for this session either way)."""
        if key not in self.DEFAULTS or not isinstance(value, bool):
            return False
        self.values[key] = value
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".sammi_gui_settings_", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self.values, f, indent=2)
                os.replace(tmp, self.path)
            except BaseException:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
        except OSError:
            return False
        return True
