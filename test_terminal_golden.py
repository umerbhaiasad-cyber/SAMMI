"""
test_terminal_golden.py -- M9 (2026-11-17): byte-for-byte terminal regression check.

About 40 scripted sessions run through the REAL main() loop. For each one the exact, ordered event stream is compared
with the golden file recorded from the accepted M8 code BEFORE the M9 refactor:
  every printed character (stdout), every prompt shown by input(), every typed answer, every spoken line (speech is
  recorded by mocks, never played), every brain request, and the audit log (action id, level, result).
Run:     python test_terminal_golden.py            (compare; used by the regression chain)
Record:  python test_terminal_golden.py --record   (only once, from the pre-M9 code; refuses to overwrite)
Safe: brain, mic, Vosk, tools, the wake listener, app windows, the mail handler and the volume reader are fakes;
data files live in fresh temp folders; nothing is launched, recorded, spoken aloud or sent.
"""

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
import laptop_control  # noqa: E402
import memory  # noqa: E402
import permissions  # noqa: E402
import privacy_context  # noqa: E402
import settings  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "terminal_golden_v1.json"
EV = []  # the ordered event stream of the current session
STATE = {"voice": [], "vosk": [], "wake": [], "brain": [], "speech_calls": [], "launches": [], "closed": [], "ran": []}


class Recorder(io.TextIOBase):
    def write(self, s):
        if s:
            EV.append(["out", s])
        return len(s)


class FakeBrain:
    def __init__(self, memory_text=""):
        self.thinking_warning, self.history, self.last_request = "", [], None

    def reply(self, text):
        STATE["brain"].append(text)
        EV.append(["brain", text])
        return "Brain answer."

    def transcribe(self, _wav):
        raise AssertionError("cloud transcription must never be used")

    def speech_text(self, text):
        STATE["speech_calls"].append(text)
        EV.append(["speech_text", text])
        return text


def fake_listen(brain):
    item = STATE["voice"].pop(0) if STATE["voice"] else ""
    if isinstance(item, Exception):
        raise item
    return item


def fake_confirmation():
    return STATE["vosk"].pop(0) if STATE["vosk"] else ""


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
fv.listen_for_confirmation = fake_confirmation
ft = types.ModuleType("tools")
ft.APPS = {"chrome": {}}


def match_action(text):
    t = text.strip().lower()
    if t == "open chrome":
        return {"kind": "app", "key": "chrome", "label": "Chrome", "target": "chrome"}
    if t == "open evilapp":
        return {"kind": "app", "key": "evilapp", "label": "EvilApp", "target": "evilapp"}
    return None


ft.match_action = match_action
ft.run_action = lambda a: (STATE["ran"].append(a["key"]) or True, f"I sent the command to open {a['label']}.")
ft.extract_app_name = lambda t: None
ft.validate_installed_target = lambda *a, **k: (False, "no", None)
ft.find_installed_app = lambda q: types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None, target=None, reason="no", candidates=())
ft.open_installed_app = lambda *a, **k: (False, "no")
sys.modules.update({"brain": fb, "mic": fm, "vosk_confirmation": fv, "tools": ft})

import main  # noqa: E402
import voice  # noqa: E402
import voice_fast  # noqa: E402
import wake  # noqa: E402


def W(kind, text=""):
    msgs = {wake.STOPPED: wake.MSG_STOPPED, wake.TIMEOUT: wake.MSG_TIMEOUT, wake.NO_COMMAND: wake.MSG_NO_COMMAND,
            wake.FAILED: wake.MSG_COMMAND_FAILED, wake.ERROR: wake.MSG_MIC_UNAVAILABLE, wake.COMMAND: ""}
    return wake.Outcome(kind, text, msgs[kind])


class _FixedClock:
    """Stand-in for memory.datetime: the same date on every run, so the golden file never depends on the day."""
    @staticmethod
    def now():
        import datetime as _dt
        return _dt.datetime(2026, 1, 1, 9, 0, 0)


