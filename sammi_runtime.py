"""
sammi_runtime.py -- SAMMI Milestone 10 (2026-11-21): the BACKGROUND RUNTIME and its LIFECYCLE (visible-console mode).

How to run:   python sammi_runtime.py     in a normal console window (the window itself is the visible state)
How to quit:  type  exit  at the "Umer:" prompt, press Ctrl+C, or close the window.
The accepted terminal program (python main.py) is unchanged and still works exactly as before.

What the runtime adds on top of SAMMI's core (D2 foundations; GUI, tray and Windows startup belong to M11):
  * Wake listening ("Hey SAMMI") starts by itself when the runtime starts. It is never saved and never switched on
    by voice; /wake on (typed only) is still the only way to switch it on again after a mute.
  * ONE explicit state model (State, TRANSITIONS below), shown as a "[SAMMI status]" line and in the window title.
  * Mute / sleep with the EXISTING mechanisms only: any deliberate key while listening, /wake off (typed or spoken),
    a spoken "go to sleep" / "stop listening" / "sleep". While MUTED no listener runs and the microphone is closed.
  * Microphone problems (missing, busy, lost, only silence) get a BOUNDED retry: 3 tries after 5 s, 15 s and 45 s;
    a key during the wait keeps SAMMI muted. After that, or for a problem a retry cannot fix (engine/model missing),
    the state is LISTENING DISABLED with the reason on screen. Nothing retries forever.
  * The wake listener's 30-minute session limit is RENEWED silently (logged) instead of switching listening off;
    the terminal program keeps the accepted M8 behaviour (it stops after 30 minutes).
  * Single instance: a Windows named mutex. The kernel frees it when the process ends -- also after a crash or a
    kill -- so a stale lock can never block a later start. A second runtime refuses to start (exit code 2).
  * A small rotating diagnostics log (sammi_runtime.log next to this file, at most 256 KB x 3 files) with lifecycle
    events ONLY: fixed event names, state names, reason codes, numbers and exception TYPE names. Never audio,
    transcripts, commands, replies, paths, settings or keys -- every field is checked against a fixed vocabulary.
  * Deterministic shutdown (exit, Ctrl+C, repeated errors, failed start): listening off -> session closed (process
    handles released) -> console handler removed -> window title restored -> lock released -> STOPPED.
    Closing the window / logoff / shutdown: Windows ends the process a few seconds later; the handler logs it and
    releases the lock first; the OS closes the microphone stream and every handle.

The runtime drives the ONE SammiSession through its public methods only (next_turn / handle_turn / close). It has no
command handling of its own, so every accepted M1-M9 rule is unchanged: permissions and audit write-ahead order,
typed YES never by voice, the wake phrase is never an approval, SCREEN_ONLY text is never spoken, a broken
interface is never a yes, voice stays on this laptop (no cloud fallback), no audio on disk or in logs.
"""

import ctypes
import enum
import logging
import logging.handlers
import os
import re
import sys
import threading
import time
from pathlib import Path

import interaction
import sammi_core
import wake

# ---------------------------------------------------------------------------------------------------- settings
APP_DIR = Path(__file__).resolve().parent
LOG_PATH = APP_DIR / "sammi_runtime.log"
LOG_MAX_BYTES = 256 * 1024
LOG_BACKUPS = 2
MUTEX_NAME = "Local\\SAMMI.Runtime.SingleInstance.v1"
RETRY_DELAYS = (5, 15, 45)  # seconds; bounded: after the last one listening is DISABLED
MAX_TURN_ERRORS = 3  # this many unexpected errors in a row stop the runtime (no runaway loop)
WAIT_POLL_SECONDS = 0.1  # key check while waiting for a retry (10 checks per second, no busy loop)

EXIT_OK, EXIT_FAILED, EXIT_ALREADY_RUNNING, EXIT_NO_CONSOLE = 0, 1, 2, 3


