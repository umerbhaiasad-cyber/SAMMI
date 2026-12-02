"""
test_sammi_runtime.py -- M10 (2026-11-21): the background runtime and its lifecycle (sammi_runtime.py).
Proves: the explicit state model (valid and invalid transitions); start, failed start, normal and repeated shutdown,
shutdown after errors and Ctrl+C; the ONE session is created once, driven through next_turn / handle_turn and always
closed; wake listening starts by itself, stops when muted (no listener runs while muted), recovers from microphone
problems with a BOUNDED retry and otherwise ends in LISTENING DISABLED; the 30-minute session is renewed (runtime)
while the terminal program keeps its accepted behaviour; the single-instance lock (first wins, second refused,
released, no stale lock after a crash); the console window handler; diagnostics hold no text, transcript, audio or
key; and every M1-M9 safety rule still holds when the runtime drives the REAL SammiSession (wake phrase is never an
approval, sensitive voice confirmation stays local, status lines are never spoken, exit/quit still work).
Run: python test_sammi_runtime.py
Safe: brain, mic, Vosk, tools, the wake listener, the lock, the console and app windows are fakes; data and logs in
temp folders; nothing spoken aloud; no Windows API is called.
"""

import ast
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path
from unittest import mock


class _Blocker:
    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice"}:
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

STATE = {"voice": [], "vosk": [], "brain": [], "mic_calls": 0, "closed": [], "brain_fail": False}


class FakeBrain:
    def __init__(self, memory_text=""):
        if STATE["brain_fail"]:
            raise fb.BrainError("GEMINI_API_KEY is missing")
        self.thinking_warning, self.history, self.last_request = "", [], None

    def reply(self, text):
        STATE["brain"].append(text)
        return "Brain answer."

    def transcribe(self, _wav):
        raise AssertionError("cloud transcription must never be used")

    def speech_text(self, text):
        return text


def fake_listen(brain):
    STATE["mic_calls"] += 1
    return STATE["voice"].pop(0) if STATE["voice"] else ""


fb = types.ModuleType("brain")
fb.Brain, fb.BrainError = FakeBrain, type("BrainError", (Exception,), {})
fm = types.ModuleType("mic")
fm.MicError = type("MicError", (Exception,), {})
fm.listen = fake_listen
fm.allow_live_audio = lambda: None
fm.live_audio_allowed = lambda: True
fm.voice_to_command = lambda t: t
fm.set_transcriber = lambda fn: None
fv = types.ModuleType("vosk_confirmation")
fv.listen_for_confirmation = lambda: STATE["vosk"].pop(0) if STATE["vosk"] else ""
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
import sammi_runtime as rt  # noqa: E402
import voice  # noqa: E402
import wake  # noqa: E402

HERE = Path(__file__).resolve().parent
passed = failed = 0
DATA = Path(tempfile.mkdtemp(prefix="sammi_runtime_t_"))
F = voice.fix_pronunciation
S = rt.State
O = wake.Outcome


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


# ---------------------------------------------------------------------------------------------------- fakes
class FakeMutexApi:
    """A fake kernel namespace: a named mutex exists while at least one handle is open (like Windows)."""

    def __init__(self, namespace, fail=False):
        self.ns, self.fail, self.handles = namespace, fail, []

    def create(self, name):
        if self.fail:
            return None, False
        already = self.ns.get(name, 0) > 0
        self.ns[name] = self.ns.get(name, 0) + 1
        handle = object()
        self.handles.append((handle, name))
        return handle, already

    def close(self, handle):
        for i, (h, name) in enumerate(self.handles):
            if h is handle:
                self.handles.pop(i)
                self.ns[name] -= 1
                return
        raise AssertionError("a handle was closed twice or never opened")

    def process_ends(self):
        """What Windows does when the process dies (crash / kill): every handle it had is closed."""
        while self.handles:
            self.close(self.handles[0][0])


class FakeConsole:
    def __init__(self):
        self.titles, self.installed, self.uninstalled, self.restored, self.on_end = [], 0, 0, 0, None

    def set_title(self, text):
        self.titles.append(text)
        return True

    def restore_title(self):
        self.restored += 1

    def install(self, on_end):
        self.installed += 1
        self.on_end = on_end
        return True

    def uninstall(self):
        self.uninstalled += 1


class FakeSession:
    """A scripted stand-in for SammiSession. Each step runs inside next_turn(); listening steps go through the REAL
    sammi_core.run_wake_session (with wake.listen faked), so the runtime sees exactly what the core reports."""

    def __init__(self, steps=(), ready=True, close_raises=None):
        self.ready, self.steps, self.close_raises = ready, list(steps), close_raises
        self.wake_mode = {"on": False}
        self.turn_calls, self.handled, self.closed, self.listen_calls = [], [], 0, 0

    def next_turn(self):
        self.turn_calls.append(bool(self.wake_mode.get("on")))
        if not self.steps:
            return sammi_core.EXIT
        return self.steps.pop(0)(self)

    def handle_turn(self, text, source):
        self.handled.append((text, source))
        if text == "RAISE":
            raise ValueError("SECRET-DETAIL-123 should never be shown")
        if text == "CTRL_C":
            raise KeyboardInterrupt
        if text == "/wake on" and source == ix.TYPED:
            self.wake_mode["on"] = True
        if text in {"/wake off", "go to sleep"}:
            self.wake_mode["on"] = False

    def close(self):
        self.closed += 1
        lock = getattr(self, "lock_ref", None)
        self.lock_held_at_close = lock.held() if lock is not None else None
        if self.close_raises:
            raise self.close_raises


def listen(kind, message="", text=""):
    def step(sess):
        assert sess.wake_mode.get("on"), "a listening step ran while wake listening was off"
        sess.listen_calls += 1
        with mock.patch.object(wake, "listen", return_value=O(kind, text, message)):
            got = sammi_core.run_wake_session(sess.wake_mode, None)
        return None if got is None else (got, ix.WAKE)
    return step


