"""
test_main_files.py -- Milestone 6.1 Phase B: /folders and read-only file search inside the REAL main() chat loop.

Run:  python test_main_files.py
Safe: brain, mic, Vosk and tools are fakes; the REAL file_manager searches a temporary folder tree (a fake home in
%TEMP%); permissions and the action log live in temporary folders; speaking is recorded only. No real Documents,
no network, no Gemini. Every check that matters for privacy looks at what was SPOKEN and what reached the fake brain.
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import action_log as real_action_log
import file_manager
import memory
import permissions as real_permissions
import settings

BRAIN_INSTANCES = []
VOICE_TEXT = ""


class BrainError(Exception):
    pass


class FakeBrain:
    def __init__(self, memory_text=""):
        BRAIN_INSTANCES.append(self)
        self.reply_calls, self.speech_calls, self.transcribe_calls, self.thinking_warning = [], [], 0, ""

    def reply(self, text):
        self.reply_calls.append(text)
        return "Brain answer."

    def transcribe(self, _wav):
        self.transcribe_calls += 1
        return VOICE_TEXT

    def speech_text(self, text):
        self.speech_calls.append(text)
        return text

    def set_memory(self, text):
        pass


fake_brain = types.ModuleType("brain")
fake_brain.Brain, fake_brain.BrainError = FakeBrain, BrainError
fake_mic = types.ModuleType("mic")
fake_mic.MicError = type("MicError", (Exception,), {})
fake_mic.listen = lambda brain: brain.transcribe(b"wav")
fake_vosk = types.ModuleType("vosk_confirmation")
fake_vosk.listen_for_confirmation = lambda: "yes"
fake_tools = types.ModuleType("tools")
fake_tools.APPS = {}
fake_tools.match_action = lambda text: None
fake_tools.run_action = lambda action: (True, "ran")
fake_tools.extract_app_name = lambda text: None
fake_tools.validate_installed_target = lambda *a, **k: (False, "no", None)
fake_tools.find_installed_app = lambda q: types.SimpleNamespace(ok=False, status="not_found", action_id=None, label=None,
                                                                target=None, reason="no", candidates=())
fake_tools.open_installed_app = lambda *a, **k: (False, "no")
sys.modules["brain"], sys.modules["mic"], sys.modules["vosk_confirmation"], sys.modules["tools"] = fake_brain, fake_mic, fake_vosk, fake_tools

import main  # noqa: E402
import voice  # noqa: E402
import voice_fast  # noqa: E402

passed = failed = 0
REAL_VALIDATE, REAL_SEARCH = file_manager.validate_folder, file_manager.search


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def section(title):
    print(f"\n== {title}")


class World:
    """A temporary fake home with files to find, SAMMI-protected folders and a junction."""

    def __init__(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sammi_mf_test_"))
        self.home = os.path.join(self.tmp, "home")
        self.data = os.path.join(self.tmp, "data")  # permissions, log, settings, memory
        os.makedirs(self.data)
        self.links = []
        for rel in ("Documents\\CV\\Resume_2026.docx", "Documents\\Old\\resume_draft.txt", "Documents\\notes.txt",
                    "Documents\\SAMMI\\resume_secret.txt", "Desktop\\resume desk.txt", "AppData\\Local\\resume_app.txt",
                    "Downloads\\SAMMI_Vosk_POC\\resume_model.txt"):
            path = os.path.join(self.home, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            Path(path).write_bytes(b"")
        import _winapi
        link = os.path.join(self.home, "DocsLink")
        _winapi.CreateJunction(os.path.join(self.home, "Documents"), link)
        self.links.append(link)

    def p(self, *parts):
        return os.path.join(self.home, *parts)

    def close(self):
        for link in self.links:
            try:
                os.rmdir(link)
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)


class Session:
    pass


def run_session(world, lines, voice_text="", speech="en"):
    global VOICE_TEXT
    VOICE_TEXT = voice_text
    BRAIN_INSTANCES.clear()
    s = Session()
    s.prompts, s.spoken = [], []
    typed = iter(list(lines) + ["exit"])

    def input_line(prompt=""):
        s.prompts.append(prompt)
        return next(typed, "exit")

    main.voice_on = True
    main.fast_ok = True
    out = io.StringIO()
    data = Path(world.data)
    validate = lambda path, *a, **k: REAL_VALIDATE(path, world.home, {}, world.p("project_x"))  # noqa: E731
    search = lambda folders, query, *a, **k: REAL_SEARCH(folders, query, world.home, {}, world.p("project_x"))  # noqa: E731
    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(settings, "DEFAULT_PATH", data / "sammi_settings.json"))
        st.enter_context(mock.patch.object(memory, "DEFAULT_PATH", data / "sammi_memory.json"))
        st.enter_context(mock.patch.object(real_permissions, "DEFAULT_PATH", data / "sammi_permissions.json"))
        st.enter_context(mock.patch.object(real_action_log, "DEFAULT_PATH", data / "sammi_action_log.json"))
        st.enter_context(mock.patch.object(file_manager, "validate_folder", validate))
        st.enter_context(mock.patch.object(file_manager, "search", search))
        st.enter_context(mock.patch.object(voice_fast, "speak_chunked", side_effect=lambda text, synth=None, play=None: s.spoken.append(text) or {}))
        st.enter_context(mock.patch.object(voice, "speak", side_effect=lambda text: s.spoken.append(text)))
        st.enter_context(mock.patch.dict(os.environ, {"SAMMI_VOICE": "", "SAMMI_SPEECH": speech, "SAMMI_FAST_VOICE": "1"}))
        st.enter_context(mock.patch("builtins.input", side_effect=input_line))
        st.enter_context(contextlib.redirect_stdout(out))
        main.main()
    VOICE_TEXT = ""
    s.out = out.getvalue()
    s.brain = BRAIN_INSTANCES[-1]
    return s


def rows(world, prefix=""):
    path = Path(world.data) / "sammi_action_log.json"
    if not path.exists():
        return []
    return [(r["action_id"], r["level"], r["result"]) + ((r["event_type"],) if r.get("event_type") else ())
            for r in real_action_log.ActionLog(path).entries() if r["action_id"].startswith(prefix)]


def folders_on_disk(world):
    path = Path(world.data) / "sammi_permissions.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {e["action_id"]: e["target"] for e in data["trusted_actions"] if e["action_id"].startswith("folder_access:")}


def leaks(s, extra=()):
    """Names, aliases or paths that reached speech or the brain."""
    bad = ["resume", "Resume", "notes", "docs", "desk", "Documents", "Desktop", "\\", ":\\"] + list(extra)
    heard = s.spoken + s.brain.speech_calls + s.brain.reply_calls
    return [b for b in bad for h in heard if b in h]


def asked(s):
    return [x for x in s.prompts if x != "Umer: "]


# ---- tests ---------------------------------------------------------------------------------------
def test_add_and_list():
    section("A. /folders add (typed YES), /folders list")
    w = World()
    try:
        s = run_session(w, ["/folders", f"/folders add docs {w.p('Documents')}", "YES", "/folders"])
        q = asked(s)
        check("adding asks once, showing the real folder path and the privacy note",
              len(q) == 1 and w.p("Documents") in q[0] and "Type YES" in q[0] and "nothing is sent to Gemini" in q[0], str(q))
        check("the folder is saved as folder_access:docs", folders_on_disk(w) == {"folder_access:docs": w.p("Documents")})
        check("audited: GRANT PENDING then SUCCESS", rows(w, "folder_access") == [("folder_access:docs", "PERMISSION", "PENDING", "GRANT"),
                                                                                   ("folder_access:docs", "PERMISSION", "SUCCESS", "GRANT")], str(rows(w)))
        check("/folders lists it on screen", f"  docs: {w.p('Documents')}" in s.out)
        check("spoken replies never contain the folder name or path", not leaks(s), str(leaks(s)))
        check("Gemini never asked", s.brain.reply_calls == [])
    finally:
        w.close()
    w = World()
    try:
        s = run_session(w, [f"/folders add docs {w.p('Documents')}", "no", f"/folders add docs {w.p('Documents')}", "yes please"])
        check("anything but YES does not authorize (and writes no grant)", folders_on_disk(w) == {} and rows(w, "folder_access") == [])
    finally:
        w.close()


def test_add_refused():
    section("B. /folders add refuses unsafe folders before asking anything")
    w = World()
    try:
        cmds = [f"/folders add a {w.p('AppData', 'Local')}", f"/folders add b {w.p('Documents', 'SAMMI')}",
                f"/folders add c {w.p('Downloads', 'SAMMI_Vosk_POC')}", f"/folders add d {w.tmp}", f"/folders add e {w.home}",
                f"/folders add f {w.p('DocsLink')}", f"/folders add g {w.p('Nope')}", f"/folders add all {w.p('Desktop')}",
                f"/folders add Bad*Name {w.p('Desktop')}", "/folders add onlyname", f"/folders add h {w.p('Documents')}\\..\\Desktop"]
        s = run_session(w, cmds)
        check("no question was asked for any unsafe folder", asked(s) == [], str(asked(s)))
        check("nothing was authorized and no grant was logged", folders_on_disk(w) == {} and rows(w, "folder_access") == [])
        for text in (file_manager.R_APPDATA, file_manager.R_PROTECTED, file_manager.R_OUTSIDE, file_manager.R_UNSAFE, file_manager.R_MISSING):
            check(f"explains: {text[:50]}", text in s.out)
        s = run_session(w, [f"/folders add docs {w.p('Documents')}", "YES", f"/folders add docs {w.p('Desktop')}",
                            f"/folders add other {w.p('DOCUMENTS')}"])
        check("same name twice and same folder twice are refused without asking again",
              len(asked(s)) == 1 and folders_on_disk(w) == {"folder_access:docs": w.p("Documents")})
    finally:
        w.close()


def test_find():
    section("C. find files: read-only, results on screen, counts spoken, logged as TRUSTED")
    w = World()
    try:
        s = run_session(w, ["find files resume"])
        check("no folder authorized: refused without a question, logged DENIED",
              asked(s) == [] and real_permissions.NO_FOLDERS_REASON in s.out and rows(w, "folder_search") == [("folder_search:all", "DENIED", "DENIED")])
        s = run_session(w, [f"/folders add docs {w.p('Documents')}", "YES", f"/folders add desk {w.p('Desktop')}", "YES",
                            "find files resume", "find files resume in docs", "/find notes", "find files resume in nope"])
        out = s.out
        check("results are printed on screen with folder name and relative path",
              "docs\\CV\\Resume_2026.docx" in out and "docs\\Old\\resume_draft.txt" in out and "desk\\resume desk.txt" in out)
        check("SAMMI's protected folder, AppData and Downloads\\SAMMI_* are never searched or shown",
              "resume_secret" not in out and "resume_app" not in out and "resume_model" not in out)
        check("the spoken reply is counts only", "I found 3 matches. They are on screen." in s.spoken, str(s.spoken))
        check("'in docs' searches only that folder", "I found 2 matches. They are on screen." in s.spoken)
        check("/find works too", "I found 1 match. They are on screen." in s.spoken)
        check("nothing spoken or sent to the brain contains a file name, folder name or path", not leaks(s), str(leaks(s)))
        check("Gemini never asked", s.brain.reply_calls == [])
        check("logged as TRUSTED folder_search:all / :docs (PENDING then SUCCESS); unknown folder DENIED; no query or path in the log",
              rows(w, "folder_search") == [("folder_search:all", "DENIED", "DENIED"),  # from the first session above
                                           ("folder_search:all", "TRUSTED", "PENDING"), ("folder_search:all", "TRUSTED", "SUCCESS"),
                                           ("folder_search:docs", "TRUSTED", "PENDING"), ("folder_search:docs", "TRUSTED", "SUCCESS"),
                                           ("folder_search:all", "TRUSTED", "PENDING"), ("folder_search:all", "TRUSTED", "SUCCESS"),
                                           ("folder_search:nope", "DENIED", "DENIED")], str(rows(w, "folder_search")))
        log_text = (Path(w.data) / "sammi_action_log.json").read_text(encoding="utf-8")
        check("the action log file contains no file name, query or folder path",
              not any(x in log_text for x in ("resume", "Resume", "notes", w.home.replace("\\", "\\\\"), "Documents")), "log leaked")
        s = run_session(w, ["find files *.txt", "find files", "search files resume"])
        check("a query with symbols is refused politely", file_manager.spoken_summary(None) in s.out)
        check("'find files' alone gives the help", main.FIND_HELP in s.out)
        check("'search files <words>' also searches", "I found 3 matches. They are on screen." in s.spoken)
    finally:
        w.close()


def test_safety_at_search_time():
    section("D. folders are re-checked at search time")
    w = World()
    try:
        run_session(w, [f"/folders add docs {w.p('Documents')}", "YES"])
        os.rename(w.p("Documents"), w.p("Documents_moved"))
        s = run_session(w, ["find files resume"])
        check("an authorized folder that disappeared is not searched; the spoken reply says a folder failed the check",
              any("failed the safety check" in x for x in s.spoken) and "Not searched (failed the safety check): docs" in s.out)
        os.rename(w.p("Documents_moved"), w.p("Documents"))
        perm = Path(w.data) / "sammi_permissions.json"
        data = json.loads(perm.read_text(encoding="utf-8"))
        data["trusted_actions"].append({"action_id": "folder_access:evil", "approved_at": "2026-11-11 12:00:00", "source": "user",
                                        "target": w.p("Documents", "SAMMI")})
        perm.write_text(json.dumps(data), encoding="utf-8")
        s = run_session(w, ["find files resume"])
        check("a hand-added grant for SAMMI's own folder is refused by the disk check before searching",
              "resume_secret" not in s.out and "evil" in s.out and "Not searched" in s.out)
    finally:
        w.close()


def test_remove_untrust_reset():
    section("E. /folders remove, /untrust and /permission-reset take folders away")
    w = World()
    try:
        s = run_session(w, [f"/folders add docs {w.p('Documents')}", "YES", "/folders remove docs", "find files resume", "/folders remove docs"])
        check("removed at once and saved", folders_on_disk(w) == {} and real_permissions.NO_FOLDERS_REASON in s.out)
        check("audited: REVOKE PENDING then SUCCESS", ("folder_access:docs", "PERMISSION", "SUCCESS", "REVOKE") in rows(w, "folder_access"))
        check("removing it again is answered politely", "There is no authorized folder with that name" in s.out)
        s = run_session(w, [f"/folders add docs {w.p('Documents')}", "YES", "/untrust 1"])
        check("/untrust <n> removes a folder", folders_on_disk(w) == {})
        s = run_session(w, [f"/folders add docs {w.p('Documents')}", "YES", "/permission-reset", "yes"])
        check("/permission-reset removes folders", folders_on_disk(w) == {})
    finally:
        w.close()


def test_voice_refused():
    section("F. /mic: file commands are refused (Gemini transcribed them); nothing is searched or changed")
    w = World()
    try:
        run_session(w, [f"/folders add docs {w.p('Documents')}", "YES"])
        before = rows(w)
        for spoken in ("find files resume", "/find resume", f"/folders add desk {w.p('Desktop')}", "/folders remove docs",
                       "search my files for resume", "/folders"):
            s = run_session(w, ["/mic"], voice_text=spoken)
            check(f"voice {spoken[:30]!r}: refused with the explanation, no question, no search",
                  main.MIC_FILE_REFUSAL in s.spoken and asked(s) == [] and "Search results" not in s.out)
            check("...nothing new in the action log, folders unchanged, nothing sent to the brain as a reply",
                  rows(w) == before and folders_on_disk(w) == {"folder_access:docs": w.p("Documents")} and s.brain.reply_calls == [])
        s = run_session(w, ["/mic"], voice_text="what time is it")
        check("other voice requests still work as before (go to Gemini)", s.brain.reply_calls == ["what time is it"])
    finally:
        w.close()


def test_routing():
    section("G. routing: file requests stay local; other sentences still go to Gemini")
    w = World()
    try:
        s = run_session(w, ["search my files for taxes", "find the folder with my photos", "find a good restaurant",
                            "how do I find files in windows", "find resume", "what is a folder"])
        check("requests to find/search files in other words get local help, never Gemini",
              s.out.count(main.FIND_HELP) == 2)
        check("ordinary sentences (even with 'find' or 'folder') still go to Gemini",
              s.brain.reply_calls == ["find a good restaurant", "how do I find files in windows", "find resume", "what is a folder"],
              str(s.brain.reply_calls))
        check("parse_find_command", main.parse_find_command("find files plan 2026 in docs") == ("plan 2026", "docs")
              and main.parse_find_command("find files plan in Docs") == ("plan", "docs")
              and main.parse_find_command("find files plan in my docs") == ("plan in my docs", None)
              and main.parse_find_command("FIND FILES Report") == ("Report", None) and main.parse_find_command("find report") is None)
    finally:
        w.close()


def test_urdu_speech():
    section("H. Urdu speech mode (reply text goes through Gemini for speech): still counts only")
    w = World()
    try:
        s = run_session(w, [f"/folders add docs {w.p('Documents')}", "YES", "find files resume", "/folders"], speech="ur")
        check("the text handed to Gemini for Urdu speech has no file name, folder name or path",
              s.brain.speech_calls and not leaks(s), str(s.brain.speech_calls))
    finally:
        w.close()


def main_tests():
    for t in (test_add_and_list, test_add_refused, test_find, test_safety_at_search_time, test_remove_untrust_reset,
              test_voice_refused, test_routing, test_urdu_speech):
        t()
    print(f"\n{passed} passed, {failed} failed")
    if failed:
        print("SOME MAIN/FILES TESTS FAILED")
        sys.exit(1)
    print(f"All {passed} main/files integration tests passed.")


if __name__ == "__main__":
    main_tests()
