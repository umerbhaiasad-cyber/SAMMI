"""
test_local_tts.py -- 2026-11-26 laptop voice (Piper "Jenny" in a separate venv): local_tts.py, local_tts_worker.py and
how sammi_core uses it. Run: python test_local_tts.py
Safe: no real voice process is started (a fake process answers), nothing is played, nothing goes online.
"""

import contextlib
import hashlib
import io
import json
import os
import queue
import sys
import tempfile
import threading
from pathlib import Path
from unittest import mock


class _Blocker:
    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in {"sherpa_onnx", "_sherpa_onnx", "sounddevice", "_sounddevice"}:
            raise ImportError(f"blocked in tests: {name}")
        return None


sys.meta_path.insert(0, _Blocker())

import local_tts  # noqa: E402
import local_tts_worker as worker_mod  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


class FakeProc:
    """Stands in for the venv voice process: answers each request line, writing a small WAV into the out folder."""

    def __init__(self, args, ready=True, fail_on=(), silent_on=(), **kw):
        self.args, self.out_dir = args, args[-1]
        self.lines = queue.Queue()
        self.requests, self.killed = [], False
        self.fail_on, self.silent_on = set(fail_on), set(silent_on)
        self.lines.put(json.dumps({"ready": ready, "sample_rate": 22050}) + "\n")
        fake = self

        class In:
            def write(self, line):
                req = json.loads(line)
                fake.requests.append(req)
                n = len(fake.requests)
                if n in fake.silent_on:
                    return
                if n in fake.fail_on:
                    fake.lines.put(json.dumps({"ok": False, "error": "x"}) + "\n")
                    return
                Path(fake.out_dir, req["out"]).write_bytes(b"RIFF fake wav")
                fake.lines.put(json.dumps({"ok": True, "seconds": 1.0}) + "\n")

            def flush(self):
                pass

        self.stdin = In()

    @property
    def stdout(self):
        while True:
            line = self.lines.get()
            if line is None:
                return
            yield line

    def kill(self):
        self.killed = True
        self.lines.put(None)


def popen_factory(**options):
    made = []

    def popen(args, **kw):
        proc = FakeProc(args, **options)
        made.append(proc)
        return proc
    return popen, made


def fresh_state():
    local_tts.stop()
    local_tts._state["status"] = local_tts.OFF


print("\n== A. the worker's request check (runs in the venv; the check itself is plain Python)")
OUT = tempfile.mkdtemp(prefix="sammi_tts_test_")
ok = worker_mod.check_request(json.dumps({"text": "Hello.", "out": "sammi_tts_1.wav"}), OUT)
check("a good request -> text and a path inside the private folder", ok == ("Hello.", os.path.join(OUT, "sammi_tts_1.wav")))
for label, line in (("broken JSON", "{x"), ("not an object", "[1]"), ("no text", json.dumps({"out": "sammi_tts_1.wav"})),
                    ("empty text", json.dumps({"text": "  ", "out": "sammi_tts_1.wav"})),
                    ("too long text", json.dumps({"text": "a" * 2001, "out": "sammi_tts_1.wav"})),
                    ("a path instead of a name", json.dumps({"text": "Hi", "out": "..\\..\\evil.wav"})),
                    ("an absolute path", json.dumps({"text": "Hi", "out": "C:\\Windows\\x.wav"})),
                    ("another file type", json.dumps({"text": "Hi", "out": "sammi_tts_1.exe"}))):
    check(f"refused: {label}", worker_mod.check_request(line, OUT)[0] is None)
check("the worker imports the voice library only inside main() (SAMMI can import it safely)",
      "import sherpa_onnx" in Path(worker_mod.__file__).read_text(encoding="utf-8").split("def main(")[1])

print("\n== B. the model files are checked before anything starts")
tmp = Path(tempfile.mkdtemp(prefix="sammi_tts_files_"))
(tmp / "espeak-ng-data").mkdir()
(tmp / "m.onnx").write_bytes(b"model")
py = tmp / "python.exe"
py.write_bytes(b"x")
good = {"m.onnx": hashlib.sha256(b"model").hexdigest().upper()}
check("all present and unchanged -> ok", local_tts.files_ok(tmp, py, local_tts.WORKER, good))
check("a changed model file -> not ok", not local_tts.files_ok(tmp, py, local_tts.WORKER, {"m.onnx": "0" * 64}))
check("no venv Python -> not ok", not local_tts.files_ok(tmp, tmp / "nope.exe", local_tts.WORKER, good))
check("no espeak data folder -> not ok", not local_tts.files_ok(tmp / "missing", py, local_tts.WORKER, good))
check("the real pins are SHA-256 hex", all(len(v) == 64 for v in local_tts.MODEL_FILES.values()))

print("\n== C. starting")
fresh_state()
popen, made = popen_factory()
check("files ok + the process says ready -> READY", local_tts.start(popen=popen, check=lambda: True) and local_tts.ready())
check("...it runs the venv Python in isolated mode with the worker, the model folder and a private temp folder",
      made and made[0].args[0] == str(local_tts.VENV_PYTHON) and made[0].args[1] == "-I"
      and made[0].args[2] == str(local_tts.WORKER) and os.path.isdir(made[0].out_dir))
out_dir = made[0].out_dir
local_tts.stop()
check("stop ends the process and removes the temp folder", made[0].killed and not os.path.exists(out_dir) and not local_tts.ready())
fresh_state()
check("changed or missing files -> FAILED, no process", not local_tts.start(popen=popen, check=lambda: False)
      and local_tts.status() == local_tts.FAILED and len(made) == 1)