KI, EOF = "<KeyboardInterrupt>", "<EOF>"
# (name, typed lines, options). Typed lines end with an implicit EOF unless they already end the session.
SESSIONS = [
    ("chat", ["hello there"], {}),
    ("voice_list", ["/voice list"], {}),
    ("voice_switch", ["/voice 2", "/voice list", "/voice 1"], {}),
    ("voice_toggle", ["/voice", "hello", "/voice"], {}),
    ("voice_help", ["/voice 9", "/voice abc"], {}),
    ("memory_basic", ["/remember buy milk", "/memories", "/forget 1", "/memories"], {}),
    ("memory_forget_all", ["/remember a", "/remember b", "/forget all", "no", "/forget all", "yes", "/memories"], {}),
    ("memory_sensitive", ["/remember my pin is 4455", "no", "/remember my otp 123456", "yes"], {}),
    ("memory_forget_words", ["/remember garden plan", "/forget garden", "/forget nothing"], {}),
    ("privacy_status", ["/privacy"], {}),
    ("privacy_memory", ["/privacy memory relevant", "YES", "/privacy", "/privacy memory off"], {}),
    ("privacy_profile_no", ["/privacy profile on", "no", "/privacy history 10", "no", "/privacy history 2", "/privacy last"], {}),
    ("privacy_help", ["/privacy banana", "/privacy preview"], {}),
    ("volume", ["/volume", "what's the volume", "/volume 50"], {}),
    ("screenshot", ["/screenshot status", "take a screenshot", "/screenshot on", "no", "/screenshot on", "YES",
                    "/screenshot status", "/screenshot off", "/screenshot status"], {}),
    ("open_trusted", ["open chrome"], {}),
    ("open_unknown", ["open evilapp"], {}),
    ("close_no", ["close notepad", "no"], {}),
    ("close_yes", ["close notepad", "yes"], {}),
    ("close_unclear", ["close notepad", "maybe", "close notepad", "cancel"], {}),
    ("close_ctrl_c", ["close notepad", KI, "hello"], {}),
    ("close_eof", ["close notepad"], {}),
    ("close_mic_yes", ["close notepad", "/mic"], {"vosk": ["yes"]}),
    ("close_mic_wake_phrase", ["close notepad", "/mic"], {"vosk": ["hey sammy"]}),
    ("permissions", ["/permissions", "/trusted", "/permission-reset", "no", "/permission-reset", "YES", "/untrust 1"], {}),
    ("folders", ["/folders", "/folders add docs C:\\Windows", "/folders add", "/folders remove docs"], {}),
    ("find", ["find files report", "/find budget", "search files notes in docs", "find my files please"], {}),
    ("create", ["create folder alpha in docs", "create file note.txt in docs", "make a new thing somewhere"], {}),
    ("move", ["move docs\\a.txt to docs\\b", "rename docs\\a.txt to b.txt", "move it somewhere"], {}),
    ("trash", ["trash docs\\a.txt", "delete docs\\b.txt", "trash it"], {}),
    ("drafts", ["/draft new ali@example.invalid | Lunch | See you at one", "/drafts", "/draft show 1",
                "/draft edit 1 body | See you at two", "/draft open 1", "/draft delete 1", "no", "/draft delete 1",
                "yes", "/drafts", "/draft help", "/draft nonsense"], {}),
    ("mic_chat", ["/mic"], {"voice": ["what is the capital of france"]}),
    ("mic_memories", ["/remember note one", "/mic"], {"voice": ["/memories"]}),
    ("mic_forget_guard", ["/remember note one", "/mic", "no", "/mic", "YES"], {"voice": ["/forget 1", "/forget 1"]}),
    ("mic_refusals", ["/mic", "/mic", "/mic", "/mic"], {"voice": ["/privacy memory relevant", "trash docs\\a.txt",
                                                                  "create folder x in docs", "/draft new a@b.c | s | b"]}),
    ("mic_empty_error_again", ["/mic", "/mic", "/mic"], {"voice": ["", "MICERROR", "/mic"]}),
    ("mic_drafts_voice", ["/mic"], {"voice": ["/drafts"]}),
    ("wake_basic", ["/wake status", "/wake on", "/wake status", "/wake banana"], {"wake": [W(wake.STOPPED)]}),
    ("wake_command", ["/wake on"], {"wake": [W(wake.COMMAND, "tell me a joke"), W(wake.NO_COMMAND), W(wake.FAILED), W(wake.TIMEOUT)]}),
    ("wake_restrictions", ["/wake on"], {"wake": [W(wake.COMMAND, "/privacy memory relevant"), W(wake.COMMAND, "exit"),
                                                  W(wake.COMMAND, "/mic"), W(wake.COMMAND, "/wake on"), W(wake.COMMAND, "go to sleep")]}),
    ("wake_error", ["/wake on", "/wake off"], {"wake": [W(wake.ERROR)]}),
    ("wake_sensitive", ["/wake on", "no"], {"wake": [W(wake.COMMAND, "close notepad"), W(wake.STOPPED)]}),
    ("wake_spoken_on_refused", ["/mic"], {"voice": ["/wake on"]}),
    ("urdu_speech", ["hello"], {"speech": "ur"}),
    ("exit_quit", ["quit"], {}),
    ("exit_ctrl_c", [KI], {}),
    ("exit_eof", [], {}),
    ("bom_and_blank", ["", "   ", "\ufeff/drafts", "\u200bhello"], {}),
]