# ---------------------------------------------------------------------------------------------------- state model
class State(enum.Enum):
    STARTING = "STARTING"  # console check, single-instance lock
    INITIALIZING = "INITIALIZING"  # SammiSession setup (memory, settings, permissions, action log, brain)
    READY = "READY"  # the session is ready; listening is about to start
    LISTENING = "LISTENING"  # wake listening on (the microphone is open only inside the wake listener)
    MUTED = "MUTED"  # Umer stopped listening (key, /wake off, sleep phrase); no listener, microphone closed
    RECOVERING = "RECOVERING"  # a microphone problem; waiting for a bounded retry
    DISABLED = "DISABLED"  # listening is off because of a problem; /wake on tries again
    FAILED = "FAILED"  # start failed or the runtime hit repeated unexpected errors
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"


S = State
TRANSITIONS = {
    S.STARTING: frozenset({S.INITIALIZING, S.FAILED, S.STOPPING}),
    S.INITIALIZING: frozenset({S.READY, S.FAILED, S.STOPPING}),
    S.READY: frozenset({S.LISTENING, S.FAILED, S.STOPPING}),
    S.LISTENING: frozenset({S.MUTED, S.RECOVERING, S.DISABLED, S.FAILED, S.STOPPING}),
    S.MUTED: frozenset({S.LISTENING, S.FAILED, S.STOPPING}),
    S.RECOVERING: frozenset({S.LISTENING, S.MUTED, S.FAILED, S.STOPPING}),
    S.DISABLED: frozenset({S.LISTENING, S.MUTED, S.FAILED, S.STOPPING}),
    S.FAILED: frozenset({S.STOPPING}),
    S.STOPPING: frozenset({S.STOPPED}),
    S.STOPPED: frozenset(),
}
QUIET_STATES = frozenset({S.STARTING, S.READY})  # logged, but no status line (they last a moment)

TITLES = {
    S.STARTING: "SAMMI - starting", S.INITIALIZING: "SAMMI - starting", S.READY: "SAMMI - starting",
    S.LISTENING: "SAMMI - LISTENING", S.MUTED: "SAMMI - MUTED (not listening)",
    S.RECOVERING: "SAMMI - microphone problem, retrying", S.DISABLED: "SAMMI - LISTENING DISABLED",
    S.FAILED: "SAMMI - FAILED", S.STOPPING: "SAMMI - stopping", S.STOPPED: "SAMMI - stopped",
}


class RuntimeStateError(Exception):
    """A transition the state model does not allow (a programming error, never a user situation)."""


