"""
test_interaction.py -- M9 (2026-11-17): the interaction layer (interaction.py) and the architecture rules of M9.
Run: python test_interaction.py
Safe: no console is needed (input/print are patched or captured), no microphone, no network, no files written.
"""

import ast
import builtins
import contextlib
import io
import sys
from pathlib import Path
from unittest import mock

import interaction as ix

passed = failed = 0
HERE = Path(__file__).resolve().parent


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


print("\n== A. kinds")
check("exactly the five question kinds", ix.ASK_KINDS == {"COMMAND", "YES_NO", "PERMISSION", "TYPED_YES", "TYPED_YES_NO_CANCEL"})
check("typed-only kinds are TYPED_YES and TYPED_YES_NO_CANCEL", ix.TYPED_ONLY_KINDS == {ix.TYPED_YES, ix.TYPED_YES_NO_CANCEL})
check("output kinds: SCREEN_ONLY and SPOKEN", ix.OUTPUT_KINDS == {ix.SCREEN_ONLY, ix.SPOKEN})
check("sources: TYPED, MIC, WAKE; MIC and WAKE are voice", {ix.TYPED, ix.MIC, ix.WAKE} == {"TYPED", "MIC", "WAKE"}
      and ix.VOICE_SOURCES == {ix.MIC, ix.WAKE})

print("\n== B. TerminalUI reproduces print()/input() exactly")
ix.set_ui(None)
check("the default interface is the terminal", isinstance(ix.get_ui(), ix.TerminalUI))
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ix.show("SAMMI: hi\n")
    ix.show()
    ix.show("a", "b", sep="-", end="!")
    ix.show("x", kind="NOT_A_KIND")
check("show() prints exactly like print() (text, empty line, sep/end)", buf.getvalue() == "SAMMI: hi\n\n\na-b!x\n", repr(buf.getvalue()))
calls = []
with mock.patch("builtins.print", side_effect=lambda *a, **k: calls.append(k)):
    ix.show("SAMMI: still thinking...\n", flush=True)
    ix.show("x")
check("flush is passed on exactly like print(flush=...) (the 'still thinking' notice relies on it)",
      calls == [{"sep": " ", "end": "\n", "flush": True}, {"sep": " ", "end": "\n", "flush": False}], calls)
seen = []
with mock.patch("builtins.input", side_effect=lambda p="": seen.append(p) or "yes"):
    check("ask() uses input() with the exact prompt and returns the raw answer",
          ix.ask(ix.PERMISSION, "SAMMI: ok? (yes/no): ") == "yes" and seen == ["SAMMI: ok? (yes/no): "])
for exc in (EOFError, KeyboardInterrupt):
    with mock.patch("builtins.input", side_effect=exc):
        try:
            ix.ask(ix.YES_NO, "q")
            check(f"{exc.__name__} passes through", False)
        except exc:
            check(f"{exc.__name__} from the terminal passes through unchanged (callers cancel/exit as before)", True)
with mock.patch("builtins.input", side_effect=lambda p="": "yes"):  # if the refusal ever broke, this would answer
    try:
        ix.ask("SOMETHING", "q")
        check("an unknown question kind is refused (no default question exists)", False, "it was asked and answered")
    except ValueError:
        check("an unknown question kind is refused (no default question exists)", True)
check("TerminalUI wake options are empty (wake.py keeps its console defaults incl. the M8 key flush)", ix.wake_options() == {})

print("\n== C. broken or missing interfaces never produce an answer")


class Broken(ix.UserInterface):
    pass


ix.set_ui(Broken())
for kind in ix.ASK_KINDS:
    try:
        ix.ask(kind, "q")
        check(f"{kind}: missing ask -> no answer", False)
    except EOFError:
        pass
check("a UserInterface without ask() -> EOFError for every kind (never a yes)", True)


class Weird(ix.FakeUI):
    def ask(self, kind, prompt):
        return 1


ix.set_ui(Weird())
try:
    ix.ask(ix.TYPED_YES, "q")
    check("non-text answer refused", False)
except EOFError:
    check("a non-text answer -> EOFError", True)


