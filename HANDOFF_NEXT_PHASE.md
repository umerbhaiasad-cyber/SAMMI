# SAMMI handoff: next phase (updated 2026-11-07)

Status: Umer confirms Milestone 4 is COMPLETE in the original Windows project folder. Python compilation passed;
Umer confirmed the four updated Windows test files passed; quiet-room Vosk microphone checks passed; and Claude's
independent review verdict was PASS WITH WARNINGS. Exact counts for the latest test run were not supplied.
Milestone 5 has NOT started and requires Umer's explicit approval.

Update 2026-11-10: Claude completed an offline regression baseline, approved by Umer: backup SAMMI_backup_20261110_115118,
1,503 PASS / 0 FAIL / 1 SKIP / 0 BLOCKED, one approved test-only fix in test_memory.py. See Section 10.

Update 2026-11-10 (later): M5.1 read-only volume status implemented and verified (full regression 1,807 PASS / 0 FAIL /
1 SKIP / 0 BLOCKED; real read and real main.py run worked). Awaiting Umer's acceptance. See Section 11.

Update 2026-11-10 (latest): M5.1 accepted by Umer. M5.2 screenshots implemented and verified (full regression 2,114 PASS /
0 FAIL / 2 SKIP / 0 BLOCKED; real capture and real main.py run worked). Awaiting Umer's acceptance. See Section 12.

## Current roadmap status (2026-11-07)
- M1 — Local Memory: COMPLETE
- M2 — Voice Performance: COMPLETE
- M3 — Persistent Settings: COMPLETE
- M4 — Permission System: COMPLETE; documented limitations and unverified integration checks remain below.
- M5 — Laptop Control: NOT STARTED
  - Update 2026-11-10: M5.1 (read-only volume status) implemented and verified; awaiting Umer's acceptance.
    M5.2 and later NOT started. See Section 11.
  - 2026-11-10: Umer ACCEPTED M5.1 as complete. M5 — Laptop Control: IN PROGRESS (M5.2 and later NOT started).
  - Update 2026-11-10 (later): M5.2 (screenshots) implemented and verified; awaiting Umer's acceptance. See Section 12.
- M6 — File Management: PLANNED
- M7 — Messaging: PLANNED
  - Update 2026-11-16: M7 local drafts implemented and verified; handoff BLOCKED here (ChromeHTML); READY FOR UMER'S
    REVIEW, NOT accepted. See Section 28.
  - 2026-11-16: Umer FORMALLY ACCEPTED M7. M7 — Messaging: COMPLETE (ACCEPTED BY UMER). See Section 31.
- M8 — Wake Word: PLANNED (NOT STARTED; reserved for a new chat)
  - Update 2026-11-16 (later): M8 implemented and verified; IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE
    (live microphone test with Umer pending; NOT accepted). See Section 32.
  - 2026-11-17: Umer FORMALLY ACCEPTED M8. M8 — Wake Word: COMPLETE (ACCEPTED BY UMER). See Section 34.
- M9 — Desktop App: PLANNED
  - 2026-11-17: roadmap changed by Umer (D1): M9 Interaction Layer Refactor, M10 Background Runtime and Lifecycle,
    M11 Desktop GUI / System Tray / Windows Startup, M12 Final Integration and Acceptance.
  - 2026-11-17: M9 IMPLEMENTED / AWAITING USER ACCEPTANCE (NOT accepted). See Section 35.
  - 2026-11-17: Umer FORMALLY ACCEPTED M9. M9 — Interaction Layer Refactor: COMPLETE (ACCEPTED BY UMER). See Section 36.
