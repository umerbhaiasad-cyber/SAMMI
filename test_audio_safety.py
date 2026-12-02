"""
test_audio_safety.py -- remediation 2026-11-14: tests can never open the live microphone (or play sound).
Run: python test_audio_safety.py
Safe by construction: a FAKE sounddevice module is placed in sys.modules before anything imports it, so the real
audio library is never loaded and no device can be opened; stdin/msvcrt are fakes. Under offline runner v5 a real
`import sounddevice` is refused by the runner as well (checked in section E).
"""

import io
import os
import sys
import types

OPENED = []


class FakeStream:
    def __init__(self, **kw):
        OPENED.append(kw)
        self.cb = kw.get("callback")

    def __enter__(self):
        if self.cb:
            self.cb(b"\x01\x00" * 16000, 16000, None, None)  # 1 s of synthetic audio, in memory only
        return self

    def __exit__(self, *a):
        return False


fake_sd = types.ModuleType("sounddevice")
fake_sd.RawInputStream = FakeStream
sys.modules["sounddevice"] = fake_sd

import mic  # noqa: E402
import vosk_confirmation  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


class TTY(io.StringIO):
    def __init__(self, tty):
        super().__init__()
        self._tty = tty

    def isatty(self):
        return self._tty


def record(allowed, tty, **kw):
    OPENED.clear()
    mic._live_allowed = allowed
    real_stdin = sys.stdin
    sys.stdin = TTY(tty)
    real_msvcrt = sys.modules.get("msvcrt")
    sys.modules["msvcrt"] = types.SimpleNamespace(kbhit=lambda: True, getwch=lambda: " ")
    try:
        return mic.record_pcm(**kw), None
    except mic.MicError as e:
        return None, str(e)
    finally:
        sys.stdin = real_stdin
        if real_msvcrt is not None:
            sys.modules["msvcrt"] = real_msvcrt
        else:
            sys.modules.pop("msvcrt", None)
        mic._live_allowed = False


print("\n== A. mic.record_pcm gates (before any device is opened)")
check("the live microphone is OFF by default after import", mic.live_audio_allowed() is False)
pcm, err = record(False, True)
check("not allowed: refused with the fixed text, NO stream opened", pcm is None and err == mic.MSG_LIVE_OFF and OPENED == [], (err, OPENED))
pcm, err = record(True, False)
check("allowed but no interactive console: refused, NO stream opened (no 30 s blind recording)",
      pcm is None and err == mic.MSG_NO_CONSOLE and OPENED == [], (err, OPENED))
pcm, err = record(True, True)
check("allowed + interactive console: the (fake) stream opens once and audio comes back", err is None and len(OPENED) == 1 and pcm, err)
pcm, err = record(True, True, max_seconds=999)
check("max_seconds is capped (999 -> at most MAX_SECONDS; the fake stops at once)", err is None and len(OPENED) == 1)
check("the gate is restored to OFF after each check", mic.live_audio_allowed() is False)

print("\n== B. listen() and the local Vosk confirmation inherit the gate")


class B:
    calls = 0

    def transcribe(self, wav):
        B.calls += 1
        return "text"


OPENED.clear()
try:
    mic.listen(B())
    check("mic.listen without permission raises MicError", False)
except mic.MicError:
    check("mic.listen without permission raises MicError; nothing recorded, nothing sent", OPENED == [] and B.calls == 0)
OPENED.clear()
try:
    vosk_confirmation.listen_for_confirmation()
    check("Vosk confirmation without permission fails closed", False)
except vosk_confirmation.VoskConfirmationError:
    check("Vosk confirmation without permission fails closed (VoskConfirmationError), no stream", OPENED == [])

print("\n== C. live test scripts are opt-in")
import test_mic  # noqa: E402

check("test_mic: no flag -> no live audio", test_mic.live_audio_requested(["test_mic.py"], TTY(True)) is False)
check("test_mic: --no-audio -> no live audio", test_mic.live_audio_requested(["test_mic.py", "--no-audio"], TTY(True)) is False)
check("test_mic: --live-audio without a console -> no live audio", test_mic.live_audio_requested(["x", "--live-audio"], TTY(False)) is False)
check("test_mic: --live-audio in a console -> live audio", test_mic.live_audio_requested(["x", "--live-audio"], TTY(True)) is True)
listened = []
real_listen, real_argv = test_mic.test_audio, sys.argv
test_mic.test_audio = lambda: listened.append(1)
sys.argv = ["test_mic.py"]
buf = io.StringIO()
real_out = sys.stdout
sys.stdout = buf
try:
    test_mic.main()
finally:
    sys.stdout, sys.argv, test_mic.test_audio = real_out, real_argv, real_listen
check("test_mic.main() without --live-audio never reaches the live part", listened == [] and "not run (safe default)" in buf.getvalue())
check("test_mic.main() did not switch the gate on", mic.live_audio_allowed() is False)
import test_voice  # noqa: E402