class ShowFails(ix.FakeUI):
    def __init__(self, answers=()):
        super().__init__(answers)
        self.fail = True

    def show(self, *a, **k):
        if self.fail:
            raise RuntimeError("screen gone")
        super().show(*a, **k)


ui = ShowFails(["yes", "yes"])
ix.set_ui(ui)
ix.show("To be deleted: draft 1")
try:
    ix.ask(ix.TYPED_YES_NO_CANCEL, "Delete?")
    check("question blocked after failed output", False)
except EOFError:
    check("if the preview could not be shown, the next question is NOT asked (EOFError) -> nothing approved blind", ui.questions() == [])
ui.fail = False
ix.show("ok")
check("after output works again, questions are asked again", ix.ask(ix.YES_NO, "again?") == "yes")
ix.set_ui(Broken())
ix.show("text")  # never raises
check("show() never crashes the core when the interface fails", True)
ix.set_ui(None)

print("\n== D. FakeUI")
f = ix.FakeUI(["a", ix.FakeUI.CANCEL, ix.FakeUI.NO_ANSWER])
ix.set_ui(f)
check("scripted answers in order", ix.ask(ix.COMMAND, "Umer: ") == "a")
try:
    ix.ask(ix.YES_NO, "q")
    check("CANCEL", False)
except KeyboardInterrupt:
    check("CANCEL -> KeyboardInterrupt", True)
for _ in range(2):
    try:
        ix.ask(ix.YES_NO, "q")
        check("NO_ANSWER/empty", False)
    except EOFError:
        pass
check("NO_ANSWER and an empty script -> EOFError", True)
ix.show("hello", kind=ix.SPOKEN)
check("events record kind and text", ("show", ix.SPOKEN, "hello\n") in f.events and f.questions(ix.COMMAND) == ["Umer: "])
opts = ix.wake_options()
check("FakeUI gives wake.listen an output and a stop check", set(opts) == {"out", "keypressed"} and opts["keypressed"]() is False)
ix.set_ui(None)

print("\n== E. M9 architecture rules (static)")
core = ast.parse((HERE / "sammi_core.py").read_text(encoding="utf-8"))
calls = {n.func.id for n in ast.walk(core) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
attrs = {n.attr for n in ast.walk(core) if isinstance(n, ast.Attribute)}
imports = {a.name.split(".")[0] for n in ast.walk(core) if isinstance(n, ast.Import) for a in n.names} | \
          {(n.module or "").split(".")[0] for n in ast.walk(core) if isinstance(n, ast.ImportFrom)}
check("sammi_core calls neither print() nor input()", not ({"print", "input"} & calls), {"print", "input"} & calls)
check("sammi_core has no console access (msvcrt, kbhit, getwch, isatty, sys.stdin/stdout)",
      "msvcrt" not in imports and not ({"kbhit", "getwch", "isatty", "stdin", "stdout"} & attrs), {"kbhit", "getwch", "isatty", "stdin", "stdout"} & attrs)
check("sammi_core uses the interaction layer", "interaction" in imports and {"_out", "_ask"} <= {n.name for n in core.body if isinstance(n, ast.FunctionDef)})
ui_src = ast.parse((HERE / "interaction.py").read_text(encoding="utf-8"))
ui_calls = {ast.unparse(n.func) for n in ast.walk(ui_src) if isinstance(n, ast.Call)}
check("interaction.py touches the console only through builtins.print / builtins.input (TerminalUI)",
      {"builtins.print", "builtins.input"} <= ui_calls and not ({"print", "input"} & {c for c in ui_calls}))
mtree = ast.parse((HERE / "main.py").read_text(encoding="utf-8"))
mcalls = {ast.unparse(n.func) for n in ast.walk(mtree) if isinstance(n, ast.Call)}
check("main.py is the thin launcher: no functions, no print/input, only sammi_core.main()",
      not any(isinstance(n, (ast.FunctionDef, ast.ClassDef)) for n in mtree.body) and mcalls == {"sammi_core.main"}, mcalls)
for name in ("mic.py", "vosk_confirmation.py"):
    check(f"{name} does not import the interaction layer (protected modules untouched by M9)",
          "interaction" not in (HERE / name).read_text(encoding="utf-8"))

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} interaction tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
