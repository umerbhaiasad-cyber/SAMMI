"""
test_sammi_core.py -- M9 (2026-11-17): SAMMI's core driven through interaction.FakeUI -- no console at all.
Proves: the core never touches input()/stdout; every command family works through the interaction layer; each
question has the right kind; typed-YES can never be answered by voice; screen-only text is never spoken; sensitive
actions still need their own approval; cancellation keeps the safe audit outcome; a wake command is never an
approval; a broken or missing interface never becomes a "yes"; the speaker (D6) is replaceable.
Run: python test_sammi_core.py
Safe: brain, mic, Vosk, tools, the wake listener and app windows are fakes; data in temp folders; nothing spoken aloud.
"""

import builtins
import contextlib
import io
import json
import os
import sys
import tempfile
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

STATE = {"voice": [], "vosk": [], "wake": [], "brain": [], "mic_calls": 0, "closed": [], "close_raises": None, "wake_kwargs": []}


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
ft.match_action = lambda t: {"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"} if t.strip().lower() == "open chrome" else None
ft.run_action = lambda a: (True, "opened")
ft.extract_app_name = lambda t: None
ft.validate_installed_target = lambda *a, **k: (False, "no", None)
ft.find_installed_app = lambda q: types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None, target=None, reason="no", candidates=())
ft.open_installed_app = lambda *a, **k: (False, "no")
sys.modules.update({"brain": fb, "mic": fm, "vosk_confirmation": fv, "tools": ft})

import main  # noqa: E402
import sammi_core  # noqa: E402
import voice  # noqa: E402
import wake  # noqa: E402

passed = failed = 0
DATA = Path(tempfile.mkdtemp(prefix="sammi_core_t_"))
F = voice.fix_pronunciation


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def close_windows(exe, t, w, p):
    if STATE["close_raises"]:
        raise STATE["close_raises"]
    STATE["closed"].append(list(t))
    return types.SimpleNamespace(requested=1, refused=0)


def session(answers, voice_items=(), vosk=(), wake_items=(), ui=None, fresh=True):
    """Run the REAL main() with a FakeUI (or the given ui). input() is forbidden and stdout must stay empty."""
    if fresh:
        for p in DATA.glob("*"):
            p.unlink()
    STATE.update(voice=list(voice_items), vosk=list(vosk), wake=list(wake_items), brain=[], mic_calls=0, closed=[], wake_kwargs=[])
    ui = ui or ix.FakeUI(answers)
    spoken = []

    def fake_wake(**kw):
        STATE["wake_kwargs"].append(kw)
        return STATE["wake"].pop(0) if STATE["wake"] else wake.Outcome(wake.STOPPED, "", wake.MSG_STOPPED)

    def forbidden_input(*a, **k):
        raise AssertionError("the core used input() directly")
    out = io.StringIO()
    main.voice_on = True
    voice._selected = ""
    previous = ix.set_ui(ui)
    main.set_speaker(lambda text, urdu: spoken.append(text))
    try:
        with contextlib.ExitStack() as st:
            for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                              (action_log, "sammi_action_log.json"), (drafts, "sammi_drafts.json")):
                st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
            st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
            st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": "en", "SAMMI_FAST_VOICE": "1", "SAMMI_VOICE": ""}))
            st.enter_context(mock.patch("builtins.input", side_effect=forbidden_input))
            st.enter_context(mock.patch.object(wake, "listen", side_effect=fake_wake))
            st.enter_context(mock.patch.object(laptop_control, "volume_status", lambda: (True, "Volume is at 50%, not muted.")))
            st.enter_context(mock.patch.object(drafts, "read_mailto_progid", lambda: "ChromeHTML"))
            st.enter_context(mock.patch.object(main, "_close_target", lambda n: ("Notepad", r"C:\Windows\notepad.exe", None)))
            st.enter_context(mock.patch.object(app_control, "find_app_windows", lambda exe, w, p: ([101], [])))
            st.enter_context(mock.patch.object(app_control, "close_app_windows", close_windows))
            st.enter_context(mock.patch.object(main, "_wait_until_gone", lambda targets, windows: []))
            st.enter_context(mock.patch.object(app_control, "app_close_message", lambda *a: "Closed Notepad."))
            st.enter_context(contextlib.redirect_stdout(out))
            main.main()
    finally:
        ix.set_ui(previous)
        main.set_speaker(None)
    s = types.SimpleNamespace(ui=ui, spoken=spoken, stdout=out.getvalue(), screen=ui.screen_text() if hasattr(ui, "screen_text") else "")
    return s


def audit(action_id=None):
    p = DATA / "sammi_action_log.json"
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    rows = raw.get("entries", raw.get("actions", [])) if isinstance(raw, dict) else raw
    return [r.get("result") for r in rows if action_id is None or r.get("action_id") == action_id]


def notes():
    return [i["text"] for i in memory.MemoryStore(path=DATA / "sammi_memory.json").items]