def run_session(name, lines, opts, data):
    EV.clear()
    for k in STATE:
        STATE[k] = []
    STATE["voice"] = [fm.MicError("Local speech recognition (Vosk) is not available, so nothing was recorded or sent. Please type instead.")
                      if v == "MICERROR" else v for v in opts.get("voice", [])]
    STATE["vosk"] = list(opts.get("vosk", []))
    STATE["wake"] = list(opts.get("wake", []))
    it = iter(list(lines))

    def inp(prompt=""):
        EV.append(["prompt", prompt])
        try:
            ans = next(it)
        except StopIteration:
            EV.append(["answer", EOF])
            raise EOFError
        EV.append(["answer", ans])
        if ans == KI:
            raise KeyboardInterrupt
        return ans

    def fake_wake_listen(*a, **k):
        EV.append(["wake_listen"])
        return STATE["wake"].pop(0) if STATE["wake"] else W(wake.STOPPED)

    def speak(text, synth=None, play=None):
        EV.append(["speak", text])
        return {}

    main.voice_on, main.fast_ok = True, True
    voice._selected = ""
    with contextlib.ExitStack() as st:
        for mod, fname in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"), (permissions, "sammi_permissions.json"),
                           (action_log, "sammi_action_log.json"), (drafts, "sammi_drafts.json")):
            st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", data / fname))
        st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", data / "profile_summary.txt"))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=speak))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: speak(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": opts.get("speech", "en"), "SAMMI_FAST_VOICE": "1", "SAMMI_VOICE": ""}))
        st.enter_context(mock.patch("builtins.input", side_effect=inp))
        st.enter_context(mock.patch.object(wake, "listen", side_effect=fake_wake_listen))
        st.enter_context(mock.patch.object(laptop_control, "volume_status", lambda: (True, "Volume is at 50%, not muted.")))
        st.enter_context(mock.patch.object(drafts, "read_mailto_progid", lambda: "ChromeHTML"))
        st.enter_context(mock.patch.object(drafts.DraftStore, "_now", lambda self: "2026-01-01 09:00"))  # fixed clock
        st.enter_context(mock.patch.object(memory, "datetime", _FixedClock))  # notes are stamped with a fixed date
        st.enter_context(mock.patch.object(main, "_launch_mailto", lambda url: STATE["launches"].append(url)))
        st.enter_context(mock.patch.object(main, "_close_target", lambda n: ("Notepad", r"C:\Windows\notepad.exe", None)))
        st.enter_context(mock.patch.object(app_control, "find_app_windows", lambda exe, w, p: ([101], [])))
        st.enter_context(mock.patch.object(app_control, "close_app_windows",
                                           lambda exe, t, w, p: STATE["closed"].append(list(t)) or types.SimpleNamespace(requested=1, refused=0)))
        st.enter_context(mock.patch.object(main, "_wait_until_gone", lambda targets, windows: []))
        st.enter_context(mock.patch.object(app_control, "app_close_message", lambda *a: "Closed Notepad."))
        st.enter_context(contextlib.redirect_stdout(Recorder()))
        main.main()
    logp = data / "sammi_action_log.json"
    log = []
    if logp.exists():
        raw = json.loads(logp.read_text(encoding="utf-8"))
        entries = raw.get("entries", raw.get("actions", [])) if isinstance(raw, dict) else raw
        log = [[e.get("action_id"), e.get("level"), e.get("result")] for e in entries]
    merged = []
    for e in EV:  # join consecutive stdout chunks so the comparison is about the terminal text, not print() chunking
        if merged and e[0] == "out" and merged[-1][0] == "out":
            merged[-1][1] += e[1]
        else:
            merged.append(list(e))
    return {"events": merged, "audit": log, "launches": STATE["launches"], "closed": STATE["closed"], "ran": STATE["ran"]}