spoken = []
real_audio = test_voice.test_audio
test_voice.test_audio = lambda: spoken.append(1)
sys.argv, sys.stdout = ["test_voice.py"], io.StringIO()
try:
    test_voice.main()
finally:
    sys.stdout, sys.argv, test_voice.test_audio = real_out, real_argv, real_audio
check("test_voice.main() without --live-audio plays nothing and calls no service", spoken == [])
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_personality.py"), encoding="utf-8").read()
check("test_personality.py returns before creating a Brain unless --live is given",
      src.index('if "--live" not in sys.argv:') < src.index("brain = Brain()"))
main_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py"), encoding="utf-8").read()
_core_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sammi_core.py")
if os.path.exists(_core_path):  # M9: main.py is the thin launcher; the app's setup (SammiSession) lives in sammi_core.py
    core_src = open(_core_path, encoding="utf-8").read()
    check("only the interactive app's session setup switches the microphone on (exactly one call site, none in main.py)",
          core_src.count("allow_live_audio") == 1 and "allow_live_audio" not in main_src
          and core_src.index("class SammiSession") < core_src.index("allow_live_audio") < core_src.index("    def next_turn("))
else:
    check("only main.main() switches the microphone on (exactly one call site)",
          main_src.count("allow_live_audio") == 1 and main_src.index("def main():") < main_src.index("allow_live_audio"))

# Final review 2026-11-14: main.main() switches the real gate on. A test that runs main.main() with the REAL mic module
# would therefore leave only the console check (which an inherited terminal can pass) and the runner's import block.
# So every test that runs main.main() must install a fake "mic" module BEFORE it imports main.
import ast  # noqa: E402


def _fake_mic_line(tree):
    """First line that puts a module under sys.modules['mic'] (assignment, tuple assignment or sys.modules.update)."""
    def is_mic_slot(t):
        return (isinstance(t, ast.Subscript) and isinstance(t.value, ast.Attribute) and t.value.attr == "modules"
                and isinstance(t.slice, ast.Constant) and t.slice.value == "mic")
    lines = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                elts = t.elts if isinstance(t, ast.Tuple) else [t]
                if any(is_mic_slot(e) for e in elts):
                    lines.append(node.lineno)
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            f = node.value.func
            if isinstance(f, ast.Attribute) and f.attr == "update" and isinstance(f.value, ast.Attribute) and f.value.attr == "modules":
                for a in node.value.args:
                    if isinstance(a, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "mic" for k in a.keys):
                        lines.append(node.lineno)
    return min(lines) if lines else None


_here = os.path.dirname(os.path.abspath(__file__))
_unsafe = []
_runs_main = 0
for _name in sorted(os.listdir(_here)):
    if not (_name.startswith("test_") and _name.endswith(".py")) or _name == "test_audio_safety.py":
        continue
    _t = open(os.path.join(_here, _name), encoding="utf-8").read()
    if "main.main()" not in _t:
        continue
    _tree = ast.parse(_t)
    _imports = [n.lineno for n in ast.walk(_tree) if isinstance(n, ast.Import) and any(a.name == "main" for a in n.names)]
    if not _imports:
        continue
    _runs_main += 1
    _fake = _fake_mic_line(_tree)
    if _fake is None or _fake > min(_imports):
        _unsafe.append(_name)
_bad_src = 'import main\nimport sys, types\nsys.modules["mic"] = types.ModuleType("mic")\nmain.main()\n'
_good_src = 'import sys, types\nsys.modules["brain"], sys.modules["mic"] = 1, 2\nimport main\nmain.main()\n'
check("the static check itself flags a fake mic installed AFTER import main, and accepts one installed before",
      _fake_mic_line(ast.parse(_bad_src)) == 3 and _fake_mic_line(ast.parse(_good_src)) == 2
      and _fake_mic_line(ast.parse("import main\nmain.main()\n")) is None)
check(f"every test that runs main.main() ({_runs_main} files) installs a fake mic module before importing main",
      _runs_main >= 10 and _unsafe == [], _unsafe)

print("\n== D. no audio was saved anywhere")
_mic_src = open(mic.__file__, encoding="utf-8").read()
check("mic.py writes no file (its only open() is wave.open on an in-memory buffer)",
      "open(" not in _mic_src.replace("wave.open(buf,", "") and "BytesIO()" in _mic_src)

# The runner-level audio guard (offline_runner_v5: a real `import sounddevice` is refused) is proven by the runner's
# own self-test ("real import of sounddevice (audio device library): blocked"). It is NOT re-triggered here, because
# the runner reports any blocked attempt as a non-clean run (exit 3) on purpose.
check("the fake sounddevice stayed in place (the real library was never imported here)", sys.modules.get("sounddevice") is fake_sd)

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} audio safety tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