# Why listening stopped / why the runtime failed: fixed codes (status line + log). Never audio or a transcript.
REASON_TEXT = {
    "STARTUP": "SAMMI just started",
    "USER_KEY": "you pressed a key",
    "USER_CTRL_C": "you pressed Ctrl+C",
    "USER_COMMAND": "you asked me to stop listening",
    "USER_EXIT": "you asked me to quit",
    "MIC_UNAVAILABLE": "the microphone could not be opened (missing, busy or blocked in Windows privacy settings)",
    "MIC_LOST": "the microphone stopped sending sound",
    "MIC_SILENT": "the microphone sends only silence (muted, or blocked in Windows privacy settings)",
    "UNEXPECTED": "the listener hit an unexpected problem",
    "ENGINE_UNAVAILABLE": "the local wake-word engine is not installed",
    "MODEL_MISSING": "the local wake-word model is missing",
    "MODEL_INVALID": "the local wake-word model files do not match the expected ones",
    "ENGINE_FAILED": "the local wake-word engine could not start",
    "VOSK_UNAVAILABLE": "local speech recognition (Vosk) is not available",
    "LIVE_OFF": "the live microphone is not allowed in this program",
    "NO_CONSOLE": "there is no interactive console window",
    "NOT_WINDOWS": "this is not Windows",
    "TIMEOUT": "the listening session ended after 30 minutes",
    "UNKNOWN": "the listener stopped for an unknown reason",
    "ALREADY_RUNNING": "SAMMI is already running in another window",
    "LOCK_FAILED": "SAMMI could not check whether it is already running",
    "SETUP_FAILED": "SAMMI's session could not start (see the message above)",
    "SETUP_ERROR": "SAMMI's session setup hit an unexpected error",
    "REPEATED_ERRORS": f"{MAX_TURN_ERRORS} unexpected errors in a row",
    "FATAL_ERROR": "an unexpected error stopped the runtime",
    "NONE": "",
}
RECOVERABLE = frozenset({"MIC_UNAVAILABLE", "MIC_LOST", "MIC_SILENT", "UNEXPECTED"})
_WAKE_ERRORS = {
    wake.MSG_MIC_UNAVAILABLE: "MIC_UNAVAILABLE", wake.MSG_MIC_LOST: "MIC_LOST", wake.MSG_MIC_SILENT: "MIC_SILENT",
    wake.MSG_UNEXPECTED: "UNEXPECTED", wake.MSG_ENGINE_UNAVAILABLE: "ENGINE_UNAVAILABLE",
    wake.MSG_MODEL_MISSING: "MODEL_MISSING", wake.MSG_MODEL_INVALID: "MODEL_INVALID",
    wake.MSG_ENGINE_FAILED: "ENGINE_FAILED", wake.MSG_VOSK_UNAVAILABLE: "VOSK_UNAVAILABLE",
    wake.MSG_LIVE_OFF: "LIVE_OFF", wake.MSG_NO_CONSOLE: "NO_CONSOLE", wake.MSG_NOT_WINDOWS: "NOT_WINDOWS",
}


def classify_wake_error(message):
    """wake.listen()'s fixed error text -> a reason code (unknown text -> UNKNOWN, which is never retried)."""
    return _WAKE_ERRORS.get(message, "UNKNOWN")


# ---------------------------------------------------------------------------------------------------- diagnostics
EVENTS = frozenset({"RUNTIME_START", "STATE", "WAKE_RENEWED", "LISTEN_ENDED", "TURN_ERROR", "FATAL", "LOCK_REFUSED",
                    "CONSOLE_END", "SHUTDOWN_STEP_FAILED", "RUNTIME_STOP"})
_STATE_NAMES = frozenset(s.value for s in State)
_ERROR_TYPE = re.compile(r"[A-Z][A-Za-z0-9]{0,40}(Error|Exception|Interrupt|Exit|Warning)")
_FIELD_VALUES = {
    "state": _STATE_NAMES, "previous": _STATE_NAMES, "reason": frozenset(REASON_TEXT),
    "step": frozenset({"STATE", "WAKE_OFF", "SESSION_CLOSE", "CONSOLE_HANDLER", "TITLE", "LOCK"}),
    "event": frozenset({"CLOSE", "LOGOFF", "SHUTDOWN"}),
    "kind": frozenset({wake.COMMAND, wake.NO_COMMAND, wake.FAILED, wake.STOPPED, wake.TIMEOUT, wake.ERROR}),
}
_INT_FIELDS = frozenset({"attempt", "delay", "exit_code", "pid"})


def _clean_field(key, value):
    """Only known keys with known values reach the log; anything else becomes '?' (free text never passes)."""
    if isinstance(value, State):
        value = value.value
    if key in _INT_FIELDS:
        return str(value) if isinstance(value, int) and not isinstance(value, bool) else "?"
    if key == "error_type":
        return value if isinstance(value, str) and _ERROR_TYPE.fullmatch(value) else "OtherError"
    allowed = _FIELD_VALUES.get(key)
    return value if allowed is not None and isinstance(value, str) and value in allowed else "?"


class _QuietRotatingHandler(logging.handlers.RotatingFileHandler):
    """A logging failure never prints a traceback into Umer's console; it only disables the log."""
    failed = False

    def handleError(self, record):  # noqa: N802 (logging API name)
        self.failed = True