def typed(text):
    return lambda sess: (text, ix.TYPED)


def raising(exc):
    def step(sess):
        raise exc
    return step


def make_runtime(session=None, steps=(), ready=True, waits=None, wait_answers=(), lock=None, console=None,
                 console_ok=True, factory=None, delays=rt.RETRY_DELAYS, log_dir=None):
    sess = session if session is not None else FakeSession(steps, ready=ready)
    made = []

    def default_factory():
        made.append(1)
        return sess
    waits = waits if waits is not None else []
    answers = list(wait_answers)

    def wait(seconds):
        waits.append(seconds)
        return answers.pop(0) if answers else False
    ns = {}
    lock = lock if lock is not None else rt.InstanceLock(api=FakeMutexApi(ns))
    sess.lock_ref = lock
    console = console or FakeConsole()
    log_dir = log_dir or Path(tempfile.mkdtemp(prefix="sammi_rt_log_", dir=DATA))
    log = rt.RuntimeLog(log_dir / "sammi_runtime.log")
    r = rt.SammiRuntime(session_factory=factory or default_factory, lock=lock, log=log, console=console, wait=wait,
                        delays=delays, console_check=lambda: console_ok)
    return types.SimpleNamespace(rt=r, session=sess, made=made, waits=waits, lock=lock, console=console, log_dir=log_dir)


def log_lines(h):
    p = h.log_dir / "sammi_runtime.log"
    return p.read_text(encoding="utf-8").splitlines() if p.exists() else []


def run_with_ui(h, answers=()):
    ui = ix.FakeUI(answers)
    previous = ix.set_ui(ui)
    spoken = []
    sammi_core.set_speaker(lambda t, u: spoken.append(t))
    sammi_core.voice_on = True
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = h.rt.run()
    finally:
        ix.set_ui(previous)
        sammi_core.set_speaker(None)
    h.code, h.ui, h.spoken, h.stdout, h.stderr = code, ui, spoken, out.getvalue(), err.getvalue()
    h.screen = ui.screen_text()
    h.status = [e[2] for e in ui.events if e[0] == "show" and e[2].startswith(rt.STATUS_PREFIX)]
    return h


# ---------------------------------------------------------------------------------------------------- A. state model
print("\n== A. the explicit state model")
check("every state has a transition entry; STOPPED is the only terminal state",
      set(rt.TRANSITIONS) == set(S) and [s for s in S if not rt.TRANSITIONS[s]] == [S.STOPPED])
check("STOPPING is reachable from every state except STOPPING/STOPPED (directly, or via FAILED)",
      all(S.STOPPING in rt.TRANSITIONS[s] for s in S if s not in (S.STOPPING, S.STOPPED)))
check("STOPPED is reachable only through STOPPING", [s for s in S if S.STOPPED in rt.TRANSITIONS[s]] == [S.STOPPING])
reach, todo = {S.STARTING}, [S.STARTING]
while todo:
    for nxt in rt.TRANSITIONS[todo.pop()]:
        if nxt not in reach:
            reach.add(nxt)
            todo.append(nxt)
check("every state is reachable from STARTING", reach == set(S), set(S) - reach)
check("MUTED/DISABLED never return to STARTING/INITIALIZING/READY (no second setup)",
      not ({S.STARTING, S.INITIALIZING, S.READY} & (rt.TRANSITIONS[S.MUTED] | rt.TRANSITIONS[S.DISABLED])))
h = make_runtime()
for bad in ((S.STARTING, S.LISTENING), (S.STARTING, S.STOPPED)):
    h.rt.state = bad[0]
    try:
        h.rt._enter(bad[1])
        check(f"invalid {bad[0].value} -> {bad[1].value} refused", False)
    except rt.RuntimeStateError:
        check(f"invalid {bad[0].value} -> {bad[1].value} refused (RuntimeStateError)", True)
h.rt.state, h.rt.history = S.MUTED, [S.MUTED]
for bad in (S.READY, S.INITIALIZING, S.STOPPED, S.RECOVERING, S.DISABLED):
    try:
        h.rt._enter(bad)
        check(f"invalid MUTED -> {bad.value} refused", False)
    except rt.RuntimeStateError:
        pass
check("MUTED -> READY/INITIALIZING/STOPPED/RECOVERING/DISABLED all refused; state unchanged",
      h.rt.state is S.MUTED and h.rt.history == [S.MUTED])
h.rt.state = S.STOPPED
try:
    h.rt._enter(S.LISTENING)
    check("STOPPED is final", False)
except rt.RuntimeStateError:
    check("STOPPED is final (nothing after it)", True)
ui = ix.FakeUI()
prev = ix.set_ui(ui)
h = make_runtime()
h.rt.state, h.rt.reason = S.LISTENING, "NONE"
h.rt._enter(S.MUTED, "USER_KEY")
h.rt._enter(S.MUTED, "USER_KEY")
ix.set_ui(prev)
check("the same state with the same reason is shown once (no repeated status lines)",
      sum(1 for e in ui.events if e[0] == "show" and "MUTED" in e[2]) == 1)

# ---------------------------------------------------------------------------------------------------- B. single instance
print("\n== B. single-instance lock")
ns = {}
api_a, api_b, api_c = FakeMutexApi(ns), FakeMutexApi(ns), FakeMutexApi(ns)
a, b = rt.InstanceLock(api=api_a), rt.InstanceLock(api=api_b)
check("the first instance acquires the lock", a.acquire() is True and a.held())
check("acquire() again in the same runtime is harmless (still one handle)", a.acquire() is True and len(api_a.handles) == 1)
check("a second instance is refused and keeps NO handle to the first one's mutex",
      b.acquire() is False and not b.held() and api_b.handles == [] and ns[rt.MUTEX_NAME] == 1)
