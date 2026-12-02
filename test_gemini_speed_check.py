"""
test_gemini_speed_check.py -- logic tests for gemini_speed_check.py.
No internet and no Gemini request is sent (fake client). Run:  python test_gemini_speed_check.py
(Needs the google-genai package, like the rest of SAMMI, only for the ThinkingConfig check.)
"""

import types as pytypes

import gemini_speed_check as g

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


# --- plan / label ---
check("plan: default rounds", g.plan(2, False) == [None, "minimal", None, "minimal"])
check("plan: with low", g.plan(1, True) == [None, "minimal", "low"])
check("plan: request count", len(g.plan(2, True)) == 6)
check("label", g.label(None) == "default" and g.label("minimal") == "minimal")

# --- tokens ---
class Meta:
    thoughts_token_count = 120
    candidates_token_count = 60


class Resp:
    text = "Answer."
    usage_metadata = Meta()


check("thinking_tokens reads the field", g.thinking_tokens(Resp()) == 120)
check("output_tokens reads the field", g.output_tokens(Resp()) == 60)


class NoMeta:
    text = "x"


class NoneThoughts:
    text = "x"
    usage_metadata = pytypes.SimpleNamespace(thoughts_token_count=None, candidates_token_count=None)


check("thinking_tokens: no metadata -> 0", g.thinking_tokens(NoMeta()) == 0)
check("thinking_tokens: None -> 0", g.thinking_tokens(NoneThoughts()) == 0)

# --- quota error detection ---
check("quota: 429 text", g.is_quota_error("429 RESOURCE_EXHAUSTED. You exceeded your current quota"))
check("quota: other error", not g.is_quota_error("503 UNAVAILABLE"))

# --- make_config with the real SDK types ---
try:
    from google.genai import types as real_types

    c0 = g.make_config(real_types, "SYS", None)
    c1 = g.make_config(real_types, "SYS", "minimal")
    check("config: no level -> no thinking_config", c0.thinking_config is None and c0.system_instruction == "SYS")
    check("config: minimal -> thinking_level set", c1.thinking_config is not None
          and "MINIMAL" in str(c1.thinking_config.thinking_level).upper())
except ImportError:
    print("SKIP  google-genai not installed here: config checks skipped")


# --- run() with a fake client ---
class FakeModels:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append((model, contents, config))
        return self.behaviour(len(self.calls), config)


class FakeClient:
    def __init__(self, behaviour):
        self.models = FakeModels(behaviour)


fake_types = pytypes.SimpleNamespace(
    ThinkingConfig=lambda thinking_level: pytypes.SimpleNamespace(thinking_level=thinking_level),
    GenerateContentConfig=lambda **kw: pytypes.SimpleNamespace(**kw),
)


def ok_behaviour(n, config):
    level = getattr(getattr(config, "thinking_config", None), "thinking_level", None)
    meta = pytypes.SimpleNamespace(thoughts_token_count=0 if level == "minimal" else 300, candidates_token_count=50)
    return pytypes.SimpleNamespace(text=f"answer {n}", usage_metadata=meta)


lines = []
client = FakeClient(ok_behaviour)
res = g.run(client, "m", fake_types, "SYS", "Q?", g.plan(2, False), out=lines.append)
check("run: all requests sent", len(client.models.calls) == 4 and len(res) == 4)
check("run: question and model passed on", all(c[0] == "m" and c[1] == "Q?" for c in client.models.calls))
check("run: instructions passed on", all(c[2].system_instruction == "SYS" for c in client.models.calls))
check("run: thinking tokens recorded", [r["thoughts"] for r in res] == [300, 0, 300, 0])
check("run: answers printed", any("answer 1" in x for x in lines))

# 429 stops at once
def quota_behaviour(n, config):
    if n >= 2:
        raise RuntimeError("429 RESOURCE_EXHAUSTED quota")
    return ok_behaviour(n, config)


lines = []
client = FakeClient(quota_behaviour)
res = g.run(client, "m", fake_types, "SYS", "Q?", g.plan(3, True), out=lines.append)
check("429: stops after the first 429", len(client.models.calls) == 2 and len(res) == 2)
check("429: message shown", any("Daily limit reached" in x for x in lines))

# other error: continues
def flaky(n, config):
    if n == 2:
        raise RuntimeError("503 UNAVAILABLE")
    return ok_behaviour(n, config)


lines = []
client = FakeClient(flaky)
res = g.run(client, "m", fake_types, "SYS", "Q?", g.plan(1, True), out=lines.append)
check("503: continues with the next request", len(client.models.calls) == 3 and res[1]["error"] and not res[2]["error"])

# --- summarize / verdict ---
rows = [
    {"level": None, "seconds": 8.0, "thoughts": 300, "error": None},
    {"level": "minimal", "seconds": 3.0, "thoughts": 0, "error": None},
    {"level": None, "seconds": 6.0, "thoughts": 200, "error": None},
    {"level": "minimal", "seconds": 4.0, "thoughts": 0, "error": None},
    {"level": "minimal", "seconds": 99.0, "thoughts": 0, "error": "503"},
]
s = g.summarize(rows)
check("summarize: medians", s["default"]["seconds"] == 7.0 and s["minimal"]["seconds"] == 3.5 and s["minimal"]["n"] == 2)
v = " ".join(g.verdict(s))
check("verdict: thinking exists and minimal is much faster", "DOES think" in v and "Worth trying" in v)

s0 = g.summarize([{"level": None, "seconds": 3.6, "thoughts": 0, "error": None},
                  {"level": "minimal", "seconds": 3.5, "thoughts": 0, "error": None}])
v0 = " ".join(g.verdict(s0))
check("verdict: 0 thinking tokens -> not the reason", "NOT thinking" in v0 and "will not help" in v0)

s2 = g.summarize([{"level": None, "seconds": 5.0, "thoughts": 100, "error": None},
                  {"level": "minimal", "seconds": 4.8, "thoughts": 50, "error": None}])
check("verdict: tiny gain is not recommended", "Too small" in " ".join(g.verdict(s2)))
check("verdict: no data", "no conclusion" in " ".join(g.verdict({})))
check("verdict: default only", "No successful 'minimal'" in " ".join(g.verdict(g.summarize(rows[:1]))))

print(f"\n{passed} passed, {failed} failed")
if failed:
    raise SystemExit(1)
print("All gemini_speed_check logic tests passed.")