def run_all():
    out = {}
    root = Path(tempfile.mkdtemp(prefix="sammi_golden_"))
    for i, (name, lines, opts) in enumerate(SESSIONS):
        d = root / f"s{i:02d}"
        d.mkdir()
        out[name] = run_session(name, lines, opts, d)
    return out


# Approved text changes made AFTER the recording (the golden file itself is never rewritten). Each (old, new) pair is
# applied to the recorded text before comparing, so every other character must still be identical.
_OPEN_LINE = "    /draft open N                             open draft N in your email app (asks first; you press Send there)\n"
INTENDED_CHANGES = (
    # 2026-11-26 (Umer: Gmail sending + writing an email by voice; tool_registry / sammi_core / drafts.py)
    ("  Draft commands (drafts stay on this laptop; SAMMI never sends email):",
     "  Draft commands (drafts stay on this laptop; SAMMI sends only after you click Send):"),
    (_OPEN_LINE, _OPEN_LINE + "    /draft send N                             send draft N from your Gmail (shows it first; you click Send)\n"),
    ("For your privacy, drafts can only be created, shown, changed, opened or deleted by typing. By voice I can only "
     "list their numbers: say slash drafts.",
     "For your privacy, drafts can only be shown, changed, opened or deleted by typing. By voice I can write a new "
     "email, send a draft after you click Send, or list their numbers."),
    # 2026-11-26 night (Umer, Dexter video): playing ONE YouTube video is a new developer-trusted action, so /permissions
    # lists it (test_quick_actions.py C).
    ("  open_site:youtube\n  read_time:now", "  open_site:youtube\n  play_youtube:video\n  read_time:now"),
)
# 2026-11-27 Dexter plan overnight run (decisions D3/D4 approved by Umer; test_dexter_*.py): the new developer-trusted
# actions, listed explicitly so any OTHER change to /permissions still fails this golden test.
_DEXTER_TRUSTED = (
    "open_site:instagram", "open_site:facebook", "open_site:whatsappweb", "open_site:twitter", "open_site:tiktok",
    "open_site:linkedin", "open_site:netflix", "open_site:chatgpt", "open_site:drive", "open_site:maps",
    "open_site:wikipedia", "open_site:amazon", "open_site:daraz",
    "site_search:google", "site_search:youtube", "site_search:daraz", "site_search:amazon", "site_search:wikipedia",
    "site_search:maps", "site_search:directions", "site_search:instagram", "site_search:facebook", "site_search:twitter",
    "site_search:tiktok", "site_search:linkedin", "site_search:netflix", "site_search:github", "site_search:drive",
    "site_search:chatgpt",
    "open_store_app:whatsapp", "open_store_app:camera", "open_store_app:clock", "open_store_app:mediaplayer",
    "open_store_app:store", "open_store_app:paint", "open_store_app:photos", "open_store_app:snippingtool",
    "open_store_app:stickynotes", "open_store_app:settings", "open_store_app:xbox", "open_store_app:weatherapp",
    "open_store_app:soundrecorder", "open_store_app:todo", "open_store_app:phonelink", "open_store_app:clipchamp",
    "open_store_app:gamebar",
    "window_arrange:side-by-side", "window_arrange:maximize", "window_arrange:focus", "desktop_view:show",
    "desktop_view:restore", "media_key:play-pause", "media_key:next", "media_key:previous",
    "volume_change:up", "volume_change:down", "volume_change:mute", "volume_change:unmute", "volume_change:set",
    "play_music:vlc",
    "whatsapp_chat:open", "set_reminder:reminder", "set_reminder:timer", "open_source:link",  # Phases F, G
    # 2026-12-01 (Umer's live test, approved by him; test_live_command_fixes.py G): minimize any / front / SAMMI window,
    # play one song file from his own folders
    "window_arrange:minimize", "play_song:local",
)
_PRE_DEXTER_TRUSTED = ("open_app:brave", "open_app:calculator", "open_app:chrome", "open_app:notepad", "open_site:github",
                       "open_site:gmail", "open_site:google", "open_site:youtube", "play_youtube:video", "read_time:now",
                       "read_volume:current")
