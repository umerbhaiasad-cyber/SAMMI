"""
test_last_job.py -- 2026-12-02 Umer's "last job" list (HANDOFF section 54, approved with "start"):
  A. no follow-up without the name after a command; phantom words: no speech -> no command; junk text dropped
  B. "SAMMI <command>" (the bare name wakes; SAMMI's own "I am Sammy" never does)
  C. stop: English + Urdu stop words, the whole command (thinking + speaking), nothing more said / run after it
  D. Roman Urdu commands (urdu_commands.py)
  E. minimize through the brain tool path; "ye band kar do" closes the front app (asks every time)
  F. the Urdu ear never uses words said before the wake phrase
  G. the command cue, the window's Stop button / Esc
Run: python test_last_job.py
Safe: no microphone, no model, no network, no real window or sound. sherpa_onnx and sounddevice are BLOCKED.
"""

import array
import contextlib
import os
import sys
import types
from pathlib import Path
from unittest import mock


class _Blocker:
    BLOCKED = {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice"}

    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in self.BLOCKED:
            raise ImportError(f"blocked in tests: {name}")
        return None


sys.meta_path.insert(0, _Blocker())
HERE = Path(__file__).resolve().parent
import barge_in  # noqa: E402
import desktop_control  # noqa: E402
import interaction  # noqa: E402
import local_asr  # noqa: E402
import sammi_core  # noqa: E402
import tool_executor  # noqa: E402
import tool_registry  # noqa: E402
import urdu_commands  # noqa: E402
import urdu_ears  # noqa: E402
import wake  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def pcm(value, n=wake.CHUNK_SAMPLES):
    return array.array("h", [value] * n).tobytes()


QUIET, SPEECH, NOISE, WAKE = pcm(20), pcm(3000), pcm(900), pcm(1234)
fake_mic = types.ModuleType("mic")
fake_mic.voice_to_command = lambda t: t
fake_mic.live_audio_allowed = lambda: True
sys.modules["mic"] = fake_mic


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeDetector:
    def load(self):
        pass

    def new_stream(self):
        return object()

    def feed(self, stream, chunk):
        return chunk == WAKE


class FakeVad:
    """Hears a voice only in SPEECH chunks (NOISE is loud but no voice: a fan, a keyboard)."""

    def reset(self):
        pass

    def speech(self, chunk):
        return chunk == SPEECH


class Audio:
    def __init__(self, clock, scripts):
        self.clock, self.scripts, self.opened, self.queue = clock, [list(s) for s in scripts], 0, None

    @contextlib.contextmanager
    def factory(self, queue):
        idx = self.opened
        self.opened += 1
        self.queue, self.script = queue, (self.scripts[idx] if idx < len(self.scripts) else [])
        try:
            yield object()
        finally:
            self.queue = None
            queue.clear()

    def sleep(self, dt):
        self.clock.t += 0.1
        if self.queue is not None and self.script:
            chunk = self.script.pop(0)
            if chunk is not None:
                self.queue.push(chunk)


def run(command, text="open youtube", after_wake=None, follow_up=False, vad=True):
    clock = Clock()
    if after_wake is not None:
        scripts = [[QUIET] * 12 + [WAKE] + command + [QUIET] * 40]
    else:
        scripts = ([] if follow_up else [[QUIET] * 12 + [WAKE]]) + [command + [QUIET] * 40]
    audio = Audio(clock, scripts)
    calls = []

    def tr(p):
        calls.append(len(p))
        return text

    with mock.patch.object(wake, "turn_detector", FakeVad() if vad else None):
        out = wake.listen(FakeDetector(), stream_factory=audio.factory, keypressed=lambda: False, clock=clock,
                          sleep=audio.sleep, gate=wake.SpeechGate(clock=clock), transcribe=tr, out=lambda *_: None,
                          check_ready=lambda: None, quiet_no_command=False, follow_up=follow_up,
                          transcribe_after_wake=after_wake)
    return types.SimpleNamespace(out=out, calls=calls)


print("\n== A. follow-up, phantom words")
check("by default no follow-up after a command (the next command needs 'SAMMI' again)",
      wake.FOLLOW_UP_AFTER_COMMAND is False)
wake._follow_up["at"] = None
r = run([SPEECH] * 6)
check("a real spoken command still works (VAD hears speech)", r.out.kind == wake.COMMAND and r.out.text == "open youtube",
      r.out)
check("...and it leaves no follow-up armed", wake._follow_up["at"] is None)
r = run([NOISE] * 8, text="it was a great experience")
check("only noise after the wake phrase (loud, but no voice) -> no command, nothing transcribed",
      r.out.kind == wake.NO_COMMAND and r.calls == [], (r.out, r.calls))
r = run([NOISE] * 8, text="it was a great experience", vad=False)
check("no VAD installed (tests / switched off) -> the old behaviour is unchanged", r.out.kind == wake.COMMAND)
seen = []


def after(p, fresh_start):
    seen.append((len(p), fresh_start))
    return "stop" if len(p) == fresh_start else "it was a great experience"


r = run([NOISE] * 8, after_wake=after)
check("one breath + only noise after 'SAMMI': only the words said WITH the name count (the noise is dropped)",
      r.out.kind == wake.COMMAND and r.out.text == "stop" and seen and seen[-1][0] == seen[-1][1], (r.out, seen))
seen.clear()
r = run([SPEECH] * 6, after_wake=after)
check("one breath + real speech: the fresh recording is used as before", r.out.text == "it was a great experience"
      and seen[-1][0] > seen[-1][1], (r.out, seen))
r = run([SPEECH] * 6, text="the the the the the the")
check("a transcript that is one word repeated ('the the the') is never a command", r.out.kind == wake.NO_COMMAND)
check("junk_text: repeats and single letters only", wake.junk_text("the the the the") and wake.junk_text("t")
      and wake.junk_text("a b") and not wake.junk_text("open chrome") and not wake.junk_text("i don't know")
      and not wake.junk_text("") and not wake.junk_text("open open chrome now please"))
check("_no_speech: only a VAD that watched everything and heard nothing",
      wake._no_speech(types.SimpleNamespace(active=True, voiced_chunks=0))
      and not wake._no_speech(types.SimpleNamespace(active=True, voiced_chunks=2))
      and not wake._no_speech(types.SimpleNamespace(active=False, voiced_chunks=0)) and not wake._no_speech(None))
r = run([NOISE] * 8, text="it was a great experience", follow_up=True)
check("Tap to talk (follow-up window) + only noise -> nothing", r.out.kind != wake.COMMAND, r.out)
r = run([SPEECH] * 6, text="open chrome", follow_up=True)
check("Tap to talk + real speech -> the command", r.out.kind == wake.COMMAND and r.out.text == "open chrome", r.out)

print("\n== B. 'SAMMI <command>' (bare name)")
for t in ("sammy open chrome", "Sammy, what's the time", "ok sammy", "sammi minimize chrome", "hey sammy open chrome",
          # 2026-12-02: how the engine wrote Umer's own bare "SAMMI" (eval_run1.json)
          "sami openp chrome", "saming what's the time", "semi open youtube", "samich chook", "sem me stop"):
    check(f"wakes: {t!r}", local_asr.is_wake_phrase(t))
for t in ("i am sammy", "I'm Sammy, your assistant", "salmon", "same time", "semi final", "a semi truck", "i semi truck",
          "say me something", "s me something", "hey sam", "summer"):
    check(f"does not wake: {t!r}", not local_asr.is_wake_phrase(t))
A = local_asr.command_after_wake
check("the command after the bare name", A("sammy open chrome") == "open chrome" and A("Sammy, minimize this window.")
      == "minimize this window")
check("before the name is thrown away; the FIRST bare name counts", A("kal milte hain sammy chrome kholo") ==
      "chrome kholo" and A("sammy email sammy hello") == "email sammy hello")
check("a greeting form still wins (old behaviour)", A("sammy said hey sammy open chrome") == "open chrome")
check("clean_command drops a leading bare name", local_asr.clean_command("sammy open chrome") == "open chrome")

print("\n== C. stop")
for t in ("sammy stop", "stop", "stop stop", "stop sammy", "okay stop", "ruk jao", "rook jao", "ruko", "bas karo",
          "bus karo", "chup karo", "chup", "khamosh", "band karo", "sammy bas", "sammy chup", "please stop it",
          # 2026-12-02: Umer's own recordings as the engine wrote them
          "look job", "look j", "chip garo", "chup garo", "bascardo", "sich chook", "sem me stop", "s me stop"):
    check(f"heard as stop while SAMMI speaks: {t!r}", barge_in.stop_phrase_in(t))
for t in ("the bus stop", "i stopped by", "sammy is listening", "open chrome", "bus station", "", None,
          "please stop the music sammy said"):
    check(f"not a stop while SAMMI speaks: {t!r}", not barge_in.stop_phrase_in(t))
for t in ("stop", "SAMMI stop", "Sammy, stop!", "ruk jao", "bas karo", "chup", "chup karo", "rehne do", "cancel",
          "never mind", "khamosh", "hey sammy stop", "baskarto", "chup garo", "chuk", "semi stop"):
    check(f"a stop command: {t!r}", urdu_commands.is_stop(t))
for t in ("stop listening", "go to sleep", "open chrome", "stop the music", "close chrome", "ye band kar do"):
    check(f"not a stop command: {t!r}", not urdu_commands.is_stop(t))

barge_in._stop.clear()
with barge_in.turn(active=False):
    check("inside a command: not cancelled at first", not barge_in.cancelled())
    barge_in.request()
    with barge_in.guard(active=False):
        check("a spoken answer inside the command does NOT clear the stop (the old guard cleared it)",
              barge_in.requested() and barge_in.cancelled())
    check("...still cancelled for the rest of the command", barge_in.cancelled())
check("after the command the flag is cleared (the next command starts fresh)", not barge_in.requested()
      and not barge_in.cancelled())
with barge_in.guard(active=False):
    barge_in.request()
check("outside a command a stop never counts as 'cancelled' (only the speech stops, like before)",
      not barge_in.cancelled())
barge_in._stop.clear()

starts = []


class FakeThreadStream:
    @contextlib.contextmanager
    def __call__(self, queue):
        starts.append(1)
        yield object()


class NeverDetector:
    def new_stream(self):
        return object()

    def feed(self, stream, pcm):
        return False


with barge_in.turn(active=True, detector=NeverDetector(), stream_factory=FakeThreadStream(), asr=None):
    import time as _t
    _t.sleep(0.05)
    with barge_in.guard(active=True, detector=NeverDetector(), stream_factory=FakeThreadStream(), asr=None):
        _t.sleep(0.05)
check("one stop listener for the whole command (thinking + speaking): the answer opens no second microphone",
      len(starts) == 1, starts)

# say(): nothing more is spoken after a stop inside the command
spoken = []
with mock.patch.object(sammi_core, "voice_on", True), mock.patch.object(sammi_core, "_speaker",
                                                                         lambda text, urdu: spoken.append(text)), \
        mock.patch.object(sammi_core, "_out", lambda *a, **k: None):
    with barge_in.turn(active=False):
        sammi_core.say("first answer", types.SimpleNamespace())
        barge_in.request()
        sammi_core.say("second answer", types.SimpleNamespace())
check("after 'stop' the rest of the command is not spoken (the text is still shown)", spoken == ["first answer"],
      spoken)
barge_in._stop.clear()

# run_calls: the remaining actions never run after a stop
ran = []


class FakeRun:
    def __init__(self, *a):
        pass

    def open_app(self, args):
        ran.append(args["name"])
        if args["name"] == "chrome":
            barge_in.request()
        return f"Opening {args['name']}."


with mock.patch.object(tool_executor, "_Run", FakeRun), barge_in.turn(active=False):
    calls = [tool_registry.ToolCall("open_app", {"name": "chrome"}), tool_registry.ToolCall("open_app", {"name": "vlc"})]
    reply = tool_executor.run_calls(sammi_core, object(), calls, True, "open chrome and vlc")
check("'stop' after the first action: the second action never runs", ran == ["chrome"], ran)
barge_in._stop.clear()

# handle_turn: a stop word does nothing and says nothing
inner = []
fake_self = types.SimpleNamespace(_handle_turn=lambda text, source: inner.append(text))
outs = []
with mock.patch.object(sammi_core, "_out", lambda *a, **k: outs.append(a[0] if a else "")):
    for word in ("stop", "ruk jao", "SAMMI chup karo"):
        sammi_core.SammiSession.handle_turn(fake_self, word, interaction.WAKE)
    sammi_core.SammiSession.handle_turn(fake_self, "stop", interaction.TYPED)
check("a spoken stop word: nothing runs, nothing goes to Gemini, nothing is spoken", inner == ["stop"], inner)
check("...only '(stopped)' is shown", any("(stopped)" in o for o in outs), outs)
inner.clear()
with mock.patch.object(sammi_core, "_out", lambda *a, **k: None):
    sammi_core.SammiSession.handle_turn(fake_self, "vs code ki window ko minimize kar do", interaction.WAKE)
    sammi_core.SammiSession.handle_turn(fake_self, "what is the capital of pakistan", interaction.WAKE)
check("a Roman Urdu command reaches the router as the English command; other sentences unchanged",
      inner == ["minimize vs code", "what is the capital of pakistan"], inner)

# _try_brain: a stop while Gemini was thinking -> nothing is said or run
said, executed = [], []
fake_brain = types.SimpleNamespace(thinking_warning="")
reply = types.SimpleNamespace(text="Here is a long answer", calls=[])
fake_sess = types.SimpleNamespace(brain=fake_brain)


def fake_reply(brain, text, ask=None):
    barge_in.request()  # Umer said "stop" while SAMMI was thinking
    return reply


with mock.patch.object(sammi_core, "brain_router", lambda b: (lambda t, spoken=False: reply)), \
        mock.patch.object(sammi_core, "reply_with_notice", fake_reply), \
        mock.patch.object(sammi_core, "say", lambda m, b: said.append(m)), \
        mock.patch.object(sammi_core, "_out", lambda *a, **k: None), barge_in.turn(active=False):
    handled = sammi_core.SammiSession._try_brain(fake_sess, "tell me a long story", True)
check("'stop' while SAMMI was thinking: the answer is not spoken", handled is True and said == [], said)
barge_in._stop.clear()

print("\n== D. Roman Urdu commands")
cases = {
    "vs code ki window ko minimize kar do": "minimize vs code", "ye window minimize kar do": "minimize this window",
    "is window ko minimize karo": "minimize this window", "chrome ko minimize kar do": "minimize chrome",
    "minimize kar do": "minimize this window", "ye band kar do": "close this window", "isko band karo":
    "close this window", "chrome band kar do": "close chrome", "vs code kholo": "open vs code", "sammy chrome kholo":
    "open chrome", "awaz kam karo": "volume down", "volume tez kar do": "volume up", "awaz band kar do": "mute",
    "screenshot lo": "take a screenshot", "chrome ko bara kar do": "maximize chrome",
}
for said_text, english in cases.items():
    got = urdu_commands.normalize(said_text)
    check(f"{said_text!r} -> {english!r}", got == english, got)
for t in ("youtube pe arijit chalao", "mera gana chalao", "aaj ka mausam kya hai", "open chrome", "/voice on",
          "pakistan ka capital kya hai", "light band kar do", "ye kya hai", ""):
    check(f"left unchanged: {t!r}", urdu_commands.normalize(t) == t)
check("the rewritten minimize commands are understood by the local window rules",
      desktop_control.parse("minimize this window") == ("minimize", desktop_control.FRONT)
      and desktop_control.parse("minimize vs code") == ("minimize", "vscode"))
check("the Urdu ear treats these as local commands (no 2 s wait)",
      urdu_ears.is_local_command("ye window minimize kar do") and urdu_ears.is_local_command("ruk jao")
      and urdu_ears.is_local_command("awaz kam karo"))

check("2026-12-02 live test: 'youtube polo' (the engine's 'youtube kholo') -> open youtube; only for known apps",
      urdu_commands.normalize("youtube polo") == "open youtube" and urdu_commands.normalize("sammy chrome holo")
      == "open chrome" and urdu_commands.normalize("vs code kolo") == "open vs code"
      and urdu_commands.normalize("marco polo") == "marco polo"
      and urdu_commands.normalize("hello prong polo") == "hello prong polo")
check("the command cue is a real WAV played through the speakers (winsound.Beep was silent on this laptop)",
      sammi_core._tone_wav(880, 70)[:4] == b"RIFF" and sammi_core._play_tone.__name__ == "_play_tone")

print("\n== E. minimize by the brain path, close the front window")
check("model app names -> the minimize target",
      [tool_executor._minimize_target(a) for a in ("vs code", "VS Code", "this window", "it", "claude", "you", "paint")]
      == ["vscode", "vscode", desktop_control.FRONT, desktop_control.FRONT, "claude", "sammi", None])
routed = []
with mock.patch.object(tool_executor.dexter, "desktop_action", lambda core, s, parsed: routed.append(parsed) or "ok"):
    run_ = tool_executor._Run(sammi_core, types.SimpleNamespace(), True, "minimize vs code")
    r1 = run_.window_control({"action": "minimize", "app": "vs code"})
    r2 = run_.window_control({"action": "minimize", "app": "this window"})
check("window_control(minimize, 'vs code') no longer says 'I cannot identify that app'",
      routed == [("minimize", "vscode"), ("minimize", desktop_control.FRONT)] and r1 == "ok", routed)


class FakeWin:
    def __init__(self, rows):
        self.rows = rows

    def app_windows(self):
        return self.rows

    def is_minimized(self, hwnd):
        return False


rows = [(1, os.getpid(), "python.exe", "SAMMI"), (2, 77, "code.exe", "main.py - Visual Studio Code"),
        (3, 78, "chrome.exe", "Google")]
check("the front window (not SAMMI) belongs to VS Code", desktop_control.front_app_key(FakeWin(rows)) == "vscode")
check("an unknown front app -> None", desktop_control.front_app_key(FakeWin([(5, 9, "paint.exe", "x")])) is None)
closed = []
with mock.patch.object(desktop_control, "front_app_key", lambda win=None: "vscode"), \
        mock.patch.object(sammi_core, "handle_app_close", lambda name, *a: closed.append(name) or "asked"):
    msg = sammi_core.handle_close_front(None, None, None, None)
check("'ye band kar do' -> the normal close of that app (which asks every time)", closed == ["vs code"]
      and msg == "asked", (closed, msg))
with mock.patch.object(desktop_control, "front_app_key", lambda win=None: None):
    check("unknown front app -> nothing closed, a clear answer",
          sammi_core.handle_close_front(None, None, None, None) == sammi_core.MSG_CLOSE_FRONT_UNKNOWN)
closed.clear()
for odd in ("sammi", "youtube"):
    with mock.patch.object(desktop_control, "front_app_key", lambda win=None, k=odd: k), \
            mock.patch.object(sammi_core, "handle_app_close", lambda name, *a: closed.append(name) or "asked"):
        check(f"front key {odd!r} (SAMMI itself / a browser tab) -> never closed",
              sammi_core.handle_close_front(None, None, None, None) == sammi_core.MSG_CLOSE_FRONT_UNKNOWN and not closed)
check("outside the real app no window is looked at (None: the sentence goes on as before)",
      sammi_core.handle_close_front(None, None, None, None) is None)

print("\n== F. Urdu ear: never the words before the wake phrase")
check("Whisper did not hear the name -> nothing (Canary's text is kept)",
      urdu_ears.command_text("kal milte hain hey smy chrome kholo", after_wake=True) == "")
check("Whisper heard the bare name -> only what follows it",
      urdu_ears.command_text("kal milte hain sammy chrome kholo", after_wake=True) == "chrome kholo")
check("without a wake part in the audio the old rule stays", urdu_ears.command_text("chrome kholo") == "chrome kholo")
check("2026-12-02 (Umer's recording): Whisper's 'prami yeh band kar do' -> the name-like first word is the name",
      urdu_ears.command_text("prami yeh band kar do", after_wake=True) == "yeh band kar do"
      and urdu_commands.normalize("yeh band kar do") == "close this window")
check("...but an ordinary first word is never taken as the name", urdu_ears.command_text("kal milte hain", after_wake=True)
      == "")
check("the English model's forms of Umer's Urdu: 'a window minimize kurtu' -> minimize this window",
      urdu_commands.normalize("a window minimize kurtu") == "minimize this window"
      and urdu_commands.normalize("chrome ko minimize gardo") == "minimize chrome")
with mock.patch.object(urdu_ears, "enabled", lambda: True):
    out = urdu_ears.second_opinion(b"\x00" * 32000, "kal milte hain", is_local=lambda t: False,
                                   listener=lambda p: ("ur", "kal milte hain"), after_wake=True)
check("second_opinion(after_wake) keeps Canary's text when Whisper heard no name", out == "kal milte hain", out)
got = {}
with mock.patch.object(wake, "second_ear", lambda a, t, after_wake=False: got.setdefault("w", after_wake) and t or t):
    wake._second_opinion(b"x", "open chrome", after_wake=True)
check("wake hands after_wake to the ear", got.get("w") is True, got)
with mock.patch.object(wake, "second_ear", lambda a, t: "old ear"):
    check("an ear without the option still works", wake._second_opinion(b"x", "t", after_wake=True) == "old ear")
flags = []
with mock.patch.object(wake, "second_ear", lambda a, t, after_wake=False: flags.append(after_wake) or t):
    run([SPEECH] * 6, after_wake=lambda p, s: "chrome kholo")
    run([SPEECH] * 6, text="open chrome")
check("a real one-breath listen tells the ear the audio starts before the wake phrase; the M8 path does not",
      flags == [True, False], flags)

print("\n== H. Gemini ear for Urdu (Umer: 'Gemini 3 sec had')")
import gemini_ears  # noqa: E402
import time as _tm  # noqa: E402
with mock.patch.dict(os.environ, {"SAMMI_GEMINI_EARS": "on"}):
    check("an answer within 3 s is used", gemini_ears.hear(b"\x01\x00" * 100, ask=lambda p: "chrome kholo") == "chrome kholo")
    t0 = _tm.monotonic()
    late = gemini_ears.hear(b"\x01\x00" * 100, ask=lambda p: _tm.sleep(1.0) or "too late", max_seconds=0.2)
    took = _tm.monotonic() - t0
    check("a late answer is thrown away and SAMMI never waits longer than the limit", late is None and took < 0.6, took)

    def boom(p):
        raise RuntimeError("503 busy")
    check("busy / offline / any error -> None (the laptop's own text is used)", gemini_ears.hear(b"\x01\x00", ask=boom) is None)
    check("NO_SPEECH / empty -> ''", gemini_ears.hear(b"\x01\x00", ask=lambda p: "NO_SPEECH") == ""
          and gemini_ears.hear(b"\x01\x00", ask=lambda p: "  ") == "")
with mock.patch.dict(os.environ, {"SAMMI_GEMINI_EARS": "off"}):
    check("SAMMI_GEMINI_EARS=off -> nothing is sent", gemini_ears.hear(b"\x01\x00", ask=lambda p: "x") is None)
check("the limit is 3 s; the request deadline is Gemini's minimum (10 s)",
      gemini_ears.MAX_SECONDS == 3.0 and gemini_ears.SERVER_DEADLINE_MS == 10000)
check("the audio goes as an in-memory WAV", gemini_ears.wav_bytes(b"\x00\x00" * 160)[:4] == b"RIFF")
check("tests never install the Gemini ear", urdu_ears.cloud_ear is None)
core_src = (HERE / "sammi_core.py").read_text(encoding="utf-8")
live_at = core_src.find("        if gmail_send.live_allowed() and urdu_ears.enabled():")
check("sammi_core installs the Gemini ear only inside the real-app block (reset to None first)",
      core_src.count("urdu_ears.cloud_ear = gemini_ears.hear") == 1
      and core_src.find("urdu_ears.cloud_ear = None") < live_at < core_src.find("urdu_ears.cloud_ear = gemini_ears.hear"))
for name in ("urdu_commands.py", "gemini_ears.py", "urdu_ears.py", "barge_in.py", "wake.py", "local_asr.py"):
    check(f"{name} has no byte-order mark (a BOM broke the mutation harness once)",
          not (HERE / name).read_bytes().startswith(b"\xef\xbb\xbf"))
asked = []
with mock.patch.object(urdu_ears, "enabled", lambda: True), \
        mock.patch.object(urdu_ears, "cloud_ear", lambda p: asked.append(1) or "Sammy, chrome kholo"):
    got1 = urdu_ears.second_opinion(b"\x00" * 32000, "crown purnam", is_local=lambda t: False,
                                    listener=lambda p: ("en", "unused"), after_wake=True)
    got2 = urdu_ears.second_opinion(b"\x00" * 32000, "open chrome", is_local=lambda t: True,
                                    listener=lambda p: ("en", "unused"), after_wake=True)
check("a command the laptop did not understand: Gemini's text, only what follows the name",
      got1 == "chrome kholo" and urdu_commands.normalize(got1) == "open chrome", got1)
check("a clear local command never leaves the laptop", got2 == "open chrome" and asked == [1], asked)
with mock.patch.object(urdu_ears, "enabled", lambda: True), mock.patch.object(urdu_ears, "cloud_ear", lambda p: None):
    got3 = urdu_ears.second_opinion(b"\x00" * 32000, "kal milte", is_local=lambda t: False,
                                    listener=lambda p: ("ur", "sammy chrome kholo"), after_wake=True)
check("no Gemini answer (late / busy) -> the laptop's Whisper as before", got3 == "chrome kholo", got3)
for t, english in (("awaaz thodi kam karo", "volume down"), ("mera screenshot lo", "take a screenshot"),
                   ("yeh windows minimize kar do", "minimize this window"), ("aawaz kam karo", "volume down")):
    check(f"Gemini's Roman Urdu {t!r} -> {english!r}", urdu_commands.normalize(t) == english, urdu_commands.normalize(t))
src = (HERE / "gemini_ears.py").read_text(encoding="utf-8")
import re as _re  # noqa: E402
check("gemini_ears.py writes no file, logs nothing, starts no process (wave.open on an in-memory buffer only)",
      not _re.search(r"(?<![.\w])open\(", src) and src.count("wave.open(") == 1 and "io.BytesIO()" in src
      and not any(w in src for w in ("logging", "subprocess", "write_text", "write_bytes")))

print("\n== G. command cue, Stop button / Esc")
beeps = []
with mock.patch.dict(os.environ, {"SAMMI_CUE": "on"}):
    ok = sammi_core.command_cue(beep=lambda hz, ms: beeps.append((hz, ms)))
import time as _time  # noqa: E402
_time.sleep(0.1)
check("a short beep when a command was heard", ok and beeps == [(sammi_core.CUE_HZ, sammi_core.CUE_MS)], beeps)
with mock.patch.dict(os.environ, {"SAMMI_CUE": "off"}):
    check("SAMMI_CUE=off -> no beep", sammi_core.command_cue(beep=lambda *a: beeps.append(a)) is False)
check("tests never make a real sound (not the real app)", sammi_core.command_cue() is False)
gui = (HERE / "sammi_gui.py").read_text(encoding="utf-8")
qml = (HERE / "gui" / "qml" / "Main.qml").read_text(encoding="utf-8")
check("the window has a Stop slot that only sets the stop flag",
      "def stopReply(self):" in gui and "barge_in.request()" in gui)
check("Main.qml: a Stop button while speaking / working, and Esc", 'text: "Stop"' in qml and 'sequence: "Esc"' in qml
      and qml.count("sammi.stopReply()") == 2)
for name in ("urdu_commands.py",):
    src = (HERE / name).read_text(encoding="utf-8")
    check(f"{name} has no network, logging, file or process code",
          not any(w in src for w in ("import socket", "import requests", "urllib", "open(", "subprocess", "logging")))

print(f"\n{passed} passed, {failed} failed")
if failed:
    print("SOME TESTS FAILED")
    sys.exit(1)
print(f"All {passed} last-job tests passed.")