print("\n== A. the core runs with NO console")
s = session(["hello there", "/voice list", "open chrome", "/volume"])
check("input() was never called and nothing went to stdout directly", s.stdout == "", repr(s.stdout[:200]))
check("everything appeared through the interface (startup text, replies, the voice list)",
      "SAMMI online" in s.screen and "Brain answer." in s.screen and "Sonia" in s.screen and "Volume is at 50%" in s.screen)
check("chat reached the brain once; replies were spoken through the replaceable speaker (D6)",
      STATE["brain"] == ["hello there"] and F("Brain answer.") in s.spoken and F("Volume is at 50%, not muted.") in s.spoken)
check("every command was read with kind COMMAND and the 'Umer: ' prompt", s.ui.questions(ix.COMMAND) == ["Umer: "] * 5)
check("open chrome (TRUSTED) wrote its intent first: PENDING then SUCCESS", audit("open_app:chrome") == ["PENDING", "SUCCESS"])
spoken_lines = [e[2] for e in s.ui.events if e[0] == "show" and e[1] == ix.SPOKEN]
check("every spoken line is exactly a reply shown as SPOKEN (one shown line per spoken line, same text)",
      len(spoken_lines) == len(s.spoken) and all(F(line[len("SAMMI: "):-2]) == said for line, said in zip(spoken_lines, s.spoken)),
      (spoken_lines, s.spoken))

print("\n== B. each question has the right kind")
s = session(["/remember a", "/forget all", "no", "close notepad", "no", "/privacy memory relevant", "no", "/screenshot on", "no",
             "/permission-reset", "no", "/draft new a@example.invalid | S | B", "/draft delete 1", "no"])
check("forget all -> YES_NO", any("Forget all" in q for q in s.ui.questions(ix.YES_NO)), s.ui.questions(ix.YES_NO))
check("sensitive close -> PERMISSION", any("Confirm sensitive action" in q for q in s.ui.questions(ix.PERMISSION)))
check("privacy / permission reset -> TYPED_YES", len(s.ui.questions(ix.TYPED_YES)) == 2, s.ui.questions(ix.TYPED_YES))
# 2026-11-26 (Umer): switching screenshots on is ONE click (YES_NO card), never by voice
check("screenshot on -> YES_NO (one click)", any(q.startswith("SAMMI: Turn screenshots on?") for q in s.ui.questions(ix.YES_NO)),
      s.ui.questions(ix.YES_NO))
check("draft delete -> TYPED_YES_NO_CANCEL", any("Delete draft 1" in q for q in s.ui.questions(ix.TYPED_YES_NO_CANCEL)))
check("all answered 'no' -> nothing changed (note kept, not closed, draft kept)", notes() == ["a"] and STATE["closed"] == []
      and len(drafts.DraftStore(path=DATA / "sammi_drafts.json").ids()) == 1)

print("\n== C. typed YES can never be answered by voice")
s = session(["/privacy memory relevant", "/mic", "/screenshot on", "/mic"], voice_items=["YES", "YES"])
check("answering a TYPED_YES / the screenshot question with /mic records NOTHING and changes nothing",
      STATE["mic_calls"] == 0 and "privacy:memory" not in str(audit()) and "take_screenshot" not in str(audit()), (STATE["mic_calls"], audit()))
session(["/remember k"])
s = session(["/mic", "/mic"], voice_items=["/forget 1", "YES"], fresh=False)
check("a SPOKEN /forget asks a TYPED_YES; answering it with /mic does not record and keeps the note",
      notes() == ["k"] and STATE["mic_calls"] == 1 and len(s.ui.questions(ix.TYPED_YES)) == 1, (notes(), STATE["mic_calls"]))

print("\n== D. screen-only text is never spoken")
s = session(["/remember GARDEN-NOTE-ALPHA", "/memories", "/privacy", "/draft new a@example.invalid | Private subject | Body text", "/drafts"])
check("lists/previews are on screen", "GARDEN-NOTE-ALPHA" in s.screen and "Private subject" in s.screen, s.screen[-600:])
check("...and never reach the speaker", not any("GARDEN-NOTE-ALPHA" in x or "Private subject" in x for x in s.spoken), s.spoken)
check("the list lines were shown as SCREEN_ONLY", any(e[1] == ix.SCREEN_ONLY and "GARDEN-NOTE-ALPHA" in e[2] for e in s.ui.events if e[0] == "show"))

print("\n== E. sensitive actions still need their own approval; cancellation keeps the safe outcome")
for ans, expect in (("no", "DENIED"), ("maybe", "CANCELLED"), (ix.FakeUI.CANCEL, "CANCELLED"), (ix.FakeUI.NO_ANSWER, "CANCELLED")):
    s = session(["close notepad", ans])
    check(f"close notepad + {getattr(ans, '__name__', ans) if isinstance(ans, str) else ('CANCEL' if ans is ix.FakeUI.CANCEL else 'NO_ANSWER')} -> not run, audit {expect}",
          STATE["closed"] == [] and audit("app_close:notepad") == [expect], (STATE["closed"], audit("app_close:notepad")))