_MIC_LINE = "  /mic recordings never leave this laptop: they are turned into text locally (Vosk); only ordinary chat TEXT goes on.\n"
INTENDED_CHANGES += (
    # 2026-12-02 (Umer: "Gemini 3 sec had"; test_last_job.py H): /privacy names the new Gemini ear
    (_MIC_LINE, _MIC_LINE
     + "  A spoken command after 'SAMMI' that the laptop cannot understand (Urdu): its audio goes to Gemini (at most 3 s,\n"
     + "    not saved); a clear local command never leaves. Switch off: SAMMI_GEMINI_EARS=off in .env.\n"),
    ("Developer trusted actions:\n" + "".join(f"  {a}\n" for a in _PRE_DEXTER_TRUSTED),
     "Developer trusted actions:\n" + "".join(f"  {a}\n" for a in sorted(_PRE_DEXTER_TRUSTED + _DEXTER_TRUSTED))),
)


# Sessions whose FLOW changed on purpose (not just a text): they are compared with a separate recording made once from
# the new code (`--record-override <name>`, refuses to overwrite). The original golden file is never rewritten.
OVERRIDES = Path(__file__).resolve().parent / "golden" / "terminal_golden_overrides_20261126.json"
OVERRIDE_REASONS = {
    # 2026-11-26 (Umer: "why do I have to type for screenshots"): while off, a screenshot request now asks ONE yes/no
    # question ("Turn screenshots on?"; a click in the window) instead of refusing, and /screenshot on asks the same
    # yes/no question instead of a typed YES. The scripted lines of this session are unchanged.
    "screenshot": "one-click screenshot switch-on (2026-11-26)",
}


def _apply_intended(value):
    if isinstance(value, str):
        for old, new in INTENDED_CHANGES:
            value = value.replace(old, new)
        return value
    if isinstance(value, list):
        return [_apply_intended(v) for v in value]
    if isinstance(value, dict):
        return {k: _apply_intended(v) for k, v in value.items()}
    return value


def main_():
    results = run_all()
    if "--record" in sys.argv:
        GOLDEN.parent.mkdir(exist_ok=True)
        with open(GOLDEN, "x", encoding="utf-8") as f:
            json.dump({"version": 1, "sessions": results}, f, indent=1, ensure_ascii=False)
        print(f"recorded {len(results)} sessions -> {GOLDEN}")
        return 0
    if "--record-override" in sys.argv:
        name = sys.argv[sys.argv.index("--record-override") + 1]
        if name not in OVERRIDE_REASONS:
            print(f"not an approved override: {name}")
            return 1
        data = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {"version": 1, "sessions": {}}
        if name in data["sessions"]:
            print(f"override for {name} already recorded; refusing to overwrite")
            return 1
        data["sessions"][name] = dict(results[name], reason=OVERRIDE_REASONS[name])
        OVERRIDES.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"recorded override {name} -> {OVERRIDES}")
        return 0
    golden = _apply_intended(json.loads(GOLDEN.read_text(encoding="utf-8"))["sessions"])
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8"))["sessions"] if OVERRIDES.exists() else {}
    for name in OVERRIDE_REASONS:
        if name in overrides:
            golden[name] = overrides[name]
    passed = failed = 0
    for name in [s[0] for s in SESSIONS]:
        g, r = golden.get(name), results[name]
        if g is None:
            failed += 1
            print(f"  FAIL  {name}: no golden recording")
            continue
        for part in ("events", "audit", "launches", "closed", "ran"):
            if g[part] == r[part]:
                passed += 1
                print(f"  PASS  {name}: {part} identical")
            else:
                failed += 1
                first = next((i for i, (a, b) in enumerate(zip(g[part], r[part])) if a != b), min(len(g[part]), len(r[part])))
                print(f"  FAIL  {name}: {part} differs at #{first}: golden={g[part][first:first + 1]!r} now={r[part][first:first + 1]!r}")
    extra = set(golden) - {s[0] for s in SESSIONS}
    if extra:
        failed += 1
        print(f"  FAIL  golden has sessions not run: {sorted(extra)}")
    print(f"\n{passed} passed, {failed} failed")
    print(f"All {passed} terminal golden checks passed." if failed == 0 else "SOME TESTS FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main_())