a.release()
a.release()
check("release() frees the name; a second release() is harmless", ns[rt.MUTEX_NAME] == 0 and not a.held())
check("after a normal release the next instance acquires", b.acquire() is True)
api_b.process_ends()  # the owner crashes / is killed: Windows closes its handles
c = rt.InstanceLock(api=api_c)
check("after an abnormal end (crash/kill) there is NO stale lock: the next start acquires", c.acquire() is True)
c.release()
try:
    rt.InstanceLock(api=FakeMutexApi({}, fail=True)).acquire()
    check("a mutex that cannot be created raises LockError", False)
except rt.LockError:
    check("a mutex that cannot be created raises LockError (the runtime then refuses to start)", True)
with mock.patch.object(rt.sys, "platform", "linux"):
    try:
        rt.InstanceLock().acquire()
        check("non-Windows: LockError before any native call", False)
    except rt.LockError:
        check("non-Windows: LockError before any native call", True)
src = (HERE / "sammi_runtime.py").read_text(encoding="utf-8")
check("the lock is a kernel named mutex (no lock file that could go stale)",
      "CreateMutexW" in src and "Local\\\\SAMMI.Runtime.SingleInstance.v1" in src and ".lock" not in src)

# ---------------------------------------------------------------------------------------------------- C. diagnostics log
print("\n== C. diagnostics log (no text, no transcript, no audio, no key)")
ldir = Path(tempfile.mkdtemp(prefix="sammi_rt_logc_", dir=DATA))
lg = rt.RuntimeLog(ldir / "x.log")
lg.event("STATE", state=S.LISTENING, previous=S.READY, reason="STARTUP")
lg.event("STATE", state=S.MUTED, reason="close notepad and open my private file")
lg.event("TURN_ERROR", error_type="AIzaSyD-FAKE-KEY-0123456789abcdefghijk", attempt=1)
lg.event("TURN_ERROR", error_type="ValueError", attempt=True)
lg.event("LISTEN_ENDED", kind="hey sammy tell me a secret")
lg.event("free text event", reason="STARTUP")
lg.event("RUNTIME_STOP", exit_code=0, pcm=b"\x01\x02audio")
lg.close()
lines = (ldir / "x.log").read_text(encoding="utf-8").splitlines()
check("lifecycle events are written one per line with known fields", len(lines) == 7 and "STATE previous=READY reason=STARTUP state=LISTENING" in lines[0], lines[:2])
check("free text in a field never reaches the log (reason -> '?')", "reason=?" in lines[1] and "notepad" not in "".join(lines))
check("a key-like value is never logged (error_type -> OtherError)", "error_type=OtherError" in lines[2] and "AIza" not in "".join(lines))
check("booleans are not numbers ('?'); a transcript-like kind -> '?'", "attempt=?" in lines[3] and "kind=?" in lines[4] and "secret" not in "".join(lines))
check("an unknown event name is replaced (UNKNOWN_EVENT)", lines[5].split()[2] == "UNKNOWN_EVENT")
check("audio bytes never reach the log", "audio" not in "".join(lines) and "\\x01" not in "".join(lines) and "pcm=?" in lines[6])
rot = Path(tempfile.mkdtemp(prefix="sammi_rt_rot_", dir=DATA))
lg = rt.RuntimeLog(rot / "r.log", max_bytes=600, backups=2)
for i in range(200):
    lg.event("STATE", state=S.LISTENING, attempt=i)
lg.close()
files = sorted(p.name for p in rot.iterdir())
check("the log rotates and keeps at most 3 files, each bounded", files == ["r.log", "r.log.1", "r.log.2"]
      and all((rot / f).stat().st_size <= 700 for f in files), [(f, (rot / f).stat().st_size) for f in files])
err = io.StringIO()
with contextlib.redirect_stderr(err):
    bad = rt.RuntimeLog(rot)  # a FOLDER as the log path: cannot be opened
    bad.event("STATE", state=S.LISTENING)
    bad.event("STATE", state=S.MUTED)
    bad.close()
check("an unwritable log never crashes and prints nothing into the console", err.getvalue() == "", err.getvalue()[:200])
off = rt.RuntimeLog(None)
check("path=None: logging off, event() still returns the safe line", off.available is False and off.event("STATE", state=S.MUTED) == "STATE state=MUTED")

# ---------------------------------------------------------------------------------------------------- D. lifecycle
print("\n== D. start, run, shutdown")
h = run_with_ui(make_runtime(steps=[listen(wake.STOPPED, wake.MSG_STOPPED), typed("exit-not-used")]))
check("start: STARTING -> INITIALIZING -> READY -> LISTENING (wake listening started by itself)",
      h.rt.history[:4] == [S.STARTING, S.INITIALIZING, S.READY, S.LISTENING], h.rt.history)
check("the session was created exactly once; the lock was taken; the console handler installed",
      h.made == [1] and h.console.installed == 1)
check("the runtime asked for the 30-minute session to be renewed", h.session.wake_mode.get("renew") is True)
check("the first next_turn ran with wake listening ON; after the key stop the next one ran with it OFF",
      h.session.turn_calls[:2] == [True, False], h.session.turn_calls)
check("a key while listening -> MUTED (USER_KEY), shown and in the title", S.MUTED in h.rt.history
      and any("MUTED (you pressed a key)" in s for s in h.status) and "SAMMI - MUTED (not listening)" in h.console.titles)
h2 = run_with_ui(make_runtime(steps=[listen(wake.STOPPED, wake.MSG_STOPPED)]))
check("EXIT from next_turn -> STOPPING -> STOPPED, exit code 0", h2.code == rt.EXIT_OK and h2.rt.history[-2:] == [S.STOPPING, S.STOPPED])
check("shutdown: session closed once, console handler removed, title restored, lock released",
      h2.session.closed == 1 and h2.console.uninstalled == 1 and h2.console.restored == 1 and not h2.lock.held())
check("shutdown: listening switched off in the session", h2.session.wake_mode["on"] is False)
check("shutdown order: the session is closed while the lock is still held (no second runtime can start mid-close)",
      h2.session.lock_held_at_close is True)