class RuntimeLog:
    """The M10 diagnostics log: one line per lifecycle event, size-limited with rotation. `path=None` = off."""

    def __init__(self, path=LOG_PATH, max_bytes=LOG_MAX_BYTES, backups=LOG_BACKUPS):
        self.path = Path(path) if path is not None else None
        self.available = False
        self._handler = None
        self._logger = logging.Logger("sammi_runtime")  # standalone: never registered globally, never propagates
        self._logger.propagate = False
        self._logger.setLevel(logging.INFO)
        if self.path is None:
            return
        try:
            handler = _QuietRotatingHandler(self.path, maxBytes=max_bytes, backupCount=backups, encoding="utf-8",
                                            delay=True)
        except Exception:  # noqa: BLE001  an unusable folder: run without a log (never a crash)
            return
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        self._logger.addHandler(handler)
        self._handler = handler
        self.available = True

    def event(self, name, **fields):
        if name not in EVENTS:
            name = "UNKNOWN_EVENT"
        line = " ".join([name] + [f"{k}={_clean_field(k, v)}" for k, v in sorted(fields.items())])
        if self._handler is not None and not self._handler.failed:
            self._logger.info(line)
        return line

    def flush(self):
        if self._handler is not None:
            try:
                self._handler.flush()
            except Exception:  # noqa: BLE001
                pass

    def close(self):
        if self._handler is not None:
            try:
                self._handler.close()
            except Exception:  # noqa: BLE001
                pass
            self._logger.removeHandler(self._handler)
            self._handler = None


# ---------------------------------------------------------------------------------------------------- single instance
class LockError(Exception):
    """The single-instance mutex could not be created at all."""


class _WinMutexApi:
    """The two kernel32 calls the lock needs (CreateMutexW, CloseHandle). Loaded on first use only."""
    ERROR_ALREADY_EXISTS = 183

    def __init__(self):
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        self._k32 = k32

    def create(self, name):
        """(handle, already_existed). handle is None when the mutex could not be created."""
        ctypes.set_last_error(0)
        handle = self._k32.CreateMutexW(None, False, name)
        already = ctypes.get_last_error() == self.ERROR_ALREADY_EXISTS
        return (handle or None), already

    def close(self, handle):
        self._k32.CloseHandle(handle)


class InstanceLock:
    """At most one SAMMI runtime per Windows session. A named mutex is a kernel object: when the owning process ends
    for ANY reason (exit, crash, kill, logoff) Windows closes its handle and the name is free again, so there is no
    lock file that could go stale. `api` is replaced by a fake in tests."""

    def __init__(self, name=MUTEX_NAME, api=None):
        self.name = name
        self._api = api
        self._handle = None
        self._guard = threading.Lock()  # release() may run on the console-handler thread

    def held(self):
        return self._handle is not None

    def acquire(self):
        """True = this process now owns the runtime; False = another runtime is running. LockError = unusable."""
        with self._guard:
            if self._handle is not None:
                return True
            if self._api is None:
                if sys.platform != "win32":
                    raise LockError("the single-instance lock needs Windows")
                try:
                    self._api = _WinMutexApi()
                except Exception as e:  # noqa: BLE001
                    raise LockError("kernel32 is not usable") from e
            handle, already = self._api.create(self.name)
            if handle is None:
                raise LockError("the mutex could not be created")
            if already:
                self._api.close(handle)  # not ours: never keep a handle to another runtime's mutex
                return False
            self._handle = handle
            return True

    def release(self):
        """Idempotent; never raises."""
        with self._guard:
            handle, self._handle = self._handle, None
            if handle is not None:
                try:
                    self._api.close(handle)
                except Exception:  # noqa: BLE001
                    pass


# ---------------------------------------------------------------------------------------------------- console window
CTRL_EVENTS = {2: "CLOSE", 5: "LOGOFF", 6: "SHUTDOWN"}  # CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT


class _WinConsoleApi:
    """SetConsoleTitleW / GetConsoleTitleW / SetConsoleCtrlHandler. Loaded on first use only."""

    def __init__(self):
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.SetConsoleTitleW.argtypes = [wintypes.LPCWSTR]
        k32.SetConsoleTitleW.restype = wintypes.BOOL
        k32.GetConsoleTitleW.argtypes = [wintypes.LPWSTR, wintypes.DWORD]
        k32.GetConsoleTitleW.restype = wintypes.DWORD
        self.HANDLER = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        k32.SetConsoleCtrlHandler.argtypes = [self.HANDLER, wintypes.BOOL]
        k32.SetConsoleCtrlHandler.restype = wintypes.BOOL
        self._k32 = k32

    def get_title(self):
        buf = ctypes.create_unicode_buffer(1024)
        return buf.value if self._k32.GetConsoleTitleW(buf, 1024) else None

    def set_title(self, text):
        return bool(self._k32.SetConsoleTitleW(text))

    def add_handler(self, fn):
        routine = self.HANDLER(fn)
        if not self._k32.SetConsoleCtrlHandler(routine, True):
            return None
        return routine  # the caller keeps it alive (ctypes callbacks must not be garbage-collected)

    def remove_handler(self, routine):
        self._k32.SetConsoleCtrlHandler(routine, False)


class ConsoleHost:
    """The visible console window: its title shows the state, and a console control handler notices when the window
    is closed or Windows logs off / shuts down. Every call is best effort and never raises."""

    def __init__(self, api=None):
        self._api = api
        self._original_title = None
        self._routine = None

    def _get_api(self):
        if self._api is None and sys.platform == "win32":
            try:
                self._api = _WinConsoleApi()
            except Exception:  # noqa: BLE001
                self._api = None
        return self._api

    def set_title(self, text):
        api = self._get_api()
        if api is None:
            return False
        try:
            if self._original_title is None:
                self._original_title = api.get_title() or ""
            return bool(api.set_title(text))
        except Exception:  # noqa: BLE001
            return False

    def restore_title(self):
        api = self._get_api()
        if api is None or self._original_title is None:
            return
        try:
            api.set_title(self._original_title)
        except Exception:  # noqa: BLE001
            pass

    def install(self, on_end):
        """on_end(event_name) runs on Windows' handler thread for close / logoff / shutdown. Ctrl+C and Ctrl+Break are
        passed on unchanged (Python turns Ctrl+C into KeyboardInterrupt, which the runtime handles)."""
        api = self._get_api()
        if api is None or self._routine is not None:
            return False

        def handler(code):
            name = CTRL_EVENTS.get(int(code))
            if name is not None:
                try:
                    on_end(name)
                except BaseException:  # noqa: BLE001  never let an error escape into Windows' handler thread
                    pass
            return False  # let the next handler / the default action run

        try:
            self._routine = api.add_handler(handler)
        except Exception:  # noqa: BLE001
            self._routine = None
        return self._routine is not None

    def uninstall(self):
        api, routine, self._routine = self._api, self._routine, None
        if api is not None and routine is not None:
            try:
                api.remove_handler(routine)
            except Exception:  # noqa: BLE001
                pass


def _console_is_interactive():
    """The approved M10 presentation is a visible console: both stdin and stdout must be a real console."""
    try:
        return bool(sys.stdin) and sys.stdin.isatty() and bool(sys.stdout) and sys.stdout.isatty()
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------------------------------------------- the runtime
STATUS_PREFIX = "[SAMMI status]"
MSG_ALREADY_RUNNING = "SAMMI is already running in another window. Use that window; this one will close."
MSG_LOCK_FAILED = ("SAMMI could not check whether it is already running, so the background runtime did not start. "
                   "You can still start the terminal program with: python main.py")
MSG_HELP = ("Background runtime (M10). Say 'Hey SAMMI' and then your command. Press any key to stop listening and "
            "type. Type /wake on to listen again, /wake off (or say 'go to sleep') to mute, exit to quit.")


