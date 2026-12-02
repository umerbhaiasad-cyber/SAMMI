"""
test_brain_thinking.py -- tests the new thinking-level setting in brain.py (and its warning in main.py).
No internet and no Gemini request: the Gemini client is a fake. Run:  python test_brain_thinking.py
(Whether SAMMI really answers faster AND well must be checked on the laptop with main.py.)
"""

import io
import os
import sys
import types as pytypes
from contextlib import redirect_stdout

# personality.py is a separate file of the project; a tiny stand-in is enough here
if "personality" not in sys.modules:
    try:
        import personality  # noqa: F401
    except ImportError:
        sys.modules["personality"] = pytypes.SimpleNamespace(SYSTEM_PROMPT="SYS|")

os.environ["GEMINI_API_KEY"] = "test-key-not-real"

import brain as brain_mod  # noqa: E402
from google.genai import types  # noqa: E402

passed = 0
failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}")


# --- read_thinking_level ---
check("level: empty -> minimal", brain_mod.read_thinking_level("") == "minimal" and brain_mod.read_thinking_level(None) == "minimal")
check("level: spaces/case", brain_mod.read_thinking_level("  LOW ") == "low")
for off in ("default", "off", "none", "OFF", "No", "0", "false"):
    check(f"level: '{off}' -> no setting", brain_mod.read_thinking_level(off) is None)
check("level: medium passes through", brain_mod.read_thinking_level("medium") == "medium")


# --- fakes ---
class FakeChat:
    def __init__(self, behaviour, history):
        self.behaviour = behaviour
        self.history = history or []
        self.sent = []

    def send_message(self, text):
        self.sent.append(text)
        return self.behaviour(self, text)

    def get_history(self, curated=True):
        return list(self.history) + [f"h:{t}" for t in self.sent]


class FakeChats:
    def __init__(self, owner):
        self.owner = owner
        self.created = []  # (config, history)

    def create(self, model, config, history=None):
        self.created.append((config, history))
        return FakeChat(self.owner.behaviour_for(len(self.created)), history)


class FakeClient:
    def __init__(self, behaviour_for):
        self.behaviour_for = behaviour_for
        self.chats = FakeChats(self)


def make_brain(env_value=None, behaviour_for=None, memory_text=""):
    if env_value is None:
        os.environ.pop("SAMMI_THINKING", None)
    else:
        os.environ["SAMMI_THINKING"] = env_value
    holder = FakeClient(behaviour_for or (lambda n: (lambda chat, text: pytypes.SimpleNamespace(text="OK answer"))))
    brain_mod._load_genai()  # remediation 2026-11-14: google-genai is loaded lazily; load it so the fake can be set
    brain_mod.genai.Client = lambda **kw: holder
    b = brain_mod.Brain(memory_text=memory_text)
    return b, holder


def level_of(config):
    tc = config.thinking_config
    return None if tc is None else str(tc.thinking_level).upper()


# --- chat config (remediation 2026-11-14: the chat is made per request, so the config is checked after a reply) ---
b, h = make_brain()
check("startup: no Gemini client and no chat are created before the first request", h.chats.created == [] and b._client is None)
b.reply("q")
cfg = h.chats.created[0][0]
check("default: minimal is sent", level_of(cfg) is not None and "MINIMAL" in level_of(cfg))
check("default: instructions kept", cfg.system_instruction.startswith(brain_mod.SYSTEM_PROMPT))
check("default: no warning", b.thinking_warning == "")

b, h = make_brain("low")
b.reply("q")
check("SAMMI_THINKING=low", "LOW" in level_of(h.chats.created[0][0]))

for off in ("default", "off"):
    b, h = make_brain(off)
    b.reply("q")
    check(f"SAMMI_THINKING={off}: no thinking setting sent", h.chats.created[0][0].thinking_config is None)

b, h = make_brain("banana")
b.reply("q")
check("unknown level: SAMMI still answers without it", h.chats.created[0][0].thinking_config is None and b.thinking_level is None)
check("unknown level: a warning is set", "banana" in b.thinking_warning)

b, h = make_brain(memory_text="\nNOTE: likes tea")
b.reply("q")
check("legacy (no privacy policy): notes passed EXPLICITLY by the caller are part of the instructions",
      "NOTE: likes tea" in h.chats.created[0][0].system_instruction)

# --- set_memory (legacy) keeps thinking + history; it sends nothing by itself ---
b, h = make_brain()
b.reply("first question")
before = len(h.chats.created)
b.set_memory("\nNOTE: new")
check("set_memory: makes no request and no chat by itself", len(h.chats.created) == before)
b.reply("second question")
cfg2, hist2 = h.chats.created[-1]
check("set_memory: thinking setting kept", "MINIMAL" in (level_of(cfg2) or ""))
check("set_memory: conversation kept (inside the history window)", hist2 and any("first question" in str(x) for x in hist2))
check("set_memory: new notes used on the next request (legacy, no policy)", "NOTE: new" in cfg2.system_instruction)

# --- reply: normal ---
b, h = make_brain()
check("reply: returns the answer", b.reply("hi") == "OK answer")


# --- reply: Gemini refuses the thinking setting -> retry without it ---
def refuse_then_ok(n):
    if n == 1:
        def beh(chat, text):
            raise RuntimeError("400 INVALID_ARGUMENT: thinking_level is not supported for this model")
        return beh
    return lambda chat, text: pytypes.SimpleNamespace(text="Answer without thinking setting")


b, h = make_brain(behaviour_for=refuse_then_ok)
ans = b.reply("hello")
check("refused: answer still comes", ans == "Answer without thinking setting")
check("refused: the new chat has no thinking setting", h.chats.created[-1][0].thinking_config is None)
check("refused: warning is set", "did not accept" in b.thinking_warning and b.thinking_level is None)
check("refused: the new chat got the old history", h.chats.created[-1][1] is not None)


# --- reply: other non-retryable error -> BrainError, no endless loop ---
def always_bad(n):
    def beh(chat, text):
        raise RuntimeError("400 something else is wrong")
    return beh


b, h = make_brain(behaviour_for=always_bad)
try:
    b.reply("hello")
    check("other error: BrainError", False)
except brain_mod.BrainError as e:
    check("other error: BrainError", "something else" in str(e))
check("other error: thinking setting is kept", b.thinking_level == "minimal" and len(h.chats.created) == 1)

# --- main.py shows the warning once ---
for name in ("memory", "mic", "tools"):
    sys.modules.setdefault(name, pytypes.ModuleType(name))
sys.modules["brain"] = brain_mod
import main  # noqa: E402

fake = pytypes.SimpleNamespace(thinking_warning="Something to know.")
buf = io.StringIO()
with redirect_stdout(buf):
    main.show_brain_warning(fake)
    main.show_brain_warning(fake)
check("main: warning shown exactly once", buf.getvalue().count("Something to know.") == 1)
fake2 = pytypes.SimpleNamespace(thinking_warning="A new warning.")
buf = io.StringIO()
with redirect_stdout(buf):
    main.show_brain_warning(fake2)
check("main: a different warning is shown", "A new warning." in buf.getvalue())
buf = io.StringIO()
with redirect_stdout(buf):
    main.show_brain_warning(pytypes.SimpleNamespace(thinking_warning=""))
    main.show_brain_warning(object())  # an old brain without the field must not crash
check("main: empty warning / old brain prints nothing", buf.getvalue() == "")

print(f"\n{passed} passed, {failed} failed")
if failed:
    raise SystemExit(1)
print("All brain thinking-setting tests passed.")