h2.rt._shutdown()
check("a second shutdown does nothing (session not closed twice, no new state)", h2.session.closed == 1 and h2.rt.history.count(S.STOPPED) == 1)
check("nothing reached stdout/stderr directly (everything through the interface)", h2.stdout == "" and h2.stderr == "")
lines = log_lines(h2)
check("log: RUNTIME_START ... STATE ... RUNTIME_STOP exit_code=0", lines and "RUNTIME_START" in lines[0] and "RUNTIME_STOP exit_code=0" in lines[-1]
      and any("STATE" in l and "state=LISTENING" in l for l in lines), lines)
check("status lines are SCREEN_ONLY and never spoken",
      all(e[1] == ix.SCREEN_ONLY for e in h2.ui.events if e[0] == "show" and e[2].startswith(rt.STATUS_PREFIX))
      and not any("status" in x.lower() or "LISTENING" in x for x in h2.spoken), h2.spoken)

print("\n== E. failed starts")
h = run_with_ui(make_runtime(ready=False))
check("session setup failed (ready False) -> FAILED, exit 1, no listening",
      h.code == rt.EXIT_FAILED and S.FAILED in h.rt.history and S.LISTENING not in h.rt.history and h.session.turn_calls == [])
check("...the session was still closed and the lock released", h.session.closed == 1 and not h.lock.held() and h.rt.state is S.STOPPED)


def broken_factory():
    raise OSError("C:\\Users\\Umer\\secret\\path could not be read")


h = run_with_ui(make_runtime(factory=broken_factory))
check("session setup raising -> FAILED (SETUP_ERROR), exit 1, no traceback, the error text not shown",
      h.code == rt.EXIT_FAILED and h.rt.reason in ("SETUP_ERROR",) and "Traceback" not in h.stderr + h.screen
      and "secret" not in h.screen and not h.lock.held(), (h.rt.reason, h.screen[-300:]))
check("...logged as FATAL with the exception TYPE only", any("FATAL error_type=OSError" in l for l in log_lines(h)) and "secret" not in "".join(log_lines(h)))
ns = {}
holder = rt.InstanceLock(api=FakeMutexApi(ns))
holder.acquire()
h = run_with_ui(make_runtime(lock=rt.InstanceLock(api=FakeMutexApi(ns))))
check("a second runtime: refused with a clear message, exit 2, no session created, nothing listened",
      h.code == rt.EXIT_ALREADY_RUNNING and h.made == [] and "already running" in h.screen and not h.lock.held() and ns[rt.MUTEX_NAME] == 1)
check("...the first runtime's lock is untouched", holder.held())
holder.release()
h = run_with_ui(make_runtime(lock=rt.InstanceLock(api=FakeMutexApi({}, fail=True))))
check("lock unusable -> refuses to start (exit 1) and points to python main.py", h.code == rt.EXIT_FAILED and h.made == [] and "python main.py" in h.screen)
h = run_with_ui(make_runtime(console_ok=False))
check("no interactive console -> exit 3, no lock taken, no session, nothing listened",
      h.code == rt.EXIT_NO_CONSOLE and h.made == [] and h.lock.held() is False and h.console.installed == 0)

print("\n== F. Ctrl+C and unexpected errors")
h = run_with_ui(make_runtime(steps=[raising(KeyboardInterrupt())]))
check("Ctrl+C inside next_turn -> orderly stop, exit 0, session closed, lock released",
      h.code == rt.EXIT_OK and h.rt.state is S.STOPPED and h.session.closed == 1 and not h.lock.held() and h.rt.reason == "USER_CTRL_C")
h = run_with_ui(make_runtime(steps=[listen(wake.STOPPED, wake.MSG_STOPPED), typed("CTRL_C")]))
check("Ctrl+C inside handle_turn (during a command) -> orderly stop, session closed", h.rt.state is S.STOPPED and h.session.closed == 1)
h = run_with_ui(make_runtime(steps=[listen(wake.STOPPED, wake.MSG_STOPPED), typed("RAISE"), typed("hello"), typed("RAISE")]))
check("one unexpected command error: a fixed message with the type only, SAMMI keeps running",
      h.code == rt.EXIT_OK and ("hello", ix.TYPED) in h.session.handled and "ValueError" in h.screen and "SECRET-DETAIL" not in h.screen)
h = run_with_ui(make_runtime(steps=[listen(wake.STOPPED, wake.MSG_STOPPED), typed("RAISE"), typed("RAISE"), typed("RAISE"), typed("never")]))
check("3 unexpected errors in a row -> FAILED (REPEATED_ERRORS), exit 1, the rest is not run",
      h.code == rt.EXIT_FAILED and h.rt.reason == "REPEATED_ERRORS" and ("never", ix.TYPED) not in h.session.handled and h.session.closed == 1)
h = run_with_ui(make_runtime(steps=[raising(RuntimeError("x"))] * 5))
check("a next_turn that keeps raising cannot loop forever (stops after 3)", h.code == rt.EXIT_FAILED and len(h.session.turn_calls) == 3)
h = run_with_ui(make_runtime(session=FakeSession([listen(wake.STOPPED, wake.MSG_STOPPED)], close_raises=RuntimeError("close broke"))))
check("session.close() raising during shutdown: the lock is still released and the state ends STOPPED",
      not h.lock.held() and h.rt.state is S.STOPPED and h.console.uninstalled == 1
      and any("SHUTDOWN_STEP_FAILED" in l and "step=SESSION_CLOSE" in l for l in log_lines(h)))

print("\n== G. mute / sleep / listen again")
h = run_with_ui(make_runtime(steps=[listen(wake.STOPPED, wake.MSG_STOPPED), typed("hello"), typed("/wake on"),
                                    listen(wake.COMMAND, text="go to sleep"), typed("x")]))
