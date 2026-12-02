"""
dexter_testkit.py -- shared helpers for the Dexter plan tests (2026-11-27). Not a test suite itself.

Safe: Gemini is a fake (FakeBrain), every data file lives in a temp folder, nothing is spoken (the speaker is a
recorder), Gmail / WhatsApp / browser / Explorer / keyboard are fakes. The REAL sammi_core, permission gate, action log
and tool executor run.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock


class _Blocker:
    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice"}:
            raise ImportError(f"blocked in tests: {name}")
        return None


sys.meta_path.insert(0, _Blocker())
os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY") or "test-key-not-real"
for _name in ("SAMMI_BRAIN", "SAMMI_THINKING", "SAMMI_WEB_SEARCH", "SAMMI_TIPS", "SAMMI_BRIEF"):
    os.environ.pop(_name, None)

import action_log  # noqa: E402
import brain as brain_module  # noqa: E402
import drafts  # noqa: E402
import gmail_send  # noqa: E402
import interaction as ix  # noqa: E402
import memory  # noqa: E402
import mic  # noqa: E402
import permissions as p  # noqa: E402
import privacy_context  # noqa: E402
import settings  # noqa: E402
import wake  # noqa: E402

RouteReply = brain_module.RouteReply
REAL_OUT = sys.stdout
COUNTS = {"passed": 0, "failed": 0}


def check(name, ok, detail=""):
    if ok:
        COUNTS["passed"] += 1
        print(f"  PASS  {name}", file=REAL_OUT)
    else:
        COUNTS["failed"] += 1
        print(f"  FAIL  {name}  {detail}", file=REAL_OUT)


def section(title):
    print(f"\n== {title}", file=REAL_OUT)


def finish(label):
    passed, failed = COUNTS["passed"], COUNTS["failed"]
    print(f"\n{passed} passed, {failed} failed", file=REAL_OUT)
    print(f"All {passed} {label} tests passed." if failed == 0 else "SOME TESTS FAILED", file=REAL_OUT)
    sys.exit(1 if failed else 0)


class FakeBrain:
    """route() / compose() / web_answer() answers come from STATE queues; every request is recorded."""
    STATE = {"routed": [], "next": [], "composed": [], "compose_next": [], "web": []}

    def __init__(self, memory_text=""):
        self.thinking_warning, self.history, self.last_request = "", [], None

    def reply(self, text):
        return "Old chat answer."

    def route(self, text, spoken=False):
        self.STATE["routed"].append(text)
        return self.STATE["next"].pop(0) if self.STATE["next"] else RouteReply("Chat answer.", [])

    def compose(self, instructions, text, json_mode=False):
        self.STATE["composed"].append((instructions, text))
        if not self.STATE["compose_next"]:
            raise brain_module.BrainError("no fake answer")
        item = self.STATE["compose_next"].pop(0)
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, str) else json.dumps(item)

    def web_answer(self, question):
        self.STATE["web"].append(question)
        return "Hytale is on top.", [("PC Gamer", "https://news.example/a")]

    def speech_text(self, text):
        return text


def reset_state():
    FakeBrain.STATE.update(routed=[], next=[], composed=[], compose_next=[], web=[])


DATA = Path(tempfile.mkdtemp(prefix="sammi_dexter_t_"))


@contextlib.contextmanager
def core_session(answers=(), gmail=False, extra_patches=(), data=None):
    """A real SammiSession with temp files, a fake brain and a recording speaker. Yields the session with
    .ui (FakeUI), .spoken (list of spoken texts), .sent (fake Gmail sends)."""
    import sammi_core  # noqa: E402  (imported late: the blocker above must be in place first)
    data = Path(data or DATA)
    data.mkdir(parents=True, exist_ok=True)
    for f in data.glob("*.json"):
        f.unlink()
    reset_state()
    ui = ix.FakeUI(list(answers))
    spoken, sent = [], []
    previous = ix.set_ui(ui)
    sammi_core.set_speaker(lambda t, u: spoken.append(t))
    sammi_core.voice_on = True
    try:
        with contextlib.ExitStack() as st:
            for mod, name in ((settings, "sammi_settings.json"), (memory, "sammi_memory.json"),
                              (p, "sammi_permissions.json"), (action_log, "sammi_action_log.json"),
                              (drafts, "sammi_drafts.json")):
                st.enter_context(mock.patch.object(mod, "DEFAULT_PATH", data / name))
            for modname, attr, fname in (("contacts", "DEFAULT_PATH", "sammi_contacts.json"),
                                         ("dexter_state", "DEFAULT_PATH", "sammi_dexter.json"),
                                         ("reminders", "DEFAULT_PATH", "sammi_reminders.json")):
                try:
                    mod = __import__(modname)
                except ImportError:
                    continue
                st.enter_context(mock.patch.object(mod, attr, data / fname))
            st.enter_context(mock.patch.object(privacy_context, "PROFILE_PATH", data / "profile_summary.txt"))
            st.enter_context(mock.patch.dict(os.environ, {"SAMMI_SPEECH": "en"}))
            st.enter_context(mock.patch.object(sammi_core, "Brain", FakeBrain))
            st.enter_context(mock.patch.object(mic, "allow_live_audio", lambda: None))
            st.enter_context(mock.patch.object(mic, "set_transcriber", lambda fn: None))
            st.enter_context(mock.patch.object(wake, "command_transcriber", wake.command_transcriber, create=True))
            st.enter_context(mock.patch.object(sammi_core, "_open_developer_app",
                                               lambda a, t: (True, f"Opening {a['label']}.")))
            st.enter_context(mock.patch.object(gmail_send, "is_connected", lambda: gmail))
            st.enter_context(mock.patch.object(gmail_send, "send", lambda to, s, b: (sent.append((to, s, b)) or
                                                                                    (gmail_send.SENT, "sent"))))
            for target, attr, value in extra_patches:
                st.enter_context(mock.patch.object(target, attr, value))
            st.enter_context(contextlib.redirect_stdout(io.StringIO()))
            sess = sammi_core.SammiSession()
            sess.ui, sess.spoken, sess.sent = ui, spoken, sent
            yield sess
            sess.close()
    finally:
        ix.set_ui(previous)
        sammi_core.set_speaker(None)


def audit(data=None):
    f = Path(data or DATA) / "sammi_action_log.json"
    if not f.exists():
        return []
    raw = json.loads(f.read_text(encoding="utf-8"))
    rows = raw.get("entries", raw.get("actions", [])) if isinstance(raw, dict) else raw
    return [(r.get("action_id"), r.get("result")) for r in rows]


def audit_text(data=None):
    f = Path(data or DATA) / "sammi_action_log.json"
    return f.read_text(encoding="utf-8") if f.exists() else ""