class SammiRuntime:
    """Owns the single-instance lock, the ONE SammiSession and the state model, and shuts everything down in a fixed
    order. All Windows-specific parts and the session are injectable, so the tests need no console or microphone."""

    def __init__(self, *, session_factory=None, lock=None, log=None, console=None, wait=None, delays=RETRY_DELAYS,
                 console_check=None):
        self.state = State.STARTING
        self.reason = "NONE"
        self.history = [State.STARTING]
        self.session = None
        self.exit_code = None
        self._session_factory = session_factory or sammi_core.SammiSession
        self._lock = lock if lock is not None else InstanceLock()
        self._log = log if log is not None else RuntimeLog()
        self._console = console if console is not None else ConsoleHost()
        self._wait = wait or self._wait_for_key
        self._delays = tuple(int(d) for d in delays)
        self._console_check = console_check or _console_is_interactive
        self._attempts = 0  # retries used for the current microphone problem
        self._turn_errors = 0  # unexpected errors in a row
        self._shut = False

    # -- state ---------------------------------------------------------------------------------------------------
    def _enter(self, state, reason="NONE", **detail):
        """The ONLY place the state changes. Same state + same reason = nothing to do (no repeated status lines)."""
        if state is self.state and reason == self.reason and not detail:
            return
        if state is not self.state and state not in TRANSITIONS[self.state]:
            raise RuntimeStateError(f"{self.state.value} -> {state.value}")
        previous, self.state, self.reason = self.state, state, reason
        if state is not previous:
            self.history.append(state)
        self._log.event("STATE", state=state, previous=previous, reason=reason, **detail)
        self._console.set_title(TITLES[state])
        if state not in QUIET_STATES:
            self._show_status(state, reason, detail)

    def _show_status(self, state, reason, detail):
        why = REASON_TEXT.get(reason, "")
        if state is S.INITIALIZING:
            text = "Starting SAMMI..."
        elif state is S.LISTENING:
            text = "LISTENING for 'Hey SAMMI' on this laptop. Press any key to stop listening and type a command."
        elif state is S.MUTED:
            text = f"MUTED ({why}): not listening, the microphone is closed. Type /wake on to listen again, or exit to quit."
        elif state is S.RECOVERING:
            text = (f"MICROPHONE PROBLEM ({why}). Trying again in {detail.get('delay')} s (try {detail.get('attempt')} of "
                    f"{len(self._delays)}). Press any key to stay muted.")
        elif state is S.DISABLED:
            tried = f" (tried {len(self._delays)} times)" if detail.get("attempt") else ""
            text = f"LISTENING DISABLED: {why}{tried}. Type /wake on to try again, or exit to quit."
        elif state is S.FAILED:
            text = f"FAILED: {why}."
        elif state is S.STOPPING:
            text = "Stopping SAMMI..."
        else:
            text = "SAMMI has stopped. You can close this window."
        interaction.show(f"{STATUS_PREFIX} {text}\n", kind=interaction.SCREEN_ONLY)

    def _fail(self, reason, exit_code):
        self.exit_code = exit_code
        if self.state is S.FAILED:
            return
        try:
            self._enter(S.FAILED, reason)
        except RuntimeStateError:  # cannot happen from a running state; if it ever does, still end in FAILED
            self._log.event("STATE", state=S.FAILED, previous=self.state, reason=reason)
            self.state, self.reason = S.FAILED, reason
            self.history.append(S.FAILED)

    # -- run -----------------------------------------------------------------------------------------------------
    def run(self):
        """Start, drive the session, shut down. Returns the exit code. Never leaves the lock or the session open."""
        self._log.event("RUNTIME_START", pid=os.getpid())
        try:
            try:
                if self._start():
                    self._loop()
            except KeyboardInterrupt:
                if self.exit_code is None:
                    self.exit_code = EXIT_OK
                self.reason = "USER_CTRL_C" if self.state is not S.FAILED else self.reason
            except Exception as e:  # noqa: BLE001  never a traceback in Umer's window; the type name is logged
                self._log.event("FATAL", error_type=type(e).__name__)
                self._fail("SETUP_ERROR" if self.session is None else "FATAL_ERROR", EXIT_FAILED)
        finally:
            self._shutdown()
        return self.exit_code

    def _start(self):
        if not self._console_check():
            self._fail("NO_CONSOLE", EXIT_NO_CONSOLE)
            return False
        try:
            owned = self._lock.acquire()
        except LockError:
            interaction.show(f"SAMMI: {MSG_LOCK_FAILED}\n")
            self._fail("LOCK_FAILED", EXIT_FAILED)
            return False
        if not owned:
            self._log.event("LOCK_REFUSED")
            interaction.show(f"SAMMI: {MSG_ALREADY_RUNNING}\n")
            self._fail("ALREADY_RUNNING", EXIT_ALREADY_RUNNING)
            return False
        self._console.install(self._on_console_end)
        self._enter(S.INITIALIZING)
        interaction.show(f"SAMMI: {MSG_HELP}\n")
        self.session = self._session_factory()  # exactly once
        if not getattr(self.session, "ready", False):
            self._fail("SETUP_FAILED", EXIT_FAILED)
            return False
        self._enter(S.READY)
        self.session.wake_mode["renew"] = True  # the 30-minute listening session is renewed, not ended (see sammi_core)
        self._start_listening("STARTUP")
        return True

    def _start_listening(self, reason):
        self.session.wake_mode["on"] = True  # the session's own wake switch: next_turn() runs the ONE wake listener
        self._enter(S.LISTENING, reason)

    def _loop(self):
        session = self.session
        while True:
            if self.state is S.RECOVERING:
                self._recover()
                continue
            wake_mode = session.wake_mode
            was_on = bool(wake_mode.get("on"))
            wake_mode.pop("last", None)
            try:
                turn = session.next_turn()
            except KeyboardInterrupt:
                raise
            except Exception as e:  # noqa: BLE001
                self._after_listening(was_on)
                if self._turn_error(e):
                    return
                continue
            self._after_listening(was_on)
            if turn is sammi_core.EXIT:
                self.exit_code = EXIT_OK
                self.reason = "USER_EXIT"
                return
            if turn is None:
                self._turn_errors = 0
                continue
            was_on = bool(wake_mode.get("on"))
            try:
                session.handle_turn(*turn)
            except KeyboardInterrupt:
                raise
            except Exception as e:  # noqa: BLE001  the command is never retried; the audit log keeps any PENDING
                if self._turn_error(e):
                    return
            else:
                self._turn_errors = 0
            self._after_command(was_on)

    def _after_listening(self, was_on):
        """Reconcile the state after next_turn(): did the wake listener end, and why?"""
        if not was_on:
            return
        wake_mode = self.session.wake_mode
        kind, message = wake_mode.get("last") or (None, "")
        if wake_mode.get("on"):
            if kind is not None and kind != wake.ERROR:
                self._attempts = 0  # the microphone worked again
            if kind == wake.TIMEOUT:
                self._log.event("WAKE_RENEWED")
            return
        self._log.event("LISTEN_ENDED", kind=kind or "?")
        if kind == wake.STOPPED:
            self._enter(S.MUTED, "USER_CTRL_C" if message == wake.MSG_STOPPED_CTRL_C else "USER_KEY")
        elif kind == wake.ERROR:
            reason = classify_wake_error(message)
            if reason in RECOVERABLE and self._attempts < len(self._delays):
                self._attempts += 1
                self._enter(S.RECOVERING, reason, attempt=self._attempts, delay=self._delays[self._attempts - 1])
            else:
                self._enter(S.DISABLED, reason, **({"attempt": self._attempts} if reason in RECOVERABLE else {}))
        elif kind == wake.TIMEOUT:
            self._enter(S.DISABLED, "TIMEOUT")
        else:
            self._enter(S.DISABLED, "UNKNOWN")

    def _after_command(self, was_on):
        """Reconcile after handle_turn(): /wake on (typed) listens again; /wake off or a sleep phrase mutes."""
        on = bool(self.session.wake_mode.get("on"))
        if on and not was_on:
            self._attempts = 0
            self._enter(S.LISTENING, "NONE")
        elif was_on and not on:
            self._enter(S.MUTED, "USER_COMMAND")

    def _recover(self):
        delay = self._delays[self._attempts - 1]
        if self._wait(delay):
            self._enter(S.MUTED, "USER_KEY")  # Umer pressed a key: stay quiet, the typed prompt comes next
        else:
            self._start_listening("NONE")

    def _wait_for_key(self, seconds):
        """Wait up to `seconds`. True = Umer pressed a deliberate key (the interface's stop check, else wake.py's
        console key check, which ignores shortcuts and consumes the key so it never reaches the next prompt)."""
        keypressed = interaction.wake_options().get("keypressed")
        if not callable(keypressed):
            wake.flush_console_input()
            keypressed = wake.key_pressed
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if keypressed():
                return True
            time.sleep(WAIT_POLL_SECONDS)
        return False

    def _turn_error(self, error):
        """True when the runtime must stop (too many unexpected errors in a row)."""
        self._turn_errors += 1
        name = type(error).__name__
        self._log.event("TURN_ERROR", error_type=name, attempt=self._turn_errors)
        if self._turn_errors >= MAX_TURN_ERRORS:
            self._fail("REPEATED_ERRORS", EXIT_FAILED)
            return True
        shown = name if _ERROR_TYPE.fullmatch(name) else "error"  # the type name only, never the error text
        interaction.show(f"{STATUS_PREFIX} Something unexpected went wrong ({shown}). That command was not retried. "
                         "SAMMI is still running.\n")
        return False

    # -- shutdown ------------------------------------------------------------------------------------------------
    def _on_console_end(self, event_name):
        """Runs on Windows' console-handler thread when the window is closed or Windows logs off / shuts down.
        Windows ends the process right after; release what matters first. The session is NOT touched from this
        thread (the main thread may be inside it); the OS closes the microphone stream and every handle."""
        self._log.event("CONSOLE_END", event=event_name)
        self._lock.release()
        self._log.flush()

    def _step(self, name, fn):
        try:
            fn()
        except (Exception, KeyboardInterrupt) as e:  # noqa: BLE001  one failed step never skips the next ones
            self._log.event("SHUTDOWN_STEP_FAILED", step=name, error_type=type(e).__name__)

    def _shutdown(self):
        if self._shut:
            return
        self._shut = True
        if self.exit_code is None:
            self.exit_code = EXIT_OK
        session = self.session
        self._step("STATE", lambda: self._enter(S.STOPPING, self.reason if self.reason in REASON_TEXT else "NONE"))
        if self.state is not S.STOPPING:  # the line above failed: force the state so the end is always STOPPED
            self.state = S.STOPPING
            self.history.append(S.STOPPING)
        if session is not None:
            wake_mode = getattr(session, "wake_mode", None)  # missing after a failed setup
            if isinstance(wake_mode, dict):
                self._step("WAKE_OFF", lambda: wake_mode.__setitem__("on", False))
            self._step("SESSION_CLOSE", session.close)
        self._step("CONSOLE_HANDLER", self._console.uninstall)
        self._step("LOCK", self._lock.release)
        self._step("STATE", lambda: self._enter(S.STOPPED, self.reason))
        if self.state is not S.STOPPED:
            self.state = S.STOPPED
            self.history.append(S.STOPPED)
        self._step("TITLE", self._console.restore_title)
        self._log.event("RUNTIME_STOP", exit_code=self.exit_code)
        self._log.close()


def main():
    """`python sammi_runtime.py`: run the background runtime in this console window. Returns the exit code."""
    return SammiRuntime().run()


if __name__ == "__main__":
    sys.exit(main())