check("MUTED: the next turn does not listen (no listener runs while muted)", h.session.turn_calls[1] is False and h.session.listen_calls == 2, h.session.turn_calls)
check("typed /wake on -> LISTENING again", h.rt.history.count(S.LISTENING) == 2)
check("a spoken sleep phrase (handled by the session) -> MUTED (USER_COMMAND)",
      h.rt.history[-3] is S.MUTED and any("state=MUTED" in l and "reason=USER_COMMAND" in l for l in log_lines(h)), log_lines(h))
check("...status says how to listen again", any("Type /wake on to listen again" in s for s in h.status))
h = run_with_ui(make_runtime(steps=[listen(wake.STOPPED, wake.MSG_STOPPED_CTRL_C)]))
check("Ctrl+C while listening -> MUTED (USER_CTRL_C), not a crash", S.MUTED in h.rt.history and any("Ctrl+C" in s for s in h.status))

print("\n== H. microphone problems: bounded recovery, then LISTENING DISABLED")
waits = []
steps = [listen(wake.ERROR, wake.MSG_MIC_LOST)] * 4
h = run_with_ui(make_runtime(steps=steps, waits=waits))
check("microphone lost -> RECOVERING with delays 5, 15, 45 s, then DISABLED (no 4th try)",
      waits == [5, 15, 45] and h.rt.history.count(S.RECOVERING) == 3 and S.DISABLED in h.rt.history and h.session.listen_calls == 4, (waits, h.rt.history))
check("...the status shows the try number and finally 'LISTENING DISABLED ... (tried 3 times)'",
      any("try 1 of 3" in s for s in h.status) and any("LISTENING DISABLED" in s and "tried 3 times" in s for s in h.status))
check("...the title shows the problem", "SAMMI - microphone problem, retrying" in h.console.titles and "SAMMI - LISTENING DISABLED" in h.console.titles)
waits = []
h = run_with_ui(make_runtime(steps=[listen(wake.ERROR, wake.MSG_MIC_UNAVAILABLE), listen(wake.NO_COMMAND, wake.MSG_NO_COMMAND),
                                    listen(wake.ERROR, wake.MSG_MIC_UNAVAILABLE), listen(wake.STOPPED, wake.MSG_STOPPED)], waits=waits))
check("microphone busy/unavailable recovers; a working session resets the tries (5 s again, not 15 s)", waits == [5, 5], waits)
waits = []
h = run_with_ui(make_runtime(steps=[listen(wake.ERROR, wake.MSG_MIC_SILENT), typed("hello")], waits=waits, wait_answers=[True]))
check("a key during the retry wait -> MUTED; listening stays off (the next turn does not listen)",
      waits == [5] and h.rt.history[-3] is S.MUTED and h.session.turn_calls[-1] is False and h.session.wake_mode["on"] is False, (h.rt.history, h.session.turn_calls))
for msg, code in ((wake.MSG_MODEL_MISSING, "MODEL_MISSING"), (wake.MSG_ENGINE_UNAVAILABLE, "ENGINE_UNAVAILABLE"),
                  (wake.MSG_VOSK_UNAVAILABLE, "VOSK_UNAVAILABLE"), (wake.MSG_NO_CONSOLE, "NO_CONSOLE"), ("some new text", "UNKNOWN")):
    waits = []
    h = run_with_ui(make_runtime(steps=[listen(wake.ERROR, msg), typed("hello")], waits=waits))
    check(f"{code}: not retried -> LISTENING DISABLED at once with the reason", waits == [] and S.DISABLED in h.rt.history
          and S.RECOVERING not in h.rt.history and any(rt.REASON_TEXT[code] in s for s in h.status))
check("classify_wake_error knows every fixed wake error text", all(rt.classify_wake_error(m) != "UNKNOWN" for m in rt._WAKE_ERRORS))
waits = []
h = run_with_ui(make_runtime(steps=[listen(wake.ERROR, wake.MSG_ENGINE_FAILED), typed("/wake on"), listen(wake.STOPPED, wake.MSG_STOPPED)], waits=waits))
check("DISABLED -> typed /wake on -> LISTENING (tries again)", h.rt.history.count(S.LISTENING) == 2 and S.DISABLED in h.rt.history)

print("\n== I. the 30-minute session")
h = run_with_ui(make_runtime(steps=[listen(wake.TIMEOUT, wake.MSG_TIMEOUT), listen(wake.TIMEOUT, wake.MSG_TIMEOUT), listen(wake.STOPPED, wake.MSG_STOPPED)]))
check("runtime: a 30-minute TIMEOUT is renewed -- still LISTENING, listening continues, nothing said",
      h.session.turn_calls[:3] == [True, True, True] and S.DISABLED not in h.rt.history and not any("30 minutes" in x for x in h.spoken), (h.session.turn_calls, h.spoken))
check("...renewals are logged (WAKE_RENEWED), no status line", sum("WAKE_RENEWED" in l for l in log_lines(h)) == 2 and not any("30 minutes" in s for s in h.status))
wm = {"on": True}
with mock.patch.object(wake, "listen", return_value=O(wake.TIMEOUT, "", wake.MSG_TIMEOUT)):
    sp = []
    p = ix.set_ui(ix.FakeUI())
    sammi_core.set_speaker(lambda t, u: sp.append(t))
    sammi_core.run_wake_session(wm, None)
    sammi_core.set_speaker(None)
    ix.set_ui(p)
check("terminal program (no 'renew'): a TIMEOUT still switches wake off and says so (accepted M8 behaviour)",
      wm["on"] is False and sp == [F(wake.MSG_TIMEOUT)] and wm["last"] == (wake.TIMEOUT, wake.MSG_TIMEOUT))
wm = {"on": True}
with mock.patch.object(wake, "listen", return_value=O(wake.COMMAND, "close notepad", "")):
    got = sammi_core.run_wake_session(wm, None)
check("the core records only the kind and the fixed message -- never the command text",
      got == "close notepad" and wm["last"] == (wake.COMMAND, "") and "close notepad" not in str(wm))

print("\n== J. console window: title and close/logoff/shutdown handler")


