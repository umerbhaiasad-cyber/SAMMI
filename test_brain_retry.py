"""
test_brain_retry.py -- remediation 2026-11-14: the Gemini retry / timeout policy and lazy loading in brain.py.
Run: python test_brain_retry.py
Safe: no network, no Gemini request, no waiting (time.sleep and time.monotonic are fakes). The REAL brain.Brain runs
against fake clients that raise the errors Gemini / httpx raise.
"""

import os
import sys
import types as pytypes

os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY") or "test-key-not-real"
os.environ.pop("SAMMI_THINKING", None)
os.environ.pop("SAMMI_GEMINI_TIMEOUT", None)

google_loaded_before = "google.genai" in sys.modules
import brain  # noqa: E402

LAZY_OK = not google_loaded_before and "google.genai" not in sys.modules
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


class Clock:
    def __init__(self):
        self.now, self.sleeps = 1000.0, []

    def monotonic(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s


clock = Clock()
brain.time = pytypes.SimpleNamespace(monotonic=clock.monotonic, sleep=clock.sleep)


# error classes named like the real ones (classification uses the class names and the status code)
class APIError(Exception):
    def __init__(self, code, text):
        super().__init__(f"{code} {text}")
        self.code = code


class ServerError(APIError):
    pass


class ClientError(APIError):
    pass


class TimeoutException(Exception):
    pass


class ReadTimeout(TimeoutException):
    pass


class ConnectTimeout(TimeoutException):
    pass


class ConnectError(Exception):
    pass


class FakeChat:
    def __init__(self, owner, history):
        self.owner, self.history = owner, list(history or [])

    def send_message(self, text):
        self.owner.calls += 1
        clock.now += self.owner.duration
        if self.owner.errors:
            e = self.owner.errors.pop(0)
            if e is not None:
                raise e
        self.history += [f"user:{text}", "model:ok"]
        return pytypes.SimpleNamespace(text="ok")

    def get_history(self, curated=True):
        return list(self.history)


class FakeClient:
    def __init__(self, errors, duration=0.5):
        self.errors, self.calls, self.duration = list(errors), 0, duration
        self.chats = pytypes.SimpleNamespace(create=lambda model, config, history=None: FakeChat(self, history))
        self.models = pytypes.SimpleNamespace(generate_content=self._gen)

    def _gen(self, **k):
        self.calls += 1
        clock.now += self.duration
        if self.errors:
            e = self.errors.pop(0)
            if e is not None:
                raise e
        return pytypes.SimpleNamespace(text="hello there")


def run(errors, duration=0.5, method="reply", thinking="minimal"):
    clock.sleeps.clear()
    b = brain.Brain(memory_text="")
    b.thinking_level = thinking
    b.client = FakeClient(errors, duration)
    start = clock.now
    try:
        out = b.reply("hi") if method == "reply" else (b.transcribe(b"RIFF") if method == "transcribe" else b.speech_text("x"))
        err = None
    except brain.BrainError as e:
        out, err = None, str(e)
    except Exception as e:  # noqa: BLE001  a raw SDK error escaping brain is reported (and fails a check), not a crash
        out, err = None, f"UNEXPECTED {type(e).__name__}: {e}"
    return {"calls": b.client.calls, "sleeps": list(clock.sleeps), "out": out, "err": err, "elapsed": clock.now - start, "brain": b}


print("\n== A. classification")
cases = [(ServerError(504, "DEADLINE_EXCEEDED"), "deadline"), (ServerError(503, "UNAVAILABLE"), "retry"),
         (ClientError(429, "RESOURCE_EXHAUSTED"), "retry"), (ServerError(500, "INTERNAL"), "fatal"),
         (ClientError(400, "INVALID_ARGUMENT bad request"), "fatal"), (ClientError(400, "thinking_level is not supported"), "thinking"),
         (ReadTimeout("The read operation timed out"), "uncertain"), (ConnectTimeout("connect timed out"), "connect"),
         (ConnectError("[Errno 11001] getaddrinfo failed"), "connect"), (RuntimeError("504 DEADLINE_EXCEEDED. {...}"), "deadline"),
         (RuntimeError("something with 429 inside but not a status"), "fatal"), (RuntimeError("The read operation timed out"), "uncertain")]
for err, want in cases:
    got = brain.classify_error(err)
    check(f"{type(err).__name__}({str(err)[:40]!r}) -> {want}", got == want, got)

print("\n== B. reply(): attempts, pauses, messages")
r = run([ServerError(504, "DEADLINE_EXCEEDED")] * 3)
check("504: exactly ONE attempt, no pause (never resent)", r["calls"] == 1 and r["sleeps"] == [], r)
check("504: a clear message that nothing was resent", "did not send it again" in r["err"] and "504" in r["err"], r["err"])
r = run([ReadTimeout("The read operation timed out")] * 3)
check("client timeout: ONE attempt (Gemini may already have it), no pause", r["calls"] == 1 and r["sleeps"] == [], r)
check("client timeout: message explains why it was not resent", "may already have received it" in r["err"])
r = run([ServerError(500, "INTERNAL")] * 3)
check("500: one attempt", r["calls"] == 1)
r = run([ServerError(503, "UNAVAILABLE")] * 5)
check("503 always: at most 2 attempts with a 2 s pause", r["calls"] == 2 and r["sleeps"] == [2.0], r)
check("503 always: busy message says how many tries", "tried 2 time" in r["err"], r["err"])
r = run([ClientError(429, "RESOURCE_EXHAUSTED")] * 5)
check("429 always: 2 attempts with a 5 s pause", r["calls"] == 2 and r["sleeps"] == [5.0], r)
r = run([ServerError(503, "UNAVAILABLE"), None])
check("503 then success: answer returned after 2 attempts", r["out"] == "ok" and r["calls"] == 2, r)
check("503 then success: the question is in the history once", r["brain"].history.count("user:hi") == 1, r["brain"].history)
r = run([ConnectError("[Errno 11001] getaddrinfo failed")] * 3)
check("connection error: 2 attempts (the request never left), 2 s pause", r["calls"] == 2 and r["sleeps"] == [2.0], r)
check("connection error: a no-connection message", "could not reach Gemini" in r["err"], r["err"])
r = run([ServerError(503, "UNAVAILABLE")] * 3, duration=14.0)
check("budget: a SLOW 503 (14 s) is not retried (14 + 2 > 15 s budget)", r["calls"] == 1 and r["sleeps"] == [], r)
r = run([ServerError(503, "UNAVAILABLE")] * 3, duration=29.0)
check("worst case stays bounded: one slow failure, no retry", r["calls"] == 1 and r["elapsed"] <= brain.DEFAULT_TIMEOUT_S, r["elapsed"])
r = run([ServerError(503, "UNAVAILABLE"), ServerError(503, "UNAVAILABLE")], duration=12.0)
check("budget: total time of a reply <= timeout + 15 s", r["elapsed"] <= brain.DEFAULT_TIMEOUT_S + brain.EXTRA_BUDGET_S, r["elapsed"])
r = run([ClientError(400, "thinking_level is not supported"), None])
check("thinking refused: retried once WITHOUT the thinking level, answer returned", r["out"] == "ok" and r["calls"] == 2
      and r["brain"].thinking_level is None and "did not accept" in r["brain"].thinking_warning, r)
r = run([ClientError(400, "thinking_level is not supported"), ServerError(504, "DEADLINE_EXCEEDED")])
check("thinking refused then 504: no further retry", r["calls"] == 2 and r["err"] and "504" in r["err"], r)
r = run([ClientError(400, "thinking bad"), ClientError(400, "thinking bad")], thinking=None)
check("'thinking' error with no thinking level set: fatal, one attempt", r["calls"] == 1, r)
# Final review 2026-11-14: the real maximum number of requests per reply (thinking refusal + one retry).
r = run([ClientError(400, "thinking_level is not supported"), ServerError(503, "UNAVAILABLE"), ServerError(503, "UNAVAILABLE"),
         ServerError(503, "UNAVAILABLE")])
check("worst request count: thinking 400 + 503 + 503 -> exactly 3 requests, one 2 s pause, then a clear error",
      r["calls"] == 3 and r["sleeps"] == [2.0] and r["err"] and "503/429" in r["err"], r)
r = run([ClientError(400, "thinking_level is not supported"), ClientError(400, "thinking_level is not supported")])
check("a second thinking refusal after the level was dropped is not retried again (2 requests)", r["calls"] == 2 and r["err"], r)
class WriteTimeout(TimeoutException):  # noqa: E302
    pass


check("WriteTimeout -> uncertain (the body may have reached Gemini; never resent)",
      brain.classify_error(WriteTimeout("The write operation timed out")) == "uncertain")
r = run([WriteTimeout("The write operation timed out")] * 3)
check("write timeout: ONE attempt, no pause", r["calls"] == 1 and r["sleeps"] == [], r)

print("\n== C. transcribe() (DISABLED since the final security remediation 2026-11-15) and speech_text()")
# Until 2026-11-15 these three checks covered the retry policy of Gemini audio transcription. Microphone audio is now
# never sent to Gemini (/mic uses local Vosk), so transcribe() must fail closed WITHOUT any request.
r = run([ServerError(503, "UNAVAILABLE"), None], method="transcribe")
check("transcribe is disabled: ZERO requests, fixed BrainError text, nothing returned",
      r["calls"] == 0 and r["out"] is None and r["err"] == brain.TRANSCRIBE_DISABLED, r)
r = run([None], method="transcribe")
check("transcribe stays disabled even when Gemini would succeed (no hidden cloud fallback)", r["calls"] == 0 and r["out"] is None, r)
b_t = brain.Brain()
try:
    b_t.transcribe(b"RIFF")
except Exception:  # noqa: BLE001  BrainError expected; anything else (e.g. a blocked network attempt) fails the check below
    pass
check("transcribe never creates a Gemini client", b_t._client is None)
r = run([ServerError(503, "UNAVAILABLE")] * 3, method="speech")
check("speech_text: no retry; failure returns None (speech skipped)", r["calls"] == 1 and r["out"] is None and r["err"] is None, r)

print("\n== D. timeout setting and lazy loading")
check("SAMMI_GEMINI_TIMEOUT parsing (valid / too small / too big / text)",
      [brain.read_timeout_seconds(v) for v in ("45", "5", "99", "abc", None)] == [45, 30, 30, 30, 30])
os.environ["SAMMI_GEMINI_TIMEOUT"] = "20"
check("the timeout setting reaches the Brain", brain.Brain().timeout_s == 20)
os.environ.pop("SAMMI_GEMINI_TIMEOUT", None)
check("importing brain does not load google-genai (startup speed)", LAZY_OK, (google_loaded_before, "google.genai" in sys.modules))
b = brain.Brain()
check("creating a Brain does not create a Gemini client", b._client is None)
check("the library's own retry stays off and the server deadline equals the timeout",
      "retry_options" not in brain.Brain.client.fget.__code__.co_names and "HttpOptions" in brain.Brain.client.fget.__code__.co_names)

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} brain retry tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