s = session(["close notepad", "yes"])
check("close notepad + typed yes -> run once with PENDING then SUCCESS", STATE["closed"] == [[101]] and audit("app_close:notepad") == ["PENDING", "SUCCESS"])
STATE["close_raises"] = KeyboardInterrupt()
s = session(["close notepad", "yes", "hello"])
STATE["close_raises"] = None
check("Ctrl+C DURING the sensitive action -> outcome unknown: only PENDING stays (never retried), SAMMI keeps running",
      audit("app_close:notepad") == ["PENDING"] and STATE["brain"] == ["hello"], (audit("app_close:notepad"), STATE["brain"]))
s = session(["close notepad", "/mic"], vosk=["yes"])
check("the separate local-Vosk path still approves only an exact 'yes'", STATE["closed"] == [[101]])
s = session(["close notepad", "/mic"], vosk=["hey sammy yes"])
check("...'hey sammy yes' is not exact -> not run", STATE["closed"] == [])

print("\n== F. a wake command is never an approval")
s = session(["/wake on"], wake_items=[wake.Outcome(wake.COMMAND, "close notepad", "")])
check("wake 'close notepad' asks its own PERMISSION question; no answer -> not run, CANCELLED",
      STATE["closed"] == [] and any("Confirm sensitive action" in q for q in s.ui.questions(ix.PERMISSION))
      and audit("app_close:notepad") == ["CANCELLED"], audit("app_close:notepad"))
check("wake.listen received the interface's output and stop check (no console needed)",
      STATE["wake_kwargs"] and set(STATE["wake_kwargs"][0]) == {"out", "keypressed"})
s = session(["/wake on", "/mic"], wake_items=[wake.Outcome(wake.COMMAND, "close notepad", "")], vosk=["hey sammy"])
check("answering by voice with the wake phrase -> not run", STATE["closed"] == [] and audit("app_close:notepad") == ["CANCELLED"])
s = session(["/wake on"], wake_items=[wake.Outcome(wake.COMMAND, "/privacy memory relevant", ""), wake.Outcome(wake.COMMAND, "trash docs\\a.txt", "")])
check("wake commands keep every voice restriction (/privacy and file commands refused)",
      F(main.PRIVACY_VOICE_REFUSAL) in s.spoken and F(main.MIC_FILE_REFUSAL) in s.spoken)

print("\n== G. a broken or missing interface never approves anything")


class BrokenAsk(ix.FakeUI):
    def ask(self, kind, prompt):
        if kind == ix.PERMISSION:
            raise RuntimeError("dialog crashed")
        return super().ask(kind, prompt)


s = session(None, ui=BrokenAsk(["close notepad"]))
check("a crashing permission dialog = no answer -> not run, CANCELLED", STATE["closed"] == [] and audit("app_close:notepad") == ["CANCELLED"])


class PreviewFails(ix.FakeUI):
    def show(self, *a, **k):
        if a and "To be deleted:" in str(a[0]):
            raise RuntimeError("screen gone")
        super().show(*a, **k)


session(["/draft new a@example.invalid | S | B"])
s = session(None, ui=PreviewFails(["/draft delete 1", "yes"]), fresh=False)
check("if the preview of what would be deleted cannot be shown, nothing is asked and the draft is KEPT",
      len(drafts.DraftStore(path=DATA / "sammi_drafts.json").ids()) == 1 and s.ui.questions(ix.TYPED_YES_NO_CANCEL) == [])


class NoUI(ix.UserInterface):
    pass


s = session(None, ui=NoUI())
check("an interface that implements nothing: SAMMI reads no command and closes cleanly (no crash, no action)", audit() == [] and STATE["brain"] == [])

print("\n== H. session API and compatibility")
check("`import main` IS the core module (one object: patches on main.X reach the core)", main is sammi_core)
check("main keeps the public names tools and tests use", all(hasattr(main, n) for n in (
    "say", "confirm", "confirm_permission", "execute_with_permission", "handle_trash", "handle_draft_command", "voice_on",
    "fast_ok", "VOICE_MIC_AGAIN", "SammiSession", "set_speaker")))
previous = ix.set_ui(ix.FakeUI([]))
spoken = []
main.set_speaker(lambda t, u: spoken.append(t))
with contextlib.ExitStack() as st:
    for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                      (action_log, "sammi_action_log.json"), (drafts, "sammi_drafts.json")):
        st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", DATA / name))
    st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", DATA / "profile_summary.txt"))
    STATE["brain"] = []
    sess = main.SammiSession()
    sess.handle_turn("what is new", ix.TYPED)
    sess.handle_turn("/privacy memory relevant", ix.MIC)
    sess.handle_turn("trash docs\\a.txt", ix.WAKE)
    end = sess.next_turn()
    sess.close()
ix.set_ui(previous)
main.set_speaker(None)
check("SammiSession.handle_turn(text, source) routes like the loop: TYPED chat to the brain; MIC/WAKE restrictions apply",
      STATE["brain"] == ["what is new"] and F(main.PRIVACY_VOICE_REFUSAL) in spoken and F(main.MIC_FILE_REFUSAL) in spoken, spoken)
check("next_turn() with no more input -> EXIT", end is main.EXIT)
check("set_speaker(None) restores the default Edge TTS speaker", main._speaker is None)

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} SAMMI core (FakeUI) tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