class FakeConsoleApi:
    def __init__(self):
        self.title, self.routines, self.removed = "Command Prompt", [], []

    def get_title(self):
        return self.title

    def set_title(self, text):
        self.title = text
        return True

    def add_handler(self, fn):
        self.routines.append(fn)
        return fn

    def remove_handler(self, routine):
        self.removed.append(routine)


capi = FakeConsoleApi()
host = rt.ConsoleHost(api=capi)
host.set_title("SAMMI - LISTENING")
host.set_title("SAMMI - MUTED (not listening)")
host.restore_title()
check("the window title shows the state and the original title comes back", capi.title == "Command Prompt")
ends = []
check("install() once; a second install() is refused", host.install(ends.append) is True and host.install(ends.append) is False)
handler = capi.routines[0]
check("Ctrl+C / Ctrl+Break are passed on to Python (handler returns False, runtime not told)", handler(0) is False and handler(1) is False and ends == [])
check("close / logoff / shutdown tell the runtime and still let Windows continue", handler(2) is False and handler(5) is False and handler(6) is False
      and ends == ["CLOSE", "LOGOFF", "SHUTDOWN"])
host2 = rt.ConsoleHost(api=FakeConsoleApi())
host2.install(lambda e: (_ for _ in ()).throw(RuntimeError("boom")))
check("an error inside the runtime's handler never escapes into Windows' thread", host2._api.routines[0](2) is False)
host.uninstall()
host.uninstall()
check("uninstall() removes the handler once", capi.removed == [handler])


class BrokenApi(FakeConsoleApi):
    def set_title(self, text):
        raise OSError("no console")

    def add_handler(self, fn):
        raise OSError("no console")


bh = rt.ConsoleHost(api=BrokenApi())
check("console API failures never raise (title/handler are best effort)", bh.set_title("x") is False and bh.install(print) is False)
h = make_runtime()
h.rt._lock.acquire()
h.rt._on_console_end("CLOSE")
h.rt._log.close()
check("window closed: the handler releases the lock and logs CONSOLE_END (before Windows ends the process)",
      not h.lock.held() and any("CONSOLE_END event=CLOSE" in l for l in log_lines(h)))

print("\n== K. waiting for a retry")
h = make_runtime()
ui = ix.FakeUI()
p = ix.set_ui(ui)
ui.stop = True
t0 = time.monotonic()
r1 = h.rt._wait_for_key(30)
ui.stop = False
r2 = h.rt._wait_for_key(0.3)
dt = time.monotonic() - t0
ix.set_ui(p)
check("a key (the interface's stop check) ends the wait at once; without a key it waits the full time",
      r1 is True and r2 is False and 0.25 <= dt < 2.0, (r1, r2, dt))
check("the wait polls at most 10 times per second (no busy loop)", rt.WAIT_POLL_SECONDS >= 0.1)

# ---------------------------------------------------------------------------------------------------- L. real session
print("\n== L. the runtime drives the REAL SammiSession (all M1-M9 rules unchanged)")
WAKE_ACTIVE = {"now": 0, "max": 0, "calls": 0, "kwargs": [], "runaway": 0}
RUNAWAY_LIMIT = 50  # extra listening calls after the script ran out = a listener loop (a bug); stop instead of hanging


def real_runtime(answers, wake_items, vosk=(), waits=None, fresh=True, extra_env=None):
    if fresh:
        for p in DATA.glob("sammi_*.json"):
            p.unlink()
    STATE.update(voice=[], vosk=list(vosk), brain=[], mic_calls=0, closed=[])
    queue = list(wake_items)
    WAKE_ACTIVE.update(now=0, max=0, calls=0, kwargs=[])
    extra = {"n": 0}

    def fake_wake(**kw):
        WAKE_ACTIVE["now"] += 1
        WAKE_ACTIVE["max"] = max(WAKE_ACTIVE["max"], WAKE_ACTIVE["now"])
        WAKE_ACTIVE["calls"] += 1
        WAKE_ACTIVE["kwargs"].append(kw)
        try:
            if queue:
                return queue.pop(0)
            extra["n"] += 1
            if extra["n"] > RUNAWAY_LIMIT:  # the runtime keeps listening although every session ended by a key
                WAKE_ACTIVE["runaway"] += 1
                raise KeyboardInterrupt
            return O(wake.STOPPED, "", wake.MSG_STOPPED)
        finally:
            WAKE_ACTIVE["now"] -= 1

    def close_windows(exe, t, w, p):
        STATE["closed"].append(list(t))
        return types.SimpleNamespace(requested=1, refused=0)
    h = make_runtime(factory=sammi_core.SammiSession, waits=waits)
    with contextlib.ExitStack() as st:
        for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                          (action_log, "sammi_action_log.json"), (drafts, "sammi_drafts.json")):
            st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
        st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
        st.enter_context(mock.patch.dict(os.environ, dict({"SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1", "SAMMI_VOICE": ""}, **(extra_env or {}))))
        st.enter_context(mock.patch("builtins.input", side_effect=AssertionError("input() used directly")))
        st.enter_context(mock.patch.object(wake, "listen", side_effect=fake_wake))
        st.enter_context(mock.patch.object(laptop_control, "volume_status", lambda: (True, "Volume is at 50%, not muted.")))
        st.enter_context(mock.patch.object(sammi_core, "_close_target", lambda n: ("Notepad", r"C:\Windows\notepad.exe", None)))
        st.enter_context(mock.patch.object(app_control, "find_app_windows", lambda exe, w, p: ([101], [])))
        st.enter_context(mock.patch.object(app_control, "close_app_windows", close_windows))
        st.enter_context(mock.patch.object(sammi_core, "_wait_until_gone", lambda targets, windows: []))
        st.enter_context(mock.patch.object(app_control, "app_close_message", lambda *a: "Closed Notepad."))
        voice._selected = ""
        run_with_ui(h, answers)
    return h


