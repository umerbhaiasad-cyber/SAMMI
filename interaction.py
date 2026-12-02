"""
interaction.py -- SAMMI M9 (2026-11-17): the INTERACTION LAYER between SAMMI's core and whatever shows it to Umer.

The core (sammi_core.py) never calls print() or input() and never reads the keyboard itself. It uses:
  show(text, kind=...)   put text on the screen          (never spoken; only say() in the core speaks)
  ask(kind, prompt)      get ONE typed answer of a fixed kind (raises EOFError = no answer, KeyboardInterrupt = cancel)
  wake_options()         keyword arguments for wake.listen() (output + stop check of the current interface)

Interfaces:
  TerminalUI  today's terminal, byte-for-byte: print() / input() exactly as before (the default)
  FakeUI      scripted answers + a full event record, for tests without any console
  (M10/M11 later: a background / desktop interface implements the same few methods)

Confirmation kinds (D3, unchanged meaning):
  YES_NO               ordinary yes/no ("forget all notes?")
  PERMISSION           the permission gate's question (may offer the separate local-Vosk path for SENSITIVE actions)
  TYPED_YES            exact typed YES; a voice transcript can NEVER answer it
  TYPED_YES_NO_CANCEL  typed yes / no / cancel only (draft delete); never by voice
  COMMAND              reading the next command at the "Umer:" prompt
Safety rules built in here:
  * an unknown kind is refused (ValueError) -- no "default" question exists;
  * a broken interface (an exception, a non-text answer) is NEVER turned into an answer: it becomes EOFError,
    which every caller already treats as "no answer" = cancel / keep;
  * if showing text failed (for example the preview of what would be approved), the next question is not asked
    at all (EOFError) until text can be shown again -- nothing is approved without its preview.
Speech (D6): speaking stays a core service (Edge TTS by default); sammi_core.set_speaker() can replace it.
"""

import builtins

# ---- confirmation / question kinds -------------------------------------------------------------------------------
COMMAND = "COMMAND"
YES_NO = "YES_NO"
PERMISSION = "PERMISSION"
TYPED_YES = "TYPED_YES"
TYPED_YES_NO_CANCEL = "TYPED_YES_NO_CANCEL"
ASK_KINDS = frozenset({COMMAND, YES_NO, PERMISSION, TYPED_YES, TYPED_YES_NO_CANCEL})
TYPED_ONLY_KINDS = frozenset({TYPED_YES, TYPED_YES_NO_CANCEL})  # never answerable by voice

# ---- output kinds ------------------------------------------------------------------------------------------------
SCREEN_ONLY = "SCREEN_ONLY"  # printed only (lists, previews, notices) -- never spoken
SPOKEN = "SPOKEN"  # the printed copy of a reply that the core's say() also speaks
OUTPUT_KINDS = frozenset({SCREEN_ONLY, SPOKEN})

# ---- sources of a command (where the text came from) --------------------------------------------------------------
TYPED = "TYPED"
MIC = "MIC"
WAKE = "WAKE"
VOICE_SOURCES = frozenset({MIC, WAKE})


class UserInterface:
    """The few things the core needs from any interface. Every method must be implemented by a real interface;
    the base class refuses (and the module functions below turn that refusal into "no answer", never into a yes)."""

    def show(self, *args, sep=" ", end="\n", flush=False, kind=SCREEN_ONLY):
        raise NotImplementedError

    def ask(self, kind, prompt):
        raise NotImplementedError

    def wake_options(self):
        """Keyword arguments for wake.listen(). {} = wake.py's own console defaults (keyboard stop with flush, print)."""
        return {}


class TerminalUI(UserInterface):
    """Today's terminal. print()/input() are looked up at CALL time, so stdout redirection and patched input() keep
    working exactly as before (the existing tests rely on that)."""

    def show(self, *args, sep=" ", end="\n", flush=False, kind=SCREEN_ONLY):
        builtins.print(*args, sep=sep, end=end, flush=flush)

    def ask(self, kind, prompt):
        return builtins.input(prompt)


class FakeUI(UserInterface):
    """Scripted, console-free interface for tests. `answers` are consumed in order by ask(); an item may be a string,
    CANCEL (raises KeyboardInterrupt) or NO_ANSWER (raises EOFError). When the list is empty, ask() raises EOFError.
    Every call is recorded in `events`: ("show", kind, text) / ("ask", kind, prompt) / ("answer", kind, text)."""

    CANCEL = object()
    NO_ANSWER = object()

    def __init__(self, answers=()):
        self.answers = list(answers)
        self.events = []
        self.stop = False

    def show(self, *args, sep=" ", end="\n", flush=False, kind=SCREEN_ONLY):
        self.events.append(("show", kind, sep.join(str(a) for a in args) + end))

    def ask(self, kind, prompt):
        self.events.append(("ask", kind, prompt))
        if not self.answers:
            raise EOFError
        answer = self.answers.pop(0)
        if answer is FakeUI.CANCEL:
            raise KeyboardInterrupt
        if answer is FakeUI.NO_ANSWER:
            raise EOFError
        self.events.append(("answer", kind, answer))
        return answer

    def stop_requested(self):
        return self.stop

    def wake_options(self):
        return {"out": lambda text: self.events.append(("show", SCREEN_ONLY, text)), "keypressed": self.stop_requested}

    # convenience for tests
    def screen_text(self):
        return "".join(e[2] for e in self.events if e[0] == "show")

    def questions(self, kind=None):
        return [e[2] for e in self.events if e[0] == "ask" and (kind is None or e[1] == kind)]


# ---- the current interface + safe module-level access ------------------------------------------------------------
_current = None
_output_failed = False


def set_ui(ui):
    """Install the interface (None = the terminal default). Returns the previous one."""
    global _current, _output_failed
    previous = _current
    _current = ui
    _output_failed = False
    return previous


def get_ui():
    global _current
    if _current is None:
        _current = TerminalUI()
    return _current


def show(*args, sep=" ", end="\n", flush=False, kind=SCREEN_ONLY):
    """Show text (same arguments as print()). An interface failure never crashes the core; it blocks the next
    question instead (see ask)."""
    global _output_failed
    try:
        get_ui().show(*args, sep=sep, end=end, flush=flush, kind=kind if kind in OUTPUT_KINDS else SCREEN_ONLY)
        _output_failed = False
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception:  # noqa: BLE001
        _output_failed = True


def ask(kind, prompt):
    """One answer of a fixed kind. EOFError = no answer (callers cancel/keep), KeyboardInterrupt = cancel."""
    if kind not in ASK_KINDS:
        raise ValueError(f"unknown question kind: {kind!r}")
    if _output_failed:
        raise EOFError("the text before this question could not be shown, so the question is not asked")
    try:
        answer = get_ui().ask(kind, prompt)
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as e:  # noqa: BLE001  a broken or missing interface is "no answer", never "yes"
        raise EOFError("the interface could not ask the question") from e
    if not isinstance(answer, str):
        raise EOFError("the interface returned no text answer")
    return answer


def wake_options():
    try:
        options = get_ui().wake_options()
    except Exception:  # noqa: BLE001
        return {}
    return dict(options) if isinstance(options, dict) else {}