fresh_state()
with mock.patch.dict(os.environ, {"SAMMI_VOICE_ENGINE": "edge"}):
    check("SAMMI_VOICE_ENGINE=edge -> the laptop voice is not used", not local_tts.start(popen=popen, check=lambda: True)
          and len(made) == 1)
fresh_state()
popen2, made2 = popen_factory(ready=False)
check("the process says it could not load -> FAILED and it is stopped", not local_tts.start(popen=popen2, check=lambda: True)
      and made2[0].killed and local_tts.status() == local_tts.FAILED)

print("\n== D. speaking")
fresh_state()
popen, made = popen_factory()
local_tts.start(popen=popen, check=lambda: True)
played = []
local_tts.speak("Hello there, I am Sammy. This is the second sentence of a long reply. " * 3,
                play=lambda p: played.append((Path(p).name, Path(p).read_bytes())))
check("pieces are made and played in order", [n for n, _ in played] == [r["out"] for r in made[0].requests]
      and len(played) >= 2, played)
check("...each played file is deleted afterwards", not any(Path(made[0].out_dir, n).exists() for n, _ in played))
check("...the text sent is the cleaned speech text only", all(set(r) == {"text", "out"} for r in made[0].requests))
local_tts.stop()

fresh_state()
popen, made = popen_factory(fail_on={1})
local_tts.start(popen=popen, check=lambda: True)
try:
    local_tts.speak("First piece fails here.", play=lambda p: None)
    raised = False
except local_tts.LocalTtsError:
    raised = True
check("a failure BEFORE anything was played -> LocalTtsError (the caller uses the online voice), voice switched off",
      raised and local_tts.status() == local_tts.FAILED)

fresh_state()
popen, made = popen_factory(fail_on={2})
local_tts.start(popen=popen, check=lambda: True)
played = []
try:
    local_tts.speak("This is the first part of a long answer that needs pieces. " * 4, play=played.append)
    raised = False
except local_tts.LocalTtsError:
    raised = True
check("a failure AFTER the first piece played -> stops quietly (nothing is said twice), voice switched off",
      not raised and len(played) == 1 and local_tts.status() == local_tts.FAILED)

fresh_state()
popen, made = popen_factory(silent_on={1})
local_tts.start(popen=popen, check=lambda: True)
with mock.patch.object(local_tts, "REQUEST_TIMEOUT", 0.3):
    try:
        local_tts.speak("Nobody answers.", play=lambda p: None)
        raised = False
    except local_tts.LocalTtsError:
        raised = True
check("the process stops answering -> timeout -> LocalTtsError, voice switched off", raised and local_tts.status() == local_tts.FAILED)

fresh_state()
try:
    local_tts.speak("Hi.", play=lambda p: None)
    raised = False
except local_tts.LocalTtsError:
    raised = True
check("not ready -> LocalTtsError at once (no waiting)", raised)

print("\n== E. how SAMMI uses it (sammi_core._speak)")
import sammi_core  # noqa: E402

calls = []
with mock.patch.object(sammi_core.local_tts, "ready", lambda: True), \
     mock.patch.object(sammi_core.local_tts, "speak", lambda t: calls.append(("local", t))), \
     mock.patch.object(sammi_core.voice_fast, "speak_chunked", lambda t: calls.append(("edge", t))):
    sammi_core._speak("Opening Chrome.", False)
    check("Jenny ready -> the laptop voice speaks; the online voice is not used", calls == [("local", "Opening Chrome.")])
    calls.clear()
    with mock.patch.object(sammi_core.voice, "speak", lambda t: calls.append(("edge-urdu", t))):
        sammi_core._speak("urdu text", True)
    check("Urdu mode -> the online voice (Jenny speaks English only)", calls == [("edge-urdu", "urdu text")])
calls.clear()


def broken(text):
    raise local_tts.LocalTtsError("x")


out = io.StringIO()
with mock.patch.object(sammi_core.local_tts, "ready", lambda: True), mock.patch.object(sammi_core.local_tts, "speak", broken), \
     mock.patch.object(sammi_core.voice_fast, "speak_chunked", lambda t: calls.append(("edge", t))), \
     mock.patch.object(sammi_core.interaction, "show", lambda *a, **k: out.write(" ".join(str(x) for x in a))):
    sammi_core._speak("Hello.", False)
check("the laptop voice fails before speaking -> the online voice says it, with a short note",
      calls == [("edge", "Hello.")] and local_tts.MSG_FAILED in out.getvalue(), (calls, out.getvalue()))
calls.clear()
with mock.patch.object(sammi_core.local_tts, "ready", lambda: False), \
     mock.patch.object(sammi_core.voice_fast, "speak_chunked", lambda t: calls.append(("edge", t))):
    sammi_core._speak("Hello.", False)
check("not ready yet (first seconds after start) -> the online voice", calls == [("edge", "Hello.")])
src = Path(sammi_core.__file__).read_text(encoding="utf-8")
check("the laptop voice is started only next to the warm-up, i.e. only in the real app (gmail_send.live_allowed)",
      src.count("local_tts.start_in_background()") == 1
      and src.index("if voice_on and gmail_send.live_allowed():") < src.index("local_tts.start_in_background()"))
check("SAMMI's close() stops the voice process", "local_tts.stop()" in src.split("    def close(self):")[1].split("def main(")[0])

fresh_state()
print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} local voice tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