def audit(action_id=None):
    p = DATA / "sammi_action_log.json"
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    rows = raw.get("entries", raw.get("actions", [])) if isinstance(raw, dict) else raw
    return [r.get("result") for r in rows if action_id is None or r.get("action_id") == action_id]


h = real_runtime(["hello", "/wake on", "exit"], [O(wake.COMMAND, "/volume", ""), O(wake.STOPPED, "", wake.MSG_STOPPED),
                                              O(wake.COMMAND, "go to sleep", "")])
check("real session: started with listening ON by itself; a wake command ran through the normal path (audited read)",
      WAKE_ACTIVE["calls"] == 3 and audit("read_volume:current") == ["PENDING", "SUCCESS"] and F("Volume is at 50%, not muted.") in h.spoken)
check("real session: key -> MUTED; typed chat works; typed /wake on -> LISTENING; spoken 'go to sleep' -> MUTED; exit -> STOPPED",
      [s for s in h.rt.history if s in (S.LISTENING, S.MUTED)] == [S.LISTENING, S.MUTED, S.LISTENING, S.MUTED]
      and STATE["brain"] == ["hello"] and h.code == rt.EXIT_OK and h.rt.state is S.STOPPED, h.rt.history)
check("never two wake listeners at once (one microphone owner)", WAKE_ACTIVE["max"] == 1)
check("the wake listener got the interface's output and stop check (no hidden console dependency)",
      all(set(k) == {"out", "keypressed"} for k in WAKE_ACTIVE["kwargs"]))
check("the typed prompt is the unchanged 'Umer: ' COMMAND question", h.ui.questions(ix.COMMAND) and set(h.ui.questions(ix.COMMAND)) == {"Umer: "})
check("the core and the runtime never used input()/stdout directly", h.stdout == "" and h.stderr == "", (h.stdout[:200], h.stderr[:200]))
h = real_runtime(["quit"], [O(wake.STOPPED, "", wake.MSG_STOPPED)])
check("typed 'quit' still quits (exit code 0)", h.code == rt.EXIT_OK and "See you later" in h.screen)
h = real_runtime([], [O(wake.STOPPED, "", wake.MSG_STOPPED)])
check("no more input (EOF) -> SAMMI closes cleanly", h.code == rt.EXIT_OK and h.rt.state is S.STOPPED)
h = real_runtime(["no"], [O(wake.COMMAND, "close notepad", "")])
check("wake 'close notepad': its own PERMISSION question; 'no' -> not run, DENIED (the wake phrase is no approval)",
      STATE["closed"] == [] and audit("app_close:notepad") == ["DENIED"] and any("Confirm sensitive action" in q for q in h.ui.questions(ix.PERMISSION)))
h = real_runtime(["/mic"], [O(wake.COMMAND, "close notepad", "")], vosk=["yes"])
check("sensitive voice confirmation still uses the LOCAL Vosk path (exact 'yes'); no cloud transcription",
      STATE["closed"] == [[101]] and audit("app_close:notepad") == ["PENDING", "SUCCESS"])
h = real_runtime(["/mic"], [O(wake.COMMAND, "close notepad", "")], vosk=["hey sammy yes"])
check("...'hey sammy yes' is not exact -> not run", STATE["closed"] == [] and "SUCCESS" not in audit("app_close:notepad"))
h = real_runtime(["/privacy memory relevant", "/mic"], [O(wake.STOPPED, "", wake.MSG_STOPPED)])
check("under the runtime, answering a TYPED_YES question with /mic records nothing (typed YES never by voice)",
      STATE["mic_calls"] == 0 and "privacy:memory" not in str(audit()) and len(h.ui.questions(ix.TYPED_YES)) == 1)
h = real_runtime([], [O(wake.COMMAND, "/privacy memory relevant", "")])
check("a spoken /privacy after 'Hey SAMMI' is refused (voice restrictions apply to wake commands)",
      F(sammi_core.PRIVACY_VOICE_REFUSAL) in h.spoken and h.ui.questions(ix.TYPED_YES) == [])
h = real_runtime(["exit"], [O(wake.TIMEOUT, "", wake.MSG_TIMEOUT), O(wake.STOPPED, "", wake.MSG_STOPPED)])
check("real session: TIMEOUT renewed silently (listening went on), then a key -> MUTED",
      WAKE_ACTIVE["calls"] == 2 and F(wake.MSG_TIMEOUT) not in h.spoken and wake.MSG_TIMEOUT not in h.screen and S.MUTED in h.rt.history)
waits = []
h = real_runtime(["exit"], [O(wake.ERROR, "", wake.MSG_MIC_UNAVAILABLE), O(wake.STOPPED, "", wake.MSG_STOPPED)], waits=waits)
check("real session: microphone unavailable -> the fixed message, RECOVERING, retried after 5 s, listening again",
      waits == [5] and WAKE_ACTIVE["calls"] == 2 and F(wake.MSG_MIC_UNAVAILABLE) in h.spoken and h.rt.history.count(S.LISTENING) == 2)
SECRET = "AIzaFAKE-TEST-KEY-runtime-0000000000"
h = real_runtime(["no", "hello", "exit"], [O(wake.COMMAND, "close notepad", ""), O(wake.ERROR, "", wake.MSG_MIC_LOST),
                                          O(wake.COMMAND, "tell me about my private plans", ""), O(wake.STOPPED, "", wake.MSG_STOPPED)],
                 waits=[], extra_env={"GEMINI_API_KEY": SECRET})
blob = "\n".join(log_lines(h))
check("diagnostics after a real session: lifecycle events only", blob and all(l.split()[2] in rt.EVENTS for l in log_lines(h)), blob[:300])
check("...no command, transcript, reply, prompt or key in the log",
      not any(s in blob for s in ("notepad", "private plans", "hello", "Brain answer", "Volume", "Umer", SECRET, "AIza")), blob)