- M10 — Final Integration: PLANNED (now: M10 Background Runtime and Lifecycle — NOT STARTED; M11, M12 PLANNED)
  - 2026-11-21: M10 IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE (NOT accepted; Umer's live test pending). See Section 37.
  - 2026-11-24: Umer FORMALLY ACCEPTED M10. M10 — Background Runtime and Lifecycle: COMPLETE (ACCEPTED BY UMER). See Section 38.
    M11 NOT started; reserved for a separate NEW chat.
Known warnings and unverified scenarios remain below. M4 completion is the owner's project status and does not imply
that any unverified integration scenario or limitation has been resolved. This document preserves historical records.

------------------------------------------------------------------------------------------------------------
## 1. Current state

Milestone 4 implementation (reported by Umer as copied into the original Windows project folder; Claude did not verify the copy):
- `permissions.py`: classifies TRUSTED / NEW_ACTION / SENSITIVE / DENIED / UNKNOWN and rejects disallowed targets,
  including known uninstaller names.
- `action_log.py`: schema v4 audit records, invocation-bound write-ahead intents/outcomes, and GRANT/REVOKE/RESET
  permission events. SENSITIVE and TRUSTED execution require durable intents; GRANT is fail-closed, while confirmed
  REVOKE/RESET proceed with a fixed warning if audit intent logging fails.
- `main.py`: permission gate, permission-management commands, local Vosk confirmation for SENSITIVE actions,
  exact typed `yes` as the alternate approval route, and startup warning for unresolved intents.
- `vosk_confirmation.py`: offline local transcription path for sensitive voice approval. Gemini transcription does
  not authorize sensitive actions; only the separate confirmation gate can accept exact `yes`.
- `tools.py`: add-only installed-app discovery from Start Menu shortcuts; only validated executable targets can be
  launched. The harmless demo uses a fake in-memory callback and does not launch an application.

Quiet-room live SAMMI microphone transcription checks, as reported by Umer:
YES -> `yes`; NO -> `no`; silence -> empty transcript; unclear MAYBE -> `maybe`. Only exact `yes` is accepted
by the confirmation gate. These are transcription checks; they do not establish speaker identity or by themselves
prove a full end-to-end microphone-to-sensitive-action run.

Earlier reviewed-package Windows test results supplied by Umer (Python 3.14.7; historical counts, not the latest run):
- `test_action_log.py`: 314 passed, 0 failed.
- `test_main_permissions.py`: 84 passed, 0 failed.
- `test_permissions.py`: 421 passed, 0 failed.
- `test_installed_apps.py`: 240 passed, 0 failed.
- Total: 1,059 passed, 0 failed.

Earlier exact test counts below are from the reviewed package, not the latest run. Umer confirmed all four updated suites passed in the latest run but supplied no new counts. Earlier test attempts and outcomes are retained as history; this documentation update did not rerun tests.

------------------------------------------------------------------------------------------------------------
## 2. Milestone 4 implementation delivered (historical plan retained)

Step 4 (implemented): main.py permission gate and command handling
- One new function, execute_with_permission(action): the single door every action must go through.
  Flow: build action_id -> permissions decide -> (TRUSTED: run) / (NEW_ACTION: ask once, remember only if Umer says
  so) / (SENSITIVE: ask every time, never remember) / (DENIED or UNKNOWN: refuse) -> run through tools.py ->
  write one line to the action log.
- Installed apps: "open spotify" uses tools.find_installed_app(), shows the exact program name, asks the first time,
  stores the approval tied to the exact .exe path.
- Commands: /permissions (show rules), /trusted (list), /trust (approve what was last asked, when allowed),
  /untrust <n>, /permission-reset, and "cancel" (stops a pending question at any time).
- Behaviour change Umer must know: Chrome, Brave, Notepad, Calculator and the 4 sites (YouTube, Google, GitHub, Gmail)
  will open WITHOUT a yes/no question. That is the Level 1 rule. stop/exit stay unchanged.

Step 5 (implemented): permission-flow and integration tests
- Fake apps, temp folders, fake launcher, zero Gemini requests, zero real windows opened.

Step 6 (completed): Level 3 demo with a harmless simulated action (sim_delete)
- There is no real delete/send tool yet (those come in Milestones 6-7). The demo proves that a SENSITIVE action asks every time,
  cannot be remembered, can be cancelled, and is logged. It deletes nothing.

The harmless typed simulated-action demo is recorded in PROGRESS.md. Full end-to-end laptop acceptance remains
incomplete; it is documented as a warning. Umer subsequently marked Milestone 4 complete.

## 3. Why the permission system was needed
This was the original rationale for Milestone 4: before adding laptop control, file management or messaging, SAMMI
needed a shared permission door, persistent approvals and an audit record. That permission system is now implemented.
The next milestone remains unstarted until Umer approves it.

------------------------------------------------------------------------------------------------------------
## 4. Implementation record and known acceptance limitations

The following records the original Step 4 plan; the implementation is now present:
1. Inspect main.py first (read only). Show Umer the exact lines to change before changing them.
2. Add execute_with_permission(), the command handlers and "cancel". Old behaviour (typo matching, voice, settings,
   memory, mic) must stay identical. The old match_action / run_action stay untouched.
3. Owner decisions are resolved: SENSITIVE actions require fresh approval; typed exact `yes` or local offline Vosk
   voice recognition are allowed. Gemini output never authorizes. A failed SENSITIVE or TRUSTED intent write blocks
   execution; confirmed REVOKE/RESET are allowed to reduce privileges if their audit intent cannot be written, with
   a fixed warning.
4. Earlier reviewed-package Windows test counts are listed in Section 1; they are not presented as the latest run. Prior attempts and historical test results remain in
   PROGRESS.md. Remaining integrated laptop checks are listed in Section 7; no test results are inferred beyond those
   recorded.

Step 5 (implemented): test_main_permissions.py covers permission branches, commands, cancel,
log-write failure, unknown action = deny, installed app with changed target = ask again, uninstaller refused.

Step 6 (completed): the harmless simulated action uses an in-memory callback and never touches the disk.

## 5. Files
The implementation touched the permission and audit modules, main permission integration, offline Vosk confirmation,
related tests, and progress documentation over the recorded M4 work. This handoff update changes documentation only.
Do not redo completed implementation or alter unrelated modules without a separately approved task.

------------------------------------------------------------------------------------------------------------
## 6. Security considerations
- Fail closed: unknown, broken or invalid action = deny. SENSITIVE and DENIED are checked before any trusted list.
- Gemini text can never approve anything. Approval comes only from Umer's own yes/no input. The model's reply is never
  used as an action_id or a path.
- Approval of an installed app is tied to the exact .exe path. If the target changes, ask again.
- No shell, no arguments, no uninstallers, no cmd/powershell/script hosts, only Program Files and LocalAppData\Programs.
- SENSITIVE is never remembered. Voice approval uses local Vosk only, and the confirmation gate accepts only exact
  `yes`; NO, silence, unclear speech, unrelated speech, timeouts and microphone/model errors cancel safely.
- No self-editing: Gemini/SAMMI cannot call /trust or edit the permission file (edit_permissions and trust_action are
  DENIED ids).
- The log has no typed text or paths and is append-only through the code. It is NOT tamper-proof against someone with
  access to the laptop. The lock works inside one SAMMI process only.
- Known gaps: a small gap between check and launch (TOCTOU) cannot be fully closed; Store apps, apps with shortcut
  arguments (Chrome/Edge/Discord via shortcut), AppData\Roaming apps are refused on purpose; name-based uninstaller block
  does not catch an uninstaller with an unrelated name; real os.startfile and UAC were never run on Windows.

## 7. Testing strategy and acceptance criteria
Strategy: fakes and temp folders for everything; mutation checks (inject a bug, confirm a test fails); run on Linux, then
Umer runs on Windows and sends a screenshot; skipped tests are reported as skipped, never as passed.

Original acceptance checklist and current evidence (historical criteria; remaining warnings are stated explicitly):
1. Prior Windows runs in PROGRESS.md cover permissions, action log, installed apps, settings, main_settings, memory and
   tools. Earlier reviewed-package Windows counts were action log 314, main permission flows 84, permissions 421, and
   installed apps 240, all with zero failures. Those four historical counts do not include settings, main_settings, memory,
   or tools; their earlier recorded runs remain historical evidence.
2. Windows `test_main_permissions.py` is reported at 84/84. A current Linux run/count is not recorded here; this
   cross-platform acceptance item remains unverified.
3. Automated permission tests and the fake-action demo cover the permission decision paths. A full laptop app-launch
   run proving Chrome opens without a question and installed-app target changes prompt again is not recorded here.
4. Harmless in-memory action demo is complete for typed approval/denial/cancellation and audit ordering. The complete
   ask-every-time / never-remember behavior remains supported by regression tests; no real sensitive action was run.
5. Audit-write failure and invalid/corrupt store handling have regression coverage in the reported suites. No real
   sensitive action or app launch was used to test these paths.
6. Still incomplete: one recorded end-to-end laptop checklist covering trusted app behavior, installed-app approval
   persistence across restart, revoke/reset, and continued normal voice/mic behavior together with the permission flow.
   Quiet-room SAMMI Vosk transcription checks are complete (YES/NO/silence/unclear MAYBE), but a full microphone
   transcription -> fresh SENSITIVE approval -> fake callback -> matched audit outcome run is not recorded as verified.
7. PROGRESS.md and this handoff are updated with the reported numbers and remaining limits.

Current owner status: Milestone 4 is COMPLETE as of 2026-11-07. A current Linux suite count and the full integrated laptop scenarios listed above remain unverified; they are warnings/limitations, not new claims of test completion. Milestone 5 has NOT started and requires Umer's explicit approval.

------------------------------------------------------------------------------------------------------------
## 8. Proposed roadmap for the remaining milestones (proposal, Umer decides order)
- M5 Laptop control: volume first (read + set), then screenshot, then safe app controls (minimize/close ONLY apps SAMMI
  opened). Each action gets an action_id and a level. Volume = Level 1 or 2; closing apps = Level 3.
- M6 File management: authorized folders only (Umer picks them), search first (read only), then create/rename/move with
  confirmation, delete only to Recycle Bin and always Level 3. Path checks reuse the same style as check_app_target.
- M7 Messaging: draft only. Sending is Level 3 every time, typed confirmation, shows full recipient and text first.
  Needs a connector/API decision before any code.
- M8 Wake word "Hey SAMMI": local detection, mute/sleep switch, no audio leaves the laptop before activation. Needs a
  local engine decision (privacy and CPU on the i7-1185G7 / 16 GB).
- M9 Desktop app: system tray, minimal JARVIS-style window; reuses the same permission door (no second set of rules).
- M10 Final integration test: full day-in-the-life script, Windows run, performance check, cleanup of old copies.
Suggested rule for all: no tool is added before its action_ids, levels and tests are agreed; every milestone ends with a
laptop test and a PROGRESS.md update.

## 9. Owner-confirmed M4 completion and next phase

Umer confirms the M4 implementation was copied into the original Windows project and marks Milestone 4 complete.
The latest reported checks are: Python compilation passed; all four updated test files were confirmed passing; quiet-room
Vosk YES, NO, silence, and MAYBE transcription checks passed with exact yes as the only accepted approval transcript;
Claude's independent review verdict was PASS WITH WARNINGS. No exact counts are assigned to this latest test run.
Previously reported package counts (314, 84, 421, 240) remain historical.

Warnings remain: the latest test result counts were not supplied; a current Linux permission-suite count is not recorded;
the full end-to-end live-microphone-to-fake-action-and-audit flow is not recorded as a single run; real sensitive actions
were not run; real application launch/UAC and the complete persistence/revoke/reset laptop checklist are not newly
verified. Voice recognition is not speaker verification; audit tampering by a person with laptop access, single-process
locking, pattern-based secret scrubbing, target TOCTOU exposure, and unproven power-loss durability remain known limits.

Milestone 5 has NOT started and must not begin without Umer's explicit approval.

Warnings carried into the next phase (do not hide, do not exaggerate):

Review warnings still open (from Claude's independent read-only review; none is a security hole, none was fixed):
- W-1 Test gap: no load-side test for a duplicate terminal permission outcome.
- W-2 A failed log write prints part of the log file path on the console.
- W-3 Fixed messages hide reasons such as "trusted list full".
- W-4 Ctrl+C during an outcome write or a TRUSTED action ends SAMMI with a traceback (safe, but unfriendly).
- W-5 An old unresolved PENDING warns on every start; there is no viewer or acknowledgement command.
- W-6 /permission-reset with nothing saved writes a PENDING+FAILED pair; lowercase "yes" is accepted; "/permission-reset yes" is
  not handled as a command.
- W-7 Old v1 completed pairs can show as unresolved.
- W-8 Schema rollback hazard: an older SAMMI cannot read a v4 log.
Other standing limits: voice "yes" is not speaker verification; Vosk has no confidence check or restricted grammar; the Vosk
model sits in the Downloads folder without an integrity check; voice text can reach /untrust and /permission-reset (reset still
needs a typed yes).

Proposal for Milestone 5 (not started; needs Umer's explicit approval first): begin with a read-only volume check (Level 1),
as its own small step with action_ids, levels and tests agreed before any code. Setting volume, screenshots and closing apps
come later as separate steps with their own levels (a screenshot can expose private content, so it should ask first).
Optional first task in the next session, only if Umer wants it: the end-to-end laptop checklist or the cheap warning fixes (W-1, W-2, W-3).

------------------------------------------------------------------------------------------------------------
## 10. Offline regression baseline (2026-11-10)

Performed by Claude (Claude Code) on Umer's laptop; Umer reviewed and approved the report on 2026-11-10. Full details,
including the per-test table, are in PROGRESS.md, "Offline regression baseline (2026-11-10)".

- Read-only audit first: the five core M4 files match the reviewed-package SHA-256 hashes; nothing had changed since
  2026-11-07 14:52; no M5 code existed. The project folder is not a Git repository.
- Backup before testing: `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261110_115118` (64/64 files verified by SHA-256).
- 14 offline test files run with Python 3.14.7 (`-I -B -X utf8`) through an offline runner outside the project that blocks
  network (except localhost), processes/apps/browser, registry changes, ctypes calls and writes under Documents\SAMMI;
  fake GEMINI_API_KEY; runner self-test 74/74 before each run. No Gemini request, no audio, no app/website launch, no
  package install. Wi-Fi stayed connected.
- Result: **1,503 PASS / 0 FAIL / 1 SKIP / 0 BLOCKED.** The SKIP is the symlink check in test_installed_apps.py (needs
  Windows privileges).
- Approved test-only fix: test_memory.py test_brain_hook got one line, `b.thinking_level = None`, because its fake Brain
  (made with `Brain.__new__`) predates the brain.py thinking_level attribute (2026-11-03). Before the fix it stopped after
  69 PASS with an AttributeError; after it, 74/74. No source file changed.
- Integrity: project differs from the pre-test manifest only in test_memory.py; the 2026-11-10 backup is identical to its
  manifest; no permission or action-log file was created in the project.

Remaining limitations (not covered by this baseline)
- Not run by design: test_personality.py (real Gemini requests); test_mic.py part 2 and test_voice.py parts 2-3
  (microphone, speakers, edge-tts internet, Gemini).
- test_vosk_confirmation.py does not exist in the project or backups, although earlier M4 records cite "18/18". The Vosk
  confirmation path is covered here only through fakes in test_main_permissions.py.
- Non-test scripts (main.py, compare_voice.py, measure_latency.py, gemini_speed_check.py, check_start_menu.py,
  list_models.py) were not run.
- Native code (C extensions) could bypass the runner's audit hook; nothing observed suggests it did.
- Unchanged M4 items: end-to-end laptop checklist and review warnings W-1 to W-8 (Section 9).

Milestone 5 has NOT started. M5.1 (read-only volume) still needs Umer's explicit approval before any implementation.

------------------------------------------------------------------------------------------------------------
## 11. M5.1 read-only volume status (2026-11-10)

Implemented and verified by Claude; each phase approved by Umer (plan, A, D1, B, C, D2, E). Awaiting Umer's acceptance
of M5.1. Full record: PROGRESS.md, "Roadmap Milestone 5.1".

- Triggers `/volume`, `volume status`, `what's the volume?`, `whats the volume`; answer shown and spoken, including mute
  state; `/volume <anything>` gets a local read-only answer. No setter or volume change exists.
- New: laptop_control.py, test_laptop_control.py (227 checks), test_main_volume.py (77 checks). main.py: 19 lines added,
  none removed. permissions.py, action_log.py and requirements.txt unchanged (plain ctypes: no comtypes/pycaw).
- Runs as the existing developer-trusted action `read_volume:current` through execute_with_permission(): PENDING intent
  first, then SUCCESS/FAILED; if the intent cannot be logged, the volume is not read.
- Read-only by the execution path: `_vtable_call` refuses every COM vtable position outside a frozen allow-list
  (Release 2, GetDefaultAudioEndpoint 4, Activate 3, GetMasterVolumeLevelScalar 9, GetMute 15) before ctypes is used.
  Order verified against windows-rs and the SDK files in microsoft/win32metadata (endpointvolume.h/.idl, mmdeviceapi.h).
- Verification: backup SAMMI_backup_20261110_221514; full offline regression of 16 files 1,807 PASS / 0 FAIL / 1 SKIP /
  0 BLOCKED; D1 real read "Volume is at 100%, not muted." with exactly 10 native calls; D2 real main.py printed and spoke
  it via edge-tts with no Gemini lookup, and wrote SAMMI's first real sammi_action_log.json (PENDING + SUCCESS).

Open points
- Default playback device only; read-only guarantee is module-scoped; `/mic` route fake-tested only.
- Spoken output confirmed audible by Umer (2026-11-10); D2 used Aria because sammi_settings.json still holds the M3 `/voice 2`
  choice (`/voice 1` returns to Sonia; not changed).
- D2 guard wrapper's false "mkdir" block (no effect); tiny Ctrl+C windows in COM cleanup; no mutation testing for M5.1.
- M4 items (end-to-end checklist, W-1 to W-8) unchanged.

Next (proposal only, needs Umer's approval): M5.2 per the roadmap (screenshot; it can expose private content, so it should
ask first), with action ids, levels and tests agreed before any code.

------------------------------------------------------------------------------------------------------------
## 12. M5.2 screenshots (2026-11-10)

Implemented and verified by Claude; design and each phase approved by Umer (A, D1, B, C, D2, E). Awaiting Umer's acceptance
of M5.2. Full record: PROGRESS.md, "Roadmap Milestone 5.2". (Note: the Section 11 "Next" proposal of asking before every
screenshot was replaced by Umer's revised design below.)

- Off by default. `/screenshot on` + typed YES switches it on (voice can ask but never confirm); then `/screenshot`,
  `take a screenshot`, `screenshot lo` capture with no question until `/screenshot off` (off at once; if saving fails,
  a warning that it may return after a restart). `/screenshot status`; `/untrust` and `/permission-reset` also switch it off.
- Permission: new FEATURE_GRANTS rule in permissions.py for exactly `take_screenshot:screen` (on -> TRUSTED, off -> DENIED,
  no question); stored as one sammi_permissions.json entry with `"target": null`. SENSITIVE, DEV_TRUSTED, approve/revoke/reset
  and the schema are unchanged. GRANT/REVOKE use the existing audited permission events; captures use the existing
  PENDING -> SUCCESS/FAILED flow; refusals are logged DENIED. No path ever enters the action log.
- Capture: new screen_capture.py, plain ctypes GDI (lazy import), per-thread per-monitor DPI awareness, whole virtual
  screen, frozen list of 11 allowed Windows functions, every resource released on every path, PNG via zlib/struct.
  Saved only to `C:\Users\Umer\Pictures\SAMMI Screenshots\` (checked before capture: no link/junction, no cloud/offline
  attributes, not under OneDrive; exclusive create, never overwrite; re-checked after writing). Never sent to Gemini.
- Files: new screen_capture.py, test_screen_capture.py (181), test_screenshot_permission.py (78), test_main_screenshot.py
  (48); permissions.py +76 lines and main.py +85 lines, nothing removed. No package installed.
- Verification: backup SAMMI_backup_20261110_231956; full offline regression of 19 files 2,114 PASS / 0 FAIL / 2 SKIP /
  0 BLOCKED; D1 real 1920x1080 capture matching the driver resolution, 16 native calls, colours confirmed by Umer; D2 real
  main.py on -> capture -> off -> refused, all logged, no Gemini lookup. Real sammi_permissions.json now exists, left OFF.

Open points
- Once on, a mis-heard /mic request captures without asking (by design). PNG files are not encrypted.
- Failed save on `/screenshot off` can bring it back after a restart (accepted). Small race window in the folder checks.
- Single-process lock; native code not fully covered by test guards; no mutation testing. Two real screenshots (D1, D2)
  remain in Pictures\SAMMI Screenshots.
- M4 items (end-to-end checklist, W-1 to W-8) unchanged.

Next (proposal only, needs Umer's approval): the remaining M5 item from the roadmap, "safe app controls" (for example
minimize/close only apps SAMMI opened), planned with action ids, levels and tests before any code.

M5.2 acceptance (added 2026-11-11): Umer accepted M5.2 as complete on 2026-11-10.

## 13. M5.3 safe app controls (2026-11-11)

Implemented and verified by Claude; design, its two revisions and each phase approved by Umer (A, D1, A rework, D1 retry,
B, close revision, C, D2, E). Awaiting Umer's acceptance of M5.3. Full record: PROGRESS.md, "Roadmap Milestone 5.3".
(The Section 12 proposal "minimize/close only apps SAMMI opened" was changed by Umer: close now works for any running
copy of an app SAMMI can identify safely; minimize/restore stay limited.)

- Commands: `minimize|minimise|restore|close <app>`, `<app> minimize karo | restore karo | band karo | band kar do`
  (exact wording). Other wording goes to Gemini as before.
- Minimize / restore (TRUSTED, no question): only windows SAMMI opened this session, proven by the kept process handle of
  the process SAMMI started itself, up to 10 windows collected in at most 5 s (1 s settle), then frozen; process and each
  window re-checked before every action; nothing kept after a restart.
- Close (SENSITIVE `app_close:<app>`, fresh confirmation every time with the window count): Chrome/Brave (App Paths) or
  the exact Start Menu name (M4 checks); windows whose process program path equals that path exactly (query-only
  process handle), visible and unowned, never SAMMI's own; one WM_CLOSE each, once; windows with a dialog open and dialogs
  are left alone; honest report of what was sent and what is still open. Never a force-kill, never input.
- Files: new app_control.py (9 allowed Windows functions), test_app_control.py (195), test_main_app_control.py (45);
  permissions.py +9 lines; main.py +175 lines with only the 2 approved run-lambda lines changed. tools.py and
  action_log.py unchanged. No package installed.
- Verification: backup SAMMI_backup_20261111_144605; full offline regression of 21 files 2,356 PASS / 0 FAIL / 2 SKIP /
  0 BLOCKED; mutation checks caught; D1 retry and D2 live checks on the laptop with WinRAR (open, minimize, restore,
  close on no/yes, close of a WinRAR not opened by this session after Umer's confirmation) and Tk test windows (dialog
  left alone, still-open reported honestly). No Gemini request in any check. Evidence in
  `C:\Users\Umer\Documents\SAMMI\_testing\` (logs, manifests, live_checks, design note).

Open points
- Close acts on every window of the named app after one confirmation; closing the app SAMMI runs inside is possible
  after "yes". Elevated apps refuse the request (reported).
- WinRAR's second window appears after the 1 s settle, so minimize/restore track only the first. Hand-off apps (running
  browser, Store apps) cannot be minimized/restored. `minimize <app>` for an app not opened this session goes to Gemini.
- Launched apps inherit SAMMI's environment (incl. GEMINI_API_KEY), unchanged from earlier routes.
- Dialog handling verified live on test windows only; voice confirmation of close tested offline only.
- M4 items (end-to-end checklist, W-1 to W-8) unchanged.

Next: Umer's acceptance of M5.3; then the next roadmap item, planned before any code, only with Umer's approval.

M5.3 acceptance (added 2026-11-11): Umer accepted M5.3 as complete on 2026-11-11.

## 14. M6.1 authorized folders and read-only file-name search (2026-11-11)

M6 design approved by Umer on 2026-11-11: M6.1 folders + read-only name search, M6.2 create folders and empty text
files, M6.3 rename and move files; M6.4 Recycle Bin delete NOT approved. M6.1 implemented and verified by Claude; each
phase approved by Umer (A, D1, B, C, D2 + re-run, E). Awaiting Umer's acceptance of M6.1. Full record: PROGRESS.md,
"Roadmap Milestone 6.1".

- Commands (typed only): `/folders`, `/folders add <name> <path>` (disk check, then typed YES), `/folders remove <name>`,
  `find files <words> [in <name>]`, `/find <words>`, `search files <words>`. /mic file commands are refused.
- Folders: inside the user folder only (not the user folder itself, AppData, OneDrive, links/junctions, hidden/system);
  SAMMI's own places (project, Documents\SAMMI, Downloads\SAMMI_*, Vosk model) are never authorized or searched.
  Every folder is re-checked on disk before every search.
- Permissions: `folder_access:<name>` grants in sammi_permissions.json (schema v1); `folder_search:<name>` /
  `folder_search:all` TRUSTED only while authorized, else DENIED without a question; GRANT/REVOKE audited; log has
  no names, queries or paths. Nothing became SENSITIVE yet (create/rename/move come in M6.2/M6.3).
- Privacy: nothing about files goes to Gemini; spoken replies are counts only; names and paths are printed on screen.
- Files: new file_manager.py, test_file_manager.py (201), test_folder_permission.py (75), test_main_files.py (52);
  permissions.py +119 and main.py +173 lines, nothing removed. No package installed. personality.py unchanged.
- Verification: backup SAMMI_backup_20261111_154235; full offline regression of 24 files 2,684 PASS / 0 FAIL / 3 SKIP /
  0 BLOCKED; 26 mutation checks caught (15 Phase A, 11 Phase B); D1 live read-only 45/0/3/0; D2 real main() 17/0/0/0,
  re-run with a content-hash fixture comparison (0 differences). Evidence in C:\Users\Umer\SAMMI_M6_test.

Open points
- /mic file commands are refused only after Gemini transcription (needs local transcription to avoid).
- Name-only search within limits (6 levels, 20,000 items, 3 s, 20 results); hard links not detectable (M6.3 topic).
- Wording: "1 authorized folder. They are on screen"; /trusted heading "Your installed-app approvals" now also lists
  folders. personality.py still tells Gemini file tasks are unavailable (to reconsider after M6.1 acceptance).
- M4 items (end-to-end checklist, W-1 to W-8) unchanged.

Next: Umer's acceptance of M6.1; then M6.2 (create folders and empty text files), planned phase by phase, only with
Umer's approval.

M6.1 acceptance (added 2026-11-11): Umer accepted M6.1 as complete on 2026-11-11.

## 15. M6.2 create folders and empty text files (2026-11-11 / 2026-11-12)

Implemented and verified by Claude; each phase approved by Umer (A, TOCTOU investigation + revised A, D1, B, C, D2 +
re-run, E). Awaiting Umer's acceptance of M6.2. Full record: PROGRESS.md, "Roadmap Milestone 6.2".

- Commands (typed only): `create folder <name> in <folder name>[\<sub>]`, `create file <name>.txt in <folder name>[\<sub>]`
  (also make / new). /mic create commands are refused.
- Permissions: `create_folder:<folder name>` / `create_file:<folder name>` are SENSITIVE (asked every time, never
  remembered; voice confirmation only via local Vosk exact "yes"). Only for authorized folders; every check runs
  before the question; refusals never ask. Log has no names or paths.
- Creation (file_create.py, separate from read-only file_manager.py): one new folder or one EMPTY .txt only, never
  overwrite, never content, never rename/move/delete. Created RELATIVE TO A LOCKED PARENT HANDLE with NtCreateFile
  (FILE_CREATE, FILE_OPEN_REPARSE_POINT), after checking the handle's real location; the result is checked through its
  own handle. This fixes a PROVEN check-then-create flaw of the first path-based version (a swapped parent junction
  redirected the create outside the authorized folder).
- Privacy: nothing about files goes to Gemini; spoken replies are fixed texts; names and places on screen only.
- Files: new file_create.py, test_file_create.py (143), test_main_file_create.py (38); permissions.py +5 and main.py
  +87 lines, nothing removed. No package installed. file_manager.py and personality.py unchanged.
- Verification: backup SAMMI_backup_20261112_001846; full offline regression of 26 files 2,869 PASS / 0 FAIL / 3 SKIP /
  0 BLOCKED; mutation checks caught (1 known equivalent); real-native TOCTOU proof 23/0; D1 41/0/0/0; D2 run 1 16/1
  (Claude's speech check flagged SAMMI's fixed ".txt" rule sentence), re-run 18/0/0/0. Evidence in
  C:\Users\Umer\Documents\SAMMI\_testing\live_checks and C:\Users\Umer\SAMMI_M6_test (m62_d1, m62_d2).

Open points
- Native behaviour provable only outside the offline runner; measured on this laptop's Windows 11 build only.
- An empty locked folder can still be converted to a junction in place (create then fails safely); "in use" refusal
  tested offline only; no delete, so a failed post-create check leaves the empty item inside the real parent.
- Wording/limits: folder names cannot contain " in " inside a create command; .md not included.
- M4 items (end-to-end checklist, W-1 to W-8) unchanged.

Next: Umer's acceptance of M6.2; then M6.3 (rename and move files), planned phase by phase, only with Umer's approval.

M6.2 acceptance (added 2026-11-12): Umer accepted M6.2 as complete on 2026-11-12.

M6.3 D1 acceptance (added 2026-11-12): Umer accepted M6.3 D1 with a documented exception. Recorded result 30 PASS /
1 FAIL / 0 BLOCKED (not relabelled). The FAIL (process-wide handle count 128 -> 138) is an explained test-harness
measurement issue with no file_move handle leak reproduced: an independent diagnostic showed file_move alone
135 -> 135 over 40 cycles x 7 operations; the original increase is attributed to process-wide test activity, and the
contribution of each process-level event was not independently isolated. Details: PROGRESS.md, "M6.3 D1 acceptance".
Phase B not started.

M6.3 B1b-p acceptance (added 2026-11-12): Umer accepted B1b-p (real-native proof of the amended file_move.py,
SHA-256 1A71F791...677D2) as reported. Run 1: 36 PASS / 4 FAIL, all caused by a proof-script bug (the rename
"question" plan omitted new_name; move() correctly refused with R_ERROR); fixed and kept as evidence. Run 2: 40 PASS /
0 FAIL. 600 junction-race move attempts (100 injected + 500 against a racing process): 0 files in a junction target.
5,536 handles opened and closed; 69 project files unchanged. Limitations kept: empty held destination conversion is
detected and refused, not prevented; emptied source folder can be converted afterwards; NTFS only; ReFS / FAT /
network / other volumes, symbolic links, mount points, admin attackers, real user folders and main.py not tested;
/mic remains NOT MET. Details: PROGRESS.md, "M6.3 B1b-p acceptance". B2 not started.

M6.3 records added in Phase E (2026-11-12, add-only; details in PROGRESS.md "M6.3 records added in Phase E"):
- B1a accepted with a documented exception (empty held destination can be converted into a junction: not prevented,
  detected and refused). B1b-m measured 3,200 move attempts under attack with 0 files in a junction target; N0 exact
  identity match on NTFS only; N5 symbolic links not tested. 0xC0000280 = STATUS_REPARSE_POINT_NOT_RESOLVED,
  0xC0000281 = STATUS_DIRECTORY_IS_A_REPARSE_POINT.
- B1b-a accepted: file_move.py 1A71F791...677D2, test_file_move.py 198/0, 24/24 mutations, 27 suites 3,067/0/3/0.
- B2 implemented (Umer then approved Phase C): main.py 80B2DACF...68EA4A, new test_main_file_move.py 116/0, 18/18
  mutations (run 1 had 2 survivors from weak tests, fixed), 28 suites 3,183/0/3/0. Fail-closed routing for typed
  move/rename, one typed or local-Vosk confirmation, question-time plan passed unchanged, OUTCOME_UNKNOWN leaves
  PENDING unresolved.
- Phase C: backup SAMMI_backup_20261112_144849 (86 files, 0 mismatches), 28 suites 3,183/0/3/0.
- D2 accepted: Run 1 18 PASS / 1 FAIL (Claude's check matched "keep" in a fixed audit sentence; recorded as is), Run 2
  19 PASS / 0 FAIL in m63_d2\run2. Typed only; no voice, no spoken /mic, no real Gemini.
Open points: spoken /mic file-command privacy NOT MET; file_create.py / test_file_create.py status-name correction NOT
APPROVED and separate from M6.3; D2 fixtures remain in place (cleanup not authorized); M6.3 not yet accepted as a whole.

M6.3 records added in Phase E2 (2026-11-12, add-only; details in PROGRESS.md "M6.3 records added in Phase E2"):
- A0 (measurements before Phase A): run 3 16 PASS / 0 FAIL / 6 MEASURED / 0 BLOCKED (runs 1-2 stopped by Claude's
  guard, kept). Phase A: file_move.py B04BB156...4121 and test_file_move.py DB215397...A514 (114/0), 20/20 mutations
  (2 caught only after added tests), real-native proof 26/0, 27 suites 2,983/0/3/0. Both later replaced by B1b-a.
- M6.3 accepted by Umer on 2026-11-12 WITH DOCUMENTED EXCEPTIONS (not without exceptions): spoken /mic file-command
  privacy NOT MET; empty held destination conversion detected and refused, not prevented; emptied source folder can be
  converted afterwards; NTFS drive C: only; untested scenarios as listed in PROGRESS.md. D1 30/1, D2 Run 1 18/1 and
  Run 2 19/0 stay as recorded.
Open items outside M6.3: file_create.py / test_file_create.py status-name correction NOT APPROVED; D2 fixtures remain
(cleanup not authorized); M4 open items unchanged. No later milestone has started.

## 16. M6.4 (SAMMI Trash): isolated test environment, S-a, S-b and D0 (2026-11-13)

**Status:** S-b (staging) and D0 (a readiness run inside Windows Sandbox) were completed and verified by Claude on 2026-11-13 under Umer's end-to-end authorisation. Umer's formal acceptance is not recorded yet.

**M6.4 itself, SAMMI Trash / Recycle Bin delete, is NOT implemented and has NOT started.** No SAMMI project code was changed. The full record is in PROGRESS.md, "Roadmap Milestone 6.4".

- **Tools:** `_testing\m64_sandbox\host_tools\review_v7`.
  - Hashes: hostcheck `A4A9E977…4AB1`, secret_scan `A9A5DEF5…A870`, stage `F61B0DA1…C3F3`, d0 `3B2B6156…2A69` (byte-identical to v6), start_d0.cmd `198DBDD5…31C7`.
  - Report: `V7_REMEDIATION_REPORT.md`.
- **Offline validation:** 418 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED (114 governing + 304 security); 12 of 12 planted defects caught; `start_d0.cmd` exit codes checked. Logs in `_testing\m64_v7_validation`.
- **S-b:**
  - Attempt 1 stopped on a synthetic key-shaped test value in `test_action_log.py`. It was archived to `_testing\m64_attempt1_archive`, not deleted.
  - Attempt 2 ran without that file. Secret scan clean (54 files), post baseline clean, S close `56B9FF12…2361C`.
- **D0:**
  - Pre, post (with Umer's typed challenges), validate, evidence scan (clean) and results all passed: results **PASS** `299257A2…0306`, D0 close `1F720AED…D245C`.
  - All 23 required steps passed inside the Sandbox: network off, read-only staging share, local Python and DLLs only, and `file_move.py` safety checks on the Sandbox disk.
  - Evidence is in `_testing\m64_sandbox\evidence_20261113_222804`.
- **Windows Sandbox:** enabled by Umer on 2026-11-13 (administrator action and restart).
- **Limitations:**
  - typed challenges are not proof of identity, and the process check is a heuristic
  - same-user race conditions remain
  - empty folders are not listed in close manifests
  - `staging\python` is not content-scanned
  - there is no automatic recovery after the Sandbox has run or after a genuine finding
  - the Sandbox test user is an administrator
  - the T0 baseline no longer matches the project after these documentation updates.

**Next:** Umer's acceptance of S-b and D0. Implementing and testing M6.4 SAMMI Trash inside the Sandbox needs Umer's explicit approval. Earlier open items (M4 W-1 to W-8, the M6.2 status-name correction, M6.3 D2 fixtures) are unchanged.

**Acceptance (2026-11-13).** Umer FORMALLY ACCEPTED M6.4 S-b and D0 as **PASS**. Records, evidence, validation logs, the v7 report and the attempt-1 archive were all verified on disk against their reported hashes before this note was added.

## 17. Handoff: next milestone, M6.4 SAMMI Trash (prepared 2026-11-13; NOT started)

### Scope
SAMMI Trash is the delete step of M6 (File Management). SAMMI sends ONE file from an authorised folder to a trash location, instead of deleting it permanently.

The working idea, recorded earlier but not yet approved as a design, is to reuse the accepted M6.3 `file_move.py` move (handle-relative, lock chain, identity checks). Until Umer approves otherwise, the milestone keeps the M6 rules:
- typed commands only
- a SENSITIVE confirmation every time, never remembered
- nothing file-related sent to Gemini
- fixed spoken texts
- no names or paths in the action log
- never permanent deletion
- never overwriting.

The risky parts are tested inside Windows Sandbox (the S-a/S-b/D0 path), not on the real folders.

### Current project state
- **Milestones:**
  - M1 to M4 complete.
  - M5.1 to M5.3 accepted.
  - M6.1 and M6.2 accepted.
  - M6.3 accepted WITH documented exceptions.
  - M6.4 S-a, S-b and D0 accepted as PASS.
  - The SAMMI Trash code does not exist.
- **Last full offline regression:** 28 suites, 3,183 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED (M6.3 Phase C, backup `SAMMI_backup_20261112_144849`). No project code changed since then; only PROGRESS.md and HANDOFF_NEXT_PHASE.md were edited.
- **Sandbox tooling:**
  - `C:\Users\Umer\Documents\SAMMI\_testing\m64_sandbox\host_tools\review_v7` (hostcheck `A4A9E977…4AB1`, stage `F61B0DA1…C3F3`, secret_scan `A9A5DEF5…A870`, harness d0 `3B2B6156…2A69`, start_d0.cmd `198DBDD5…31C7`).
  - Windows Sandbox is enabled on this laptop (build 22621, update revision 4317).
- **The finished D0 cycle stays sealed and must not be reused or changed:**
  - records: `_testing\m64_sandbox\records` (13 files, including V7_S_close `56B9FF12…` and V7_D0_close `1F720AED…`)
  - evidence: `_testing\m64_sandbox\evidence_20261113_222804`
  - staging: `staging_20261113_222804`
  - archived attempt 1: `_testing\m64_attempt1_archive`
  - validation logs: `_testing\m64_v7_validation`.

### Prerequisites before any Sandbox work for SAMMI Trash
- **A new T0 baseline.** The S-a baseline no longer matches the project, because PROGRESS.md and HANDOFF_NEXT_PHASE.md were edited on 2026-11-13.
- **A new, separately approved Sandbox cycle.** The v7 records are write-once, so every name in the finished cycle is used up. A new cycle needs either a fresh workspace folder or a new record namespace in the tools. That is a tool change, and it needs review and approval.
- **The approval gates still apply.** The staging approval text with hashes, HOLD and recovery decisions, the pre and post challenge lines, and starting and closing the Sandbox window all require Umer personally.
- **Before any code change:** a fresh project backup, and a regression run with offline runner v4 (`_testing\runner`).

### Pending decisions for Umer (to settle in the design phase)
1. **What "trash" means:**
   - (a) a SAMMI-owned trash folder, using the M6.3 move
   - (b) the Windows Recycle Bin, through a Windows shell API
   - (c) both.

   Each has different native code, risk and Sandbox needs.
2. **What can be trashed:** files only or also folders; which authorised folders; size and type limits; read-only, hidden and system files; files with hard links or open in another program.
3. **Restore:** whether a restore command is in scope; the name-collision rules on restore; whether SAMMI records where each file came from (and where, without leaking names to the log).
4. **Retention:** never empty automatically? A separate "empty trash" command (permanent deletion) would need its own approval.
5. **Confirmation and voice:** typed only, or the local-Vosk "yes" as in M6.3. Spoken /mic commands stay refused (privacy NOT MET).
6. **The next Sandbox cycle:** fresh workspace versus a new namespace; what is staged; what the D-phase test inside the Sandbox must prove.

### Exact first task for the next chat
Read PROGRESS.md ("Roadmap Milestone 6.3", "Roadmap Milestone 6.4") and this handoff (sections 16 and 17). Read `file_move.py` and `test_file_move.py` read-only. Then write a **design proposal ONLY** for M6.4 SAMMI Trash and present it to Umer for approval. The proposal must cover:
- the options for decisions 1 to 6
- the threat model
- the commands and texts
- the files to add or change
- the test and mutation plan
- the Sandbox D-phase plan.

No code, no tests run against the project, no Sandbox use and no file changes until Umer approves the design.

### Open items carried forward (unchanged)
- M4 end-to-end checklist and warnings W-1 to W-8.
- The 0xC0000280 status-name correction in `file_create.py` / `test_file_create.py` is NOT approved.
- The M6.3 D2 fixtures remain in `C:\Users\Umer\SAMMI_M6_test`; cleanup is not authorised.
- Spoken /mic file-command privacy is NOT MET.
- Fully local /mic is a candidate future milestone.

## 18. M6.4 SAMMI Trash: implemented and verified, NOT accepted (2026-11-13, later)

Section 17 was true when written; this section supersedes its "NOT started" and its "design proposal only" first task. Umer gave an end-to-end completion authorization. Full record: PROGRESS.md, "M6.4 SAMMI Trash: implementation and verification". Design and decisions: `_testing\design\m64_trash_design_20261113.md`.

- **Feature:**
  - Typed `trash <folder name>\<path>` (or `delete ...`, which is the same) moves ONE file into `SAMMI_Trash` inside the same authorized folder.
  - It uses the unchanged M6.3 `file_move.move()`, so there is no permanent delete and no overwrite.
  - SENSITIVE every time (`trash_file:<folder name>`). Fail-closed local routing; nothing goes to Gemini. Fixed spoken texts; no names or paths in the log.
  - SAMMI never creates or empties SAMMI_Trash. Restore with `move <folder>\SAMMI_Trash\<file> to <folder>\<place>`.
- **Decisions 1-6:** a SAMMI folder, not the Recycle Bin; the same files M6.3 may move; no restore command and no origin record; never emptied; the unchanged confirmation rule (typed yes or local-Vosk "yes"); Sandbox D-phase not run.
- **Files:**
  - `main.py` `1CC789A5…267A19` (+125/−0)
  - `permissions.py` `0D308BB8…A3F0F4` (+3/−0)
  - new `test_main_file_trash.py` `CC4F3A1B…E2895` (136 checks)
  - `file_move.py` unchanged `1A71F791…677D2`
  - Backup: `SAMMI_backup_20261113_231312` (86 files, manifest `FFE53D72…9A03`).
- **Evidence:**
  - Pre-change regression: 28 suites, unchanged counts.
  - New suite: 136/0 (debug run 1 was 133/3, all test defects; recorded).
  - Mutation: 26/26 caught, control passed.
  - Full regression: 29 suites, 3,321 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED.
  - Real `main.py` live check with the real native layer: run 1 13/2 (harness bugs, recorded); run 2 **15/0/0**, handles 70/70, guard blocked 0.
  - Project and the pre-existing M6 fixtures unchanged.
  - Evidence in `_testing\live_checks\m64_trash_d2` and `C:\Users\Umer\SAMMI_M6_test\m64_trash_d2` and `\m64_trash_d2_run2` (left in place).
- **Open:**
  - The **Sandbox D-phase for Trash was NOT run.** It needs Umer in person: the approval text, the typed pre and post challenges, and starting and closing the Sandbox. It also needs a reviewed new namespace or workspace for the v7 tools, and a fresh T0 taken after the docs are final.
  - The inherited M6.3 exceptions remain.
  - Trashed files stay visible to `find`.
  - Spoken /mic privacy is NOT MET. M4 W-1 to W-8, the M6.2 status-name correction and the D2 fixtures are unchanged.
- **Next:** Umer decides. Either accept M6.4 with the Sandbox D-phase as a documented exception, or approve and attend a new Sandbox cycle (T0, namespace change, staging, challenges, D-phase run).

## 19. M6.4 Sandbox validation: T1 STOP, T2 PASS; M6.4 ready for acceptance (2026-11-14)

Section 18's "Sandbox D-phase NOT run" is superseded. Full record: PROGRESS.md, "M6.4 SAMMI Trash: Windows Sandbox validation, cycles T1 (STOP) and T2 (PASS)". No SAMMI code changed in this phase.

- **Harness:** both cycles add step group C6 (SAMMI's real `handle_trash` in the Sandbox, six required steps). The 23 accepted D0 steps are unchanged.
- **T1** (`_testing\m64_t1`): **STOP**, preserved and never resumed.
  - Stopped at C6a: the harness guard blocked SAMMI's atomic `os.fdopen` writes, so both test grants failed. Nothing was moved; SAMMI failed safe.
  - It was a harness defect, not a SAMMI defect.
  - Results `066293042B7276B73514839C90A13302F382291AF5C1B986448F2F8C293C76BB`.
  - Umer's manual decision is in `_testing\m64_t1_validation\T1_STOP_RECORD.md`.
- **T2** (`_testing\m64_t2`, tools `review_t2`): **PASS, sealed.**
  - The guard fix allows an fd write only if the fd's real path (GetFinalPathNameByHandleW) is inside the allowed roots; everything else is refused, fail closed.
  - Tool tests 114/0 and 347/0. Mutation 22 of 22 non-equivalent caught (M19 equivalent).
  - The armed host dry run reproduced T1 with the T1 harness and passed with the T2 harness (0 blocks).
  - SAMMI regression 3,321/0/3/0.
  - Fresh T0 `634F3FFCC3AE2B82BDA7011E118987D375FDBC3E0B22DBAE523611517582AB13`.
  - All 29 required steps OK in the Sandbox, with 0 guard blocks during C6.
  - Records: results `C83B2997588FFEC97938F52FED37F479DE29B0CF799ED35D0E04D14D30115F56`, D0 close `A4364AF59111E1A5B66BDA5FAB1B15111978F6B790B42157467233E4CB660B14`, S close `15CA7FFC573FEC68DD5222DAAA1CA7E9B85C8DCB6910371EF402B3ED23013B6F`.
  - Both secret scans clean.
  - Hash lists: `_testing\m64_t2_validation\T2_RECORD_HASHES.txt`, `T2_EVIDENCE_HASHES.txt`, `T2_TOOL_HASHES.txt`.
- **Integrity:** v7, T1 and the backup `SAMMI_backup_20261113_231312` are verified unchanged; the project has 87 files.
- **Code hashes (unchanged since section 18):** `main.py` `1CC789A588EC5ACE22E1DF0A9670E627BB22EBD0363E3EA87310E6556A267A19`, `permissions.py` `0D308BB8AF13D4158E6AF50BF91B11E9D920DFA673E3B6FED17F9B3683A3F0F4`, `test_main_file_trash.py` `CC4F3A1BED2412FA0F3641F85F3DFBCEDEAEED03748554EEBD8DF89DE29E2895`, `file_move.py` `1A71F791ADFE02AA92B0C4609781E970374D4E57003A37B864291C55357677D2`.
- **Open items outside M6.4 (unchanged):** spoken /mic privacy NOT MET; M4 W-1 to W-8; the M6.2 status-name correction; the D2 and dry-run fixtures left in `SAMMI_M6_test`.
- **Status:** M6.4 is **ready for Umer's formal acceptance; NOT accepted.**
- **Next, after acceptance:** a comprehensive M6 performance and speed audit (startup, response, voice, tools, memory and file operations, resources), documented for Umer's review. **M7 does not start without Umer's explicit approval.**

**M6.4 acceptance (added 2026-11-14).** Umer FORMALLY ACCEPTED M6.4 on 2026-11-14 ("I accept M6.4"). T1 = STOP (preserved), T2 = PASS (governing). Next: the M6 performance and speed audit, documented for Umer's review. M7 has NOT started.

## 20. Full system audit (2026-11-14): waiting for review
Audit only; no code was changed. Report: `_testing\full_system_audit\reports\SAMMI_FULL_SYSTEM_AUDIT_REPORT.md`.
- Regression 3,321/0/3/0; e2e 36 PASS; permission matrix OK.
- 0 critical, 0 high defects.
- Priorities for the next decision: D-01 Gemini 504 retry, D-02 Gemini latency, D-03 lazy google.genai import (about 1.9 s faster startup), D-04 Notepad close.
- Next: Umer and ChatGPT review the report. **M7 does not start without Umer's explicit approval.**

## 21. Remediation and hardening (2026-11-14): waiting for review
Reports: `_testing\remediation_20261114\SAMMI_REMEDIATION_REPORT.md`, `SAMMI_REMEDIATION_TEST_RESULTS.md`, `SAMMI_REMAINING_ISSUES.md`. Full record: PROGRESS.md, "Remediation and hardening".
- **Privacy defaults:** no profile, no notes, a 6-turn history window. `/privacy` controls; enabling needs a typed YES. `about_umer.txt` is never sent.
- **Fixed:** `/forget` speech; bounded Gemini retry (504 and timeouts never resent; ≤ about 45 s); lazy google-genai (startup 0.40 s); microphone gate and opt-in live tests; runner v5 audio guard; BOM input; .gitignore.
- **Tests:** regression 3,457/0/3/0 (34 suites, runner v5); mutation 30/30; E2E v2 40/40.
- **Open:**
  - one manual real-Gemini check
  - D-11 spoken /mic privacy
  - Umer's decisions: profile summary, cleanup of obsolete files and old Sandbox staging
- **Next:** Umer and ChatGPT review the remediation. **M7 does not start without Umer's explicit approval.**

## 22. Remediation final review (2026-11-14): waiting for review
Reports: `_testing\final_review_20261114\` (final report, test results, remaining issues, changed files, SHA-256, M6.4 impact assessment). Full record: PROGRESS.md, "Remediation final review".
- **M6.4 acceptance still applies** (Case A: no Trash code path changed; no Sandbox re-run).
- **New:**
  - `/privacy` profile/memory changes are written to the action log (no text)
  - an honest retry-timing statement
  - test exit-code and audio-safety hardening
  - E2E v2.1
- **Tests:** regression 3,476/0/3/0; mutation 29/29 + 8/8; E2E v2.1 41/41 twice.
- **Open, Umer's decisions:**
  - one manual real-Gemini check
  - D-11 spoken /mic privacy
  - profile summary (Umer writes it himself, or keeps profile off)
  - cleanup/archive of obsolete files and old staging
  - optional T3 Sandbox
  - whether `history_turns` changes should be logged
- **Next:** Umer and ChatGPT review. **The remediation is NOT accepted. M7 does not start without Umer's explicit approval.**

## 23. Final pending-work closure (2026-11-15): waiting for acceptance
Reports: `_testing\final_closure_20261115\` (closure report, test results, remaining issues, changed files, SHA-256). Full record: PROGRESS.md, "Final pending-work closure".
- **Done:**
  - `history_turns` changes are audited (`privacy:history`, direction only)
  - one real Gemini request passed, with `/privacy last` checked
  - one TTS synthesis passed, with no playback
  - `/mic` privacy documented
  - M6.4 acceptance re-confirmed (Case A)
- **Tests:** regression 3,484/0/3/0; mutation 29/29 + 8/8 + 3/3; E2E v2.1 41/41 twice.
- **Still needs Umer:**
  - a 2-minute live microphone and playback check
  - acceptance of the remediation
- **Optional decisions:**
  - local-first `/mic` design (D-11)
  - profile summary
  - archive of obsolete files and old staging
  - optional T3 Sandbox
- **The remediation is NOT accepted. M7 does not start without Umer's explicit approval.**

## 24. Final comprehensive security remediation (2026-11-15): waiting for acceptance
Reports: `_testing\final_security_remediation\` (report, test results, remaining issues, changed files, SHA-256, findings register). Full record: PROGRESS.md, "Final comprehensive security remediation".
- **Fixed:**
  - D-11 (local-first `/mic`, no audio ever sent, no cloud fallback)
  - R-23 (spoken `/forget` and `/untrust` need a typed YES)
  - S-1 (sound-alike numbers)
  - S-4 (spoken "slash mic")
- **Every other audit finding:** already fixed, not reproducible, blocked or deferred, with evidence in the register.
- **Tests:** regression 3,544/0/3/0; mutation 51 killed + control; E2E v2.2 46/46 twice.
- **Still needs Umer:**
  - a live microphone and speaker check
  - acceptance
- **Optional decisions:**
  - archiving obsolete files and old staging
  - profile summary
  - the duplicate `GEMINI_MODEL` line in `.env`
  - an Urdu offline speech model
- **The remediation is NOT accepted. M7 does not start without Umer's explicit approval.**

## 25. Manual tests passed; pre-M7 performance audit (2026-11-16)
- **Manual checks (USER-REPORTED PASS):** speaker output, local `/mic`, the reply after transcription, the spoken `/forget` typed YES, and `no` cancelling.
- **Remediation status:** READY FOR ACCEPTANCE (Umer's explicit acceptance not yet received).
- **Performance audit:** `_testing\pre_m7_performance_audit\`. No code changes.
  - local work is fast: startup 0.33 s, commands ≤ 11 ms
  - Gemini replies 0.82 s median today
  - the waits are the first-chat import (about 2.2 s) and cloud TTS (about 1.5 s to first audio)
- **Optional optimisations need Umer's decision** (listed in the report).
- **M7 stays blocked until Umer explicitly approves it.**

## 26. Acceptances recorded; M7 started with its design phase (2026-11-16)
- **Umer's decisions:** final security remediation ACCEPTED; pre-M7 performance audit ACCEPTED; manual checks PASS; no performance code changes; **M7 AUTHORIZED TO BEGIN** (documented scope only).
- **M7 status: Phase M7.0 (design and connector decision) delivered.** See `_testing\design\m7_messaging_design_20261116.md`. No code yet.
- **Next:** Umer answers D1 to D6 in the proposal, especially D1 (the connector). The recommendation is local drafts plus a mail-app handoff, with SAMMI never sending. Then Phase A (an isolated drafts module and tests) starts after his approval.

## 27. RESUME HERE for M7 (updated 2026-11-16)
- **Approved:** D1 = **Option A, local drafts + `mailto:` handoff; SAMMI never sends** (Umer, 2026-11-16).
- **Read first:**
  - `_testing\design\m7_messaging_design_20261116.md`: commands, validation, threat model, phases A to E, expected files
  - PROGRESS.md, "M7 decision D1 approved"
- **Next steps, in order:**
  1. Ask Umer for decisions **D2 to D6**. Recommendations: D2 no Gemini help; D3 Windows default mail app; D4 spoken create/list allowed, open/delete need a typed YES; D5 local file, max 50 drafts, kept until deleted; D6 one recipient.
  2. After his answers, take a backup, then **Phase A**: an isolated `drafts.py` and `test_drafts.py` (store, validation, `mailto:` builder; no launching). Then B (main integration), C (SENSITIVE handoff), D (a live check with Umer), E (docs and full verification).
- **Rules carried forward:**
  - Adding the `permissions.py` id `mail_handoff:draft` must be add-only (an M6.4 dependency); re-check the Trash AST closure afterwards.
  - Do not touch `brain.py`, `mic.py`, `vosk_confirmation.py`, `file_move.py` or `action_log.py`.
  - Regression driver: `_testing\final_security_remediation\security_verification.ps1` (36 suites + the mutation set + E2E v2.2).
- **State:**
  - last backup `SAMMI_backup_20261116_021729`
  - source and tests equal to the accepted security-verified hashes
  - M1 to M6, the security remediation and the performance audit all accepted
- (Superseded by Section 28 on 2026-11-16: D2–D6 were set by Umer and M7 was implemented.)

## 28. RESUME HERE: M7 implemented, waiting for Umer's review (2026-11-16)
- **Status:**
  - M7 (Option A, local drafts) is implemented and verified. **READY FOR UMER'S REVIEW, NOT accepted.**
  - The mail handoff is **BLOCKED on this laptop**, because the Windows `mailto:` handler is ChromeHTML (a browser).
  - The local drafts work fully.
- **Read first:**
  - PROGRESS.md, "M7 local drafts implemented and verified"
  - the design addendum in `_testing\design\m7_messaging_design_20261116.md`
  - evidence in `_testing\m7_drafts_20261116\`:
    - `m7_verification.ps1` and its log
    - the mutation sets
    - Phase D runs 1–3
    - `m7_bench_results.json`
    - `SAMMI_M7_CHANGED_FILES.txt`, `SAMMI_M7_SHA256.txt`
- **Files:**
  - new: `drafts.py`, `test_drafts.py`, `test_main_drafts.py`
  - changed: `main.py`, `permissions.py` (add-only: SENSITIVE `mail_handoff`, `draft_delete`), `PROGRESS.md`, `HANDOFF_NEXT_PHASE.md`
  - protected modules: unchanged
- **Backup before M7:** `SAMMI_backup_20261116_025707`.
- **Tests:**
  - regression 38 suites + self-test: 3,921 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED
  - security mutation: 51 killed + control
  - M7 mutation: 24 killed + control
  - E2E v2.2: 46/46 twice
- **Regression driver from now on:** `_testing\m7_drafts_20261116\m7_verification.ps1 -Tag <new tag>`. Use a new tag each time; the mutation result files refuse to overwrite.
- **Open, for Umer:**
  1. review and accept, or not, M7;
  2. to use the handoff, set a desktop email app (Outlook / Thunderbird / Windows Mail) as the default for email links himself; then a one-time live check of `/draft open` with his own address, including a spoken YES via `/mic`;
  3. optional: extend the handler allow-list (for example new Outlook) only after checking its ProgId.
- **Rules carried forward:**
  - SAMMI never sends email.
  - Draft content never goes to Gemini, TTS or the action log.
  - Voice: `/drafts` (numbers only) and a YES/NO to a handoff only.
  - Do not touch `brain.py`, `mic.py`, `vosk_confirmation.py`, `file_move.py` or `action_log.py`.
- **M8 has NOT started.**

## 29. RESUME HERE: M7 handoff verified on the laptop (2026-11-16)
- **Handler:** Thunderbird 160.0 (official winget package, Mozilla CDN, hash verified, Mozilla-signed) is the Windows `mailto:` default (`Thunderbird.Url.mailto`, already allow-listed).
  - It was set by Umer in Settings and persisted only after a restart.
  - The browser defaults are unchanged (Chrome).
  - Umer added his own Gmail account to Thunderbird himself; without an account Thunderbird shows account setup instead of a compose window.
- **Verified (live, real laptop):**
  - SAMMI handoff → Thunderbird compose with the correct recipient, subject and body (Umer's confirmation + UI Automation read);
  - typed no/unclear refused; one launch per approval; only the confirmed draft opens.
- **Verified (real Vosk + real launch, synthetic SAPI audio instead of the microphone):** yes opens; no, silence, "maybe" and an expired yes (real 125 s wait) do not; yes for draft 2 opens only draft 2.
- **PENDING:** a live microphone test with Umer's own voice (`/draft open N` → `/mic` → "yes"). Vosk is transcription, not speaker verification.
- **No source code changed. No email sent.** Test drafts deleted via `/draft delete` + yes.
- **Final regression:** 3,921 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED; mutants 51 + 24 caught; E2E 46/46 twice. Source identical to the M7 SHA-256 record.
- **Next:** Umer's decision on accepting M7 (optionally after the live-voice check). M8 not started.

## 30. RESUME HERE: M7 final verification documented (2026-11-16)
- **Live microphone test: USER-REPORTED PASS.**
  - Umer typed `/draft open 1`, then `/mic`, and said "YES" with his own voice; Thunderbird compose opened and was closed unsent.
  - The production action log shows two approved `mail_handoff:draft` handoffs (14:58, 15:01). The log does not say whether they were typed or spoken, so the spoken YES is user-reported.
  - This is separate from the synthetic-WAV Vosk tests (13/13). Vosk is not speaker verification.
- **Draft cleanup: USER-REPORTED PASS, but the files disagree (open).** `SAMMI\sammi_drafts.json` still holds draft 1 (subject "M7 Voice Test", `example.invalid`), and the action log has no `draft_delete` entry. Claude did not touch it. Umer deletes it (`/draft delete 1` + yes) or authorizes Claude.
- **Unchanged results:**
  - regression 3,921 / 0 / 3 / 0 (39 runs); mutants 51 + 24; E2E 46/46 twice;
  - Thunderbird handoff PASS; no email sent; 0 network attempts; logs hold ids only.
- **Source:** every `.py` file is identical to the M7 SHA-256 record; only docs, data files and compiled caches differ (PROGRESS.md "M7 final verification").
- **Status: M7 — READY FOR UMER'S FINAL ACCEPTANCE (not accepted). M8 — NOT STARTED, NOT AUTHORIZED.**
- **Update 2026-11-16 19:14:** with Umer's approval, Claude deleted the leftover test draft 1 through SAMMI's own `/draft delete 1` + typed `yes`. Production `sammi_drafts.json` now has 0 drafts; the action log has `draft_delete:draft` PENDING + SUCCESS with no content. **No open cleanup items.**

## 31. M7 ACCEPTED; M8 reserved for a new chat (2026-11-16)
- **Umer's explicit decision (in chat, 2026-11-16):** "I formally ACCEPT SAMMI Milestone 7 (M7)." Basis: the live microphone handoff test, the verified Thunderbird compose, and the production cleanup through SAMMI's own deletion workflow (0 drafts; deletion logged without content; the pre-cleanup evidence copy preserved). The full record is in PROGRESS.md, "M7 formal acceptance".
- **Status: M7 — ACCEPTED BY UMER.** M1 to M7 are all accepted.
- **M8 — NOT STARTED; RESERVED FOR A NEW CHAT.**
  - The new chat must first read PROGRESS.md and HANDOFF_NEXT_PHASE.md (Sections 28–31).
  - No M8 planning, design or code exists, and none was started here.
  - M8 begins only with Umer's explicit go-ahead in that chat.
- **Carry-forward rules:**
  - SAMMI never sends email; draft content never goes to Gemini, TTS or the action log.
  - The protected modules (`brain.py`, `mic.py`, `vosk_confirmation.py`, `file_move.py`, `action_log.py`) need a clear, approved reason before any change.
  - Regression driver: `_testing\m7_drafts_20261116\m7_verification.ps1 -Tag <new tag>`.
  - The last backup before M7 work: `SAMMI_backup_20261116_025707`.

## 32. RESUME HERE: M8 wake word implemented, AWAITING USER ACCEPTANCE (2026-11-16)
- **Authority:** Umer's "SAMMI M8 — Full End-to-End Implementation Authorization" (in chat, 2026-11-16), after the read-only M8 planning report.
- **Status: M8 — IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE. NOT accepted.** The live microphone test needs Umer (BLOCKED / AWAITING USER TEST).
- **Read first:** PROGRESS.md "M8 local wake word 'Hey SAMMI'"; design + evaluation record `_testing\design\m8_wake_word_design_20261116.md`; evidence `_testing\m8_wake_20261116\` (`eval\`, `M8_USER_LIVE_TEST.md`, `m8_verification_log_M8_B.txt`, `m8_bench_results_A.json`, `SAMMI_M8_CHANGED_FILES.txt`, `SAMMI_M8_SHA256.txt`).
- **What it is:** typed `/wake on` → foreground local listening for "Hey SAMMI"/"Hey Sammy" (sherpa-onnx 2.0.1, fp32 gigaspeech KWS model in `Downloads\SAMMI_KWS`, SHA-256 checked) → a fresh command recording → local Vosk → the normal voice path with `from_voice=True`. Any key / Ctrl+C / 30 min / "go to sleep" / `/wake off` / any device or engine problem ends it. Off at every start, never saved.
- **Files:** new `wake.py`, `test_wake.py` (76), `test_main_wake.py` (84); changed `main.py` (additions; AST: `say`, `main`, imports), `requirements.txt` (+`vosk==0.3.45`, +`sherpa-onnx==2.0.1`), `PROGRESS.md`, this file. Protected modules byte-identical. M6.4 Trash closure unchanged.
- **Tests (chain M8_B):** 41 runs exit 0, 4,084 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED; mutants security 51/51, M7 24/24, M8 30/30; E2E 46/46 ×2 (7/7 mutants); real-engine synthetic check and guarded real `main()` run 10/10; startup unchanged (187 vs 186 ms).
- **Backup before M8:** `SAMMI_backup_20261116_194349`.
- **Regression driver from now on:** `_testing\m8_wake_20261116\m8_verification.ps1 -Tag <new tag>` (runner v6; new tag each time).
- **Next:** Umer runs the 13-step live test and reports; then Umer decides on acceptance. M9 has NOT started.
- **Carry-forward rules:** wake phrase is never an approval; no audio on disk or in logs; no cloud fallback; protected modules (`brain.py`, `mic.py`, `vosk_confirmation.py`, `file_move.py`, `action_log.py`) need an approved reason before any change.

## 33. RESUME HERE: M8 fix after Umer's live try (2026-11-16, later)
- **Problem (Umer's recording):** `/mic` heard "Hey Sammy…" as "usa me a"; wake mode stopped by itself after ~3 s. On his own voice clips the M8 keyword spotter found "Hey Sammy" in 1 of 9.
- **Fixed (Umer: "fix it, all permissions granted"):** deliberate-key-only stop + flush; new `local_asr.py` (local Parakeet TDT-CTC 110M, CC-BY-4.0, hash-pinned, `Downloads\SAMMI_ASR`) for `/mic` and wake commands with Vosk fallback; a second local wake path (Parakeet on a 2 s rolling window, energy-gated); command clean-up (leading "hey sammy" removed, fixed-phrase snapping). Authorized minimal `mic.py` change (`set_transcriber` hook). Full record: PROGRESS.md "M8 fix — final".
- **Evidence:** `_testing\m8_fix_20261116\` (his clips in `voice_umer\`, engine evals, `umer_wake_e2e_run2.json`: wake→command 6/7, 0/7 false). Chain `M8FIX_B`: 4,141 / 0 / 3 / 0; mutants 51 + 24 + 41; E2E 46/46 ×2.
- **Backup before the fix:** `SAMMI_backup_20261116_211447`.
- **Next:** Umer's 5-minute live test `_testing\m8_fix_20261116\M8_FIX_LIVE_TEST.md`, then his acceptance decision. Background runtime (review delivered, not started) remains a later, separately approved milestone.
- (Superseded by Section 34 on 2026-11-17: live test user-reported PASS; M8 accepted.)

## 34. M8 ACCEPTED; M9 not started (2026-11-17)
- **Umer's explicit decision (in chat, 2026-11-17):** "I formally accept SAMMI Milestone 8 (M8)." Full record: PROGRESS.md, "M8 formal acceptance".
- **Status: M8 — ACCEPTED BY UMER.** M1 to M8 are all accepted.
- **M9 — NOT STARTED.** It begins only with Umer's explicit approval. Input for that decision: the read-only background-runtime review of 2026-11-16 (proposed split: M9 interaction-layer refactor, M10 background runtime and lifecycle, M11 desktop GUI / tray / Windows startup, M12 final integration; open decisions D1–D6 in that review). Not approved yet.
- **Carry-forward rules:** the wake phrase is never an approval; no audio on disk or in logs; no cloud fallback; protected modules (`brain.py`, `mic.py`, `vosk_confirmation.py`, `file_move.py`, `action_log.py`) need an approved reason before any change; keep the existing `if text.lower() in {"exit", "quit"}:` line in main.py (an accepted E2E mutant matches it).
- **Regression driver:** `_testing\m8_wake_20261116\m8_verification.ps1 -Tag <new tag>` (runner v6; includes test_wake, test_main_wake, test_local_asr; new tag each time).
- **Latest backups:** `SAMMI_backup_20261116_194349` (before M8), `SAMMI_backup_20261116_211447` (before the M8 fix).

## 35. RESUME HERE: M9 Interaction Layer implemented, AWAITING USER ACCEPTANCE (2026-11-17)
- **Authority:** Umer's "SAMMI M9 — Full Implementation Authorization" (P0–P6; D1–D6 decided; M9 only).
- **Status: M9 — IMPLEMENTED / AWAITING USER ACCEPTANCE. NOT accepted. M10 NOT started** (needs Umer's explicit approval).
- **Read first:** PROGRESS.md "M9 Interaction Layer Refactor"; `_testing\design\m9_interaction_layer_20261117.md`; evidence `_testing\m9_interaction_20261117\` (`m9_verification_log_M9_B.txt`, `P3_trash_closure_io_equivalence_FINAL.json`, `M9_VERSIONED_TOOLS_REPORT.json`, `m9_bench_results_A.json`, `SAMMI_M9_CHANGED_FILES.txt`, `M9_FINAL_HASHES.txt`).
- **Structure now:** `interaction.py` (TerminalUI / FakeUI, question and output kinds, safe ask/show) → `sammi_core.py` (SammiSession: `next_turn()`, `handle_turn(text, source)`, all accepted handlers; no print/input) → `main.py` (thin launcher; `import main` IS `sammi_core`).
- **Tests:** chain `M9_B` 4,448 / 0 / 3 / 0; mutants 51 + 24 + 41 + 17 (new M9); E2E 46/46 ×2 + 7/7; golden 240/240 byte-identical; M6.4 closure 0 semantic changes; startup unchanged.
- **Regression driver from now on:** `_testing\m9_interaction_20261117\m9_verification.ps1 -Tag <new tag>` (runner v6; versioned mutation tools `*_v9.py`, `m9_mutation.py`, `e2e_v23_mutation.py`). The golden file `golden\terminal_golden_v1.json` is a permanent regression check; re-record it only for an approved, intended terminal change.
- **Backup before M9:** `SAMMI_backup_20261117_031010` (rollback = restore the files listed in `SAMMI_M9_CHANGED_FILES.txt` from it).
- **For M10 (not started):** drive `SammiSession` from a background runtime with its own `UserInterface`; D2 (auto wake listening after login, visible state, mute/sleep, shutdown) and a non-console recorder (D4) belong there.
- **Carry-forward rules:** typed YES never by voice; SCREEN_ONLY never spoken; the wake phrase is never an approval; a broken UI is never a yes; no audio on disk/logs; no cloud fallback; keep main.py's alias and the `if text.lower() in {"exit", "quit"}:` line in `next_turn` (E2E mutant v2.3).
- (Superseded by Section 36 on 2026-11-17: M9 accepted.)

## 36. RESUME HERE (NEW CHAT): M9 ACCEPTED; M10 is the next milestone, NOT started (2026-11-17)
- **Umer's explicit decision (in chat, 2026-11-17):** "I formally accept SAMMI Milestone 9 (M9)." Manual smoke test PASS (user-reported); automated results accepted. Full record: PROGRESS.md, "M9 formal acceptance".
- **Status:** M1 to M9 — ALL ACCEPTED. **M10 — Background Runtime and Lifecycle — NOT STARTED.** Reserved for a NEW chat; it begins only with Umer's explicit go-ahead there. No M10 planning, design or code exists.
- **Roadmap (Umer's D1):** M10 Background Runtime and Lifecycle → M11 Desktop GUI, System Tray and Windows Startup → M12 Final Integration and Acceptance.
- **The new chat must first read:** PROGRESS.md (sections "M9 Interaction Layer Refactor", "Gemini model switch", "M9 formal acceptance"), this file (Sections 33–36), `_testing\design\m9_interaction_layer_20261117.md`, and the read-only background-runtime review / M9 proposal (recorded in this session's chat; their decisions are summarised in PROGRESS.md "M9 Interaction Layer Refactor" → Authority).
- **Decisions already made that M10 must honour:** D2 — wake listening starts automatically after every Windows login, with a clearly visible listening state, an easy mute/sleep control, a clear "listening disabled" indication and a reliable shutdown path; D4 — `mic.py` / `vosk_confirmation.py` may change only if genuinely necessary (smallest change, documented, tested); D5 — GUI toolkit and packaging belong to M11; D6 — Edge TTS kept behind `sammi_core.set_speaker`.
- **Starting point for M10 (facts, not a plan):** `SammiSession` (next_turn / handle_turn / close) can be driven by any `interaction.UserInterface`; `FakeUI` proves the core runs without a console; the console dependencies left are `/mic` and the sensitive voice confirmation (key stop inside the protected modules) and wake.py's console defaults (TerminalUI).
- **Current configuration:** `GEMINI_MODEL=gemini-3.1-flash-lite` in `.env` (switched 2026-11-17; undo: `gemini-3.5-flash`). Umer plans a paid ChatGPT or Claude API later (separate, approved task).
- **Regression driver:** `_testing\m9_interaction_20261117\m9_verification.ps1 -Tag <new tag>` (runner v6; golden terminal check included). Latest backup: `SAMMI_backup_20261117_031010` (before M9).
- **Carry-forward rules:** typed YES never by voice; SCREEN_ONLY never spoken; the wake phrase is never an approval; a broken interface is never a yes; no audio on disk or in logs; no cloud fallback; audit write-ahead order unchanged; protected modules (`brain.py`, `mic.py`, `vosk_confirmation.py`, `file_move.py`, `action_log.py`) need an approved reason before any change; every milestone ends with Umer's explicit acceptance.
- (Superseded by Section 37 on 2026-11-21: M10 implemented, awaiting acceptance.)

## 37. RESUME HERE: M10 Background Runtime implemented, AWAITING USER ACCEPTANCE (2026-11-21)
- **Authority:** Umer's "SAMMI M10 — FULL IMPLEMENTATION, TESTING, BUG FIXES & COMPLETION" (in chat, 2026-11-21), after the read-only M10 inspection report.
- **Status: M10 — IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE. NOT accepted.** Umer's live microphone test is pending (`_testing\m10_runtime_20261121\M10_USER_LIVE_TEST.md`, 11 steps, ~10 min). **M11 and M12 NOT started.**
- **Read first:** PROGRESS.md "M10 Background Runtime and Lifecycle"; `_testing\design\m10_background_runtime_20261121.md`; evidence `_testing\m10_runtime_20261121\` (`m10_verification_log_M10_D.txt`, `m10_mutation_results_M10_D.json`, `m10_native_check_results_2.json`, `m10_bench_results_A.json`, `m10_ast_closure_result.json`, `M10_FINAL_HASHES.txt`, `SAMMI_M10_CHANGED_FILES.txt`; records of the incomplete/crashed chains `M10_B_INCOMPLETE_NOTE.txt`, `M10_C_MUTATION_HANG_NOTE.txt`).
- **What exists:** `python sammi_runtime.py` (visible console) = `SammiRuntime`: explicit state model (STARTING, INITIALIZING, READY, LISTENING, MUTED, RECOVERING, DISABLED, FAILED, STOPPING, STOPPED), wake listening on at start (D2 foundation), mute by key / `/wake off` / sleep phrase, `/wake on` (typed) listens again, bounded microphone retry 5/15/45 s then LISTENING DISABLED, silent renewal of the 30-minute wake session, status lines + window title, Windows named-mutex single instance (exit 2 for a second runtime), console close/logoff/shutdown handler, rotating lifecycle-only log `sammi_runtime.log`, deterministic shutdown. `python main.py` is unchanged.
- **Files:** new `sammi_runtime.py` `EEFD710D…A46A`, `test_sammi_runtime.py` (117 checks); changed `sammi_core.py` `593BD54B…04BF` (`run_wake_session` last-outcome record + renew branch; `SammiSession.close()` safe after a failed setup), `.gitignore` (+`sammi_runtime.log*`), PROGRESS.md, this file. Unchanged: `main.py`, `interaction.py`, `mic.py`, `vosk_confirmation.py`, `wake.py`, all protected modules, `requirements.txt`, `.env`, golden file. No dependency added. M6.4 Trash closure: 0 changes.
- **Tests:** chain `M10_D` 4,565 / 0 / 3 / 0 (46 runs exit 0); mutants 51 + 24 + 41 + 17 + **25 (M10)**; E2E 46/46 ×2 + 7/7; golden 240/240; real-native 15/15; static check PASS.
- **Regression driver from now on:** `_testing\m10_runtime_20261121\m10_verification.ps1 -Tag <new tag>` (runner v6; M9 chain + `test_sammi_runtime.py` + `m10_mutation.py`). Run it detached (`Start-Process powershell -File … -WindowStyle Hidden`) — about 5 minutes; a Claude session ending stops a foreground/background tool run.
- **Backup before M10:** `SAMMI_backup_20261121_034941` (rollback = restore `sammi_core.py` and `.gitignore` from it and delete `sammi_runtime.py`, `test_sammi_runtime.py`).
- **Next:** Umer runs the live test and reports; then Umer decides on M10 acceptance. M11 only after that, with Umer's explicit approval.
- **Update 2026-11-24 (automated live verification):** at Umer's request every automatable check was run: chain `M10_E` 4,565/0/3/0 + all mutants + E2E (identical to M10_D); native check run 3 15/15; **`m10_live_auto.py` executed all 11 live-test steps automatically: 15/15 PASS twice** (`m10_live_auto_results_3.json`, `_4.json`; real runtime/console/lock/engines/permission gate, synthetic SAPI audio, injected keys). No SAMMI defect found; harness defects fixed and recorded (PROGRESS "M10 automated live verification"). Remaining manual-only checks: Umer's real voice + microphone, audible speakers, physical X/keyboard on the default Windows Terminal host, mic unplug, sleep/resume/screen lock.
- (Superseded by Section 38 on 2026-11-24: M10 accepted.)

## 38. RESUME HERE (NEW CHAT): M10 ACCEPTED; M11 is the next milestone, NOT started (2026-11-24)
- **Umer's explicit decision (in chat, 2026-11-24):** "M10 is officially accepted by Umer (24 November 2026)." Full record: PROGRESS.md, "M10 formal acceptance".
- **Status:** M1 to M10 — ALL ACCEPTED. **M11 — Desktop GUI, System Tray and Windows Startup — NOT STARTED.** It will be started in a separate NEW chat and begins only with Umer's explicit go-ahead there. No M11 planning, design or code exists; none was started in the M10 chat.
- **Roadmap (Umer's D1):** M11 Desktop GUI, System Tray and Windows Startup → M12 Final Integration and Acceptance.
- **The new chat must first read:** PROGRESS.md (sections "M10 Background Runtime and Lifecycle", "M10 automated live verification", "M10 formal acceptance"), this file (Sections 36–38), `_testing\design\m10_background_runtime_20261121.md`, and `_testing\m10_runtime_20261121\M10_USER_LIVE_TEST.md`.
- **Accepted M10 state:** `python sammi_runtime.py` (visible console background runtime; see Section 37 for the feature list) and the unchanged terminal program `python main.py`. Hashes: `sammi_runtime.py` `EEFD710D…A46A`, `sammi_core.py` `593BD54B…04BF`, `test_sammi_runtime.py` `DDC2A6CD…B276`; full list `_testing\m10_runtime_20261121\M10_FINAL_HASHES_20261124_final.txt` (taken before this acceptance note; only PROGRESS.md and this file changed afterwards).
- **Open items handed to M11 (from Section 37; decisions for Umer, not yet approved):** Windows login start mechanism (D2); GUI/tray UI implementing `interaction.UserInterface` and showing `SammiRuntime.state`, toolkit and packaging (D5); a non-console recorder for `/mic` and sensitive voice confirmation once there is no console (D4); single instance for `python main.py`; pausing while the screen is locked and a real sleep/resume test.
- **Regression driver:** `_testing\m10_runtime_20261121\m10_verification.ps1 -Tag <new tag>` (runner v6; run it detached with `Start-Process powershell -File … -WindowStyle Hidden`, about 5 minutes). Automated live check: `_testing\m10_runtime_20261121\m10_live_auto.py` (opens console windows and briefly a WinRAR window). Latest backup: `SAMMI_backup_20261121_034941` (before M10).
- **Carry-forward rules:** typed YES never by voice; SCREEN_ONLY never spoken; the wake phrase is never an approval; a broken interface is never a yes; no audio on disk or in logs; no cloud fallback; audit write-ahead order unchanged; the runtime log holds fixed codes only; protected modules (`brain.py`, `mic.py`, `vosk_confirmation.py`, `file_move.py`, `action_log.py`) need an approved reason before any change; keep main.py's alias and the `exit`/`quit` line in `next_turn`; every milestone ends with Umer's explicit acceptance.
- **M11 handoff (responsibilities and open decisions for Umer):**
  1. Windows login start of the runtime (D2): mechanism (Startup-folder shortcut / HKCU Run / Task Scheduler) and whether a visible console stays or the GUI/tray hosts the runtime.
  2. GUI/tray UI implementing `interaction.UserInterface` (show / ask by kind / wake_options with a stop check) and showing `SammiRuntime.state`; tray mute/listen controls; toolkit and packaging (D5).
  3. A non-console recorder for `/mic` and the sensitive voice confirmation once there is no console (D4: `mic.record_pcm` key stop, `mic`/`wake` isatty gates) — smallest change, documented, tested.
  4. Single instance for the terminal program too (`python main.py` does not take the mutex; changing main.py needs the accepted static check in test_interaction.py updated with approval).
  5. Pause listening while the Windows session is locked (needs session notifications; decision for Umer) and a real sleep/resume test.
- **Carry-forward rules:** typed YES never by voice; SCREEN_ONLY never spoken; the wake phrase is never an approval; a broken interface is never a yes; no audio on disk or in logs; no cloud fallback; audit write-ahead order unchanged; the runtime log holds fixed codes only; protected modules need an approved reason before any change; keep main.py's alias and the `exit`/`quit` line in `next_turn`; every milestone ends with Umer's explicit acceptance.

## 39. RESUME HERE (NEXT SESSION): M11 GUI mockup APPROVED; implementation NOT started (2026-11-24)
- **Umer's decisions (in chat, 2026-11-24):**
  - M11 direction approved in principle: PySide6 + Qt Quick/QML, a modern dashboard, a separate GUI bridge preserving the architecture and security boundaries.
  - Final mockup: Concept B with Concept A's conversation section.
  - "The M11 GUI mockup is officially APPROVED. However, we will begin the actual M11 development work in the next separate step/session."

  Full record: PROGRESS.md, "M11 planning and GUI mockup approval".
- **Approved design files:** `_testing\design\m11_gui_mockup_approved_20261124\`
  - `M11_GUI_MOCKUP_APPROVED.html` (open in a browser; SHA-256 `9CE92B955F6CFE36255A9FB913E19F21F631D0FF46C749CE3D5A8F3341264DDE`);
  - `m11_gui_design_record_20261124.md` (the design, decision history, open decisions and binding rules).

  Build the GUI to match this design. Do not redesign the orb or the approved layout.
- **Nothing implemented:** no source, test, dependency, data or configuration file changed in the planning chat. The M10 hashes in `_testing\m10_runtime_20261121\M10_FINAL_HASHES_20261124_final.txt` still match, apart from PROGRESS.md and this file.
- **Decide with Umer before or at the start of implementation:**
  - D11-2 to D11-13 and D11-15 (recommendations in the design record; D11-8 A and D11-11 A change accepted files `sammi_runtime.py` / `main.py` and need explicit approval);
  - system monitoring as M11 scope (the mockup shows demo values only);
  - one or two Mute/Listen buttons;
  - drawing the permission card, typed-YES card, tray and settings screens in the approved style.
- **First steps of the implementation session (once Umer says go):**
  1. Re-verify the M10 hashes.
  2. Make a new backup.
  3. Run the baseline chain `m10_verification.ps1 -Tag M11_BASE` detached; it must give 4,565 / 0 / 3 / 0.
  4. Only then write new files.
- **Carry-forward rules:** unchanged from Section 38. The GUI also makes no network requests (fonts bundled) and shows text as plain text only.
- **Status:** M1 to M10 accepted. **M11 — mockup approved, implementation NOT started; waits for Umer's go-ahead in the next session.**
- (Superseded by Section 40 on 2026-11-25: M11 implemented.)

## 40. RESUME HERE (NEXT SESSION): M11 IMPLEMENTED; awaiting Umer's live test and acceptance (2026-11-25)
- **Status:** M1 to M10 ACCEPTED. **M11 — Desktop GUI, System Tray and Windows Startup — IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE (NOT accepted).** M12 not started. Full record: PROGRESS.md "M11 Desktop GUI, System Tray and Windows Startup (implementation, 2026-11-25)" and `_testing\m11_gui_20261125\M11_IMPLEMENTATION_RECORD.md`.
- **Run:** `pythonw sammi_gui.py` (in this folder; no console window). `python sammi_gui.py --startup-setup on|off|status` (start with Windows; exact typed YES). `python sammi_gui.py --quit`. Unchanged: `python main.py`, `python sammi_runtime.py`. The app was left RUNNING (LISTENING) at the end of the implementation session for Umer's test.
- **Umer's live test:** `_testing\m11_gui_20261125\M11_USER_LIVE_TEST.md` (voice, speech, Mute/Listen, cards, tray, second start, Win+L, Settings / start with Windows, quit, visual comparison with the approved mockup).
- **New files:** `sammi_gui.py`, `sammi_gui_bridge.py`, `sammi_startup.py`, `sammi_sysmon.py`, `test_sammi_gui_bridge.py`, `gui\qml\*` (19 QML + qmldir), `gui\fonts\*` (5 families + OFL licences). Changed: `requirements.txt` (+ `PySide6-Essentials==6.11.3`). **No accepted module changed** (hashes in `_testing\m11_gui_20261125\M11_HASHES_20261125.txt` equal the M10 ones). Approved mockup unchanged (`9CE92B95…4DDE`).
- **Architecture in one line:** the app hosts the unchanged `SammiRuntime` on a worker thread through `sammi_gui_bridge` (`GuiInterface` = `interaction.UserInterface`, `GuiConsoleHost`, `SessionProxy`, speaker hook); the app and the console runtime share the runtime mutex; started without a console the app restarts itself once with a hidden console (the accepted wake gate needs one).
- **Decisions:** see PROGRESS.md (D11-2..D11-15). Notable: D11-8 implemented in the GUI layer (no runtime change; log reason `USER_KEY`); **D11-11 deferred to M12** (`main.py` is byte-pinned by accepted tests); startup left OFF.
- **Regression driver (new):** `_testing\m11_gui_20261125\m11_verification.ps1 -Tag <new tag>` (= M10 chain + `test_sammi_gui_bridge.py` + `m11_mutation.py`); run detached (~6 min). Expected: **4,796 / 0 / 3 / 0**, all mutant sets killed (M11 25/25), E2E 46/46 ×2, 7/7. Other M11 checks (outside the runner): `m11_qml_harness.py <out_dir>` (0 warnings), `m11_live_check.ps1 -Out <json>` (23/23; drives the real app; switches voice off during the test), `m11_startup_check.ps1` (11/11; real HKCU value, restored), `m11_exclusive_check.ps1` (5/5), `m11_sysmon_check.py` (12/12). M10 checks still pass: native 15/15, live_auto 15/15.
- **Latest backup:** `SAMMI_backup_20261125_023432` (before M11; manifest `SAMMI_backup_20261125_023432_SHA256.txt`).
- **Known limitations / open for Umer:** /mic + sensitive voice confirmation terminal-only (D11-5); some core texts keep terminal wording; main.py not single-instance (D11-11 → M12); ~650 MB while listening (models); packaging (M12).
- **Carry-forward rules:** unchanged from Section 38, plus: the GUI makes no network request, bundles its fonts, shows plain text only; approval cards unlock after 0.5 s, Enter never answers, closing = cancel, typed confirmation = exactly `YES`; the GUI may only remove speech, never add it; every milestone ends with Umer's explicit acceptance.
- **Update 2026-11-25 (later) — voice fix after Umer's first live test:** `wake.py` (the leftover of "Hey SAMMI" no longer ends the command recording) and `local_asr.py` (the command clean-up never swaps in a different real word, e.g. "what's the time" stayed "what's the time") changed on purpose; new hashes `wake.py 3008E46D…DEDE`, `local_asr.py 47602EF2…3966` (pinned in test_sammi_gui_bridge.py and, for wake.py, in test_sammi_runtime.py). Chain `M11_VOICEFIX`: **4,811 / 0 / 3 / 0**, mutants all killed (M11 **31/31**), E2E 46/46 ×2, 7/7. The regression driver's expected numbers are now these. Details: PROGRESS.md M11 section, "Voice fix after Umer's first live test". The "microphone not working" report earlier the same morning was a Windows audio problem after Modern Standby, fixed by a reboot (no code change).
- ~~Open decision for Umer: one-breath "Hey SAMMI, <command>"~~ → decided by Umer ("I want smooth conversation") and done:
- **Update 2026-11-25 (afternoon) — smooth conversation:** (1) follow-up window: after a spoken command SAMMI listens 6 s for the next command without "Hey SAMMI" (silence/filler/"thanks" → back to the wake word quietly; never after Mute/key/error; not after > 180 s); (2) one-breath commands: in the app the command is recorded from the same open stream + the last 2 s of wake audio, and `local_asr.transcript_after_wake` keeps only the words after the last wake phrase (no wake phrase in the text → fresh recording only). Without the local transcriber the M8 two-stream path is unchanged. New hashes `wake.py BC20C10C…C1AA`, `local_asr.py 338EAD8A…1BD2`. Chain `M11_SMOOTH`: **4,858 / 0 / 3 / 0**, M11 mutants **43/43**, all other sets killed, E2E 46/46 ×2, 7/7 — the regression driver's expected numbers are now these. Details: PROGRESS.md M11 section, "Smooth-conversation fix". Known: "chrome" heard as "prom"/"groom" is still not matched (tools.py allows 1 typo).
- **Update 2026-11-25 (~15:00) — pause fix + short reply:** SAMMI waits 10 s after "Hey SAMMI" (was 4 s) and never says "I heard 'Hey SAMMI' but no command" (it quietly listens again); opening an app/site says just "Opening Chrome.". `wake.py` hash `9CD2DD2B…004B`; `tools.py` old-block pin in test_installed_apps.py updated (`68af9419…6c5d`). Chain `M11_PAUSE`: **4,870 / 0 / 3 / 0**, M11 mutants **49/49**, all sets killed, E2E 46/46 ×2, 7/7 — the regression driver's expected numbers are now these. Umer will send further fixes in a new chat.
- **Next step:** Umer runs the live test and decides on M11 acceptance. M12 only after that, with Umer's explicit approval.
## 41. RESUME HERE (NEW CHAT): Phase 1 "Brain" researched; code starts in the next chat (2026-11-25)
- **Umer's decisions (2026-11-25):** stay on Gemini; the Groq idea is dropped; a ChatGPT API replaces Gemini only at the very end. Command text MAY go to Gemini. Priority = fast replies. Roman Urdu is deferred until the ChatGPT API. Audio stays on the laptop (sending audio to Gemini Live was NOT approved). SAMMI should later write AND send email itself (Gmail SMTP + App Password; confirmation style still open: Claude proposed one "Send" click, no typed YES).
- **Goal:** SAMMI understands plain speech like Siri. Design: `PHASE1_BRAIN_DESIGN.md` (local fast path first, then ONE Gemini function-calling call with 13 tools, local executor through the unchanged permission gate / action log / voice rules, fixed local spoken reply, provider-neutral `tool_registry.py`).
- **Research done (no SAMMI code changed):** `..\_testing\phase1_research_20261125\RESEARCH_REPORT.md` + scripts `phase1_research.py`, `model_probe.py`. gemini-3.5-flash-lite: 50/50 correct, median 0.72 s, 0 errors; one call + local reply median 0.90 s vs two calls 1.77 s. gemini-3.1-flash-lite: 32/50 server errors (503/504/500).
- **Config change (Umer approved, 2026-11-25 ~17:00):** `.env` `GEMINI_MODEL=gemini-3.5-flash-lite` (was `gemini-3.1-flash-lite`). Backup of the old .env (contains the API key): `..\_testing\phase1_research_20261125\env_backup_before_model_switch.env`. Checked with SAMMI's own `brain.Brain()`: 3/3 replies, 0.64-2.73 s, thinking "minimal" accepted. The GUI that was already running keeps the old model until it is restarted. The full regression chain was NOT re-run for this one-line config change.
- **Next chat (Umer said: Phase 1 code there):** make a new backup, run the M11 regression chain (`_testing\m11_gui_20261125\m11_verification.ps1 -Tag <new tag>`, expected 4,870 / 0 / 3 / 0), then implement Phase 1 per the design with fake-Gemini unit tests, then a live run. M11 is still awaiting Umer's live test and acceptance.
- (Superseded by Section 42: Phase 1 implemented.)

## 42. RESUME HERE (NEXT SESSION): Phase 1 "Brain" IMPLEMENTED; awaiting Umer's live test and acceptance (2026-11-25)
- **Status:** M1 to M10 ACCEPTED. M11 implemented, NOT accepted (live test pending). **Phase 1 "Brain" — IMPLEMENTED / AWAITING USER ACCEPTANCE (NOT accepted).** Evidence folder: `..\_testing\phase1_build_20261125\`.
- **Before coding:** backup `SAMMI_backup_20261125_170513` (+ `_SHA256.txt`, 136 files; only `sammi_runtime.log` could not be re-hashed because the running app had it open). Baseline chain `P1_BASE`: 4,870 / 0 / 3 / 0, all mutant sets killed, E2E 46/46 ×2, 7/7.
- **How it works:** exact commands stay local and instant (unchanged). A plain-language request that no exact command handles makes ONE Gemini call (`brain.Brain.route`) offering 13 tools; `tool_registry.check_calls` accepts the answer only if every call has a known name and clean, typed arguments (one bad call = nothing runs); `tool_executor.run_calls` runs them through the EXISTING handlers, permission gate, action log and voice rules. The spoken reply is SAMMI's own local text; no result goes back to Gemini. Gemini's own words beside a tool call are dropped.
  - Only a plain "open <name>" runs locally; "open chrome and tell me the volume" goes to the brain so nothing is lost.
  - Typed file wording the local parsers could only answer with help ("delete old.txt from downloads") now goes to the brain; folder names are matched on the laptop (`resolve_folder`). Spoken file requests are still refused BEFORE any Gemini call, and a file tool is refused for voice even if the model asks.
  - `write_email`: Gemini writes subject + body; saved as a LOCAL draft only with an address Umer typed himself (an invented address is ignored; then SAMMI shows the text and waits for a typed address; any other command drops it). By voice: refused (unchanged M7 voice rule). Never sends.
  - Text starting with "/" never goes to the router. `/privacy` now lists what the brain sends. `SAMMI_BRAIN=off` in .env = the old behaviour.
- **Files:** new `tool_registry.py`, `tool_executor.py`, `test_brain_router.py` (104 checks). Changed on purpose: `brain.py` (route(), one shared `_window()` helper), `sammi_core.py` (router hooks, pending email, /privacy lines), `test_sammi_gui_bridge.py` (pins re-set to the new hashes), `.env.example` (SAMMI_BRAIN). Hashes: `..\_testing\phase1_build_20261125\PHASE1_HASHES_20261125.txt`. No other accepted module changed.
- **Regression driver:** `..\_testing\phase1_build_20261125\phase1_verification.ps1 -Tag <new tag>` (= M11 chain + test_brain_router.py). Final run `P1_FINAL2`: **4,974 / 0 / 3 / 0** (4,870 + 104), SECURITY 51/51 + control, M7 24/24, M8 41/41, M9 17/17, M10 25/25, M11 49/49, E2E 46/46 ×2, E2E mutations 7/7. (The driver's exit code is 1 in both the baseline and final runs: it is the last mutation harness's own code, not a failure.) Run `P1_FINAL` had 2 security mutants "not applied" because the privacy-window code existed twice; fixed by the shared `_window()` helper.
- **Live run with real Gemini** (`phase1_live_run.py`, actions replaced by recorders, temp data): 50 research sentences, 7 local, 43 brain: 42 correct, 0 errors, median 0.77 s, max 3.9 s. The 1 "fail" is "open spotify": not installed, so the local Start Menu lookup answered correctly before Gemini. Negation probe (8 sentences: "don't open chrome" ...): no wrong action.
- **Not done / open:** the GUI that was running during this session still has the OLD code until it is restarted. Umer's live test of Phase 1 (voice + typed). Email SENDING (Gmail SMTP + Send click) is a separate later step. Roman Urdu deferred.
- **Update 2026-11-25 ~17:40 — spoken-transcript fix after Umer's first Phase 1 voice test:** the local speech-to-text wrote "open youtube" as "o been you'd you" and Gemini joked about "gibberish" (and the follow-up window kept the loop going). Now a spoken request is sent with `route(text, spoken=True)`, which adds `tool_registry.SPOKEN_RULES`: it may be misheard, call the tool if it clearly sounds like one, otherwise reply exactly "Sorry, I didn't catch that.", never joke about it. Live probe (`misheard_probe.log`): "o been you'd you" -> open youtube (note: this exact example is in the rules), "oben chrom" -> chrome, "the the the" -> not caught. test_brain_router.py now 108 checks. Chain `P1_SPOKEN`: **4,978 / 0 / 3 / 0**, all mutant sets killed, E2E 46/46 ×2, 7/7. App restarted 17:42 with this code. The speech-to-text itself (the "ears") was NOT changed; if mishearing stays frequent, the microphone/ASR need their own check.
- **Next step:** Umer tests SAMMI and decides on Phase 1 acceptance (and M11's).
- **Ears research 2026-11-25 (Umer: "hear me from a distance without a headset"; research only, no SAMMI file changed):** report `..\_testing\ears_research_20261125\RESEARCH_REPORT.md`. Models (verified SHA-256) in `Downloads\SAMMI_ASR_RESEARCH`. Result: Parakeet TDT 0.6B v2 hears far speech best (84% vs 66% sentences, ~1/3 fewer errors on Umer's far voice; +0.26 s per command, +~520 MB). Noise removers and VoxLock do not help (VoxLock is worse); other people talking has no good local fix. Proposed: v2 for the command after "Hey SAMMI" and /mic, keep 110M for wake detection. Next: Umer's 2-minute live far-voice recording (`record_far_voice.py`, processed + raw mic), then the code proposal for approval.
  - **Live test done (~20:10, 10 phrases, no headset):** Canary 180M flash was the most usable (~9/10 judged, 0.23 s, ~300 MB), v2 ~7/10 (one empty result), today's 110M ~4-5/10. Noise removers worsened live results; the raw mic was not reachable (stream B = processed). New proposal: Canary for commands + /mic, 110M stays for wake detection. Needs Umer's approval (changes local_asr.py). SAMMI restarted 20:18.
  - **IMPLEMENTED (Umer: "Haan, laga do", ~20:25):** backup `SAMMI_backup_20261125_202612` (+ `_SHA256.txt`, 138 files, 0 mismatches). Canary model installed in `Downloads\SAMMI_ASR\sherpa-onnx-nemo-canary-180m-flash-en-es-de-fr-int8` (encoder/decoder/tokens SHA-256 pinned in `local_asr.COMMAND_MODEL_FILES`). `local_asr.py`: new `load_command()`, `transcribe_command()` (Canary -> Parakeet 110M -> Vosk), `best_transcript` and `transcript_after_wake` use it; `wake_phrase_in` still uses 110M; `load()` (the app's preload) also loads Canary; one shared `_checked_files()` hash check. test_local_asr.py +11 checks (64). New local_asr hash `607546B7…C860` (pinned in test_sammi_gui_bridge.py). Chain `EARS_CANARY2`: **4,989 / 0 / 3 / 0**, all mutant sets killed (M8 41/41), E2E 46/46 ×2, 7/7 (only a comment backslash changed afterwards; local_asr/wake/gui suites + M8 mutants re-run clean). In `EARS_CANARY` (first run) test_brain_retry had exit 3 from Windows' `platform` module running `cmd /c ver` (WMI fallback) — not reproducible (3/3 clean). Umer's 10 real far clips through SAMMI's own code: 7/10 exact or same meaning, 0.4-0.5 s each (`far_through_sammi.log`). Wake check on 2 s windows: 110M 12/13 = Canary 12/13 (`wake_check_eval.log`), so 110M stays. SAMMI restarted with Canary; memory ~924 MB (was ~650). NOT accepted yet: Umer's live test.
  - **2026-11-26 ~15:10:** SAMMI was not running after the laptop shut down (start with Windows is OFF); Claude started it (Canary loaded, ~941 MB). Umer tested and said he has **2 fixes**, which he will describe in the NEXT chat. Start there: ask for the 2 fixes, then fix, test and re-run the chain (`phase1_verification.ps1`, expected 4,989 / 0 / 3 / 0). Phase 1, Ears (Canary) and M11 are still NOT accepted.
  - **2026-11-26 (later):** Umer's two points were (1) a spoken "write an email" was refused and (2) screenshots need typing `/screenshot on`, plus "voice is not smooth". Claude explained the causes. Umer chose: email first (Gmail API OAuth), then screenshot, then smoothness. → Section 43.

## 43. RESUME HERE (NEXT SESSION): Gmail sending + email by voice + 30 s commands IMPLEMENTED; awaiting Umer's Google Cloud setup and live test (2026-11-26)
- **Status:** M1 to M10 ACCEPTED. M11, Phase 1 "Brain", Ears (Canary) and this Gmail step are IMPLEMENTED and **NOT accepted**. Full record: PROGRESS.md "Gmail sending (OAuth), email by voice and 30-second commands". Evidence: `..\_testing\gmail_20261126\`. Backup before coding: `SAMMI_backup_20261126_154817`.
- **Umer's decisions (2026-11-26):** Gmail via **Google's official OAuth sign-in** ("Tareeqa 2"), not an App Password; one **Send click** per email (no typed YES); email may be written by voice; package download approved (google-auth-oauthlib 1.5.0 + oauthlib + requests-oauthlib).
- **How it works:** "write an email …" (spoken or typed) → Gemini writes subject + body (`write_email`) → shown on screen, never spoken → Umer **types** the address (a spoken or invented address is never used) → saved as a local draft → with Gmail connected, the full email is shown and the PERMISSION card asks; its Yes button reads **Send** → `send_email:gmail` (SENSITIVE, write-ahead log) → `gmail_send.send`. Without Gmail it stays a draft and SAMMI says to run `/gmail setup`. Also `/draft send N` and the `send_draft` tool (by voice too; the click is still required). `/gmail setup` (typed only), `/gmail status`, `/gmail disconnect`.
- **Security:** scope `gmail.send` only (anything more is refused); refresh token only, in Windows Credential Manager `SAMMI/Gmail`; client file checked (Google's addresses only); send result unknown → PENDING, never retried; changed draft or a click after 120 s → not sent; tests can never reach the real Gmail (`gmail_send.LIVE_ENTRY_POINTS`); the regression runner additionally blocks Windows API calls from tests.
- **Also:** voice commands may last **30 s** (8 s in a very loud room); `wake.py` hash `8D95EC70…C2A6`; `sammi_core.py` `6B36CDA2…0A0E`.
- **Regression driver:** `..\_testing\gmail_20261126\gmail_verification.ps1 -Tag <new tag>` (Phase 1 chain + `test_gmail_send.py` + `gmail_mutation.py`). Final run `GMAIL3` (16:19–16:26): **49/49 suites exit 0** (log `_testing\logs\test_run_*_gmail_full_regression_GMAIL3`; test_gmail_send 47/0), mutants SECURITY 51/51, M7 23 killed + 1 not applied (old voice line removed on purpose; covered by the Gmail set), M8 40 killed + 1 not applied (old 8 s line changed on purpose; covered), M9 17/17, M10 25/25, M11 49/49, **GMAIL 22/22**, E2E 46/46 ×2, E2E mutants 7/7 caught. The driver's exit code 1 is normal (see Section 42).
- **Google Cloud done by Claude in Umer's Chrome (2026-11-26 ~16:35, Umer: "tu khud hi kar"):** project `sammi-515911`; Gmail API enabled; Data access = `gmail.send` only (saved); app stays **Testing** (Publish needs a home page + privacy policy link, which SAMMI does not have) with test user `[email removed]` → Google asks to sign in again about every 7 days (`/gmail setup`); Desktop client "SAMMI desktop" created; its JSON moved to `gmail_client_secret.json` here (checked VALID by `gmail_send.read_client`, gitignored). Remaining for Umer: type `/gmail setup` in SAMMI and press Allow on Google's page (his own consent; Claude does not grant OAuth consent). Google says new settings may take 5 minutes to a few hours.
  - **Update ~16:40 (Umer: "tum karo mujhe kuch nahi bolo"):** Claude ran the same sign-in through `gmail_send.setup` (scratch script that prints Google's address instead of opening a browser), chose Umer's account, continued past the unverified-app warning, and pressed Continue on the consent page, which showed only "Send email on your behalf". Result: connected; `python gmail_send.py status` = connected (send only). This connect was done outside the running SAMMI, so SAMMI's action log has no GRANT entry for it. One real test email "SAMMI test email" was sent to [email removed] through `gmail_send.send` (result: sent). The full SAMMI flow (voice → typed address → Send card) has NOT been tried live yet.
  - **Update ~17:48: Umer's live test PASSED.** Umer sent an email "Hello" / "hello" to himself through SAMMI; it arrived (his Gmail screenshot, 17:48). SAMMI's action log shows `send_email:gmail` PENDING → SUCCESS (write-ahead), with no address, subject or body in the log. Umer has not yet said the formal word "accepted". Next agreed work: screenshot one-click enable, then voice smoothness.
- **One-click screenshot switch-on IMPLEMENTED (2026-11-26, Umer: "Yes, start"):** while off, a screenshot request asks once "Turn screenshots on?" (YES_NO card = one click; typed yes in the terminal; never by voice); yes → audited GRANT + capture at once; no / no answer → DENIED as before. `/screenshot on` uses the same question (no typed YES). Details: PROGRESS.md "One-click screenshot switch-on". `sammi_core.py` hash `A8CCAF88…D144`. Golden: `golden/terminal_golden_overrides_20261126.json` for the "screenshot" session. Chain `SHOT1` (18:00–18:07): **49/49 suites exit 0**, SECURITY 51/51, M7 23 + 1 not applied, M8 40 + 1 not applied (both explained above), M9 17/17, M10 25/25, M11 49/49, GMAIL 22/22 + shot 3/3, E2E 46/46 ×2, E2E mutants 7/7. SAMMI restarted 18:08 with this code. NOT accepted; next after Umer's try: voice smoothness.
  - **Umer's try 18:09–18:10:** "screenshot lo" by voice → captured twice (log TRUSTED PENDING → SUCCESS). Screenshots were already ON since Umer's typed `/screenshot on` at 15:23, so the new "Turn screenshots on?" card was NOT shown in this try; it is covered by tests only so far (to see it live: `/screenshot off`, then ask for a screenshot).
- **Voice smoothness step 1 IMPLEMENTED (2026-11-26, Umer: "Yes, start"):** measured Edge TTS = 1.1–3.2 s even for "Opening YouTube." → phrase cache for SAMMI's fixed replies (`voice_fast.prewarm`/`cached_audio`, `sammi_core.fixed_speech_phrases`, warm-up only in the real app, `%TEMP%\sammi_tts_cache`; first sound 1.12 s → 0.000 s) and pause after speaking 1.0 → 0.4 s (`wake.SPEECH_PAUSE_SECONDS`). Hashes: `wake.py` `CFA80F03…61BD`, `sammi_core.py` `4A278BBA…70CC`. Chain `SMOOTH1` (18:25–18:33): 49/49 suites, all mutant sets as before + smooth 3/3, E2E 46/46 ×2, 7/7. SAMMI restarted 18:35. Umer tested ~18:40: "haan sahi chal raha hai" (works fine). Not formally accepted.
- **Voice smoothness step 2: laptop voice "Jenny" IMPLEMENTED (2026-11-26 evening):** Umer approved downloads, heard Jenny vs Sonia and chose Jenny. SAMMI's sherpa-onnx 2.0.1 cannot read English text any more (espeak-ng removed upstream), so Jenny runs in a separate venv `Downloads\SAMMI_TTS\venv` (sherpa-onnx 1.13.8) via `local_tts.py` + `local_tts_worker.py`; model `Downloads\SAMMI_TTS\dl_vits-piper-en_GB-jenny_dioco-medium` (SHA-256 pinned). Short reply ~0.1 s (Sonia ~1.2 s); Edge Sonia stays the automatic fallback (and for Urdu mode); `SAMMI_VOICE_ENGINE=edge` switches Jenny off. Kokoro rejected (3–13 s) and deleted. Details: PROGRESS.md "Voice smoothness, step 2". `sammi_core.py` hash `6FA344D0…B29F`. Chain `JENNY1` (21:17–21:25): **50/50 suites** (+ test_local_tts 34/0), all mutant sets as before + jenny 5/5, E2E 46/46 ×2, 7/7. SAMMI restarted ~21:27: Jenny worker running (venv launcher + child; stop ends both, checked). Umer listened live: **"Sounds good"** (Jenny kept). Not formally accepted.
- **RESUME HERE (NEXT CHAT, Umer: "next work in new chat"):** next speed steps for Umer to choose: (1) smart end-of-turn (Silero VAD + a small turn model, needs a ~10 MB download and Umer's OK; aim: shorten the fixed 1.0 s end-of-speech wait without cutting his sentences), (2) "SAMMI stop" to interrupt SAMMI while it speaks. Still NOT accepted (live-tested OK): M11, Phase 1 Brain, Ears (Canary), Gmail send, one-click screenshot, voice cache + 0.4 s pause, Jenny. Regression driver: `..\_testing\gmail_20261126\gmail_verification.ps1 -Tag <new tag>` (last green: `JENNY1`; exit code 1 is normal). Umer prefers that Claude does setup steps himself. Evidence `..\_testing\smooth_20261126\`. **Open options for Umer (need downloads / his choice):** local voice (sherpa-onnx TTS, removes the ~1.2 s on every non-fixed reply and keeps reply text on the laptop; different voice than Sonia), smart end-of-turn (VAD + turn model; could cut the fixed 1.0 s end-of-speech wait), "SAMMI stop" during speech.
- **Next step (Umer):** follow `GMAIL_SETUP_GUIDE.md` (Google Cloud: project, Gmail API, consent screen External and **In production**, Desktop client, JSON → `gmail_client_secret.json` in this folder), then `/gmail setup` in SAMMI and a first test email to himself. Claude never handles the client secret or any password. Then Umer's live test and acceptance decision. **Next work (agreed order):** screenshot one-click enable, then voice smoothness (Phase 3 ideas: smart end-of-turn, 0.3 s after speaking, streaming/local TTS, local fast path, "SAMMI stop").

## 44. RESUME HERE (NEXT SESSION): smart end-of-turn + "SAMMI stop" IMPLEMENTED; awaiting Umer's live test (2026-11-26 night)
- **Status:** M1 to M10 ACCEPTED. Still NOT accepted (most live-tested OK): M11, Phase 1 Brain, Ears (Canary), Gmail send, one-click screenshot, voice cache + 0.4 s pause, Jenny, and now **smart end-of-turn** and **"SAMMI stop"**. Full record: PROGRESS.md "Smart end-of-turn and 'SAMMI stop'". Evidence `..\_testing\turn_stop_20261126\`. Backup before coding `SAMMI_backup_20261126_213536`.
- **Umer's decision:** "Both, one after another" (smart end-of-turn first, then "SAMMI stop").
- **Smart end-of-turn:** new `turn_end.py` (Silero VAD `Downloads\SAMMI_VAD\silero_vad.onnx`, SHA-256 pinned). A finished short command ends after ~0.55 s of quiet (was 1.0 s) and its early text is reused; an unfinished sentence / dictation gets up to 1.8 s. The ~8 MB Pipecat turn model was NOT used (it needs onnxruntime + numpy); Canary's words decide. Off: `SAMMI_SMART_TURN=off`.
- **"SAMMI stop":** new `barge_in.py`. Only while SAMMI speaks with wake mode on in the real app; keyword model (stop phrases only, threshold 0.30) + Parakeet 110M text check; Jenny/Edge stop within ~0.03 s. Off: `SAMMI_BARGE_IN=off`. If false stops happen on the laptop speakers: raise `barge_in.STOP_THRESHOLD`, or remove the `barge_in.set_asr(...)` line in sammi_core.
- **Regression driver:** `..\_testing\gmail_20261126\gmail_verification.ps1 -Tag <new tag>` (now also runs test_turn_end.py + test_barge_in.py; mutant sets turn 5 + stop 7). Last green: **`TURNSTOP2`** — 52/52 suites (5,095 checks), all mutant sets as before + turn 5/5 + stop 7/7, E2E 46/46 ×2, 7/7. Exit code 1 of the driver is normal (Section 42). Hashes: `wake.py` `56F62484…7DF4`, `sammi_core.py` `74F9EB9B…33AE`.
- **Next step (Umer):** live test with wake mode on: (1) "Hey SAMMI, open YouTube" should be answered noticeably sooner; a sentence with a thinking pause ("open the … downloads folder") must not be cut; (2) ask something with a long answer, say "SAMMI stop" while it speaks; also check SAMMI does not stop by itself. Then acceptance decisions. Umer prefers that Claude does setup steps himself.
- **Update 2026-11-26 ~22:24: Umer's live test PASSED.** Umer: "haan test kar liya, sahi chal raha hai" (tested, works fine) for smart end-of-turn + "SAMMI stop". Not formally "accepted" yet. No code changed after TURNSTOP2.
- **Update 2026-11-26 ~22:31: smart end-of-turn + "SAMMI stop" ACCEPTED by Umer** ("Yes, accepted"). Last green chain TURNSTOP2. Still NOT formally accepted: M11, Phase 1 Brain, Ears (Canary), Gmail send, one-click screenshot, voice cache + 0.4 s pause, Jenny. No next milestone chosen yet.

## 45. RESUME HERE (NEXT SESSION): "Dexter-style" step IMPLEMENTED — folders by voice, YouTube videos, news answers, "On it." (2026-11-26 night)
- **Why:** Umer showed an Instagram ad of "Dexter Copilot" (dextercopilot.ai, streamer voice assistant; research note `..\_testing\dexter_research_20261126.md`; the ad is edited, its 0.2–0.5 s turn gaps are not real). He asked: open folders by voice ("SAMMI darti hai"), open the exact YouTube video asked for, recommendations, smoothness. Umer approved the 4-step plan ("Haan, shuru karo").
- **Backup before coding:** `SAMMI_backup_20261126_225313` (+ `_SHA256.txt`, 151 files).
- **What changed:**
  - New `quick_actions.py`: `parse_open_folder` / `standard_folder_key` / `standard_folder_path` (Windows SHGetKnownFolderPath) / `open_folder_path` (existing folder only, `os.startfile(path, "explore")`, never a file); `parse_youtube_request` / `find_first_video` (YouTube's own results page, first videoRenderer, else first watchEndpoint) / `safe_youtube_url` (only `watch?v=<11>` or `results?search_query=`) / `play_youtube` (search page when no video found).
  - New `web_lookup.py`: news RSS (Google News, then Bing News) → headlines as DATA for Gemini. Why not Google Search grounding: Umer's free Gemini key gets 429 for grounding on every model (checked); `SAMMI_WEB_SEARCH=google` in .env uses grounding if he ever pays. DuckDuckGo was tried and serves a bot check → not used (SAMMI never gets around bot checks).
  - `permissions.py`: kind `open_folder` (TRUSTED for the 6 standard folders + folders authorized with /folders add; everything else DENIED); `play_youtube:video` in DEV_TRUSTED.
  - `sammi_core.py`: local fast path 0e (before app/site matching): plain "open downloads" / "downloads folder kholo" and "play X on youtube" / "youtube pe X chalao" run locally (no Gemini), by voice too; `handle_open_folder`, `handle_play_youtube` (says "Finding it on YouTube." first); voice + several tool calls → "On it." first; new fixed phrases cached; /privacy lists YouTube + news feeds.
  - `tool_registry.py`: +`open_folder`, `play_youtube` (query, search_page boolean — boolean type support added), `web_answer`; router rules updated (music/trailers → play_youtube; weather/news/trending → web_answer). `tool_executor.py`: the 3 methods (allowed by voice; web_answer says "Let me check." by voice, sources printed only).
  - `brain.py`: `web_answer(question)` = one separate request, question only (+ profile/notes ONLY if Umer switched them on in /privacy; no history), no tools; answer ≤3 spoken sentences, named picks.
  - File CHANGES by voice (create/move/rename/trash/find) are still refused exactly as before.
- **Tests:** new `test_quick_actions.py` (126 checks); `test_brain_router.py` tool list 14→17; `test_sammi_gui_bridge.py` pins: permissions.py `3F3E3086…3432`, sammi_core.py `E16D676B…862D`, brain.py `CE079AAB…8751`. Driver `gmail_verification.ps1` now also runs test_quick_actions.py. Chain `QUICK1`: 52/53 (only test_terminal_golden: `/permissions` now lists `play_youtube:video` → added to its INTENDED_CHANGES). Chain **`QUICK2`: 53/53 suites exit 0 (5,222 checks)**, SECURITY 51/51 + control, M7 23 + 1 not applied, M8 40 + 1 not applied (both as before), M9 17/17, M10 25/25, M11 49/49, GMAIL 22/22 + shot 3 + smooth 3 + jenny 5 + turn 5 + stop 7, E2E 46/46 ×2, E2E mutants 7/7 caught. Exit code 1 of the driver is normal. SAMMI was not running; Claude started it at 23:43 (Umer: "Haan, restart karo") with `pythonw sammi_gui.py` → pid 22876 LISTENING (~1.2 GB), Jenny worker running.
- **Live probes (real internet, nothing opened):** router 5/5 right tool (open_folder, play_youtube ×2 incl. "show me the crimson desert trailer", open_app+open_folder, web_answer), 0.7–2.3 s; YouTube lookup ~1.7 s ("crimson desert official trailer" → the PS5 launch trailer); news answers 1.5–4.5 s (El Clasico, new movies OK; "trending on Twitch" stays general because news headlines are general).
- **Update 2026-11-27 (Umer: "it opens, but slowly"):** the action log showed no `open_folder` entry and one `play_youtube` that took 32 s. Causes: (1) misheard wake words ("hey semi open downloads") and extra words ("open downloads like downloads folder") did not match the strict parser, so the sentence went to Gemini first; (2) the 1.4 MB YouTube page was read completely, very slowly on a slow connection. Measured: Explorer itself opens Downloads in 0.4 s; end-of-turn says "finished" for these commands. Fixes: `quick_actions._FILLER` accepts misheard wake names (semi, sami, …); new `loose_folder_key` (short sentence, open-word + exactly ONE standard folder + only filler words; never with and/delete/move/play/youtube …) runs locally from sammi_core 0e; `_fetch_page` reads in 64 KB pieces, stops ~20 KB after the first video and after 3 s in total (then the search page opens). test_quick_actions.py 148 checks. A PowerShell hash edit briefly broke test_sammi_gui_bridge.py's UTF-8 (QUICK3: 3 fails + M11 control failed); the file was restored from the backup and the pins re-applied with the editor. sammi_core.py pin `49CA7F10…28C4`. Chain **`QUICK4`: 53/53 suites exit 0 (5,244 checks)**, all mutant sets as in QUICK2, E2E 46/46 ×2, 7/7. SAMMI started 03:20 (pid 2524, LISTENING).
- **Update 2026-11-27: Umer's live test PASSED** ("haan test kar liya, ab fast chal raha hai"). Not formally "accepted" yet. No code changed after QUICK4.
- **Next step (Umer):** acceptance decision. (Original test list:) try by voice: "Hey SAMMI, open downloads", "downloads folder kholo", "play the GTA 6 trailer on YouTube", "youtube pe arijit singh chalao", "what's trending in gaming today", "open chrome and my documents folder". Then acceptance decision. Personal recommendations need `/privacy profile on` + a `profile_summary.txt` Umer approves (not created by Claude).

## 46. RESUME HERE (NEW CHAT): full "Dexter for SAMMI" plan written; build starts in the new chat (2026-11-27)
- **Umer (2026-11-27):** "saare features daal do", SAMMI must be on the taskbar as soon as the laptop opens, connect his own apps/folders/websites/social media/WhatsApp (no Twitch/OBS), be intelligent (e.g. a detailed, warm birthday email for his mom), ChatGPT API on Monday, a speed check + speed-up at the end. **Do NOT start before the new chat; plan only.**
- **Plan:** `DEXTER_PLAN_20261127.md` (phases A-L, decisions D1-D8, order of work, honest limits). Section 45's Dexter step was live-tested OK but is not formally accepted.
- **Next chat:** read the plan, get Umer's answers to D1-D8 (or use Claude's suggestions if he says so), backup, baseline chain (`gmail_verification.ps1`, last green QUICK4 = 53/53, 5,244 checks), then Phase A → C → B.- **Update 2026-11-27:** Umer approved Claude's suggestions for D1-D7 ("tumhare mashware theek hain"): mixed style, short morning brief, volume change by voice allowed, the phase-E site list, WhatsApp Send card + click, tips on (max 1 per 10 min), start with Windows. D8 (ChatGPT key) open until Monday. Build starts in the NEW chat with Phase A.

## 47. RESUME HERE (NEXT SESSION): Dexter plan Phase A (SAMMI on the taskbar) IMPLEMENTED; waiting for Umer (2026-11-27)
- **Umer:** "Dexter plan shuru karo". Full record: PROGRESS.md "Dexter plan, Phase A". Backup `SAMMI_backup_20261127_034709`. Baseline `DEXA_BASE` green.
- **Done:** new `sammi_shortcut.py` (identity `SAMMI.Desktop`, SAMMI.lnk in Start Menu + Desktop, icon `gui\sammi.ico`), `sammi_gui.py` sets the identity before the window exists, new `test_sammi_shortcut.py` (44), mutant set `shortcut` 7/7. Both shortcuts exist on the laptop; Windows lists "SAMMI" = `SAMMI.Desktop`. SAMMI restarted from the Start Menu shortcut at 03:53 (pid 3492, LISTENING).
- **Regression driver:** `..\_testing\gmail_20261126\gmail_verification.ps1 -Tag <new>`; last green **`DEXA1`**: 54/54 suites, all mutant sets killed, E2E 46/46 ×2, 7/7. Exit code 1 of the driver is normal.
- **Waiting for Umer:** (1) his yes to switch start-with-Windows ON (D7 was approved as a plan decision; the switch itself writes the HKCU Run value, asked again in this session); (2) one right-click on Start > SAMMI > "Pin to taskbar" (Windows 11 blocks self-pinning) — or he lets Claude do it with computer use; (3) restart test; (4) Phase A acceptance.
- **Next (plan order):** Phase C (intelligent writing, the mom birthday email), then B (greeting/style, D1 mixed, D2 morning brief).
- **Update 2026-11-27 ~04:15 (Umer):** he **pinned SAMMI to the taskbar himself** ("pin kar diya hai"). Restart test NOT done yet (he is watching a movie). Start with Windows still OFF (no answer yet).
- **Umer's instruction for the NEXT chat:** do ALL remaining Dexter phases in ONE overnight run, not one by one, while he sleeps; he wants it finished when he wakes. Order: C → B → D → E → F → G → H → I → K (speed, without ChatGPT) → L. Phase J (ChatGPT) waits for his key on Monday. Keep per phase: backup, tests, full chain, HANDOFF/PROGRESS; if a phase fails, roll it back from its backup and carry on with the next one, so SAMMI always keeps working. Things that still need Umer in the morning: typing contact emails/WhatsApp numbers (`/contacts add`), any new download, the start-with-Windows yes, every voice live test and every acceptance. Keep the laptop awake (keep-awake request) during the run.
- **Update 2026-11-27 ~04:20 (Umer):** "Downloads: you have all my permission. Whatever permission you need, you have it from me." → for the overnight run, downloads of packages/models needed by the plan are APPROVED in advance. Use official sources only (PyPI, official model releases), pin SHA-256, and list every download in the morning report. Hard limits stay: no passwords, keys or payments; nothing is sent to another person without Umer's own Send click; contact addresses/numbers only typed by Umer; no CAPTCHA/bot-check workarounds; no reading of private messages.
- **Start with Windows:** Claude tried to switch it on after this message (`sammi_startup.enable()`), but the Claude Code permission check BLOCKED the registry write. Still OFF. Umer can do it in one click in SAMMI (Settings > Start with Windows > Yes card), or allow the action in Claude Code.

## 48. RESUME HERE (NEXT SESSION): Dexter overnight run DONE — Phases C, B, D, E, I, F, G, H, K, L implemented; J waits for Monday (2026-11-27)
- **Status:** all Dexter phases except J (ChatGPT) are IMPLEMENTED and **NOT accepted**. Full record: PROGRESS.md "Dexter plan, overnight run". Timeline + every number: `..\_testing\dexter_20261127\RUN_NOTES.md`. No downloads were needed (standard library + what was installed).
- **New files:** contacts.py, writing.py, dexter.py, dexter_state.py, greeting.py, weather.py, desktop_control.py, store_apps.py, site_search.py, whatsapp.py, reminders.py, dexter_gui.py, dexter_testkit.py, test_dexter_writing.py (108), test_dexter_personality.py (70), test_dexter_control.py (108), test_dexter_whatsapp.py (78), test_dexter_gui.py (28). Changed: sammi_core.py, brain.py (+compose), tool_registry.py (26 tools), tool_executor.py, permissions.py, tools.py (new end block only), sammi_gui.py, gui/qml Main / Conversation / SettingsView.
- **Regression driver:** `..\_testing\dexter_20261127\dexter_verification.ps1 -Tag <new> -Extra @('test_dexter_writing.py','test_dexter_personality.py','test_dexter_control.py','test_dexter_whatsapp.py','test_dexter_gui.py')`. Exit code 1 is normal. Final chain **`DEXFINAL1`**: **GREEN** (05:43–05:51): 59/59 suites exit 0, SECURITY 51/51, M7 23 + 1 not applied, M8 40 + 1 not applied (both known), M9 17/17, M10 25/25, M11 49/49, GMAIL all sets killed, DEXTER control pass + 37/37 (writing 11, personality 8, whatsapp 9, gui 3, desktop 6), E2E 46/46 ×2, E2E mutants 7/7 caught.
- **SAMMI was restarted with the new code at 13:51 on Umer's word** ("haan, restart karo"), from the Start Menu shortcut: pid 21884, LISTENING, the morning brief was given by the real app. (It was not restarted during the night on purpose: the brief would have woken Umer.)
- **Afternoon follow-up (Umer: "kuch reh tu nahi gaya ... sab plan mutabiq ... test ... bug fix"):** added the two missing plan items, routines (`/routine add <name>: a, b, c`, "open my <name> setup") and "close all games" (Steam / Counter-Strike 1.6 fail the M4 program checks here, so SAMMI says it cannot close them), plus the caption rule; live read-only integration checks all OK (`live_check.log`); a side effect in my own new test (real Explorer window) fixed. Chain **`DEXFINAL2`**: **GREEN** (13:51–14:00): 59/59 suites exit 0, SECURITY 51/51, M7 23 + 1 not applied, M8 40 + 1 not applied (both known), M9 17/17, M10 25/25, M11 49/49, GMAIL all sets killed, DEXTER control pass + 39/39 (writing 11, personality 8, whatsapp 9, gui 3, desktop 8), E2E 46/46 ×2, E2E mutants 7/7. This is now the last green chain.
- **Things only Umer can do:** (1) `/contacts add mom <her email>` and `/contacts add <name> +92 ...` for WhatsApp (typed, once per person); (2) `/city <your city>` (typed, once); (3) start with Windows: Settings > Start with Windows (his click); (4) live voice tests; (5) acceptances.
- **Morning live test list (by voice after "Hey SAMMI"):** "good morning SAMMI" (brief) · "what's the weather" · "write an email for my mom wishing her happy birthday" then "make it more emotional" then click Send · "send a WhatsApp to <name> that I'm coming at 8" (Send card, then WhatsApp sends) · "open whatsapp" · "put chrome and vs code side by side" · "hide everything" / "bring everything back" · "volume up" / "set volume to 40" / "mute" · "pause" / "next song" · "play my music" · "search shoes on daraz" · "directions to Lahore" · "open instagram" · "remind me in 2 minutes to drink water" (wait for it) · "what are my reminders" · `/routine add study: chrome, vs code, documents` then "open my study setup" · "close all games" (with Call of Duty open) · window: Tap to talk, Chat mode, Open link after a news answer, Settings rows.
- **Honest limits (unchanged):** SAMMI never reads or posts on Instagram / Facebook / TikTok / WhatsApp; email bodies are one paragraph (accepted drafts rule: no line breaks); window control works for known apps only; "Tap to talk" gives a 6 s window; the typed `/volume 50` still answers read-only (natural "set volume to 50" works).
- **Next:** Monday Phase J (ChatGPT: Umer pastes `OPENAI_API_KEY` into .env himself), then acceptance decisions.

## 49. RESUME HERE (NEXT CHAT): Umer's first live test found 3 problems — research + fix them first (2026-11-28)
Umer's screenshots (02:12-02:16), his words: "fixes next chat mein, sab research karke theek karna".
1. **Mom's number was saved under "ali".** He typed `/contacts add ali +92 335...` (meant for mom), then typed "no its my mom number" -> that went to Gemini chat, which answered "Alright, I will remember that!" — a FALSE claim (Gemini cannot save anything). Fix: router/chat rules must never claim to remember/save/change contacts (point to /contacts); add `/contacts rename <old> <new>` (typed) and a local answer for "that's my mom's number" style corrections; show the saved name clearly after /contacts add.
2. **"send my email to my mom singhi" -> contact "mom singhi" not found.** Mom's email was never added (only the number under ali), and the misheard extra word broke the lookup. Fix: contact lookup should try the known family word inside the spoken name ("mom singhi" -> mom), and the reply should say exactly what is missing ("I have no email for mom; type /contacts add mom <email>"). Also voice heard "signed my mom's number saying hi" for "send my mom a WhatsApp saying hi" -> the WhatsApp parser/router should handle misheard "signed/sent/send" + "message mom" forms.
3. **"Hey SAMMI" must be said again and again; it hears only once.** Research the wake path live (keyword threshold, the 2nd ASR wake check, follow-up window 6 s, speech gate 0.4 s, the runtime's renew) with recordings of Umer's voice before changing wake.py (hash-pinned, M8 mutants). Note the screenshots show VOICE chip grey / "Voice replies OFF": SAMMI was not speaking replies at that time — check why (voice toggled off by Chat mode or /voice?) as part of this.
Also check: GUI chips layout OK on the real screen (seen fine).
- **DONE 2026-11-28 ~03:17 → Section 50.**

## 50. RESUME HERE (NEXT SESSION): the 3 live-test problems of Section 49 FIXED; waiting for Umer's live test (2026-11-28)
- **Umer:** "HANDOFF 49 fix karo". Backup before coding `SAMMI_backup_20261128_022626` (+ `_SHA256.txt`, 178 files, 0 mismatches). Evidence `..\_testing\h49_fix_20261128\`. Full record: PROGRESS.md "HANDOFF 49 fixes".
- **Root causes found (with Umer's screenshots 02:14 / 02:16 and the runtime log):**
  1. **Wake word heard only sometimes:** the keyword spotter hears **0 of Umer's own recorded "Hey SAMMI"s** (it hears 40/40 synthetic voices), so the Parakeet 2 s window is the real wake path, and it wrote "hey sammy" in only **69%** of his near tries (else "hey smy", "he say me", "hey eammy" ... depending on where the phrase fell in the window). Also: typing anything paused listening until Listen was pressed (log: MUTED 02:08:10 → 02:14:03, so every "Hey SAMMI" in between was ignored), and "Hey SAMMI" said again inside the 6 s follow-up window lost the command that came after the pause.
  2. **Voice replies OFF:** the Chat/Voice buttons used the `/voice` toggle; two quick clicks left voice off (sammi_dexter.json changed 02:08:23). One failed reply (TTS error) also switched the voice off for good.
  3. **Contacts:** `/contacts add this is my mom email <address>` saved the whole sentence as the name (Umer's file has the contacts "ali" = mom's number and "this is my mom email"); "no its my mom number" went to Gemini, which falsely said "I will remember that"; "mom singhi" was not found.
- **Fixes:** `wake.py` window every 0.3 s (was 0.5 s, gate still over 0.5 s) + "Hey SAMMI" alone in the follow-up window records the command next; `local_asr.WAKE_NEAR_RE` (his measured forms); window: typing pauses listening and it **comes back by itself** after the typed command (`sammi_gui_bridge.pause_for_typing`/`end_turn`; not in Chat mode, not after an explicit Mute, not after a typed /wake); Chat/Voice use exact `/voice off`/`/voice on` (+ `keep_listening`); voice off only after 3 failed replies in a row; `contacts.py` name from a sentence, `/contacts rename <old> [to] <new>` (typed only, merges when nothing clashes), family word inside a misheard name, local honest answer to "that's my mom's number" (names the exact rename command); router rule + `tool_registry.honest_reply` filter: never "I will remember / I've saved"; WhatsApp parser accepts misheard "signed/sent ... saying ...".
- **Measured (Umer's own recordings, local only):** every 2 s window of 10 real wake clips + 234 non-wake clips (`wake_window_eval.py`, `wake_window_analyse.py`, `final_rule_check.log`): near tries **27/27 wake** (was 31/45 = 69%), **0/234 false wakes** (cmd_01/02 excluded: Umer said "Hey Sammy" in those recordings). Real `wake.listen()` on one continuous room timeline (`repeat_wake_probe.py`): 6 wakes in a row **5/5** (was 3/5; the 6th clip is silent), with follow-up on **5/5** (was 4/5), follow-up commands without the wake word 4/4, a command 7 s later without the wake word correctly NOT heard. Far voice (no headset, far_02) is still not woken: a microphone-distance limit, not changed here.
- **Tests:** new `test_live_test_fixes.py` (110; the runner accepts only letters and _ in test names), test_wake.py 152 (+6), test_local_asr.py 66 (+2). New mutation set `h49_mutation.py` (26). Hashes re-pinned: `sammi_core.py` `8FB260F7…6CB9`, `wake.py` `16ABEC93…8E53`, `local_asr.py` `BCC880FE…6004`.
- **Regression driver:** `..\_testing\h49_fix_20261128\h49_verification.ps1 -Tag <new> -Extra @('test_dexter_writing.py','test_dexter_personality.py','test_dexter_control.py','test_dexter_whatsapp.py','test_dexter_gui.py','test_live_test_fixes.py')`. Last green **`H49B`** (03:06–03:16): **60/60 suites exit 0**, SECURITY 51/51, M7 23 + 1 not applied, M8 40 + 1 not applied (both known), M9 17/17, M10 25/25, M11 49/49, GMAIL all sets killed, DEXTER 39/39, **H49 26/26**, E2E 46/46 ×2, E2E mutants 7/7. Driver exit code 1 is normal. (H49A: only the new test file was refused by the runner because of the digits in its old name.)
- **SAMMI restarted 03:17** with the new code (`sammi_gui.py --quit`, then the Start Menu shortcut): pid 4476, LISTENING, Jenny worker running.
- **Umer's contacts file NOT changed by Claude.** To fix it, type in SAMMI: `/contacts rename ali mom` and then `/contacts rename this is my mom email mom` (mom then has the number and the email).
- **Next step (Umer):** live test: say "Hey SAMMI, open YouTube" several times in a row; type something, then say "Hey SAMMI" (no Listen click needed now); after an answer say "Hey SAMMI … open chrome" again quickly; click Chat then Voice quickly (Voice replies must be ON); "no its my mom number"; "send my mom a WhatsApp saying hi". Then acceptance decisions. Phase J (ChatGPT) still waits for Monday.
- **Update 2026-11-28 (Umer's live report):** email to mom sent correctly, WhatsApp message to mom sent correctly, and Umer renamed "ali" to "mom" himself (checked, names and field types only: one contact, `mom`, with email and phone). He did NOT report on the other live checks (repeated "Hey SAMMI", listening after typing, Chat → Voice), and has not said "accepted". No code changed.
- **Update 2026-11-28 (later):** asked "Is \"Hey SAMMI\" now working every time?", Umer answered **"Yes, working"**. Typing-resume and Chat → Voice were not asked about separately. Still not formally accepted.
- **Update 2026-11-28: the HANDOFF 49 fix is ACCEPTED by Umer** ("Yes, accepted"). Last green chain H49B. This accepts the Section 49/50 fix only; the earlier items listed as not accepted (M11, Phase 1 Brain, Ears, Gmail send, one-click screenshot, voice cache + pause, Jenny, the Dexter phases) are unchanged. Next planned: Phase J (ChatGPT, Monday, Umer's key).

## 51. RESUME HERE (NEXT SESSION): open-all-apps fix IMPLEMENTED ("open my vs code" works, Windows' own app list); waiting for Umer's live test (2026-11-28)
- **Umer:** the apps-opening fix "do it now". Backup `SAMMI_backup_20261128_041738`. Evidence `..\_testing\apps_fix_20261128\`. Full record: PROGRESS.md "Open-all-apps fix".
- **What changed:** new `windows_apps.py` (Windows' app list via COM, read once in the background; nicknames + initials; safety verdict; opens through shell:AppsFolder after a re-check), new permission kind `open_windows_app` in `permissions.py` (asked once, /trust remembers), `sammi_core.find_app()` / `open_windows_app()`, `tool_executor.open_app`, `dexter.resolve_routine_item`. 84 of 142 entries on this laptop open; 42 refused (cmd, PowerShell, Python, Terminal, Registry, admin tools, Quick Assist, Power Automate ...); 16 help/manual entries skipped.
- **Tests:** `test_windows_apps.py` 167/0, `apps_mutation.py` 27/27. Driver: `..\_testing\apps_fix_20261128\apps_verification.ps1 -Tag <new> -Extra @('test_dexter_writing.py','test_dexter_personality.py','test_dexter_control.py','test_dexter_whatsapp.py','test_dexter_gui.py','test_live_test_fixes.py','test_windows_apps.py')`. Last green **`APPS2`** (61/61 suites, all mutation sets, E2E 46/46 x2). Hash pins re-set: permissions.py `2A710C3F…4BC1`, sammi_core.py `47F347C3…ABDC`.
- **SAMMI restarted 04:46** (pid 13896, LISTENING).
- **Next step (Umer):** live test: "Hey SAMMI, open my VS Code" (no question: already approved), "open WPS Office" / "open Word" / "open Claude" / "open Steam" (one question the first time; type /trust to remember), "open command prompt" (must refuse). Then acceptance. Phase J (ChatGPT) still waits for Monday.

## 52. RESUME HERE (NEXT SESSION): December 1 live-test fixes IMPLEMENTED (open Claude, side by side, minimize, local song, offline); waiting for Umer's live test (2026-12-01)
- **Umer:** HANDOFF 51 tested OK ("sab theak chala"); then: "open Claude" did nothing, minimize a tab, "open YouTube" + "put VS Code side by side", "open media player and play intro song". He asked for the plan first and said "start" (approved incl. minimize of any window). Backup `SAMMI_backup_20261201_162326`. Evidence `..\_testing\dec1_fix_20261201\`. Full record: PROGRESS.md "December 1 live-test fixes".
- **What changed:** `windows_apps.py` (cloud/clawed/... -> Claude, vs court/... -> VS Code), `desktop_control.py` (side by side waits for a just-opened window; one-app side by side; minimize app / front window / SAMMI; Claude + YouTube windows), `dexter.py` (opens a missing app first; minimize; local song), new `local_songs.py`, `permissions.py` (+ `window_arrange:minimize`, `play_song:local` developer-trusted), `sammi_core.py` (minimize any open window of a known app; restore/close keep M5.3; spoken offline answer).
- **Tests:** `test_live_command_fixes.py` 126/0 (new); intended changes: test_sammi_gui_bridge.py pins (permissions.py `EF3827B8…CDAB`, sammi_core.py `3D096D71…8B94`), test_terminal_golden.py (`/permissions` lists the 2 new ids). Mutation `dec1_mutation.py` 30/30 + control (DEXTER mutant `untitled_window_used` no longer applies to the rewritten find_window; re-aimed as `untitled_window_used_v2` in DEC1, killed). Driver: `..\_testing\dec1_fix_20261201\dec1_verification.ps1 -Tag <new> -Extra @('test_dexter_writing.py','test_dexter_personality.py','test_dexter_control.py','test_dexter_whatsapp.py','test_dexter_gui.py','test_live_test_fixes.py','test_windows_apps.py','test_live_command_fixes.py')`. Last green **`DEC1B`** (62/62 suites exit 0, all mutation sets as before, E2E 46/46 x2, E2E mutants 7/7). DEC1A: only test_terminal_golden (the /permissions list) failed, fixed.
- **SAMMI restarted 17:02** (pid 10360, LISTENING).
- **Next step (Umer):** live test: "open Claude" (asked once the first time; /trust remembers), "open VS Code and Chrome side by side" (VS Code closed first), "open YouTube" then "put VS Code side by side", "minimize this window", "minimize Chrome", "minimize your tab" (SAMMI's own window), "open media player and play intro song", and with Wi-Fi off any question (short offline answer). Then acceptance. Phase J (ChatGPT) still waits.

## 53. RESUME HERE (NEXT SESSION): Urdu second ear (local Whisper) IMPLEMENTED; waiting for Umer's live test (2026-12-01 evening)
- **Why / what:** see PROGRESS.md "Urdu second ear: local Whisper". Canary first; Whisper turbo only when Canary's text is no local command, and only used when Whisper recognised Urdu/Hindi. New `urdu_ears.py`; hooks in `wake.py` / `sammi_core.py`. Off switch `SAMMI_URDU_EARS=off` in `.env`. Backup `SAMMI_backup_20261201_192624`.
- **Expectation told by the data:** about half of Umer's Urdu test sentences get through (5/10); English unchanged (0/27 changed); about 2-3 s extra for anything that is not a clear local command; SAMMI uses about 1.1 GB more memory.
- **Tests:** `test_urdu_ears.py` 88/0, `urdu_mutation.py` 23/23. Driver: `..\_testing\whisper_20261201\urdu_verification.ps1 -Tag <new> -Extra @('test_dexter_writing.py','test_dexter_personality.py','test_dexter_control.py','test_dexter_whatsapp.py','test_dexter_gui.py','test_live_test_fixes.py','test_windows_apps.py','test_live_command_fixes.py','test_urdu_ears.py')`. Last green **`URDU3`** (63/63, all mutation sets, E2E 46/46 x2).
- **SAMMI restarted 19:50** (pid 720, listening).
- **Also decided / measured today:** Gemini hearing audio got 10/10 Urdu (~1.6 s) but Umer rejected it (Gemini is often busy); nothing of it is in SAMMI. ChatGPT (Phase J) comes in 2-3 days; then compare OpenAI transcribe on the same 10 clips in `..\_testing\whisper_20261201\urdu_voice\`.
- **Next step (Umer):** live test of Urdu and English commands, and the Section 52 list (not yet reported separately). Then acceptance or switch-off.

## 54. RESUME HERE (NEXT SESSION): Umer's "last job" list after the Urdu ear live test (2026-12-01 ~20:05) - NOT started
- **Umer is very frustrated** ("sab bigar diya"). He wants ONE complete fix, everything smooth, then no more breakage. He asked to confirm understanding first; work starts in the NEXT chat (wait for his go-ahead there if he asks for the plan again).
- **His list:**
  1. Hearing: he had to repeat commands many times before SAMMI acted.
  2. SAMMI "heard" things he never said (e.g. "it was a great experience") - likely Whisper hallucinating on silence/noise; must never happen.
  3. Replies not right / not what he said ("aaj ka mausam kya hai" was answered correctly).
  4. Urdu must be understood properly (Roman Urdu commands, Urdu word order: "vs code ki window ko minimize kar do", "ye window minimize kar do").
  5. Minimize via Gemini fails ("I cannot identify that app"): tool_executor.window_control only knows SAMMI-opened windows; Dec 1 any-window minimize was not wired into the brain tool path; local parser does not know Urdu word order.
  6. No "Hey SAMMI" again and again: always listening in the background; he just says "SAMMI <command>" (e.g. "SAMMI ye band kar do").
  7. Smooth, as fast as possible.
- **Also seen:** SAMMI used 3.2 GB (laptop memory 81%) with Whisper turbo loaded; "jawburn's ghost" was misheard and played YouTube "Ghost" (what he said is unknown - ask).
- **State:** Section 53 code (urdu_ears.py) is live and NOT accepted; off switch SAMMI_URDU_EARS=off; backup before it `SAMMI_backup_20261201_192624`.
### 54b. Added by Umer 2026-12-01 ~20:10 (part of the same last job)
8. **Code review first:** check all recent code fixes/changes, because he used a lower model (Sonnet) and fears it broke things. Facts from the chat: the Dec 1 live-command fixes (HANDOFF 52) came before the model switch; all Whisper / urdu_ears work (HANDOFF 53) was done while the session model was Sonnet 5.5. Review both, compare against `SAMMI_backup_20261201_162326` and `SAMMI_backup_20261201_192624`; judge by the code, not by which model wrote it.
9. **Stop must work:** SAMMI gave unwanted replies; he said "stop SAMMI stop" again and again and it did not stop. Stop must work reliably in English AND Urdu (e.g. "ruk jao", "bas karo", "chup", "SAMMI stop"). Investigate barge_in.py (only armed while speaking in wake mode) and the stop parsing.
## 55. RESUME HERE (NEXT SESSION): Umer's "last job" list (Section 54) IMPLEMENTED; waiting for his voice recording + live test (2026-12-02)
- **Umer:** "start" (after the plan; model Opus 5.5). Backup `SAMMI_backup_20261202_035408`. Evidence `..\_testing\lastjob_20261202\`. Full record: PROGRESS.md "Umer's last job list".
- **Done:** phantom words (no VAD speech -> no command; junk text; no follow-up without the name), "SAMMI <command>" (bare name wakes; "I am Sammy" never), stop in English + Urdu for the whole command (thinking + speaking; nothing more said or run after it; Stop button + Esc), Roman Urdu commands (urdu_commands.py), minimize through the brain path, "ye band kar do" = close the front app (asks every time), the Urdu ear never uses words said before the name, a short beep when a command was heard (SAMMI_CUE=off). Health check before (LASTJOB0) and after (**LASTJOB1 green**, LASTJOB 36/36).
- **SAMMI restarted 04:20** (pid 9908).
- **Next step:** Umer records ~3 min of his voice (`python record_lastjob_voice.py` in `..\_testing\lastjob_20261202\`, run BY CLAUDE in a terminal tab he can see; he only speaks), then Claude runs `eval_lastjob_voice.py <new.json>` and tunes the bare-name / stop-word lists if needed; then Umer's live test and acceptance. Still unknown: what he said for "jawburn's ghost". Phase J (ChatGPT) still waits.
- **Update 2026-12-02 13:30:** Umer recorded his voice; bare-name forms and stop-word forms tuned on it (wake 6/8, stop while speaking 4/6, as a command 5/6; 0 false wakes on his normal sentence / silence). Chains LASTJOB3 + LASTJOB4 green (M7/M8/M9 timeouts were laptop standby). SAMMI running (pid 8240). **Next:** Umer's live test, then acceptance.
- **Update 2026-12-02 14:00:** live test failed on Urdu; Umer chose **Gemini ear with a 3 s limit** (gemini_ears.py; audio of a command the laptop cannot understand goes to Gemini, else Whisper). Replay: Urdu 16/17 right, ~1.4 s. Beep now a WAV; 'polo'=kholo for known apps. SAMMI restarted 13:54. Next: chain LASTJOB6 result, then Umer's live test.
- **Update 2026-12-02 ~14:35:** final chain **LASTJOB8 green** (64/64, LASTJOB 45/45, E2E 46/46 x2). SAMMI pid 8552 has the final code. Next: Umer's live test, then acceptance.
- **Update 2026-12-02: ACCEPTED by Umer** after his live test ("test sahi, accepted"): the last-job fixes (Section 54/55) incl. the Gemini 3 s Urdu ear. Last green chain LASTJOB8. Earlier items listed as not accepted stay unchanged. Next: Phase J (ChatGPT) when his key arrives.