check("...the microphone status is there as a code (MIC_LOST, RECOVERING)", "reason=MIC_LOST" in blob and "state=RECOVERING" in blob)
check("no real-session run got stuck in a listening loop (a key stop always ends listening)", WAKE_ACTIVE["runaway"] == 0, WAKE_ACTIVE["runaway"])
STATE["brain_fail"] = True
h = real_runtime([], [])
STATE["brain_fail"] = False
check("real session setup failure (no brain): FAILED, exit 1, close() after the failed setup does not crash",
      h.code == rt.EXIT_FAILED and h.rt.state is S.STOPPED and "Traceback" not in h.stderr and not h.lock.held()
      and not any("SHUTDOWN_STEP_FAILED" in l for l in log_lines(h)), (h.code, log_lines(h)))
p = ix.set_ui(ix.FakeUI())
STATE["brain_fail"] = True
with contextlib.ExitStack() as st:
    for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                      (action_log, "sammi_action_log.json"), (drafts, "sammi_drafts.json")):
        st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
    failed_session = sammi_core.SammiSession()
    try:
        failed_session.close()
        failed_session.close()
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = e
STATE["brain_fail"] = False
ix.set_ui(p)
check("SammiSession.close() after a failed setup and twice: no exception (M10 fix)", failed_session.ready is False and ok is True, ok)

# ---------------------------------------------------------------------------------------------------- M. static rules
print("\n== M. architecture rules (static)")
tree = ast.parse(src)
calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
imports = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | \
          {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
check("the runtime calls neither print() nor input() (everything through the interaction layer)", not ({"print", "input"} & calls), calls & {"print", "input"})
check("the runtime imports no brain, cloud, audio, mic or Vosk module (no cloud fallback, no audio handling)",
      not (imports & {"brain", "google", "mic", "vosk_confirmation", "vosk", "sounddevice", "wave", "local_asr", "voice", "voice_fast", "subprocess", "winreg"}), imports)
check("the runtime has no command handling of its own (no permission or action-log calls)",
      not ({"permissions", "action_log", "tools", "file_move"} & imports))
check("the runtime registers nothing for Windows startup (that is M11)",
      not any(s in src for s in ("CurrentVersion\\\\Run", "schtasks", "Start Menu\\\\Programs\\\\Startup", "winreg")))
mtree = ast.parse((HERE / "main.py").read_text(encoding="utf-8"))
check("main.py is still the thin terminal launcher (only sammi_core.main())",
      {ast.unparse(n.func) for n in ast.walk(mtree) if isinstance(n, ast.Call)} == {"sammi_core.main"})
accepted = {"mic.py": "40A6C0144FF4CB941F6C74F7499D5F4D37B61C995BFBF53E2A09207A0A8DA2CC",
            "vosk_confirmation.py": "9FAA14F74034DC2198437D34789CC0A6BE80EE78D3A103CF00F9AA8BFF37F873",
            "interaction.py": "BD6C6C7C0AA72505451C82077AF8B120F7051475A4CCEA804266D3F6BC90B9CD",
            "main.py": "415719764E1DEEF472B6CFAD12A751B1A845367A8FB49123364B1308CDC22F43"}
for name, digest in accepted.items():
    check(f"{name} is byte-identical to the M9 acceptance hash (D4: no recorder change was needed)",
          hashlib.sha256((HERE / name).read_bytes()).hexdigest().upper() == digest)
# M11 voice fix (2026-11-25, requested by Umer): wake.py changed ONLY in the command recording (the end of "Hey SAMMI"
# no longer ends it; test_wake.py section J). The M10 runtime itself needed no recorder change (D4 still holds).
# Previous (M9/M10 accepted) hash: EF41EF16E95FC0E7E235E14D26C8BDD9AB354679A0D9A09DA1B04C58E90EEBE0.
# Changed again 2026-11-25 for the M11 smooth-conversation fix (one-breath commands + follow-up window, test_wake.py K;
# the runtime still needed no change). Voice-fix hash before it: 3008E46DF32F8A297A176E7BAA7163D5978B94D2CB45CDB68A582F21FC69DEDE.
# Changed once more 2026-11-25 for the M11 pause fix (10 s after "Hey SAMMI", never "no command"; test_wake.py L).
# Smooth-conversation hash before it: BC20C10C2150DCDA1E0673D667706587A22E6810114C63C34165986071FFC1AA.
# Changed 2026-11-26 (Umer: a spoken email was cut off): a command may last 30 s (8 s in a very loud room); test_wake.py
# section L. Pause-fix hash before it: 9CD2DD2B03B9A3D2CBDAA54E2F1FAE7E819C8B646B70E8F0DA87AE17F88B004B.
# Then (same day, smoothness) the pause after SAMMI speaks went from 1.0 s to 0.4 s. 30-second hash before it: 8D95EC70..C2A6.
# Then (same day, Umer chose smart end-of-turn) the recorder got the turn_end hooks (test_turn_end.py). 0.4 s hash: CFA80F03..61BD.
# Then 2026-11-28 (HANDOFF 49, Umer: "Hey SAMMI must be said again and again"): the 2 s wake window every 0.3 s and
# "Hey SAMMI" alone inside the follow-up window records the command next (test_wake.py). Turn-end hash: 56F62484..7DF4.
# Then 2026-12-01 (Umer: "Haan, laga ke test karo"; test_urdu_ears.py H): the optional second_ear hook for the Urdu
# second ear (the recording itself is unchanged; the runtime needed no change). HANDOFF 49 hash: 16ABEC93..8E53.
# Then 2026-12-02 (Umer's "last job" list; test_last_job.py A): no follow-up without the name, no command from noise
# (VAD), junk text, after_wake for the Urdu ear (the runtime needed no change). Before: EEC0AB62..DE8F.
check("wake.py is byte-identical to its last-job hash (2026-12-02; recorder unchanged by the runtime)",
      hashlib.sha256((HERE / "wake.py").read_bytes()).hexdigest().upper()
      == "3FB6C9207940DF99D706EA466769ED505F5F2EC622E839CF11A365EED71E7F8B")

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} SAMMI runtime tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
