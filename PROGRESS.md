# SAMMI -- Progress (only the truth)

## START HERE (for a new chat)
- Project: SAMMI, Umer's personal AI assistant on Windows 11 (Python 3.14.7, folder Documents\SAMMI\SAMMI).
- Rules: inspect files first, no rewrites, small steps, free tools, tests for every feature, test on the
  laptop, never claim untested things work, update this file after each milestone.
- Done and tested on the laptop: Gemini brain (gemini-3.5-flash, English replies), open apps/sites with
  typo matching, Sonia voice + /voice switch, /mic push-to-talk.
- Milestone 1 Local Memory (/remember, /memories, /forget; files memory.py, test_memory.py) is DONE:
  test_memory.py passed 74/74 on the laptop (screenshot, 2026-11-02) and Umer said the SAMMI commands
  worked ("sahi chala", 2026-11-03).
- Milestone 2 (Voice performance) is DONE (2026-11-03, see "Roadmap Milestone 2" below): the voice speaks in sentence
  pieces (long text first sound 17.9 s -> 3.8 s, no pauses heard) and Gemini now uses thinking_level "minimal"
  (3.6 s -> about 1.4 s in the measurement). Umer ran test_brain_thinking.py and main.py on the laptop and said
  "sab sahi chala" (no stopwatch numbers and no details about answer quality were given).
- Milestone 3 (Persistent settings) is DONE (2026-11-04, see "Roadmap Milestone 3" below): Linux tests pass (163 + 38) and
  Umer ran the Windows test steps (4 test files, then /voice 2, restart, hello) and said "sahi chala" (no screenshots or
  details were given).
- Milestone 4 (Permission system) is COMPLETE (2026-11-07, per Umer). M4 implementation files are reported copied into
  the original Windows project. Python compilation passed, and Umer confirmed all four updated Windows test files passed:
  test_action_log.py, test_main_permissions.py, test_permissions.py, and test_installed_apps.py. No new exact counts were
  supplied for this run; earlier package counts remain historical. Quiet-room SAMMI Vosk microphone checks passed:
  YES -> "yes", NO -> "no", silence -> empty transcript, MAYBE -> "maybe"; only exact "yes" is accepted. Claude's
  independent review verdict was PASS WITH WARNINGS. Known limitations and unverified end-to-end checks remain documented
  below; completion does not mean those limitations were resolved. Milestone 5 has NOT started and requires Umer's
  explicit approval.
- 2026-11-10: offline regression baseline completed by Claude and approved by Umer (backup SAMMI_backup_20261110_115118;
  1,503 PASS / 0 FAIL / 1 SKIP / 0 BLOCKED; one approved test-only fix in test_memory.py). Details: "Offline regression
  baseline (2026-11-10)" at the end of this file. Milestone 5 has still NOT started.
- 2026-11-10 (later): M5.1 read-only volume status (/volume, volume status, what's the volume?, whats the volume) was
  implemented and verified by Claude with Umer's approval of each phase (A, D1, B, C, D2, E). Full offline regression
  1,807 PASS / 0 FAIL / 1 SKIP / 0 BLOCKED; real read and real main.py run both worked. Awaiting Umer's acceptance of
  M5.1. Details: "Roadmap Milestone 5.1" at the end of this file. M5.2 and later have NOT started.
- 2026-11-10 (later): M5.2 screenshots (/screenshot, take a screenshot, screenshot lo; /screenshot on|off|status) were
  implemented and verified by Claude with Umer's approval of each phase (A, D1, B, C, D2, E). Off by default; switched on
  with /screenshot on + typed YES and off with /screenshot off. Full offline regression 2,114 PASS / 0 FAIL / 2 SKIP /
  0 BLOCKED; real capture and real main.py run both worked. Awaiting Umer's acceptance of M5.2. Details: "Roadmap
  Milestone 5.2" at the end of this file.
- Small ideas: a male British voice (en-GB-RyanNeural / en-GB-ThomasNeural, both exist in Umer's edge-tts list,
  Umer has NOT listened to them yet): write SAMMI_VOICE=en-GB-RyanNeural in .env.
- Gemini FREE tier gives only 20 requests per day per model (429 error on 2026-11-03). Do not run
  measuring scripts that call Gemini many times.
- Umer's full roadmap (10 milestones) is listed at the bottom of this file.

## Current roadmap status (2026-11-07)
- M1 — Local Memory: COMPLETE
- M2 — Voice Performance: COMPLETE
- M3 — Persistent Settings: COMPLETE
- M4 — Permission System: COMPLETE; documented limitations and unverified integration checks remain below.
- M5 — Laptop Control: NOT STARTED
  - Update 2026-11-10: M5.1 (read-only volume status) implemented and verified; awaiting Umer's acceptance.
    M5.2 and later NOT started. See "Roadmap Milestone 5.1" at the end of this file.
  - 2026-11-10: Umer ACCEPTED M5.1 as complete. M5 — Laptop Control: IN PROGRESS (M5.2 and later NOT started).
  - Update 2026-11-10 (later): M5.2 (screenshots) implemented and verified; awaiting Umer's acceptance.
    See "Roadmap Milestone 5.2" at the end of this file.
- M6 — File Management: PLANNED
- M7 — Messaging: PLANNED
  - Update 2026-11-16: M7 (Option A, local drafts) implemented and verified; mail handoff BLOCKED on this laptop
    (mailto: handler is ChromeHTML). READY FOR UMER'S REVIEW, NOT accepted. See "M7 local drafts implemented" at the end.
  - 2026-11-16: Umer FORMALLY ACCEPTED M7. M7 — Messaging: COMPLETE (ACCEPTED BY UMER). See "M7 formal acceptance" at the end.
- M8 — Wake Word: PLANNED (NOT STARTED; reserved for a new chat)
  - Update 2026-11-16 (later): M8 local wake word implemented and verified under Umer's full M8 authorization.
    IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE (live microphone test with Umer pending; NOT accepted).
    See "M8 local wake word 'Hey SAMMI'" at the end.
  - 2026-11-17: Umer FORMALLY ACCEPTED M8. M8 — Wake Word: COMPLETE (ACCEPTED BY UMER). See "M8 formal acceptance" at the end.
- M9 — Desktop App: PLANNED
  - 2026-11-17: roadmap changed by Umer (D1): M9 Interaction Layer Refactor, M10 Background Runtime and Lifecycle,
    M11 Desktop GUI / System Tray / Windows Startup, M12 Final Integration and Acceptance.
  - 2026-11-17: M9 (Interaction Layer Refactor) IMPLEMENTED / AWAITING USER ACCEPTANCE (NOT accepted). See "M9 Interaction
    Layer Refactor" at the end.
  - 2026-11-17: Umer FORMALLY ACCEPTED M9. M9 — Interaction Layer Refactor: COMPLETE (ACCEPTED BY UMER). See "M9 formal
    acceptance" at the end. M10 NOT started; reserved for a new chat.
- M10 — Final Integration: PLANNED (now: M10 Background Runtime and Lifecycle — NOT STARTED; M11, M12 PLANNED)
  - 2026-11-21: M10 (Background Runtime and Lifecycle) IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE (NOT accepted;
    Umer's live microphone test pending). See "M10 Background Runtime and Lifecycle" at the end. M11, M12 NOT started.
  - 2026-11-24: Umer FORMALLY ACCEPTED M10. M10 — Background Runtime and Lifecycle: COMPLETE (ACCEPTED BY UMER). See "M10
    formal acceptance" at the end. M11 NOT started; it will start in a separate NEW chat.
- M11 — Desktop GUI, System Tray and Windows Startup
  - 2026-11-24: GUI mockup APPROVED (Concept B "Reactor" + Concept A's conversation); implementation not started.
  - 2026-11-25: IMPLEMENTED under Umer's full M11 authorization; automated verification green; the real desktop app was
    launched and left running. IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE (Umer's manual live test pending; NOT
    accepted). See "M11 Desktop GUI, System Tray and Windows Startup (implementation)" at the end.
## Decisions
- New project, from zero. The old Llama/Aether project is separate and was not touched.
- AI brain: hybrid. The brain is in the cloud (Gemini free tier), everything else is on the laptop.
- The brain is its own module, so the model can be changed later.
- 2026-10-28: SAMMI talks in English only (on screen and in voice). Umer can still write in
  Roman Urdu or Urdu; SAMMI understands it and answers in English.

## Milestone 1: text-only brain
- [x] Files written: brain.py, personality.py, main.py, test_personality.py
- [x] Installed on the laptop (pip install -r requirements.txt)
- [x] Gemini API key put in .env
- [x] test_personality.py was run and the quality was checked (2026-10-27, model gemini-3.5-flash;
      that test was with the old Roman Urdu personality)
- [x] Interactive main.py ran on the laptop and SAMMI answered (Umer used it on 2026-10-28)

## Test results (2026-10-27)
- gemini-2.5-flash: 404, closed to new users.
- gemini-3.8-flash: first 503 (busy), then 504 timeout, slow.
- gemini-3.5-flash: fast, 6 out of 6 answers came.
- Weakness found then: some answers were long, and the Urdu grammar had small mistakes.
  (This is one reason SAMMI now answers in English.)

## Milestone 2: first tool (open apps/websites) -- 2026-10-28
- [x] tools.py, test_tools.py written
- [x] Text-matching logic (match_action) passes 19 test cases (on Linux, nothing was opened)
- [x] test_tools.py ran on Umer's laptop: 19/19 PASS (2026-10-28)
- [x] Notepad opened on the laptop after confirmation (2026-10-28)
- [x] Chrome, Calculator, Brave opened (reported by Umer, 2026-10-28)
- [x] GitHub and Gmail opened in the browser (2026-10-28)
- [x] Google opened (2026-10-29) and YouTube opened (Umer confirmed, 2026-10-30)
- [x] A typo ("chorme kholo") was not caught by the tool at first; the brain told him to spell it correctly
- [x] 2026-10-30: typo-friendly matching added in tools.py (edit distance: 1 typo for names of 4-9
      letters, 2 for 10+, names under 4 letters must be exact). Only names from APPS/SITES can match,
      and yes/no confirmation is unchanged. test_tools.py now has 35 cases, all pass (on Linux).
- [x] Typo matching tested on Umer's laptop: test_tools.py and typo phrases in main.py gave the right result (Umer confirmed, 2026-11-02)
- Known limits: 3-letter words with typos (like "opn") are not matched; "open email" opens Gmail
  after the yes/no question (close enough to "gmail").
- [x] Saying "no" opens nothing: tested with Chrome, it did not open (2026-10-28)
- [x] Normal conversation (Gemini) kept working after a tool action
Security: only items in the APPS/SITES lists can open, and it asks yes/no every time.

## Milestone 3: SAMMI speaks (voice out) -- 2026-10-28
- [x] voice.py, test_voice.py written; small changes in main.py (say() + "/voice" switch)
- [x] edge-tts added to requirements.txt; installed on the laptop (edge-tts 7.3.1, Umer's screenshot)
- [x] test_voice.py ran on the laptop and audio played (Umer's screenshot)
- [x] Problem found: on Roman Urdu text, every voice (English, Hindi, Urdu) sounds bad and says
      Umer's name wrongly.
- [x] Decision: SAMMI answers in English, so the voice speaks the answer directly.
      The spoken text changes "Umer" to "Omer" and "SAMMI" to "Sammy" (screen text stays the same).
      Voice: en-US-AriaNeural (female) by default. Change it with SAMMI_VOICE in .env.
- [x] Optional Urdu mode still exists: SAMMI_SPEECH=ur in .env (Gemini converts to Urdu script,
      Urdu voice speaks). It costs one extra Gemini call per answer.
- [x] Text logic (cleaning, pronunciation fix) passes tests on Linux; the chat loop was run with a fake brain
- [x] New English version run on the laptop: test_voice.py (4 voices) and main.py (2026-10-29)
- [x] New English version ran on the laptop: test_voice.py (4 voices + Gemini real path) worked (2026-10-28)
- [x] Umer picked en-GB-SoniaNeural (2026-10-28)
- [x] 2026-10-29: voice switch added: "/voice list", "/voice 1|2|3" (VOICE_CHOICES in voice.py:
      Sonia, Aria, Jenny). Mock-tested on Linux only.
- [x] Voice switch tested on the laptop: "/voice list", "/voice 2", "/voice 1" worked (2026-10-29)
- [x] "open google" worked on the laptop (2026-10-29). YouTube still untested.
- [x] Default voice is now en-GB-SoniaNeural (built into voice.py, no .env line needed)
- [x] Umer confirmed Sonia (British) as the voice he wants (2026-10-30)
- [x] 2026-11-02: Umer is happy with the voice (Sonia). No need to choose more voices. The
      /voice switch stays in the code (Aria and Jenny are just extra options).
- Note: edge-tts needs internet (Microsoft's online voice). It does not work offline.
- Note: while SAMMI speaks, the chat waits (the next input comes after speaking ends). Ctrl+C stops it.

## Milestone 4: SAMMI listens (mic input) -- 2026-11-02
- [x] Decision (Umer): use Gemini to turn speech into text, with the same fast model SAMMI already
      uses (gemini-3.5-flash). The slow gemini-3.8-flash is not used.
- [x] mic.py written: type /mic, speak, press Space/Enter to stop (max 30 s, push-to-talk, Windows).
      brain.transcribe() sends the recording to Gemini; Roman Urdu comes back as Roman Urdu text,
      which then goes through the same steps as typed text (tools first, then the brain).
- [x] sounddevice added to requirements.txt (it has a Python 3.14 Windows wheel; pyaudio does not)
- [x] WAV packing tests pass; the /mic flow was run on Linux with a fake mic and fake brain
- [x] pip install -r requirements.txt on the laptop worked (2026-11-02)
- [x] test_mic.py ran on the laptop with the real mic + real Gemini (2026-11-02): it wrote Roman Urdu
      for a sung line and "Open Chrome" for a spoken sentence. So gemini-3.5-flash does accept audio.
- [x] /mic tried in main.py on the laptop: Umer said it worked correctly (2026-11-02)
- Not verified yet: that gemini-3.5-flash accepts audio input (the code is written for it).
  If it gives an error, the error text will tell us, and we switch to another way.
- Privacy: the recording is sent to Google (Gemini) only while in /mic mode; nothing is saved on disk.
- Note: it is push-to-talk (not always-listening) on purpose: simple, and SAMMI's own voice cannot
  be picked up by the mic.

## Roadmap Milestone 1: Local Memory -- 2026-11-02, confirmed working on the laptop 2026-11-03
Umer's roadmap document (2026-11-02) sets the order of work. This is its Milestone 1.
- [x] memory.py (new): notes saved in sammi_memory.json next to the code (readable JSON, laptop only)
- [x] Commands: /remember <text>, /memories, /forget <number>, /forget <words>, /forget all (asks yes/no)
- [x] Nothing is saved automatically. Only /remember saves. Conversations are never stored.
- [x] The notes are given to the AI as facts, not as instructions (so a note cannot order SAMMI around)
- [x] brain.py: Brain(memory_text=...) and Brain.set_memory(): a new /remember takes effect at once
      and the conversation so far is kept
- [x] main.py: memory commands wired in; short answers are spoken, lists are only printed
- [x] Safety: missing file = empty memory; broken file = moved to sammi_memory.corrupt-<time>.json and
      memory starts empty (nothing lost); atomic save (temp file, then swap); limits: 50 notes, 300 characters each
- [x] Privacy: notes are sent to Gemini (Google) as part of SAMMI's instructions. If a note looks like a
      password/OTP/PIN/secret/card or a long number, SAMMI asks yes/no first. (This check is simple word
      and number matching; it cannot catch everything. Do not save secrets.)
- [x] .gitignore: sammi_memory*.json added
- [x] test_memory.py (new): 74 checks pass on Linux (saving, reading, forgetting, missing file, 7 kinds of
      broken file, sensitive check, commands, prompt text, brain hook with a fake chat)
- [x] Chat loop mock-run on Linux with a fake brain: remember, list, forget, restart, broken file all worked
- [x] Old tests still pass on Linux: test_tools (35), test_voice (text part), test_mic (WAV part)
- [ ] pip install is NOT needed (no new packages)
- [x] test_memory.py run on the laptop: All 74 memory tests passed (2026-11-02)
- [x] /remember, /memories, /forget tried in main.py on the laptop: Umer said it worked (2026-11-03)
- (Umer's "sahi chala" covered the whole memory test list; no separate details were reported.)
- Known limits (still true): memory commands are typed (saying "remember that..." with /mic is not turned into
  /remember); /forget by words needs all the words to be in one note; the Gemini part (the AI really using
  the notes, and keeping history after set_memory) is only tested with a fake client.

## Roadmap Milestone 2: Voice performance -- started 2026-11-03
Measured first (measure_latency.py, on the laptop, no code of SAMMI changed). Facts:
- [x] measure_latency.py + test_measure_latency.py: 27/27 logic checks pass (Linux and the laptop).
- [x] Gemini (gemini-3.5-flash): the full answer took 3.6-3.9 s for a short, a medium and a long answer.
      The first streaming token came at about the same time as the full answer. So Gemini streaming
      would NOT help. (Idea, NOT tested: the model may "think" before answering; a smaller thinking
      setting might lower the 3.6 s.)
- [x] edge-tts was the biggest part: voice file for 6 s / 15 s / 32 s of speech took 3.6 s / 8.4 s / 16.9 s.
      The wait before the first sound (old way) was 7.2 s / 12.0 s / 20.9 s.
- [x] Network is not the problem (connection to Google 34 ms, to Microsoft's voice server 127 ms).
- [x] Mistake found: the measuring script called Gemini 2 times per question and used up the free
      daily limit (429). SAMMI's brain was blocked for about 2 hours. Lesson: measure the voice without Gemini.
- [x] voice_fast.py (new): cuts the answer into sentence pieces, makes up to 3 pieces at the same time,
      plays piece 1 as soon as it is ready. voice.py was not changed.
- [x] test_voice_fast.py: 33 checks pass on Linux (32 on the laptop, 1 Linux-only check is skipped) with fake voice/player.
- [x] compare_voice.py --quick on the laptop (2026-11-03, ONE run, 3-sentence text): first sound after
      11.13 s (old) vs 2.64 s (new). Umer confirmed it was fine ("ye sahi hai"). One run only; edge-tts
      timing jumps around, so the real saving is probably smaller than 76%. Longer text not compared yet.
- [x] main.py: say() now speaks with voice_fast (SAMMI_FAST_VOICE=0 in .env turns it off; Urdu mode uses the
      old way; an unexpected error switches back to voice.speak by itself).
- [x] test_main_voice.py: 19 checks pass on Linux with fake modules.
- [x] compare_voice.py (full, on the laptop, 2026-11-03 16:42, one run): medium text OLD 1.48 s vs NEW 1.01 s;
      long text (about 500 characters, 5 pieces) OLD 17.92 s vs NEW 3.79 s (79% less); waits between pieces 0.00 s.
      Note: the SAME medium text took 11.13 s (old way) in the first run and 1.48 s in this one, so edge-tts time
      jumps a lot between runs. Do not trust one run.
- [x] main.py with the new switch tried on the laptop (Umer's report, by eye, no stopwatch): for "hi" the text came in
      about 3 s and the voice 1-2 s later; for a longer question the text came in about 9 s and the voice about
      6 s later; NO pauses between sentences were heard. The 6 s is longer than compare_voice's 3.79 s: cause not known
      (edge-tts variance, a longer first sentence, or the estimate). Umer feels the chat is still slow; the biggest
      part now is Gemini.
- [x] Docs (2026-11-03): Gemini has a "thinking_level" setting (minimal/low/medium/high; support differs per model).
      gemini-3.6-flash default = medium and accepts minimal. The docs do NOT clearly say the default of gemini-3.5-flash.
      The 429 error named gemini-3.6-flash although SAMMI asks for gemini-3.5-flash (relation unknown).
      "minimal" does not guarantee thinking is off.
- [x] gemini_speed_check.py + test_gemini_speed_check.py written: asks the same question with the default setting and
      with thinking_level "minimal" and prints Gemini's own "thinking tokens" count. 26 logic checks pass on Linux
      (fake client). Uses 4 Gemini requests of the 20 per day.
- [x] gemini_speed_check.py run on the laptop (2026-11-03 16:50, 2 requests per setting, one simple question,
      "Explain what a firewall is in four sentences."): default = 3.55 s and 3.65 s with 368 and 390 thinking tokens;
      minimal = 1.51 s and 1.25 s with 0 thinking tokens; answers about the same length (60-64 tokens) and read fine.
      So the model DOES think by default, and "minimal" removed about 2.2 s (62%) here. Small sample, one easy question:
      quality on hard questions (Roman Urdu, memory notes, reasoning) is NOT checked.
- [x] brain.py changed: thinking level "minimal" is now the default (SAMMI_THINKING in .env: minimal|low|medium|high,
      or default/off = no setting, the old way). Safe fallbacks: unknown level or old google-genai package -> starts
      without it with a warning; if Gemini refuses the setting during a chat -> retries without it, keeps the history,
      warning shown by main.py once. test_brain_thinking.py: 32 checks pass on Linux with a fake Gemini client.
- [x] test_brain_thinking.py and main.py with the new brain.py were run on the laptop (2026-11-03 17:10).
      Umer's report: "sab sahi chala". Not recorded: stopwatch numbers, or how Roman Urdu / memory / reasoning answers
      compare. If the answers ever feel worse, write SAMMI_THINKING=low or SAMMI_THINKING=default in .env.
- [x] Files cleaned by Umer (old duplicates deleted; brain.py, main.py, PROGRESS.md are the new versions).
      Old backups main_old.py may be in the folder.
- Not done (ideas, not tested): the /mic path (brain.transcribe) still uses no thinking setting; edge-tts rate/pitch
  for a deeper "JARVIS" voice; a shorter first piece in voice_fast.py.
- VoiceStudio (open-source local TTS with voice cloning) was researched 2026-11-03 and is NOT a good fit now: on
  a CPU the default engine needs about 24-36 s of computing per 1 s of speech (measured by others on other
  CPUs); Umer's laptop has no NVIDIA GPU. ElevenLabs (cloud API) was mentioned by Umer for later: not researched yet.
- Known limit: the first piece still needs about 2.6 s (edge-tts opens a new connection each time).
  Ideas, untested: a shorter first piece; warming up the connection at start.

## Roadmap Milestone 3: Persistent settings -- DONE 2026-11-04 (laptop run reported OK by Umer: "sahi chala")
- [x] settings.py (new): SettingsStore. File sammi_settings.json next to the code, format
      {"version": 1, "settings": {"voice": "..."}}. SCHEMA dict = one entry (default + check) per setting, so new
      settings (rate, pitch, thinking level...) are added with one line. Separate from sammi_memory.json (never touched).
- [x] Safety: missing or empty file = defaults (no backup, no warning for missing); invalid JSON / wrong shape / not text =
      moved to sammi_settings.corrupt-<time>.json (never overwritten) + defaults + warning; unknown or wrong-type value =
      only that setting falls back to default, file is not touched; atomic save (temp file in same folder, fsync, os.replace);
      failed save leaves the old file unchanged and removes the temp file; only SCHEMA names are written (no API key can
      get in); a value already on disk is not rewritten.
- [x] main.py (small edits, nothing removed): import settings; new function apply_saved_voice(); settings loaded at start
      (before Brain) with a [settings] warning if needed; /voice N now also saves the choice (a failed save only prints a
      [settings] note, the voice still changes for this session). voice.py and voice_fast.py were NOT changed:
      main.py calls the existing voice.set_voice(), and voice_fast already reads voice.get_voice() on every call.
- Priority (unchanged idea): voice chosen with /voice N (saved) > SAMMI_VOICE in .env > default Sonia.
  The saved choice only counts once Umer has really chosen a voice with /voice N.
- [x] test_settings.py (new): 163 checks pass on Linux (Python 3.13.18), temp folders only.
- [x] test_main_settings.py (new): 38 checks pass on Linux. Runs the real main() loop several times ("restarts") with fake
      brain/mic/tools and a fake speaker that records the voice name (shows voice_fast follows the saved choice).
- Found and fixed during testing: after a failed save, setting the same value again was wrongly skipped as "already saved".
- Laptop: Umer ran test_settings.py, test_main_settings.py, test_memory.py, test_tools.py and tried /voice 2 + restart
  in main.py; his report was only "sahi chala" (exact pass counts not recorded).
- Not done: existing tests other than those named above (test_voice, test_voice_fast, test_main_voice, test_mic,
  test_brain_thinking) were not part of this check; /voice on|off state is not saved (not asked for).

## Roadmap Milestone 4: Permission system -- DONE (2026-11-07, per Umer)
Plan (6 steps; Umer approves each step before the next one starts):
- [x] Step 1: permissions.py + test_permissions.py (new files only)
- [x] Step 2: action_log.py + test_action_log.py (new files only)
- [x] Step 3: tools.py (ADD only): look up installed apps through Start Menu shortcuts (.lnk) and read the real target
      (+ uninstaller block in permissions.py, approved by Umer 2026-11-06)
- [x] Step 4: main.py permission gate uses offline local Vosk for SENSITIVE voice confirmation; exact typed "yes" is also
      allowed. Every SENSITIVE execution requires fresh approval and durable PENDING logging first. Ordinary /mic remains
      on the existing Gemini transcription path. Existing confirm() was left unchanged.
- [x] Step 5: fake-action permission, Vosk routing, log-failure, schema-version and recovery tests added/updated. No real
      app launch or sensitive action was executed.
- [x] Step 6: harmless in-memory SENSITIVE action demo completed on Windows (details below); no real delete/send tool exists.
- [x] M4 accepted as complete by Umer on 2026-11-07. Outstanding limitations and unverified integrated scenarios remain listed below; they are not represented as tested.

### Harmless simulated-action demo (Windows, 2026-11-06)
- Ran `test_main_permissions.py`: **46 passed, 0 failed**; `test_action_log.py`: **273 passed, 0 failed**;
  `test_permissions.py`: **421 passed, 0 failed** using Python 3.14.7. All test callbacks are fake; no app or real action ran.
- Ran an additional isolated typed-input demo through `main.execute_with_permission()` using `sim_delete:demo`, a
  callback that only records an in-memory event, and temporary audit logs. Typed YES: callback observed `PENDING` already
  present; final log was `PENDING, SUCCESS`. Typed NO: callback was not called; log was `DENIED`. Typed unclear (`maybe`):
  callback was not called; log was `CANCELLED`. Forced PENDING-write failure after typed YES: callback was not called,
  gate denied execution, and no PENDING/terminal log entries were written.
- The first version of the standalone harness omitted mocked typed input in its forced-log-failure case and therefore
  cancelled at end-of-input; the corrected harness patched input and passed the intended failure-path assertion.
- Tests and demo used the isolated SAMMI working copy; no files in the original laptop project were changed. No external
  dependencies were installed. The demo validated typed confirmation only; it did not repeat live Vosk/microphone tests.
- (Historical note: the milestone was still in progress when this was written; it was later marked complete by Umer on 2026-11-07.)

### Final Vosk runtime verification (Windows, 2026-11-06)
- SAMMI runtime inspected: `C:\Users\Umer\AppData\Local\Python\pythoncore-3.14-64\python.exe`, Python **3.14.7**.
- `vosk` imports successfully and package metadata reports **0.3.45**.
- Runtime model override `SAMMI_VOSK_MODEL_PATH` is unset. The resolved default is
  `C:\Users\Umer\Downloads\SAMMI_Vosk_POC\vosk-model-small-en-us-0.15`; it exists.
- `vosk_confirmation.load_model()` successfully loaded that model using SAMMI's actual Python runtime.
- At that time, live microphone verification was attempted twice using SAMMI's real confirmation path and a fake callback
  only, in a noisy room. Captures produced unrelated transcripts and all cases cancelled; the fake callback was never
  called. Umer clarified that those noisy-room results were inconclusive. This historical pending status was superseded
  by the quiet-room results recorded in "Latest M4 verification update" below.
- Harmless mocked Vosk and permission/log tests were rerun under the SAMMI Python:
  `test_vosk_confirmation.py` **18/18**, `test_main_permissions.py` **46/46**, `test_action_log.py` **273/273**,
  `test_permissions.py` **421/421** (all zero failures). No actions/apps were run.
- No dependencies were installed in that review. At the time, the existing POC had previously passed live mic tests per
  Umer. The later quiet-room results and the distinction between transcription checks and full integration acceptance
  are recorded in "Latest M4 verification update" below.
- Additional Windows non-audio regressions: `test_main_settings.py` **38/38**, `test_settings.py` **164/164**,
  `test_mic.py --no-audio` WAV checks passed, `test_voice.py --no-audio` text checks passed, `test_voice_fast.py` **32/32**,
  `test_tools.py` reported **All good**, and `test_installed_apps.py` **240/240**. `test_memory.py` initially exposed a
  stale test fixture that bypassed `Brain.__init__`; after adding `thinking_level=None` to that fixture, it passed **74/74**.
- Existing POC-folder WAVs were also decoded offline with the actual SAMMI runtime/model (no microphone recording): the
  clips labelled YES, NO, silence, unclear, unrelated yielded `will the bs`, `no really`, `little`, `he is`, and
  `when we are open a window`, respectively. Because clip provenance/room conditions are not independently established,
  these were supplemental local inference observations and did not resolve the live SAMMI mic check at that time. The
  later quiet-room live results are recorded in "Latest M4 verification update" below.

Step 1: permissions.py (decides only: runs nothing, opens nothing, imports no AI module)
- Levels: TRUSTED (runs directly), NEW_ACTION (ask once, can be remembered), SENSITIVE (ask every time, never remembered),
  DENIED (never), UNKNOWN (broken or unrecognised id = deny). SENSITIVE and DENIED are checked before any trusted list.
- action_id looks like "open_app:chrome". Control characters, non-ASCII and path-like text make an id invalid.
- Developer trusted list (DEV_TRUSTED) = the same apps and sites tools.py already knows (chrome, brave, notepad, calculator,
  youtube, google, github, gmail). A test compares the list with tools.APPS and tools.SITES. open_app/open_site names that
  are not in that list are UNKNOWN (deny), not "ask".
- Umer's approvals are saved in sammi_permissions.json (version 1, atomic save, corrupt file moved to .corrupt-<time>,
  bad single entries ignored with a copy kept as .rejected-<time>, max 200). Only open_installed_app entries can be saved.
  If saving fails, the permission is not granted.
- Installed apps (Start Menu shortcut approach, approved by Umer 2026-11-05): an approval is tied to the app name AND the exact
  .exe path. If the shortcut later points elsewhere, Umer is asked again. check_app_target() refuses: UNC/relative/".."/
  "/"/%/&/quotes/hidden characters, trailing space or dot, ":stream", anything that is not .exe, 50+ programs that can run
  other programs or commands (cmd, powershell, wscript, mshta, rundll32, python...), anything outside Program Files,
  Program Files (x86) or %LocalAppData%\Programs, and shortcuts that pass extra arguments. It checks text only.
- A draft permissions.py and test_permissions.py were found in Umer's attachments folder (origin not known). They were
  reviewed and corrected, not trusted as they were. Found and fixed: a new line inside an id was accepted (turned into a
  space), and approve() could crash instead of failing safe. Added: target checks and the approval-to-target binding.
- Tests: test_permissions.py 372 checks pass on Linux (Python 3.13.18). Umer ran it on the laptop and reported
  "All 372 permission tests passed" (2026-11-05, typed in chat, no screenshot).
- Checked that the tests can fail: 11 deliberate bugs were put into a copy of the code (target binding off, blocklist off,
  sensitive checked after trusted, any extension allowed, ".." allowed, ...). 10 were caught; the ".." one was not, because
  a second rule also refuses "..", so the result is the same.

Step 2: action_log.py (records only: runs nothing, asks nothing)
- sammi_action_log.json (version 1): per action: time, action_id, level, approval_requested, approval_granted, result
  (SUCCESS / FAILED / DENIED / CANCELLED), error. Newest 500 lines are kept.
- Nothing Umer says or types, no Gemini text, no message, file path or URL has a place in the log. The only free text
  ("error") is cleaned: keys, "password/token/otp/pin" values, long numbers, e-mail, the Windows user name, hidden characters
  removed, cut to 150 characters. Invalid action ids are stored only as "invalid".
- record() refuses impossible lines (for example SUCCESS for a SENSITIVE action Umer did not approve). The only way to
  change the log is record() (add one line): no edit, no delete, no clear function, and no AI import.
- record() never raises and never runs or repeats an action. A failed write returns (False, message). An unreadable file is
  never overwritten. Atomic save, corrupt file copy, bad lines ignored (same pattern as permissions.py).
- Tests: test_action_log.py 251 checks pass on Linux (Python 3.13.18); test_permissions.py still 372 after it. Umer ran
  test_action_log.py on the laptop and reported "passed" (2026-11-05; the pass count was not recorded, no screenshot).
- Checked that the tests can fail: 14 deliberate bugs were put into a copy of the code; all 14 were caught.

Step 3: tools.py (add-only) + uninstaller block
- tools.py: the original 194 lines are byte-identical (a test checks the hash); about 350 lines were added after a banner
  comment. New: a pure-Python reader for Start Menu .lnk files (nothing is executed, no PowerShell/COM), list_installed_apps(),
  find_installed_app(), open_installed_app(), extract_app_name(). Only the real target is used: it must pass
  permissions.check_app_target() twice (shortcut text and resolved real path), must exist, and is started with
  os.startfile(real_path) (one argument, no shell, no arguments). Store apps, network shortcuts, damaged files, shortcuts with
  arguments (Chrome/Brave/Edge/Discord) and anything outside Program Files / %LocalAppData%\Programs are refused on purpose.
  open_installed_app() does NOT check permissions itself: main.py must do that (Step 4).
- check_start_menu.py: read-only diagnostic (opens nothing). On Umer's real laptop it read 104 shortcuts: 24 OK, 80 refused
  (reasonable results). "spotify" was NOT OK (no usable Start Menu shortcut found/accepted), which is the safe outcome.
- Uninstaller block (Umer approved 2026-11-06, found because "Uninstall IDM" and "Uninstall BrandWings Business Hub" passed
  validation): permissions.check_app_target() now refuses an .exe whose lower-case file name starts with "unins"
  (unins000, uninst, uninstall, uninstaller) or contains "uninstall" anywhere. Case-insensitive. Only the FILE name counts
  (a folder called "Uninstall Tools" does not block Tool.exe). Names like Union, Unity, Unison, Update, Setup still work.
  Because tools.py and PermissionStore both call check_app_target, an uninstaller cannot be listed, approved or remembered.
  Limit: name-based only. An uninstaller with an unrelated name (for example "Remove.exe") is not caught.
- Tests (Linux, Python 3.13.18): test_permissions.py 410 pass (372 + 38 new uninstaller checks, section N2),
  test_installed_apps.py 241 pass (+6 uninstaller checks), test_action_log.py 251 pass.
  Checked that the new tests can fail: with the "unins" rule disabled 13 permission checks and the installed-app tests fail;
  with the "uninstall" word rule disabled 4 permission checks fail.
- WINDOWS RESULT (reported by Umer 2026-11-06 with a screenshot, run BEFORE the uninstaller block was added, with the
  235-check version of test_installed_apps.py): 234 passed, 0 failed, 1 skipped. The skipped test is the symlink test
  ("a symlinked .lnk is skipped"), which needs Windows privileges to create a symlink; the Linux run included it (235/235).
  The skip itself was not visible in the screenshot (only the last 3 lines were shown); it is inferred from 235 - 234 and from
  the code (the test prints SKIP when os.symlink fails). A skipped test is not counted as passed or failed.
  The 3 files touched after that run (permissions.py, test_permissions.py, test_installed_apps.py) have NOT been run on
  Windows yet. (Historical: later Windows runs reported permissions 421 and installed apps 240; see the 2026-11-07 sections.)
- Fixed on the way: Windows pipe (cp1252) crashed the test output on an Urdu letter in a test name; the test scripts and
  check_start_menu.py now use errors="backslashreplace". Laptop test_tools.py printed "All good!" (old behaviour intact).
  (test_tools.py is not in the Linux sandbox; it was run only on the laptop.)

Known limits (Milestone 4 so far)
- The Step 4 permission gate is wired in main.py. SENSITIVE voice approval uses local Vosk and accepts only exact "yes";
  SENSITIVE typed approval accepts only exact "yes". NO, silence, unclear/unrelated speech, microphone/model errors and
  failed PENDING writes stop the action. Ordinary /mic remains on Gemini. The existing normal voice, TTS, settings and
  memory paths were regression-tested with their relevant suites.
- permissions.py cannot look at the disk; tools.py resolves the real path. Real os.startfile launching, junction resolution
  and UAC prompts have never been run on Windows. A tiny gap between checking and launching (TOCTOU) cannot be fully closed.
- No typo matching for installed apps; names must be plain characters; the file tools.py docstring at the top is outdated
  (left on purpose, change was add-only).
- Some apps will be refused on purpose (for example apps installed in AppData\Roaming, or Squirrel apps that use Update.exe
  with arguments). This is intended behaviour.
- Cleaning of secrets in the log is pattern matching and cannot catch everything. The log file is not tamper-proof against a
  person with access to the laptop. The lock works inside one SAMMI process only (two SAMMI at once can overwrite lines).
- The action log and permission store require the supported schema version. Unsupported/missing versions are quarantined;
  if quarantine cannot happen, the stores refuse mutation so invalid data cannot be overwritten as trusted state.
- Public action-log writes cannot create PENDING; only begin_sensitive() can. SENSITIVE SUCCESS/FAILED outcomes require an
  earlier unresolved PENDING record for the same action id. SENSITIVE execution stops if durable PENDING logging fails.
- Logs are not tamper-proof against a person with access to the laptop, and the in-process lock does not coordinate two
  simultaneous SAMMI processes. The existing target validation has its documented TOCTOU limit.
- Vosk uses the local model at %USERPROFILE%\\Downloads\\SAMMI_Vosk_POC\\vosk-model-small-en-us-0.15 by default, or
  SAMMI_VOSK_MODEL_PATH. No network fallback exists. Quiet-room live SAMMI transcription checks are complete as recorded
  below; the checks do not establish speaker identity.
- The current Python 3.14.7 runtime has Vosk 0.3.45 installed and the configured model loads. Quiet-room YES/NO/silence/
  unclear transcription results are complete; full end-to-end laptop integration acceptance remains open. Sensitive
  approval fails closed for anything other than exact "yes", while typed approval remains available. No Python version
  was changed.
- Independent security review was reported as passed by Umer (2026-11-06). Its remaining cautions include voice not being
  speaker verification and Windows power-loss durability of the directory rename not being proven.
- Focused results recorded during Step 4 implementation: Vosk unit tests 18/18; main permission routing 46/46; action log 273/273;
  permissions 421/421; main settings 38/38; mic WAV checks 5; voice fast 32; settings 164; memory 69; installed apps 240;
  tools reported "All good!". `test_voice.py --no-audio` failed at output encoding (Windows cp1252 could not print a Urdu
  test label); it was not verified successfully with UTF-8 in the final pass. The memory brain hook was skipped in the POC
  environment because that environment lacked python-dotenv; the brain-think test also failed there for the missing package.
  Those results were recorded during implementation; the permission, action-log, and permission-store suites were freshly
  rerun on Windows for the simulated demo above. The earlier inability to launch Python applied to the prior review session.

## What works now
Tested on Umer's laptop: text brain (Gemini), the open-apps/sites tool with yes/no confirmation
and typo matching, voice output (Sonia British is the default), the voice switch, and mic input (/mic).
Memory also works on the laptop (Milestone 1 done).
Milestone 4 permission routing and offline sensitive voice confirmation are implemented in the original Windows project.
The harmless simulated-action demo passed on Windows; no real sensitive action was run. Quiet-room Vosk microphone
transcription checks are complete. Umer marked Milestone 4 complete on 2026-11-07; full end-to-end integrated scenarios
that lack evidence remain identified as limitations below.

## Roadmap still to do (Umer's order, 2026-11-02)
1. [x] Milestone 1: Local Memory (done, confirmed on the laptop)
2. [x] Milestone 2: Voice performance: DONE (voice in sentence pieces + Gemini thinking_level minimal; confirmed on
       the laptop by Umer, details above).
3. [x] Milestone 3: Persistent settings: DONE (Linux 201 checks; confirmed on the laptop by Umer, 2026-11-04)
4. [x] Milestone 4: Permission system (level 1 trusted actions run directly, level 2 new actions ask,
       level 3 sensitive/destructive actions need explicit confirmation, easy cancel)
        -- DONE per Umer (2026-11-07): implementation copied into original Windows project, compilation passed, four updated
           Windows test files reported passed, quiet-room Vosk checks passed, and Claude review was PASS WITH WARNINGS.
           Existing limitations remain; M5 has not started and requires Umer approval.
5. [ ] Milestone 5: Laptop control (volume first, then screenshot, safe app controls)
       -- 2026-11-10: M5.1 read-only volume status implemented and verified (awaiting Umer's acceptance); rest not started.
       -- 2026-11-10 (later): M5.1 accepted by Umer; M5.2 screenshots implemented and verified (awaiting Umer's acceptance).
6. [ ] Milestone 6: File management (only authorized folders, search first, then create/rename/move with confirmation)
7. [ ] Milestone 7: Messaging (drafts only; sending needs explicit approval every time)
8. [ ] Milestone 8: Wake word "Hey SAMMI" (local detection, mute/sleep, no cloud audio before activation)
9. [ ] Milestone 9: Desktop app (system tray, minimal JARVIS-style interface)
10. [ ] Milestone 10: Final integration test of the whole experience

Small ideas (not scheduled): typo matching for 3-letter words (like "opn"); "SAMMI stop" to stop speech.
Development rules: see the roadmap document (inspect before editing, no rewrites, tests for every feature,
test on Windows, never claim untested features work, update this file after every milestone).

## Latest M4 verification update (2026-11-07)

Umer reports the following quiet-room live microphone results through SAMMI's Vosk confirmation path:
- YES -> `yes`
- NO -> `no`
- Silence -> empty transcript
- Unclear MAYBE -> `maybe`
- The approval gate accepts only the exact `yes` transcript; other outcomes do not approve.

These results complete the live microphone transcription checks. They do not by themselves verify the full end-to-end
permission flow from a microphone recording through a fresh SENSITIVE approval, write-ahead audit, fake-action callback,
and matching terminal audit outcome in one laptop run. No claim is made here that this full integration scenario was
performed. The earlier harmless simulated-action demo verified typed approval and audit ordering with an in-memory fake
callback.

Latest Windows test results supplied by Umer (Python 3.14.7):
- `test_action_log.py`: 314 passed, 0 failed.
- `test_main_permissions.py`: 84 passed, 0 failed.
- `test_permissions.py`: 421 passed, 0 failed.
- `test_installed_apps.py`: 240 passed, 0 failed.
- Total: 1,059 passed, 0 failed.

These are the reported results; this documentation-only update did not rerun tests. Earlier test attempts and their
outcomes remain in the historical sections above.

Status at the time of this 2026-11-07 review: Milestone 4 had not yet been marked complete because the handoff acceptance
checklist still called for an integrated laptop run covering trusted app behavior, installed-app approval persistence,
revoke/reset, and normal voice/mic behavior alongside permissions. The full SENSITIVE microphone-to-fake-action-and-audit
path was not recorded as a single end-to-end run. Umer subsequently confirmed M4 complete. These evidence gaps remain
limitations and are not claimed as verified by the latest test results. Milestone 5 has not started.

Cleanup (optional): delete the old copies in the folder: brain (1), main (1), main (2), voice (2),
test_voice (1), test_voice (2), env (1).example, env (2).example, env.example, PROGRESS (2).md.
Do NOT delete .env, .gitignore or list_models.py.

## C1/C2 independent-review fixes (2026-11-06)

Scope: only Claude/ChatGPT review findings C1 (interruption and startup recovery) and C2 (unique
invocation IDs). No Milestone 5 work, real sensitive action, application launch, or microphone test
was performed.

Files changed in the isolated working copy:
- `action_log.py`: advanced the action-log schema to version 2, added per-sensitive-invocation UUIDs,
  and require each SENSITIVE SUCCESS/FAILED entry to match the exact earlier PENDING ID and action ID.
  Older version 1 history is retained with no authorizing ID; legacy PENDING entries remain unresolved.
  Added a read-only unresolved-PENDING query for startup recovery warnings.
- `main.py`: carries the PENDING invocation ID to its terminal record; catches KeyboardInterrupt during
  sensitive callback execution, leaves the entry PENDING, reports that the outcome is unknown, and does
  not retry. Startup now warns about unresolved entries and explicitly says it will not retry them.
- `test_action_log.py`: updated schema/API expectations and added coverage for distinct IDs and stale-ID
  isolation.
- `test_main_permissions.py`: added fake-callback interruption and startup warning/no-retry coverage.
- `PROGRESS.md`: this record.

Verification status:
- Attempted Windows test command: `python -m py_compile action_log.py main.py test_action_log.py test_main_permissions.py`.
  Result: NOT RUN; this session has no `python` command (`The term 'python' is not recognized`).
- Retried with `C:\Users\Umer\Downloads\SAMMI_Vosk_POC\.venv\Scripts\python.exe` for compilation and
  `test_action_log.py`. Result: NOT RUN; Windows returned `Access is denied` while creating the process.
- Exact executed test counts: 0 passed, 0 failed; the suites did not start. C1/C2 regression tests and
  syntax compilation therefore remain unverified in this session. No PASS is claimed.
- A `git diff --check` attempt was also unavailable because this working-copy directory is not a Git
  repository. No code outside the five files listed above was intentionally changed.

Status at the time of this 2026-11-06 review: C1/C2 implementation changes were present but not verified until both
focused suites and syntax compilation could run in an authorized Windows Python environment. Milestone 4 remained open.
This historical microphone status was superseded by the later quiet-room live results recorded below; it is retained
here to preserve the review history.

## Latest C1/C2 review corrections (2026-11-06)

Worked only in the isolated working copy. Corrected the issues reported in Claude's latest C1/C2 review:
- Added the missing `test_interruption_and_startup_recovery()` declaration so the main permission test
  runner can call it and reach its final summary.
- Restored the action-log loader's intended compatibility behavior: unknown fields are ignored and
  dropped after known fields are validated.
- Added `uuid` to the test's explicit standard-library import allowlist.
- Log loading now rejects every SENSITIVE SUCCESS/FAILED record without a valid, earlier PENDING with
  the same action ID and invocation ID, including schema version 1. Legacy version 1 PENDING entries
  that have no invocation ID are retained as explicitly unbound unresolved history; they cannot match
  any terminal result and survive schema version 2 migration.
- Non-SENSITIVE entries carrying an `invocation_id` field (including a null value) are rejected. New
  ordinary entries omit that field.
- Added v1/v2 loading tests for matched, duplicate and unmatched outcomes; missing/null IDs; IDs on
  non-SENSITIVE records; unknown-field compatibility; and preservation of legacy unresolved PENDING.
- Startup warnings now list up to five unresolved records with their timestamp and action ID, followed
  by a count for any remaining records. No log clearing, resolution, or acknowledgement command was
  added.

Verification attempt after these corrections:
- Tried `C:\Users\Umer\Downloads\SAMMI_Vosk_POC\.venv\Scripts\python.exe -m py_compile action_log.py main.py test_action_log.py test_main_permissions.py`,
  followed by `test_action_log.py` and `test_main_permissions.py` if compilation succeeded.
- Windows returned `Access is denied` before starting the interpreter. Compilation and both test suites
  did not run: 0 passed, 0 failed, NOT RUN. No test pass is claimed. The missing test function and test
  allowlist corrections are source-reviewed only in this session.
- C3 and C4 policies were not changed. Milestone 5 has not started. Milestone 4 remains open.

Safe future viewer/acknowledgement proposal (not implemented): add a read-only command that displays
unresolved entries by timestamp and action ID. Any acknowledgement should be an in-memory, current-run
dismissal only; it must not rewrite, clear, or terminally resolve the durable audit record. A resolution
workflow would require separately reviewed evidence of the action's outcome and an explicit audit event.

## C3 TRUSTED fail-closed audit policy (2026-11-06)

Implemented only the approved C3 policy in the isolated SAMMI working copy. C4 policy was not changed;
Milestone 5 has not started, and no real application or sensitive action was run.

- TRUSTED actions now write a durable `PENDING` intent before the action callback. The log assigns a
  unique `intent_id`; a write failure blocks the callback.
- TRUSTED `SUCCESS`/`FAILED` outcomes must match the exact earlier PENDING entry by action ID and
  `intent_id`. The action-log schema is version 3. Older v1/v2 trusted outcomes are retained as
  unbound historical records and cannot resolve or authorize a new outcome.
- If writing a terminal outcome fails after the callback, the existing PENDING remains unresolved.
  The callback is not retried automatically; startup reports the unresolved intent.
- SENSITIVE behavior retains its separate `invocation_id` and existing approval/write-ahead flow.
  NEW_ACTION's existing execution behavior is unchanged.

Files changed for this C3 step: `action_log.py`, `main.py`, `test_action_log.py`,
`test_main_permissions.py`, `test_installed_apps.py`, and this `PROGRESS.md`.

Regression coverage added/updated for failed TRUSTED intent writes, durable PENDING before callback,
matching intent IDs on terminal outcomes, rejection of unbound/mismatched outcomes, failed terminal
writes leaving unresolved intent without callback repetition, startup warning without retry, and
preservation of NEW_ACTION behavior. Existing action-log and permission integration test helpers now
use the write-ahead contract for TRUSTED outcomes.

Verification: attempted Windows compilation and the focused action-log, main-permission, and
installed-app suites using `C:\Users\Umer\Downloads\SAMMI_Vosk_POC\.venv\Scripts\python.exe`.
Windows denied process creation (`Access is denied`; command exit 101) before Python started.
Compilation and test suites are NOT RUN (0 passed, 0 failed); no test pass is claimed. No C4 or
Milestone 5 work was performed.

## C3 v2 compatibility regression correction (2026-11-06)

Fixed one action-log loading regression: after the C3 schema bump to v3, the loader's """older than
current""" check accidentally treated v2 logs as legacy v1 for SENSITIVE PENDING rows without an
`invocation_id`. Only v1 predates invocation IDs. V2 rows without an ID are now rejected, while
explicitly marked legacy unresolved rows remain loadable. The affected check is
`test_action_log.py::test_invocation_schema_and_pairing`, """v2 rejects duplicate and unpaired outcomes
plus PENDING without an ID""". No test or production behavior outside this compatibility condition
was changed. C1/C2/C3 behavior is otherwise preserved; C4 and Milestone 5 remain untouched.

Post-fix Windows test attempt: the available POC Python executable again returned `Access is denied`
before starting. The action-log suite is NOT RUN after the fix (0 passed, 0 failed); no pass is claimed.

## C4 permission-management audit events (2026-11-07)

Implemented dedicated invocation-bound audit events for permission grants, revocations and resets in
the isolated working copy. C1/C2/C3 intent behavior remains in place; no Milestone 5 work or real app
launches were performed.

- `action_log.py`: advanced the schema to v4 while preserving v1/v2/v3 loading. Added the `PERMISSION`
  level, constrained `event_type` values (`GRANT`, `REVOKE`, `RESET`), UUID invocation binding,
  PENDING/outcome pairing and unresolved-intent recovery. Permission records contain action IDs and
  operation type only; no executable target paths, typed confirmation text or exception details.
- `main.py`: `/trust` now writes a durable GRANT intent before saving approval. Intent failure blocks
  both the grant and requested launch. Store failure records FAILED; outcome-log failure leaves the
  intent unresolved and blocks launch. `/untrust` and confirmed reset attempt an intent first but still
  proceed if audit logging fails, with a fixed warning that the change was not documented. Failed store
  mutations are recorded as FAILED, never SUCCESS. Interruptions retain unresolved intents without an
  automatic retry. Reset uses a separate typed prompt accepting only exact `yes` (case-insensitive);
  the existing `confirm()` function is unchanged. Voice-originated revoke/reset commands are covered;
  voice cannot authorize `/trust` or confirm reset.
- Tests updated: `test_action_log.py` and `test_main_permissions.py`. No changes to `permissions.py` or
  C4 policy outside the requested behavior.

Windows verification using the isolated Python 3.14 runtime:
- `py_compile action_log.py main.py test_action_log.py test_main_permissions.py`: PASS, exit 0.
- `test_action_log.py`: PASS, 307 passed, 0 failed.
- `test_main_permissions.py`: PASS, 82 passed, 0 failed.
- `test_permissions.py`: PASS, 421 passed, 0 failed.
- `test_installed_apps.py`: PASS, 240 passed, 0 failed.
- Tests use fake actions/launchers and temporary data; no real permission changes or app launches.

C4 code and focused regression tests are implemented and passed these suites. Milestone 4 remains
subject to its separate completion and live-microphone requirements; Milestone 5 has not started.

## C4 review follow-up: W1/W2/W4 and missing regressions (2026-11-07)

Applied only the requested C4 review fixes in the isolated working copy:
- W1: permission-store failure messages are replaced with fixed safe console/TTS responses in grant,
  revoke and reset flows. Raw store exception text is not forwarded to logging or speech.
- W2: PERMISSION event writes reject any non-empty free-text `error`; loading rejects such rows too.
- W4: failed GRANT persistence is represented by the dedicated GRANT `FAILED` event only. It no longer
  creates a contradictory NEW_ACTION DENIED event carrying `approval_granted=true`.
- Added regressions that reject loaded permission outcomes with wrong action IDs or event types, reject a
  second terminal outcome for the same permission invocation, and check startup warnings display the
  unresolved permission event type. Added tests also cover error-text rejection and ensure store failure
  messages do not leak into console/TTS responses.

No optional W3/W5 work was performed. C1/C2/C3 flows, schema v4, GRANT fail-closed behavior,
REVOKE/RESET fail-open behavior, typed YES reset confirmation, and the existing `confirm()` function
remain unchanged. No Milestone 5 work or real permission changes/app launches were performed.

Windows verification using the isolated Python 3.14 runtime:
- `py_compile action_log.py main.py test_action_log.py test_main_permissions.py`: PASS, exit 0.
- `test_action_log.py`: PASS, 314 passed, 0 failed.
- `test_main_permissions.py`: PASS, 84 passed, 0 failed.
- `test_permissions.py`: PASS, 421 passed, 0 failed.
- `test_installed_apps.py`: PASS, 240 passed, 0 failed.

## W1 regression tests (2026-11-06)

Inspected `action_log.py` before adding tests. Existing write validation rejects invocation IDs for
non-SENSITIVE entries, and log loading tracks seen invocation IDs to reject duplicate PENDING records.
Added only two regression tests in `test_action_log.py`:
- TRUSTED SUCCESS with an invocation ID is rejected without writing.
- A duplicate PENDING invocation ID in a v2 log is ignored and warned about, while the first PENDING
  remains unresolved.

No production code or original SAMMI files were changed. Test execution was attempted with the available
POC Python executable; Windows returned `Access is denied` before process startup. These two tests are
NOT RUN (0 passed, 0 failed). A fresh source-and-tests ZIP was created and its contents inspected; it
excludes `.env`, mutable runtime state, `__pycache__`, `.pyc`, and temporary files. Milestone 5 has not
started.

## Milestone 4 completion update (2026-11-07)

Umer confirms that M4 implementation files have been copied into the original Windows project folder and declares
Milestone 4 complete. This is the current project status.

Latest reported verification:
- Python compilation passed (reported by Umer).
- Umer confirmed these four updated Windows test files passed: test_action_log.py, test_main_permissions.py,
  test_permissions.py, and test_installed_apps.py. Exact counts for this latest run were not supplied and are not
  claimed here.
- Earlier reviewed-package counts were test_action_log.py 314, test_main_permissions.py 84,
  test_permissions.py 421, and test_installed_apps.py 240; these are earlier counts, not asserted as the latest run.
- Quiet-room Vosk microphone checks passed: YES -> yes, NO -> no, silence -> empty transcript, MAYBE -> maybe.
  The confirmation gate accepts only exact yes.
- Claude's independent security review verdict: PASS WITH WARNINGS.

Known limitations and evidence boundaries remain:
- The full integrated run combining live Vosk capture, fresh SENSITIVE approval, a harmless fake callback, and matched
  audit outcome is not recorded as completed. Transcription checks and the earlier typed fake-action demo are separate
  evidence.
- The tests used fakes; no real sensitive action was executed for these checks. Real application launch/UAC behavior and
  the complete laptop permission-management/restart checklist are not claimed as freshly verified by the latest results.
- Voice recognition is not speaker verification. Audit logs are not tamper-proof against a person with laptop access;
  process locking is local to one SAMMI process. Target checking retains its documented TOCTOU limitation, and Windows
  power-loss durability of directory replacement has not been proven. Secret scrubbing is pattern-based and may not
  catch every secret.
- Earlier test attempts and failures recorded above are preserved as historical records. Their outcomes are not replaced
  by the latest user-reported results.

Milestone 5 has NOT started. It requires Umer's explicit approval.

## Independent review summary and open follow-ups (documentation note, 2026-11-07)

Independent read-only review by Claude, final verdict PASS WITH WARNINGS (no security hole found). The review ran the reviewed
package in a Linux sandbox with fakes and did not run real apps, real Vosk, UAC or anything on Windows. All Windows results in
this file are as reported by Umer. Claude did not verify that the original laptop folder equals the reviewed package; Umer
reports the files were copied there. Optional check: compare SHA-256 hashes (Get-FileHash) with the reviewed package:
- action_log.py ECCEBD78C68EB168F9C6151D1EE967CCE7DAF0BC571CAB55A63FD814AEB640F4
- main.py 13C290664D91203F4BC6EDE835C121882F210E56B1E2C1CAAC36FDD31634D41F
- vosk_confirmation.py 9FAA14F74034DC2198437D34789CC0A6BE80EE78D3A103CF00F9AA8BFF37F873
- permissions.py 054ECD5A...E434 and tools.py FFD78F12...2AF1 (first and last characters only, as recorded in review notes)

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

Open follow-ups (not blockers; Umer decides): a recorded end-to-end run (mic -> fresh SENSITIVE approval -> fake callback ->
matching log lines); the manual laptop checklist (Chrome opens without a question, installed app asked once and remembered after
restart, /untrust, /permission-reset); the warnings above. Milestone 5 has NOT started and needs Umer's explicit approval.

## Offline regression baseline (2026-11-10)

Performed by Claude (Claude Code) on Umer's laptop. Umer reviewed and approved the final report on 2026-11-10.
No Milestone 5 work was done.

Audit and backup
- A read-only audit came first. The five core M4 files (action_log.py, main.py, vosk_confirmation.py, permissions.py,
  tools.py) match the SHA-256 hashes of the reviewed package listed in the review summary above. No project file had
  changed since 2026-11-07 14:52, and no M5 code existed. The project folder is not a Git repository.
- Fresh backup before any test: `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261110_115118` (64 files, including .env
  and __pycache__). Verified 64/64 identical to the project by path, size, SHA-256 and modified time.

How the tests were run
- Interpreter: `C:\Users\Umer\AppData\Local\Python\pythoncore-3.14-64\python.exe` (Python 3.14.7) with `-I -B -X utf8`
  (isolated mode, no .pyc files written, UTF-8 output).
- Every test ran through an offline test runner kept outside the project (in Claude's session scratchpad; it is not part
  of SAMMI). It uses a Python audit hook that refuses: network connections and DNS lookups except localhost, starting
  processes/apps/the browser, registry changes, ctypes calls, and any write under Documents\SAMMI (project and backups).
  GEMINI_API_KEY was replaced with a fake value inside the test process, the working directory was a temp folder, and
  for test_main_settings.py the permission and action-log files were redirected to a temp folder. Wi-Fi stayed connected.
- The runner's self-test passed 74/74 before each run (real attempts against a decoy folder, local-only network attempts,
  a non-existent program; synthetic events for anything that could reach outside).
- No Gemini request, no audio recording or playback, no app or website launch, no package installed.

Results (two runs; logs were kept in Claude's session scratchpad folders test_run_20261110_122244 and
test_run_20261110_122820, which are temporary and may not persist)

| # | Test | PASS | FAIL | SKIP | BLOCKED |
|---|---|---|---|---|---|
| 1 | test_permissions.py | 421 | 0 | 0 | 0 |
| 2 | test_action_log.py | 314 | 0 | 0 | 0 |
| 3 | test_installed_apps.py | 240 | 0 | 1 | 0 |
| 4 | test_main_permissions.py | 84 | 0 | 0 | 0 |
| 5 | test_main_settings.py | 38 | 0 | 0 | 0 |
| 6 | test_settings.py | 164 | 0 | 0 | 0 |
| 7 | test_memory.py (after the fix below) | 74 | 0 | 0 | 0 |
| 8 | test_tools.py | 35 | 0 | 0 | 0 |
| 9 | test_voice_fast.py | 32 | 0 | 0 | 0 |
| 10 | test_brain_thinking.py | 32 | 0 | 0 | 0 |
| 11 | test_measure_latency.py | 27 | 0 | 0 | 0 |
| 12 | test_gemini_speed_check.py | 26 | 0 | 0 | 0 |
| 13 | test_mic.py --no-audio | 5 | 0 | 0 | 0 |
| 14 | test_voice.py --no-audio | 11 | 0 | 0 | 0 |
|   | **Total** | **1,503** | **0** | **1** | **0** |

- The SKIP is test_installed_apps.py "a symlinked .lnk is skipped" (creating a symlink needs Windows privileges). A skipped
  test is not counted as passed.
- Counts come from every PASS/FAIL/SKIP line in the logs, not only exit codes (some test files exit 0 even when they print
  failures). Each total matches the test's own summary line.

One test-only fix (approved by Umer, 2026-11-10)
- First run: test_memory.py stopped after 69 PASS with `AttributeError: 'Brain' object has no attribute 'thinking_level'`
  in test_brain_hook. Cause: the fake Brain made with `Brain.__new__` (skipping `__init__`) predates the thinking_level
  attribute added to brain.py on 2026-11-03. The same fixture fix is recorded above (Final Vosk runtime verification,
  Windows non-audio regressions) for the isolated working copy, but it had never been copied into this project.
- Fix: one added line `b.thinking_level = None` after `b.memory_text = ""` in test_memory.py test_brain_hook. No source
  file changed. After the fix: 74/74 (69 + the 5 brain-hook checks).
- Tests 1-6 ran before the fix; the fix touched only test_memory.py, which no other test imports.

Integrity after testing
- Project vs the pre-test manifest: the only difference is test_memory.py (the approved fix). Backup vs its manifest:
  64/64 identical. SAMMI_backup_20261107_145024 and SAMMI.zip unchanged. No sammi_action_log.json or
  sammi_permissions.json was created in the project.
- Leftover: one empty %TEMP%\tmp* folder created by test_permissions.py (expected; safe to delete).

Not covered (by design or missing)
- test_personality.py: not run (it sends 6 real Gemini requests).
- test_mic.py part 2 (real microphone + Gemini) and test_voice.py parts 2-3 (edge-tts over the internet, speakers, one
  Gemini request): not run; only their --no-audio parts ran.
- test_vosk_confirmation.py: does NOT exist in the project, in either backup, or in Downloads, although the M4 sections
  above record "18/18" for it. In this baseline the Vosk confirmation path is covered only through the fakes in
  test_main_permissions.py.
- Scripts that are not tests (main.py, compare_voice.py, measure_latency.py, gemini_speed_check.py, check_start_menu.py,
  list_models.py) were not run.
- Native code (C extensions) could bypass the runner's audit hook; nothing observed suggests it did.
- M4 open items are unchanged: the end-to-end laptop checklist and review warnings W-1 to W-8 above.

Milestone 5 has NOT started and needs Umer's explicit approval.

## Roadmap Milestone 5.1: Read-only volume status (2026-11-10)

Implemented and verified by Claude (Claude Code). Umer approved every phase separately (plan, A, D1, B, C, D2, E).
Status: implementation and verification finished; awaiting Umer's acceptance of M5.1. M5.2 and later have NOT started.

Umer's decisions
- Triggers: `/volume`, `volume status`, `what's the volume?`, plus `whats the volume` (case, extra spaces, trailing ?.!
  and curly apostrophes do not matter). `/volume <anything>` gets a local "I can only read the volume" answer.
- Output: shown on screen and spoken (say()). Includes muted/unmuted. READ-ONLY: no setter, no volume change, now or in M5.1.

Files
- New `laptop_control.py` (SHA-256 2B43622A5E1CDFABE936E7055A2B5676732C50466E9FE827614F78C0953BBDF5): trigger matching,
  messages ("Volume is at 45%, not muted." / "Volume is at 45%, and the sound is muted." / "I couldn't read the volume
  right now."), and the Windows reader.
- New `test_laptop_control.py` (D7F4C7DF50BDDDE2408DD6447F8AF0C55DEC60163010D81D399B51351147A904), 227 checks.
- New `test_main_volume.py` (9CE47A0FEF685F50B3D8E80A067D9FAFE66209EBD147654DD408F0440D0EA829), 77 checks.
- `main.py` (E60C09AF212AF5A12D32013DD45C2A423060D328603A7FFF5F79F19698484E45): 19 lines added, none removed (help line,
  `import laptop_control`, block "0b) Volume status" after the memory/permission/`/voice` handling).
- Not changed: permissions.py, action_log.py, requirements.txt, .env, tools.py, voice files, brain.py.

How it works
- Permission: `read_volume:current` was already in DEV_TRUSTED (permissions.py), so it runs without a question through the
  existing execute_with_permission(): durable PENDING intent first, then SUCCESS or FAILED with the same intent id. If the
  intent cannot be written, the volume is not read.
- Windows reader: plain ctypes COM (no comtypes, no pycaw, nothing installed; requirements.txt needs no new line).
  Default playback device (eRender, eMultimedia): IMMDeviceEnumerator.GetDefaultAudioEndpoint -> IMMDevice.Activate
  (IAudioEndpointVolume) -> GetMasterVolumeLevelScalar + GetMute -> Release x3 -> CoUninitialize.
- Read-only by the execution path: the only function that turns a COM vtable position into a callable function
  (`_vtable_call`) first checks a frozen allow-list (READ_ONLY_SLOTS: Release 2, GetDefaultAudioEndpoint 4, Activate 3,
  GetMasterVolumeLevelScalar 9, GetMute 15). Setter positions are never declared and are refused before ctypes is used.
- ctypes is imported only inside the reader function (importing laptop_control loads nothing native).
- Vtable order, GUIDs and signatures verified against two Microsoft sources: windows-rs bindings (generated from SDK
  metadata) and the Windows SDK files kept in microsoft/win32metadata (endpointvolume.h, endpointvolume.idl,
  mmdeviceapi.h). Setters are at 6, 7, 10, 11, 14 (SetMute); VolumeStep at 17, 18. CLSCTX_ALL = 23 (SDK); comtypes
  defines 7, which was not used.

Review and fixes during M5.1
- Phase A first run: 2 mistakes in the new test file (expected 8 setter slots, the SDK has 7; wrong way to test a read-only
  mapping) were fixed; no module change was needed for them.
- Independent static review: no critical/high defects. Fixed: L2 (cleanup always attempts every Release and
  CoUninitialize even after Ctrl+C; the original error is preserved), T1 (offline fake-vtable test of the real address
  calculation), T2 (test now proves the default reader is really the Windows reader). L1 (interface label is trusted; no
  QueryInterface) is documented only.

Verification
- Phase C full offline regression (16 test files, Python 3.14.7, offline runner, self-test 74/74), after a fresh backup
  `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261110_221514` (67/67 verified):
  previous 14 files unchanged at 1,503 PASS; test_laptop_control.py 227; test_main_volume.py 77.
  Total **1,807 PASS / 0 FAIL / 1 SKIP / 0 BLOCKED** (the SKIP is the known symlink check). Project unchanged by testing.
- D1 real read (standalone, guarded, outside the project): GetMasterVolumeLevelScalar = 1.0, GetMute = 0 ->
  "Volume is at 100%, not muted."; exactly the expected 10 native calls; nothing changed.
- D2 real main.py run (`/volume` then `exit`, guarded): printed "Volume is at 100%, not muted.", spoke it via edge-tts
  (only host looked up: speech.platform.bing.com; no Google/Gemini lookup, so no Gemini request or quota use).
  SAMMI's first real `sammi_action_log.json` now exists in the project with exactly two entries for read_volume:current
  (TRUSTED, PENDING then SUCCESS, same intent id, no approval asked). Settings and memory files unchanged.

Limitations / open points
- Only the default playback device (multimedia role) is read.
- The read-only guarantee covers laptop_control.py; other code in the same process could still use ctypes directly.
- Spoken output: Umer confirmed on 2026-11-10 that Aria's speech in the D2 run was audible on the laptop.
- D2 spoke with Aria, not Sonia: sammi_settings.json still holds en-US-AriaNeural from the M3 `/voice 2` test (saved
  choice wins). Not changed; `/voice 1` would switch back to Sonia (it rewrites the settings file).
- The `/mic` voice path for volume triggers is covered only by fakes (real /mic uses Gemini transcription).
- The D2 guard wrapper reported exit 3 because it wrongly refused `mkdir(exist_ok=True)` on the existing project folder;
  this had no effect (nothing created, log written correctly). SAMMI needed no change.
- Tiny interruption windows (Ctrl+C right after CoInitializeEx returns or between an operation and its cleanup entry)
  could leave one COM object/initialisation unreleased. No mutation testing was done for M5.1.
- M4 open items (end-to-end checklist, warnings W-1 to W-8) are unchanged.

M5.2 and later have NOT started and need Umer's explicit approval.

## Roadmap Milestone 5.2: Screenshots (2026-11-10)

Implemented and verified by Claude (Claude Code). Umer approved the design and every phase separately (A, D1, B, C, D2, E).
Status: implementation and verification finished; awaiting Umer's acceptance of M5.2. Nothing after M5.2 has started.

Umer's decisions
- Screenshots are OFF by default. `/screenshot on` shows a privacy note and needs a typed YES (a voice transcript can ask,
  but can never confirm). After that, `/screenshot`, `take a screenshot` and `screenshot lo` capture at once, with no
  further question, until `/screenshot off`. `/screenshot status` says whether it is on; `/screenshot <anything else>`
  shows a help line. Voice (/mic) captures are allowed while on.
- `/screenshot off` switches it off immediately in the current session and then tries to save; if saving fails, SAMMI
  warns that it may come back after a restart (Umer accepted this; just run `/screenshot off` again). `/untrust` and
  `/permission-reset` also switch it off.
- Saved only locally in `C:\Users\Umer\Pictures\SAMMI Screenshots\` as `SAMMI_YYYY-MM-DD_HH-MM-SS.png`; never
  overwritten; never sent to Gemini or anywhere else, never opened, never analysed. No mouse pointer. Size limit 16,384
  pixels per side and 100 megapixels.

Files
- New `screen_capture.py` (SHA-256 1AFA0222BFDB806491855506B612892A58BCFB18E924FAFFCAC064A56569EC52): commands, capture,
  PNG writer, folder checks, saving.
- New `test_screen_capture.py` (75042AC19E1E296168E981E140BE7B5A32BE3D73A4D21568A9061B3841F7CBAA), 181 checks.
- New `test_screenshot_permission.py` (A65B9E18A6E28D03014DF0D4EF8A9E3B59F364800FCC3FEE4FA1226A073294D5), 78 checks.
- New `test_main_screenshot.py` (8F2076D798209245D34982B96FBB23B662BD2003858B7A382FC5D8E77BB22B47), 48 checks.
- `permissions.py` (C23E3252D38C6E54A1C3E3EA37FC91956603E480FBEC71D73745A232A97B6FEB): 76 lines added, none removed.
- `main.py` (521EB7607021C4B9A78F66262ABB29D6631DD867B6D5118A310D4F720502942C): 85 lines added, none removed.
- Not changed: action_log.py, settings.py, requirements.txt, .env, all earlier test files. No package installed.

How it works
- Permission (permissions.py): new FEATURE_GRANTS = {"take_screenshot:screen"}. decide() for that exact id: switched on
  (one entry in sammi_permissions.json with source "user" and "target": null) -> TRUSTED; otherwise DENIED without a
  question. This rule comes after DENIED, SENSITIVE and DEV_TRUSTED, so it cannot change them. SENSITIVE_KINDS,
  DEV_TRUSTED, approve(), revoke(), reset() and the file schema (version 1) are unchanged; "target": null is accepted only
  for that id. New methods: feature_enabled, enable_feature (save fails -> stays off), disable_feature (off in memory at
  once, then save). Missing, corrupt, unsupported or unreadable permission file = off.
- main.py: the capture goes through execute_with_permission() as take_screenshot:screen (TRUSTED: PENDING intent, then
  SUCCESS/FAILED; off: DENIED entry, nothing captured). `/screenshot on` writes a GRANT audit intent first (fail-closed),
  `/screenshot off` a REVOKE (fail-open with a warning), both with their outcome. The file name is shown on screen only;
  the action log never contains a path or file name.
- Capture (screen_capture.py): plain ctypes GDI, imported only inside the capture function. Per-thread
  DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 (restored afterwards; refuses if unavailable), whole virtual screen,
  GetDC/CreateCompatibleDC/CreateDIBSection (32 bpp, top-down)/SelectObject/BitBlt (SRCCOPY|CAPTUREBLT)/GdiFlush, every
  resource released in reverse on every path (also after Ctrl+C). Only the 11 functions in a frozen ALLOWED_API list can
  be loaded (no input, window, clipboard or launch function). PNG written with zlib/struct only.
- Saving: the folder is checked BEFORE capturing (no link/junction, no cloud/offline attributes, not under OneDrive,
  real path must equal the expected path; created on first use, one level only). File created with exclusive create
  (never overwrites; _2, _3 ...), flushed to disk, real location/size/PNG header re-checked; any partial file removed.
- API facts verified 2026-11-10 against Microsoft Learn (all prototypes, return values, minimum versions), with constants
  cross-checked in Microsoft's windows-rs bindings and pywin32 win32con. CAPTUREBLT had one source (windows-rs). The
  32-bit pixel byte order had no written source; it was confirmed by Umer viewing the D1 screenshot (colours correct).

Verification
- Phase A: test_screen_capture.py 181 PASS / 1 SKIP (symbolic link needs a Windows privilege; real junctions tested).
- D1 real capture (standalone, all network blocked): 1920x1080 PNG, matching the video driver's 1920x1080 (scaling handled);
  exactly 16 native calls (the expected sequence); independent PNG decode OK; Umer confirmed the colours. Claude did not
  open the image (that would send screen content to a cloud model).
- Phase B: new tests 78 + 48 pass; every affected earlier suite unchanged.
- Phase C full offline regression (19 test files, offline runner, self-test 74/74), after a fresh backup
  `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261110_231956` (72/72 verified): earlier 16 files unchanged at 1,807;
  test_screen_capture.py 181, test_screenshot_permission.py 78, test_main_screenshot.py 48.
  Total **2,114 PASS / 0 FAIL / 2 SKIP / 0 BLOCKED** (both SKIPs are symbolic-link checks). Project unchanged by testing;
  no real screenshot taken during offline tests.
- D2 real main.py run (`/screenshot on`, YES, `/screenshot`, `/screenshot off`, `/screenshot`, exit; guarded): on after
  YES, one screenshot saved at once without a question (SAMMI_2026-11-10_23-22-45.png, 1920x1080), off immediately, next
  request refused. Action log: GRANT PENDING/SUCCESS, TRUSTED PENDING/SUCCESS, REVOKE PENDING/SUCCESS, DENIED; no
  unresolved entries; no path in the log. Only host looked up: speech.platform.bing.com (no Gemini request). The real
  `sammi_permissions.json` now exists and is left switched OFF (`trusted_actions: []`).

Limitations / open points
- Once switched on, a mis-heard /mic request captures without asking (by design); the file stays local.
- Screenshot PNG files are NOT encrypted: anyone with access to the Windows account or the files can open them.
- A failed save on `/screenshot off` can bring screenshots back after a restart (accepted; run `/screenshot off` again).
- The folder checks cannot fully exclude a link swapped in between the check and the write (narrowed by the re-check
  after creating the file). Some protected (DRM) windows may appear black; UAC and the lock screen cannot be captured.
- The permission lock works inside one SAMMI process only. The guarantees cover screen_capture.py; native code is not
  fully covered by the test guards. No mutation testing was done for M5.2.
- Two real screenshots exist from D1 and D2 in Pictures\SAMMI Screenshots (left in place).
- M4 open items (end-to-end checklist, warnings W-1 to W-8) are unchanged.

Nothing after M5.2 has started; the next step needs Umer's explicit approval.

M5.2 acceptance (added 2026-11-11): Umer accepted M5.2 as complete on 2026-11-10 ("M5.2 is officially complete").

## Roadmap Milestone 5.3: Safe app controls (2026-11-11)

Implemented and verified by Claude (Claude Code). Umer approved the design, its two revisions and every phase separately
(A, D1, A rework, D1 retry, B, close revision, C, D2, E). Status: implementation and verification finished; awaiting
Umer's acceptance of M5.3. Nothing after M5.3 has started.

Umer's decisions
- Commands (exact wording, no typo matching): `minimize|minimise|restore|close <app>`, `<app> minimize karo`,
  `<app> restore karo`, `<app> band karo`, `<app> band kar do`. Anything else (for example "how do I close chrome?",
  "kill chrome", "close the door") goes to Gemini as before. Only minimize, restore and close; no maximize, no kill.
- Minimize / restore: ONLY windows SAMMI itself opened in the current session, no question (TRUSTED). Ownership is proven
  by the process: SAMMI starts the exact validated program itself (`_winapi.CreateProcess`, no shell, no arguments) and
  keeps the process handle; up to 10 new visible top-level windows of that process are collected (until 1 s without a
  new one, at most 5 s), then the set is frozen (later windows are never added; more than 10 -> nothing tracked). The
  process and every window are re-checked before each action. Nothing is remembered after a restart.
- Close (revision approved 2026-11-11): works for ANY running copy of an app SAMMI can identify safely, whether SAMMI
  opened it or not. SENSITIVE `app_close:<app>`: a fresh confirmation every time, naming the window count, never
  remembered. One normal WM_CLOSE per window, once; never a force-kill, never input. Windows with a dialog open (for
  example "Save changes?") and dialogs themselves are never touched; SAMMI says it left them for Umer. The report says
  what was sent and what is still open; it never claims a close that did not happen.
- Which apps can be closed: Chrome and Brave (App Paths program, M4 path checks) and installed apps by their exact Start
  Menu name (tools.find_installed_app, M4 checks). Notepad and Calculator (Store apps, no safe program path) are refused
  with a reason. Which windows: visible, unowned top-level windows whose process program path equals that validated path
  exactly (read with a query-only handle, PROCESS_QUERY_LIMITED_INFORMATION), never SAMMI's own process.
- Launch routes: Chrome/Brave via `app_control.open_developer_app` (falls back to today's `tools.run_action` route if
  anything does not check out); installed apps via the existing `tools.open_installed_app(launcher=...)` hook (falls back
  to `os.startfile` if no process could be started, for example when elevation is needed). tools.py is unchanged.
  Opening still uses the M4 permission rules unchanged. A browser that was already running hands off to its existing
  process, so it opens but cannot be minimized/restored. `control_app` stays UNKNOWN.

Files
- New `app_control.py` (SHA-256 BA63263519B6A97B66BAB2E607F0BC25E038F1F77186BDA28918FE729F0C84DF, 673 lines): commands,
  tracker, launch routes, close of any running copy, frozen ALLOWED_API of 9 Windows functions (user32 EnumWindows,
  IsWindow, IsWindowVisible, GetWindow, GetWindowThreadProcessId, ShowWindow, PostMessageW, IsWindowEnabled; kernel32
  QueryFullProcessImageNameW). Process start/handles through the standard-library `_winapi`.
- New `test_app_control.py` (D4270A3EC2F0CF91F8204C3E966512B1C5351066363ED540534F5F110F3BB750), 195 checks.
- New `test_main_app_control.py` (5441F26056D9D67D015F5C591E8850397FC493CFF50C76FE9ADDDCC3ACE3E4C3), 45 checks, real
  main() loop with fake windows/processes.
- `permissions.py` (85DA52782AA0D66D2561E67ABCE922183E8B1B443C067BEDEBD17136A1B21B95): 9 lines added, none removed
  (`app_close` in SENSITIVE_KINDS; WINDOW_CONTROL_KINDS window_minimize/window_restore -> TRUSTED).
- `main.py` (FA3D0EEB43FE7EA969128C80E6D5F26121CDC9D96EA7276EA730D9CD91324697): 175 lines added; the only 2 changed lines
  are the approved run-lambdas of the developer-app and installed-app routes.
- Not changed: tools.py, action_log.py, settings.py, requirements.txt, .env, all earlier test files. No package installed.

Verification
- Phase A tests, then D1 (WinRAR): the first D1 showed WinRAR opening 2 windows; under the original "exactly one window"
  rule nothing was tracked (fail-safe), so Umer revised the rule to multi-window tracking. D1 retry: WinRAR pid 16568,
  2 windows tracked, minimize/restore confirmed with IsIconic, 2 close requests / 0 refused, process exited; Umer's own
  WinRAR (archive open) untouched.
- Phase B and the close revision: affected suites pass; in-memory mutation checks (close not SENSITIVE, ownership check
  skipped, busy windows closed, no re-check, dialogs included, path not compared, false "closed" message, handles kept)
  were each caught by the tests.
- Phase C full offline regression (21 test files, offline runner v4, self-test 74/74), after a fresh backup
  `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261111_144605` (76/76 verified): earlier 19 files unchanged except
  +1 in test_permissions.py (422) and +1 in test_screenshot_permission.py (79), both from `app_close` joining
  SENSITIVE_KINDS; test_app_control.py 195; test_main_app_control.py 45. Total **2,356 PASS / 0 FAIL / 2 SKIP /
  0 BLOCKED** (both SKIPs are symbolic-link checks). Project unchanged by testing.
- D2 live checks on the laptop (guard: no network, no kill, no project writes, every minimize/restore/close checked
  against an allowed process list; brain replaced by a fake, so no Gemini request):
  - run A (real main() loop): `open winrar` (one-time Allow) -> SAMMI started WinRAR (pid 18520, tracked); minimize and
    restore confirmed with IsIconic; `close winrar` + no -> nothing sent; `winrar band karo` + yes -> 2 close requests,
    "I asked WinRAR to close 2 windows. None of those WinRAR windows is open now.", process exited.
  - run B: a WinRAR this SAMMI session did not open (pid 15532) closed after Umer's chat confirmation: question
    "close WinRAR (2 windows)", 2 requests to that pid only, process exited. `minimize winrar` did nothing.
  - run C (two Tk test windows, because WinRAR has no save dialog; through app_control's real functions): a window
    disabled by an owned "Save changes?" dialog was reported busy and neither it nor the dialog got anything; a window
    that ignores close got exactly one request and was reported "1 is still open (it may be asking you to save)".
  - A first run A attempt hit a bug in the D2 guard script (not SAMMI): it refused the query-only process lookups, and
    SAMMI failed safe ("I found no open WinRAR window", nothing sent). Fixed and run A repeated in full.
  - Afterwards: no WinRAR or test process left running; project files unchanged. Evidence:
    `C:\Users\Umer\Documents\SAMMI\_testing\live_checks\m53_d2\`.

Limitations / open points
- Close acts on EVERY window of the named app (all running copies), after one confirmation that names the count.
  Closing the app SAMMI runs inside (for example a terminal app or VS Code, if installed under Program Files) is possible
  after "yes"; there is no special guard for that.
- An app running as administrator refuses the close request (reported honestly as refused).
- WinRAR opens a second window about 1-2 s after the first, later than the 1 s settle time, so only the first is tracked
  for minimize/restore (close finds both). Apps that hand off to an existing process (browser already running, Store
  apps) cannot be minimized/restored.
- `minimize <app>` for an app SAMMI did not open in this session is not recognised as a command and goes to Gemini
  (which cannot act on windows).
- Launched apps inherit SAMMI's environment (including GEMINI_API_KEY), the same as the earlier open routes; not changed.
- Dialog handling was verified live on test windows, not on a real app's save dialog. Voice confirmation of close was
  tested offline only. The old tracker-based close in handle_app_control is no longer reached from the chat loop (kept).
- M4 open items (end-to-end checklist, warnings W-1 to W-8) are unchanged.

Nothing after M5.3 has started; the next step needs Umer's explicit approval.

M5.3 acceptance (added 2026-11-11): Umer accepted M5.3 as complete on 2026-11-11 ("Accept M5.3").

## Roadmap Milestone 6.1: Authorized folders and read-only file-name search (2026-11-11)

M6 (File Management, roadmap item 6) was planned by Claude and Umer approved the design on 2026-11-11: M6.1 authorized
folders + read-only name search, M6.2 create folders and empty text files, M6.3 rename and move files. M6.4 (Recycle
Bin delete) is NOT approved. M6.1 was implemented and verified by Claude; Umer approved every phase separately
(A, D1, B, C, D2 including a D2 re-run, E). Status: awaiting Umer's acceptance of M6.1. M6.2 has NOT started.

Umer's decisions
- Only folders Umer authorizes: inside his user folder, not the user folder itself, not AppData, not OneDrive, no
  links/junctions/reparse points, cloud placeholders, hidden or system folders. None authorized at the start.
- SAMMI's own places are permanently excluded and never searched: the project folder, Documents\SAMMI (backups,
  _testing), every Downloads\SAMMI_* folder (the Vosk model) and the folder in SAMMI_VOSK_MODEL_PATH.
- Search = file and folder NAMES only (no contents), read-only; hidden and system items skipped; limits 6 folder
  levels, 20,000 items, 3 seconds, 20 results; an incomplete search is always said honestly.
- Privacy: typed file commands are handled locally. No file command, file name, path, search result or file detail is
  sent to Gemini. Spoken replies carry counts only (names and paths are printed on screen), also in Urdu speech mode.
  /mic file commands are refused (their transcript comes from Gemini) until local transcription exists. No new cloud
  processing. personality.py is unchanged in M6.1.
- Folder grants are stored in sammi_permissions.json (schema v1 unchanged); /folders add needs a typed YES (never
  voice); the audit log stays path-free (folder name and operation only).

Commands
- `/folders` (list on screen), `/folders add <name> <path>` (checked on disk, then typed YES), `/folders remove <name>`
  (removed at once). `/untrust` and `/permission-reset` also remove folders.
- `find files <words>`, optionally ending with `in <name>`; also `/find <words>` and `search files <words>`.
  Requests that clearly ask to find files in other words (find/search/locate/dhoondo + file/folder/document) get a
  local help line instead of going to Gemini. Plain "find <something>" still goes to Gemini.

Files
- New `file_manager.py` (SHA-256 4589AF310E733C5DC0BE67D11A1079C0032DD0D44792ED33E3E6CC3302132C97, 363 lines):
  folder validation, protected exclusions, read-only search, spoken summary. Standard library only; no write,
  rename, move, delete or open function; imports no other SAMMI module.
- New `test_file_manager.py` (B761667DB7298893607CCA2B6D91B2AC279479723550B5E020D416F8981008E7), 201 checks.
- New `test_folder_permission.py` (D1B58FE7B353EA5A37C4BCB1A358812AA62A008147728A478BF2F2416C0079C5), 75 checks.
- New `test_main_files.py` (9C54F45425D5704EDC82A9807E304C0BA4D84E6EA77B094DA56C606846BFE965), 52 checks.
- `permissions.py` (296F1F9113B6E152ECACB6404E45FBD60B648FA2E8F74BF406607C1ED112A1B9): 119 lines added, none removed
  (folder_access grants; folder_search:<name> TRUSTED only while authorized, folder_search:all while at least one
  folder is; otherwise DENIED; enable_folder / disable_folder / folders; at most 10 folders).
- `main.py` (EAD349C36BE9796F198EDF028E1E65435318ACD7CCE6FF074A625ADC9B8CE16E): 173 lines added, none removed.
- Not changed: tools.py, action_log.py, settings.py, personality.py, requirements.txt, .env, every earlier test file.
  No package installed.

Verification
- Phase A: test_file_manager.py 201 PASS / 1 SKIP (symbolic link cannot be created here; real junctions tested);
  15 in-memory mutations of safeguards all caught.
- D1 (guarded, read-only, in C:\Users\Umer\SAMMI_M6_test): 45 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED. Real junctions,
  real hidden/system/offline files, Windows' own hidden junctions in Documents and the profile, OneDrive, AppData,
  the 8.3 name DOCUME~1 and all SAMMI places handled as designed; a read-only search of Documents never listed
  Documents\SAMMI; spoken summaries contained no names. Cloud placeholder, symlink and access-denied cases were
  skipped live (covered offline with fakes).
- Phase B: new tests 75 + 52 pass; 11 in-memory mutations all caught. Fixed during Phase B: a folder name with a
  trailing newline was accepted (re.match with $; now fullmatch); a spoken help line contained an example path.
- Phase C full offline regression (24 test files, offline runner v4, self-test 74/74), after a fresh backup
  `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261111_154235` (80/80 verified): earlier 21 files unchanged at
  2,356; test_file_manager.py 201, test_folder_permission.py 75, test_main_files.py 52. Total **2,684 PASS / 0 FAIL /
  3 SKIP / 0 BLOCKED** (all SKIPs are symbolic-link checks). Project unchanged by testing.
- D2 (real main() loop, fake brain, guarded, data and the only authorized folder inside SAMMI_M6_test): 17 PASS /
  0 FAIL / 0 SKIP / 0 BLOCKED: /folders add + typed YES (GRANT audited), find files (3 matches on screen, "I found 3
  matches. They are on screen." spoken), two /mic file commands refused, /folders remove (REVOKE audited), search
  refused afterwards; no Gemini request; no name or path spoken or logged. Run 1's own fixture comparison reported
  a difference (a folder timestamp Windows had not finished updating; the fixtures were deleted before the diff was
  printed). D2 was re-run with a settled content-hash comparison: identical results and 0 differences.
  Evidence: C:\Users\Umer\SAMMI_M6_test\evidence (D1) and \d2_run (D2, run 1 in \d2_run\run1).

Limitations / open points
- A /mic file command is refused only after Gemini has transcribed the audio (the spoken words reached Gemini; SAMMI
  does not act on them or send anything back). Avoiding that needs local transcription.
- Search finds names only, within the limits; deeply nested folders (more than 6 levels) are not searched (said so).
- Hard links to SAMMI files inside an authorized folder cannot be detected (search is read-only; to handle in M6.3).
- The time limit is checked between items, so one slow folder listing can exceed 3 seconds (still reported).
- Items with names Windows normally forbids are skipped (reported). Results are not remembered between commands yet.
- A rare question such as "search documents for python tutorials" gets the local file-search help instead of Gemini.
- `/folders` with one folder says "They are on screen" (should be "It is"); folder entries appear in /trusted under
  the old heading "Your installed-app approvals". Small wording fixes for a later phase.
- During D1/D2 Claude made two script mistakes (a PowerShell listing followed a test junction into Documents and
  printed file names to Claude's working output; a mistyped helper name skipped one cleanup check). Neither changed
  anything; both are noted in the D1/D2 reports.
- M4 open items (end-to-end checklist, warnings W-1 to W-8) are unchanged.

Nothing after M6.1 has started; M6.2 needs Umer's explicit approval.

M6.1 acceptance (added 2026-11-11): Umer accepted M6.1 as complete on 2026-11-11 ("Accept M6.1").

## Roadmap Milestone 6.2: Create folders and empty text files (2026-11-11 / 2026-11-12)

Implemented and verified by Claude (Claude Code). Umer approved every phase separately (A, TOCTOU investigation and
revised A, D1, B, C, D2 including a D2 re-run, E). Status: awaiting Umer's acceptance of M6.2. M6.3 has NOT started.
M6.4 (Recycle Bin delete) is not approved.

Umer's decisions
- Create ONE new folder or ONE new EMPTY text file inside an authorized folder (M6.1 grants). Only ".txt" in this
  milestone (the M6 design allowed .txt/.md; Umer's Phase A authorization named .txt). Never overwrite, never write
  content, never rename, move or delete.
- SENSITIVE: a fresh confirmation every time, never remembered (/trust refused); a voice confirmation of a TYPED
  command only through the local Vosk exact "yes". The commands themselves are typed only: /mic create commands are
  refused (the transcript comes from Gemini). Nothing about files goes to Gemini; spoken replies are fixed texts; names
  and places are printed on screen only; the action log records only create_folder:<folder name> /
  create_file:<folder name>.
- After Umer's review of Phase A: investigate the check-then-create (TOCTOU) risk without dismissing it as a small
  window, and without assuming O_EXCL protects against parent-path redirection.

Commands
- `create folder <name> in <folder name>[\<subfolders>]`, `create file <name>.txt in <folder name>[\<subfolders>]`
  (also `make` / `new`). Requests that clearly ask to create a folder/file in other words get a local help line.
  Before asking, SAMMI checks the folder is authorized and runs every create check; refusals never ask.

TOCTOU finding and fix (measured on this laptop, evidence in _testing\live_checks\m62a_toctou_20261111_164337)
- PROVEN: the first Phase A version created by path (os.mkdir / os.open(O_CREAT|O_EXCL)). When the parent folder was
  swapped for a junction between the final check and the create, the new folder AND the new file were created
  OUTSIDE the authorized folder (only detected afterwards). O_EXCL does not protect parent folders.
- Measured Windows behaviour: an attribute-only directory handle does not lock anything. A list-directory handle with
  share mode READ only blocks rename, delete, DELETE/write-data opens and renaming a folder above it, but NOT turning
  an EMPTY folder into a junction in place through a write-attributes handle.
- Fix: file_create.create() never creates by path. It locks the parent folder handle (CreateFile with
  FILE_FLAG_OPEN_REPARSE_POINT, list-directory access, share READ only), checks through that handle that it is a real,
  normal folder at exactly the expected place (GetFileInformationByHandle, GetFinalPathNameByHandleW), creates
  RELATIVE TO THE HANDLE with NtCreateFile (one plain name, FILE_CREATE, FILE_OPEN_REPARSE_POINT), and checks the new
  item through its own handle. The in-place junction conversion then makes NtCreateFile fail with
  STATUS_REPARSE_POINT_ENCOUNTERED and nothing is created anywhere (measured). Native calls only through a frozen list
  of 3 functions; nothing is created if the native layer is unavailable.

Files
- New `file_create.py` (SHA-256 3447D116D26C7B0657A47A6B4A543D9E594408028CA4151FC30CFC95C13F3286, 343 lines),
  separate from the read-only file_manager.py (which is unchanged).
- New `test_file_create.py` (034C8A7795BA15D9A5DE8E7D3F32EF9E85913AFF556F92B24ED58642E383D3E2), 143 checks.
- New `test_main_file_create.py` (EF25E10D5D8A26F550714489182F45065133905A0D081E9156467D5DBFBEC014), 38 checks.
- `permissions.py` (2471A5265D291C4E174F764D2B109237A31DAAA1CB2EAF0C1D76F3C26187D3C0): 5 lines added, none removed
  (create_folder and create_file added to SENSITIVE_KINDS).
- `main.py` (E86F3463A97664590E2B2AC5D07BC7CFF2C408D8F3D49759240F96B7D5696E2B): 87 lines added, none removed.
- Not changed: file_manager.py, tools.py, action_log.py, settings.py, personality.py, requirements.txt, .env, every
  earlier test file. No package installed.

Verification
- Phase A (first version): 101 checks, 10 of 11 mutations caught (1 equivalent). After the TOCTOU revision:
  test_file_create.py 143 PASS; 10 new TOCTOU mutations all caught (the known equivalent one remains); real-native
  proof script 23 PASS / 0 FAIL (parent swap, ancestor swap, attacks while locked: nothing created outside).
- D1 (guarded, real native layer, SAMMI_M6_test\m62_d1): 41 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED. Normal creation,
  existing names (any case, and a name appearing mid-create), protected places with the real Documents/Downloads
  folders (refused before any native call), parent/ancestor swaps and in-place conversion: nothing created outside.
  Protected folders byte-identical before/after (1,241 and 1,819 items).
- Phase B: test_main_file_create.py 38 PASS; 7 mutations all caught. Fixed: an invalid escape sequence in a new
  main.py docstring line (SyntaxWarning).
- Phase C full offline regression (26 test files, offline runner v4, self-test 74/74), after a fresh backup
  `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261112_001846` (83/83 verified): earlier 24 files unchanged except
  +2 in test_permissions.py (424) and +2 in test_screenshot_permission.py (81) from the two new SENSITIVE kinds;
  test_file_create.py 143; test_main_file_create.py 38. Total **2,869 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED** (all SKIPs
  are symbolic-link checks). Project unchanged by testing.
- D2 (real main() loop, real native create, fake brain, guarded, SAMMI_M6_test\m62_d2): run 1 16 PASS / 1 FAIL -- the
  FAIL was Claude's own speech check flagging SAMMI's fixed rule sentence "A new file must be a text file ending in
  .txt."; a separate check found no leak. Re-run with the corrected check (fixed sentences allowed by exact match):
  18 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED. Creates on yes, nothing on no / Vosk "maybe", refusals before questions, /mic
  create refused, removal blocks creating; fixtures unchanged (content-hash comparison, 0 differences); nothing
  outside the authorized folder. Run 1 evidence kept in m62_d2\run1.

Limitations / open points
- Real native behaviour can be proven only outside the offline runner (which blocks native calls); offline tests use
  a stand-in for the native layer. Measured on this laptop's Windows 11 only; Microsoft does not document the access
  needed for in-place junction conversion.
- An empty locked folder can still be turned into a junction in place; SAMMI's create then fails safely (nothing
  created). If another program has the folder open for writing/deleting, SAMMI refuses ("in use") instead of waiting.
- No delete exists: a failed post-create check would leave the new empty item where it was made (inside the real
  parent) and SAMMI says so.
- A folder name inside a create command cannot contain " in " (it separates name and place). A rare sentence starting
  with create/make/new and mentioning a file/folder gets the local help instead of Gemini.
- "Folder in use" was tested offline only; protected-place refusals were verified live in D1, not repeated in D2.
- M4 open items (end-to-end checklist, warnings W-1 to W-8) are unchanged.

Nothing after M6.2 has started; M6.3 needs Umer's explicit approval.

M6.2 acceptance (added 2026-11-12): Umer accepted M6.2 as complete on 2026-11-12.

M6.3 D1 acceptance (added 2026-11-12): Umer accepted M6.3 Phase D1 (guarded live check) on 2026-11-12 WITH A
DOCUMENTED EXCEPTION. The recorded D1 result stays 30 PASS / 1 FAIL / 0 SKIP / 0 BLOCKED (it is not relabelled).
- What ran: the project's file_move.py (SHA-256 B04BB156B02385FF692DFF53E1CEF5396E8B05643E8FB1EAA1E808963A7F4121) with
  the real Windows native layer and the real user-folder layout, guarded, only inside C:\Users\Umer\SAMMI_M6_test\m63_d1
  (fixtures removed afterwards; evidence kept there). Covered: real rename / move / case-only rename; hard-link refusal
  (before planning, added after planning, added during the operation); identity check (file changed after the
  question); source / destination / ancestor redirection before locking; attacks while locked (incl. in-place junction
  conversion of the destination); collisions and no-overwrite; file open in another process; protected real places
  refused before any native call.
- The 1 FAIL: the process-wide handle count (GetProcessHandleCount) went 128 -> 138 over the whole run, although every
  handle file_move opened was paired with a close. Classified as an explained TEST-HARNESS MEASUREMENT ISSUE, with no
  file_move handle leak reproduced. An independent diagnostic in the same guarded folder (m63_d1_handle_diag.py,
  SHA-256 790D5459D9C6FC49C7E7E25A6387645B1C48241A62D9E018B2101D007ABB1B13; output m63_d1_handle_diag_out.txt, SHA-256
  EFFC575E511BD15FF3F7A83A7756886097CE1695560C5E925596A09664D7E890) measured file_move alone after warm-up: 40 cycles
  x 7 real operations (4 successes, an existing-name refusal, a hard-link refusal, a junction-swap refusal) -> handle
  count 135 -> 135 (delta 0). This supports the conclusion that the original process-wide increase was caused by
  process-wide test activity rather than a reproducible file_move leak. The exact contribution of each process-level
  event in the original run was not independently isolated. (Separate diagnostic observation: starting one helper
  process raised the count by 3, with 2 still counted after it was released.)
- Main run evidence: m63_d1_move.py (1E89D3077EFEAC1A1EDF9E0FD3B2C33A198F7D3D70B8D58CFB0BE9BD8E6BE3EF), m63_d1_out.txt
  (C4E31AD837748C88EAB9163C7E8D3E53FB4DFAFA7111390ACD3B97D75ADBE1F6), m63_d1_result.json
  (32AD6792ACE01B898C13CBBC68EC62FB09301F0D2C4459C7C5FC0127D32FB7C7).
- Integrity after D1: project 85/85 files unchanged against the approved Phase A list; backup SAMMI_backup_20261112_001846
  83/83 unchanged; Downloads\SAMMI_Vosk_POC byte-identical. Documents\SAMMI showed 12 differing lines, all old
  _testing\logs folder timestamps that Windows updated lazily to times from 2026-11-11 (no file entry or folder content
  changed; the guard blocked no write).
- Follow-up for later live checks: process-wide handle counts must be measured after warm-up, with helper processes
  excluded or released, and file_move's own open/close pairing kept as the primary check.
M6.3 Phase B (integration) has NOT started; it needs Umer's explicit approval.

M6.3 B1b-p acceptance (added 2026-11-12): Umer accepted M6.3 Phase B1b-p (real-native proof of the B1b-a amended
file_move.py) on 2026-11-12, as reported, with all documented limitations preserved.
- What ran: the project's amended file_move.py (SHA-256 1A71F791ADFE02AA92B0C4609781E970374D4E57003A37B864291C55357677D2;
  test_file_move.py 4B0813F90B8486E780150A74B28D43BF7CC8F94D0BB43BDAD8E02DD0196C7208; file_manager.py
  4589AF310E733C5DC0BE67D11A1079C0032DD0D44792ED33E3E6CC3302132C97) with its REAL Windows native layer, guarded, only
  inside %TEMP%\sammi_m63b1bp_20261112_135219\fixtures (removed afterwards; evidence kept in ...\evidence). The real
  folders above the fixtures (C:\ down to Temp) were only opened read-only by file_move's lock chain; nothing outside
  the fixtures was renamed, deleted, converted or written.
- Run 1 (36 PASS / 4 FAIL) -- harness failure, recorded and corrected: the proof script's helper made the "question"
  plan for renames without passing new_name, so those 4 renames reached move() without question-time values and
  move() correctly refused them (R_ERROR). The script was fixed (proof script run 1 SHA-256 9FC9E0475D2E7E8D804ABD6FB26F51B316C7FA604337F77EADADA4DB27AD647F,
  run 2 A25F30840A3CBE762DCA52D8C34E7A95C44E9654CB82D7DE383B26AAA32D6246); run 1 evidence kept in
  evidence\run1_harness_bug.
- Run 2: 40 PASS / 0 FAIL, exit 0, stderr empty, guard blocked 0, stop rule not triggered, 154 real renames.
  Covered: exact identities (all 14 folders in the tested lock chain, from C:\ through the fixture path, and the file
  equal the real handle's 64-bit volume serial and 128-bit file id; the serial uses more than 32 bits); normal rename /
  move / case-only rename; mandatory
  question-time binding (missing or malformed values -> R_ERROR, differing values -> R_CHANGED, zero native handles
  opened); never overwrite; hard links (existing; added after the question; added after the file was opened, caught
  by the re-read with the rename never called; added during the rename -> R_LINK_ADDED); a folder replaced by a
  different real folder after the question (source, destination, authorized folder, folder above it) -> R_CHANGED
  with zero handles; swaps as the lock chain reaches a folder (source and destination refused as changed; an ancestor
  swap refused by Windows because the folder was already held); 17 rename / delete / non-empty-conversion attacks
  from this process and another process while everything was held, all refused (winerror 32 / 145); file held by
  another process -> R_IN_USE; a file changed, or deleted and recreated as a different file with the same name,
  after the question -> R_CHANGED; protected places refused before any native handle.
- Junction race: 600 move attempts while the EMPTY destination was turned into a junction -- 100 with the conversion
  injected at fixed points (50 after opening the file: refused at the re-read, rename never called; 50 right before
  NtSetInformationFile: refused by the rename) and 500 against a separate process that converted the destination
  55,480 times (36 moved into the real destination; 230 R_CHANGED, 131 R_PLACE_UNSAFE, 103 R_ERROR when the question
  itself was refused). 0 files ever reached a junction target; no R_REDIRECTED or R_VERIFY; all files accounted for
  with unchanged content.
- Handles: 5,536 native handles opened, 5,536 closed. Every real rename had its file handle and destination lock
  inside the fixtures.
- Integrity: all 69 project files unchanged (hash comparison before and after: 0 differences).
- Evidence: b1bp_out.txt (A34CB62477C82530B8A1C870F9B80ADE066D4966AB9E4DD8D591CE7E30171E3F), b1bp_results.json
  (10A7E32DB3E74A2B8DFA28C046505B59FC63C7E432C2ACFFE26689C95CC1394A), hashes.txt, project_before.txt /
  project_after.txt, run1_harness_bug\.
- Documented limitations (unchanged): an EMPTY held destination can still be turned into a junction (not prevented;
  detected and refused, nothing moved); a source folder that becomes empty after its last file was moved out can be
  converted afterwards (later operations refuse it). Measured on NTFS (drive C:) only.
- Not tested: ReFS, FAT, network drives and other volumes; directory symbolic links (privilege not held); volume
  mount points and administrator/SYSTEM attackers (need admin); attacks on the real folders above the fixtures
  (excluded by design); real user folder layout (belongs to D2); main.py integration (B2). The /mic limitation
  (spoken file commands reach Gemini for transcription) remains NOT MET.
M6.3 Phase B2 (main.py integration) has NOT started; it needs Umer's explicit approval.

M6.3 records added in Phase E (2026-11-12). Add-only; listed in the order of the phases. B1a, B1b-m and B1b-a happened
before B1b-p (recorded above) and are added here because earlier entries are never reordered or changed. The line
above "M6.3 Phase B2 (main.py integration) has NOT started" was true when written and is superseded by the B2 record
below.

M6.3 B1a (multi-level ancestor-lock measurement, 2026-11-12): Umer accepted B1a as a completed measurement phase WITH A
DOCUMENTED EXCEPTION: an EMPTY destination folder can still be turned into a junction while SAMMI holds its handle
(NOT prevented); it was detected and the move was refused without moving the file.
- Where: guarded %TEMP%\sammi_m63b1a_20261112_120141 only (fixtures removed; evidence kept). Real folders above the
  fixtures (C:\ to Temp) were only opened read-only. No project file changed (69/69 hashes equal). No SAMMI code used.
- Run 1 was stopped by Claude's own guard (Python 3.14 reports different _winapi.CreateProcess audit arguments); it
  stopped safely, evidence kept in run1_stopped_by_guard (script E47BF7EF63352E723485F38F6012D086E32C208BFC5AED85EA372370F8C4B225).
- Run 2 (script 7A31652C1403A998414CEF8599B6FDEE4CD79BBB65D424D1D3F0736F8C27F46C): exit 0, guard blocked 0, native
  handles 352 opened / 352 closed. Results: 6 PASS, 39 PREVENTED, 13 DETECTED, 3 NO FALSE ALARM, 1 NOT PREVENTED,
  1 MEASURED.
  - Whole chain from C:\ held (share READ|WRITE, no DELETE): renaming every fixture level refused from the same process
    and from another process (16, winerror 32); deleting the empty destination refused (2, winerror 32); turning
    non-empty levels into junctions refused (7, winerror 145); SAMMI's own handle-relative move still worked.
  - Only Src and Sub locked (Phase A design): renaming the folders up to 5 levels above refused from both processes
    (12, winerror 5); 2 non-empty conversions refused.
  - Changes made BETWEEN planning and execution with nothing held: 7 same-name real-folder replacements DETECTED only by
    the folder id (a path check would have accepted all 7); 4 junction swaps DETECTED; 3 controls no false alarm.
  - NOT PREVENTED: converting the EMPTY held destination (X5a); the rename then failed (0xC0000280), the held handle
    showed attributes 0x410, a fresh walk refused it, nothing moved.
- Not tested: attacks on the real folders above the fixtures (excluded), administrator/SYSTEM attackers, an attacker
  holding a DELETE handle first, other rename paths, volume mount points, drive-letter remapping, ReFS/FAT/network
  drives, other drives. Python 3.14 reports a 64-bit volume serial (low 32 bits = the handle's 2149597441).

M6.3 B1b-m (measurement only, 2026-11-12): reviewed by Umer (no separate acceptance statement); its findings were used
for the approved B1b-a scope. Guarded %TEMP% only; no project file changed (69/69).
- Main run %TEMP%\sammi_m63b1bm_20261112_121817 (script B6D241E3453F6E593250B33320C739FC0DF397B9B3D151DBD43D88585D7D2189)
  and supplementary N4 diagnostic %TEMP%\sammi_m63b1bm_n4diag_20261112_121951 (script
  2F922DBF567697C956FAF16AB9B30CFE443F2649BE25DC0AEEA9EF181CEDD820); both exit 0, guard blocked 0, fixtures removed.
- N0: on 20 objects (16 folders incl. C:\ and real ancestors, 4 files) Python 3.14 st_dev == FILE_ID_INFO
  VolumeSerialNumber (64-bit) and st_ino == FileId (128-bit) exactly; mismatches none. NTFS (drive C:) only -- no ReFS
  compatibility is claimed. GetFileInformationByHandleEx was used in the harness only.
- Junction race: 3,200 move attempts in total (main run 2,200: N1 200, N2 1,000, N3 500, N4 500; diagnostic 1,000:
  N4a 500, N4b 500); 0 files ever reached a junction target.
  - N1 (same process, conversion injected at 4 points x 50): walk / re-read / re-read / rename refused every time.
  - N2 (another process toggled the empty destination 111,683 times): 416 refused by the walk, 256 by the re-read,
    146 by the rename (103 x 0xC0000280, 43 x 0xC0000281), 182 into the real destination; all files accounted for.
  - N3 (target 'protected', 58,440 toggles): 255 / 76 / 73 refused, 96 real; secret.txt unchanged.
  - N4: 500/500 real moves; 13 conversions succeeded -> diagnostic N4a (500/500 real moves): 4,159 successful
    conversions, all on the source folder Src. 4,154 were tagged as made after the timing marker file existed; because
    the marker was created only after the move loop had completed, these 4,154 conversions happened after the loop.
    The exact timing of the remaining 5 conversions is not established. N4b (Src kept non-empty, 500/500 real moves):
    0 of 163,134 conversion attempts succeeded.
  - N5 directory symbolic link: NOT TESTED (winerror 1314, privilege not held).
  - N6 native handles: main run 36,699 opened / 36,699 closed; N4 diagnostic 17,000 opened / 17,000 closed.
- Status codes (Microsoft [MS-ERREF]): 0xC0000281 = STATUS_DIRECTORY_IS_A_REPARSE_POINT; 0xC0000280 =
  STATUS_REPARSE_POINT_NOT_RESOLVED (the earlier label "STATUS_REPARSE_POINT_ENCOUNTERED" in harness output and code
  was wrong; values and handling were correct).
- Documented limitation: a source folder that becomes empty after its last file was moved out can be turned into a
  junction afterwards; later operations refuse such a folder.

M6.3 B1b-a (file_move.py amendment, 2026-11-12): Umer accepted B1b-a as reported.
- Backup before editing: _testing\backups\m63_b1b_a_20261112_123824 (hashes verified). file_move.py
  B04BB156B02385FF692DFF53E1CEF5396E8B05643E8FB1EAA1E808963A7F4121 -> 1A71F791ADFE02AA92B0C4609781E970374D4E57003A37B864291C55357677D2
  (597 lines); test_file_move.py DB215397CBE67540CD3AD8979270BD9870D5662A6EC4529CCB32004282AEA514 ->
  4B0813F90B8486E780150A74B28D43BF7CC8F94D0BB43BDAD8E02DD0196C7208 (114 -> 198 checks). No other file changed.
- Changes: lock chain from the drive root (each lower folder opened relative to its parent handle, held without DELETE
  sharing); exact identities via FileIdInfo (64-bit volume, 128-bit file id; no 32-bit fallback); move() REQUIRES the
  question-time expected and expected_dirs (missing/malformed -> R_ERROR, different from a fresh check -> R_CHANGED,
  both before any handle opens; the handle walk always runs); re-read of every held handle right before the rename;
  R_REDIRECTED (proven elsewhere, never moved again) and R_VERIFY (unproven, also after any error once Windows
  reported the rename); 0xC0000281 -> R_CHANGED; constant renamed to STATUS_REPARSE_POINT_NOT_RESOLVED (value
  unchanged). ALLOWED_API: only GetFileInformationByHandleEx added. Docstring records the limitations above.
- Verification (offline, stand-in native layer): test_file_move 198/0; mutation checks 24/24 caught
  (_testing\logs\mutation_20261112_124845_m63b1ba, script 5CBFEA661B10D95B9EF8E25DEC826AB6E6A9A132E9021609B1339629A95851A0);
  regression 27 suites 3,067 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED (_testing\logs\test_run_20261112_124930_m63b1ba_regression).
  Native behaviour was proven separately in B1b-p (recorded above).

M6.3 B2 (main.py integration, 2026-11-12): implementation reported; Umer then approved Phase C (no separate B2
acceptance statement).
- Backup before editing: _testing\backups\m63_b2_20261112_143537 (main.py
  E86F3463A97664590E2B2AC5D07BC7CFF2C408D8F3D49759240F96B7D5696E2B, hash verified). main.py ->
  80B2DACFCC36C43ADCE574C1A12623A10D3ED092BB1208854BD4A670B168EA4A (1,085 -> 1,258 lines, additions only plus the
  approved gate branch); new test_main_file_move.py 7EE9B794774288E1B4CD7891EDEF22E7F9209821F08F5184EA0CE159B97D0A33
  (116 checks). 69 -> 70 project files; no other file changed.
- Design (consolidated proposal revision 2): typed commands rename <folder>\<path> to <new name> and move <folder>\<path>
  to <folder>[\<sub>], quoted form for names containing "to"; no "to" -> help, several "to" or malformed quotes ->
  ambiguous. FAIL-CLOSED routing: typed text whose lead word (after at most one fixed polite phrase) is move or rename
  is handled locally and never given to Gemini (accepted false positive: "move the meeting to Friday" gets local
  help). check_move runs ONCE at question time and the same plan.identity / plan.dirs objects go unchanged to move().
  Both folder grants checked before the question and again in run(). Exactly ONE SENSITIVE confirmation: typed yes,
  or /mic at the question with LOCAL Vosk (confirm_permission unchanged). Results: success / R_LINK_ADDED -> SUCCESS;
  R_VERIFY / R_REDIRECTED -> OUTCOME_UNKNOWN (falsy marker; with a PENDING record it stays unresolved and is reported
  at the next start; without one it is logged FAILED); every other reason -> FAILED; refusals before the question ->
  DENIED. Audit holds only rename_file:<folder> / move_file:<folder> and fixed texts; names and paths on screen only.
- Verification: test_main_file_move first run 113/2 (Claude's test compared spoken text without SAMMI's pronunciation
  fix; test corrected), final 116/0. Mutation run 1 (_testing\logs\mutation_20261112_144241_m63b2): 16 caught, 2
  SURVIVED because of weak tests (destination grant, polite-phrase list), plus the no-change control run, which passed
  as designed; tests strengthened. Mutation run 2 (_testing\logs\mutation_20261112_144348_m63b2_run2, script
  3E184D608F8C62131F8E2D8CE7FBD630B260D75C4C9FF780E14DBDA1C4C37D9F): 18/18 caught, no-change control passed.
  Regression 28 suites 3,183 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED (_testing\logs\test_run_20261112_144418_m63b2_regression);
  all existing counts unchanged.

M6.3 Phase C (full regression + fresh backup, 2026-11-12): reported; Umer reviewed it and then approved D2 (no
separate acceptance statement).
- Backup C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261112_144849: 86 files (70 top-level + 16 in __pycache__),
  0 hash mismatches; manifest SAMMI_backup_20261112_144849_SHA256.txt beside it
  (9265E5EDBC5A8826CA5EC08306D40C659B20B02165C54B10F113AD5B6458EA0A).
- Regression 28 suites 3,183 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED, runner self-test 74/74
  (_testing\logs\test_run_20261112_144901_m63_phaseC). Afterwards project and backup each 86/86 files, 0 differences.

M6.3 D2 (real main.py live check, 2026-11-12): Umer accepted D2. Both runs stay recorded exactly as they happened.
- Scope: the real main.py (80B2DACF...68EA4A) with the real Windows native layer of file_move.py (1A71F791...677D2),
  only in C:\Users\Umer\SAMMI_M6_test\m63_d2. TYPED confirmation only: no voice confirmation, no spoken /mic command
  (mic and Vosk stand-ins called 0 times); fake brain only, no real Gemini call. 26 commands: 2 folder authorizations;
  typed-yes rename, move, case-only rename and quoted rename; one NO; one cancel; 9 refusals before the question
  (destination not authorized, existing name, existing destination file, hard link, extension change, folder as file,
  missing file, same folder, unknown folder name); 4 malformed commands; fail-closed routing (2 local, 1 to the brain
  stand-in); one folder revocation (/folders remove, REVOKE audited); a move refused after the revocation. After every
  command the whole fixture tree was compared with that command's allowed effect (stop rule).
- Run 1: 18 PASS / 1 FAIL / 0 SKIP / 0 BLOCKED (recorded result, not relabelled). All file operations, refusals,
  audit sequence, spoken texts and boundaries were as expected; native handles 35 opened / 35 closed. The FAIL was
  Claude's privacy check 14: it matched the word "keep" inside SAMMI's fixed audit text "Renaming must keep the same
  file extension."; all 26 audit error values were exact fixed texts and no name appeared in the log. Evidence in
  m63_d2 (script 6B1C86B805A9B00F24965CF8A25EC673433D4FE3D2F0FEEE4FB3D0BAD4F332CE, output
  273D60B5DFB4EC1EB3C59D28AB4392968FCB1FFFF2069E53953B5525637A1F1F, result
  BE2DDCA23D5906B8C5BB3134CB7F33E4B87C73DAB9B4F4A8DF5F9D13AF10EA55, action log
  8FCAF0DEDB5032AF1B3B347215FF1B9270025E77C8BD548F58DE28DFAD8965EB, hash list m63_d2_hashes.txt
  21E204ECFD733F8D224309C66100A9623780DF19FFF86824E702E9B732A5DF9A).
- Run 2 (one rerun approved by Umer): 19 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED in the fresh folder m63_d2\run2. Script
  90995C1BCC939120B8ECBE1C77BC1A7C3EADB7A2941A64FEBCF12722549B1BA8 differs from Run 1 only in the folder, a write
  boundary limited to run2, and check 14 (audit 'error' values must EXACTLY equal one of SAMMI's fixed sentences or be
  empty; every other field searched for names, paths and command text). Exactly the expected names changed with the
  same file ids; refusal/NO/cancel/malformed/routing commands changed nothing; area3 and outside unchanged; no
  unresolved PENDING; native handles 39 opened / 39 closed; guard blocked nothing. Evidence: output
  60A5E5CF965F27F4C313FE6A518BCA92C00EBE8A9D9062740A8C5F962BAD5296, result
  F9804DC6CB8FA82C365EDA585FE2879715DD4FD0489F5890281D33E629CD1EE0, run evidence
  A165258BCF1F9007F35DF2F031CCD29CD233A3226160D536AB80BC7639772E35, action log
  B39A1EF9B6FC0B1F029BE9ABD28D443A5D7545C87F2DE446331AC68C26DFD890, hash list m63_d2_run2_hashes.txt
  4C1AF666FBF96832605EECF3ADA803D08017F646D4A19686588B69F85762F614. Run 1's tree (21 files) was verified unchanged
  before and after Run 2; project 70 files unchanged.
- Not tested in D2: voice confirmation and spoken /mic commands (excluded; offline only); protected-place refusals
  (would need SAMMI's real folders; covered live in D1 and offline); R_VERIFY / R_REDIRECTED (covered offline and in
  B1b-p); real Gemini.
- D2 fixtures from both runs REMAIN IN PLACE in SAMMI_M6_test\m63_d2 and \run2; cleanup is NOT authorized.

M6.3 open points (as of 2026-11-12):
- Spoken /mic file commands: privacy NOT MET. The audio is sent to Gemini to be transcribed before SAMMI can refuse
  the command; SAMMI never acts on it. Typed move/rename commands never reach Gemini; /mic as the answer to the
  confirmation question uses local Vosk only. Fully local /mic is a separate future milestone.
- Correction of the 0xC0000280 status name in file_create.py and test_file_create.py (accepted M6.2 files): NOT
  APPROVED and separate from M6.3; those files still use the old label (value and behaviour correct).
- D2 fixtures remain in place; cleanup not authorized.
- M6.3 as a whole has NOT been accepted yet.

M6.3 records added in Phase E2 (2026-11-12, add-only). A0 and Phase A happened before every other M6.3 record above
and were not written down at the time; they are added here from their saved evidence. Nothing above is changed.

M6.3 A0 (guarded Windows measurements before Phase A, 2026-11-12): approved by Umer as a measurement step (dedicated
guarded %TEMP% folder only, no admin, no real user files, no overwrite, evidence kept); results reported, after which
Umer approved Phase A (no separate acceptance statement recorded). Evidence: %TEMP%\sammi_m63a0_20261112_022237\evidence
(fixtures removed). No SAMMI code was used or changed.
- Runs 1 and 2 (scripts 0560A9F3A708D9FCDD87E2D0D9E401BC5B9087A376CE1289C5F2CAC627B9B35A and
  22553B2901A5B4074CA1297A83742F8AB88C880BD0BD7B0111CAEA870B508351): 13 PASS / 0 FAIL / 5 MEASURED / 0 BLOCKED each,
  both stopped by Claude's own guard, which blocked the E8 helper process (subprocess.Popen); kept in run1 and run2.
- Run 3 (script FFD1E0859C99B1D68CA2B7E846359AB660D066632835553FCB245160C489BD22, output
  3411568D77EB987B3B44FFE29ADBDC77C71BB8FDA94CC181AFA82FEF7F5A266E, results
  6CD983B3C37DF50F523FB6D2DD9FC2F55818ECDB443CB861779AACAE98900B47): 16 PASS / 0 FAIL / 6 MEASURED (behaviour recorded,
  no pass/fail claim) / 0 BLOCKED; guard blocked 0; fixtures removed. Measured facts:
  - rename and move through NtSetInformationFile(FileRenameInformation) relative to folder handles work (E1);
  - M6.2's share-READ-only folder lock blocks SAMMI's own rename (sharing violation); a share READ|WRITE lock without
    DELETE allows it while renaming/deleting the locked folders stays refused (winerror 32) and renaming an ancestor
    stays refused (winerror 5) (E2, measured);
  - an EMPTY locked destination CAN be turned into a junction in place; the handle rename then fails (0xC0000280) and
    nothing moves; a NON-empty folder cannot be converted (winerror 145) (E3);
  - folders swapped for junctions before locking are revealed through the handle (reparse attribute or real location);
    path-based os.rename followed the swap and moved files outside (E4/E5 naive comparisons, measured); attacks while
    both locks and the file handle are held were refused (E4c); an ancestor rename while locked was refused (E5b);
  - the hard-link count is visible through a handle (scandir showed 0); a NEW hard link can be added while SAMMI holds
    the file (measured); renaming one name of a linked file changes only that name (E6);
  - case-only rename keeps the same file id; a case-only name of a DIFFERENT file collides (E7);
  - a file held open by another process (Word-like and Notepad-like sharing) blocks SAMMI's open with a sharing
    violation (E8); an existing destination name is never overwritten (E9); a folder given as the file is refused
    (E10).
- The status label "STATUS_REPARSE_POINT_ENCOUNTERED" printed for 0xC0000280 was wrong (correct name
  STATUS_REPARSE_POINT_NOT_RESOLVED, see the B1b-m record); the value was correct.

M6.3 Phase A (isolated file_move.py core, 2026-11-12): implementation reported, after which Umer approved D1 (no
separate acceptance statement recorded). The Phase A files were later replaced by B1b-a (recorded above).
- New files: file_move.py B04BB156B02385FF692DFF53E1CEF5396E8B05643E8FB1EAA1E808963A7F4121 (485 lines) and
  test_file_move.py DB215397CBE67540CD3AD8979270BD9870D5662A6EC4529CCB32004282AEA514 (587 lines); main.py,
  file_create.py and file_manager.py unchanged (copies kept in _testing\backups\m63_b1b_a_20261112_123824).
- Offline tests: test_file_move first 111/1, then 112/0, final 114/0 (_testing\logs\test_run_20261112_023428_m63a_debug1,
  _debug2, _023624_m63a_debug3).
- Mutation checks (_testing\logs\mutation_20261112_023516_m63a, script
  15E7FEF5C26FD9FEE630398A3673A77B3D3873A1D0FD503FA5A6BB7083641ED5): 20 mutations. First round against the 112-check
  test: 18 caught, 2 SURVIVED (protected source file, protected destination file). Tests for a protected FILE in an
  unprotected folder were added; both survivors were re-run against the 114-check test and caught. Result: 20/20
  caught.
- Real-native proof: 26 PASS / 0 FAIL, guard blocked 0, fixtures removed (%TEMP%\sammi_m63a_proof_20261112_023639,
  script 1013DD3D99E233AC170269038757541538B15C6DDF9A29BA8D5C288657862FE4, tested file_move.py B04BB156...4121).
- Regression: 27 suites 2,983 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED, runner self-test 74/74
  (_testing\logs\test_run_20261112_023814_m63a); the 3 skips are symbolic-link tests in test_file_manager,
  test_screen_capture and test_installed_apps (symlinks cannot be created on this account).

M6.3 acceptance (added 2026-11-12): Umer accepted M6.3 (rename / move files) on 2026-11-12 WITH DOCUMENTED EXCEPTIONS
-- not as complete without exceptions. Phase results stay as recorded above, including D1 30 PASS / 1 FAIL, D2 Run 1
18 PASS / 1 FAIL and D2 Run 2 19 PASS / 0 FAIL.
Documented exceptions and limitations that remain:
- Spoken /mic file commands: privacy NOT MET. The audio is sent to Gemini to be transcribed before SAMMI can refuse
  the command; SAMMI never acts on it. Typed move/rename commands never reach Gemini; /mic as the answer to the
  confirmation question uses local Vosk only. Fully local /mic is a separate future milestone.
- An EMPTY destination folder can be turned into a junction while SAMMI holds it: not prevented; detected and refused,
  nothing moved.
- A source folder that becomes empty after its last file was moved out can be turned into a junction afterwards;
  later operations refuse it.
- Testing scope: NTFS on drive C: only; no ReFS compatibility claimed.
- A hard link added by another program during a rename cannot be prevented; it is reported (R_LINK_ADDED).
- Fail-closed routing false positives: typed text starting with move/rename (e.g. "move the meeting to Friday") gets
  SAMMI's local help instead of Gemini.
Untested scenarios (as recorded): voice confirmation with the real Vosk and spoken /mic commands in M6.3 live checks
(offline only); R_VERIFY / R_REDIRECTED on the real system (offline and B1b-p only); real Gemini; directory symbolic
links (privilege not held); volume mount points; administrator/SYSTEM attackers; attacks on the real folders above
the test folders; an attacker holding a DELETE handle first; other rename paths; drive-letter remapping; ReFS, FAT,
network drives and other volumes; protected-place refusals in D2 (covered live in D1 and offline).
Separate open items (not part of this acceptance): the 0xC0000280 status-name correction in file_create.py and
test_file_create.py is NOT APPROVED; D2 fixtures remain in place and cleanup is not authorized; the M4 open items
(end-to-end checklist, warnings W-1 to W-8) are unchanged.
No later milestone has started; the next step needs Umer's explicit approval.

## Roadmap Milestone 6.4 (SAMMI Trash): isolated test environment, phases S-a, S-b and D0 (2026-11-13)

**Status:** NOT complete. M6.4 itself, SAMMI Trash / Recycle Bin delete, has NOT been implemented. What was completed is only the preparation for testing it safely inside Windows Sandbox:
- S-a: T0 baseline and inventory (done earlier)
- S-b: staging, secret scan, post baseline, S close
- D0: a readiness run inside Windows Sandbox.

S-b and D0 were completed and verified by Claude on 2026-11-13 under Umer's end-to-end authorisation. Umer's formal acceptance of S-b and D0 is not recorded yet. No SAMMI project code was changed.

**Tool set used:** `C:\Users\Umer\Documents\SAMMI\_testing\m64_sandbox\host_tools\review_v7`. Folders review_v4 to review_v6 and the root drafts are kept unchanged.

| File | SHA-256 |
|---|---|
| `hostcheck.py` | `A4A9E9770EAC02C236918EB6799B37F4912106FA9FB4BEEA616E3A93905D4AB1` |
| `secret_scan.py` | `A9A5DEF5369899A5A74C6150F4C1C864D0CE00D9044A19C6609BD15EAFA5A870` |
| `stage.py` | `F61B0DA1C7D3AE217FF3D1CE5FD4044C2EEE43EB63D445293B7EDF0B91F5C3F3` |
| `harness\d0.py` | `3B2B6156FE8795F21506CAED9C9EE790E0BF8BBCFAC5F861DD1D3909B7BE2A69` |
| `harness\start_d0.cmd` | `198DBDD5D76CE9B7850890929CBC0A565064F9E736C8DC272F07F05E170A31C7` |

- `harness\d0.py` is byte-identical to the review_v6 version.
- The full history (security reviews, findings N-01 to N-06, R-01 to R-14, and the run log) is in `review_v7\V7_REMEDIATION_REPORT.md`, sections 10 and 11.

**Offline validation** (logs in `C:\Users\Umer\Documents\SAMMI\_testing\m64_v7_validation`):
- `python -I -S -B test_hostcheck_governing.py`: 114 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED.
- `python -I -S -B test_v7_security.py`: 304 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED.
- **Mutation check (do the tests catch defects?):** 12 deliberate defects were planted in temporary copies of the tools.
  - First run: 3 were missed, because those tests were refused for an unrelated reason and still passed.
  - The tests were corrected to assert the refusal reason, and EP29 was added. No tool code changed.
  - Final run: 12 of 12 caught.
- **`start_d0.cmd` exit-code reporting**, checked on a safe temporary copy: exit codes 1 and 3 and robocopy code 16 are reported correctly; codes 0 and 4, or an unsafe evidence path, write no file.

**S-b staging**
- **Attempt 1:** the staging secret scan returned STOP.
  - The generic Google API key pattern matched in `test_action_log.py` (lines 388 and 443, inside `test_scrubbing`). It is a synthetic test value; Umer's real key was found in no staged file.
  - On Umer's decision the attempt was archived (moved, NOT deleted) to `C:\Users\Umer\Documents\SAMMI\_testing\m64_attempt1_archive`, with its hashes in `ARCHIVED_HASHES.txt`.
- **Attempt 2:** restarted without `test_action_log.py` (Umer's decision). The scanner was not relaxed.

| Record | SHA-256 |
|---|---|
| `V7_S_allowlist_approved.json` | `75485DBEC7593993DDD4DABDDF3FD4F28C30D0F2892930C258E4771F41684B76` |
| `V7_S_manifest_hash.txt` (9,067 staged files) | `736862D0E641B39449B1091C6CEAD4B32BA6D311FBD4AD0344AFB0D8530BD7DC` |
| `V7_S_staging_secret_scan.json` | `0B02F46B9A84B5D4E55B620BFD0F8A940C0ADC3DC937543A7AD3084DF71BA326` |
| `V7_S_post_baseline.json` | `FE49C2A14CEBB7E246CEA59343AB2C94551E1B199D41F8B08BFE1673D5EA8355` |
| `V7_S_close.sha256` (9,115 entries) | `56B9FF12CE0DE77391480D6D73662A00549D36B6B1EB8CFC95F015AE9CC2361C` |

- **Staging scan: clean.** 54 files; 0 value matches, 0 key patterns, 0 secret-named files; all 5 secret sources read and bound to T0.
- **Post baseline: clean.** The S gate passes, and the project, Python, runner and M6 test folders are unchanged since T0.
- **`.wsb` settings:** networking, clipboard, audio input, video input, printers and vGPU are off; staging is mapped read-only and only the evidence folder writable.

**D0 run in Windows Sandbox**
- **Setup:** Umer enabled the Windows Sandbox feature (administrator action and restart). The Windows build is 22621 with update revision 4317, unchanged since T0.
- **Pre:** `V7_D0_pre.json` = `170EB91F48F5DA5C054856A9A9755C78634FA77A80E25F4534AD78B4CA081D16`, clean, accepted with Umer's typed pre challenge.
- **Sandbox run:** Umer started the Sandbox from `m64_d0.wsb` and closed it.
  - The first close took longer: the Sandbox processes were still running at the first check, and nothing was run until they had exited.
  - The process names seen on this laptop were `WindowsSandbox`, `WindowsSandboxClient`, `vmmemSandbox` and `vmwp`. The "windowssandbox" marker matched them. `vmmemCmZygote` keeps running in the background.
- **Post:** `V7_D0_post.json` = `D67CC799342914C2EBA448CCF5EF772291CC24B79732C34C9D38E8D7B33C795D`, clean, with Umer's typed post challenge and a 15-second settle check.
- **Validate:** `V7_D0_evidence_validation.json` = `13E361F5E5AACA1458BF4238B4880404985777958B2A08F5213F7870EA61C4F4`, clean.
- **Evidence scan:** `V7_D0_secret_scan.json` = `AD7DE02ADEB8F7849E3557F419B7D12E15DE0203067ACFB39FBC9E057734C613`, clean (7 files, no findings).
- **Results:** `V7_D0_results_check.json` = `299257A23A0915BCB1FC6431AFC476E3BD51B477A4F7C3BF8988762478480306`, **PASS**, no problems.
- **Close:** `V7_D0_close.sha256` = `1F720AEDCBF27A1978BDF4F89C305B4C595EF308925E1CD2B3A247084ABD245C`, 9,121 entries.
- **What the run showed:** all 23 required steps passed inside the Sandbox:
  - the copied Python runs on its own, every module and DLL loaded locally (99 DLLs), and the local copy matches the manifest (9,067 of 9,067 files)
  - build and update revision equal the host values
  - only the staging share is visible, read-only (create, write and rename were all refused)
  - no routable address, and the TCP and DNS probes failed
  - no audio input, and the only video adapter is the Microsoft Remote Display Adapter
  - SAMMI's `main.py` imports from the local copy
  - the accepted `file_move.py` works on the Sandbox's own disk: identity kept, collisions refused, junctions refused, directory symbolic link refused
  - the Python guard blocked all four probes.
- **Evidence files** in `C:\Users\Umer\Documents\SAMMI\_testing\m64_sandbox\evidence_20261113_222804`:

  | File | SHA-256 |
  |---|---|
  | `DONE.json` | `3CF977C7590A176C811B3C45705AD48085709BFD0305F9108F6E09B897021551` |
  | `d0_results.json` | `59E4604ED267A53E4980663C4F7BEA1FDB1847D976A6B657B786EADE54815702` |
  | `EVIDENCE_MANIFEST.sha256` | `B6A13D71FF30EA770229EF5AEC54C8E8D5E174C537CC1B177D353D61855CF202` |

**Accepted limitations (remaining)**
- **Typed challenge lines** bind a statement to one run but do not prove who typed it. The process-name check is a heuristic.
- **Freshness** of challenges depends on the host clock.
- **Same-user race conditions** in the folder walkers and the self-hash check are outside the threat model.
- **Empty folders** are not listed in the close manifests.
- **`staging\python`** (a byte copy of the installed runtime) is not content-scanned, by documented decision.
- **No automatic recovery** exists after the Sandbox has run, after a partial build, or after a genuine secret finding. These need a manual decision and a new cycle.
- **Inside the Sandbox** the test user is an administrator (`WDAGUtilityAccount`). This is recorded, not a pass condition.
- **Share devices:** the shares report a device different from C:, recorded as information only.
- **The T0 baseline** no longer matches the project now that this file and HANDOFF_NEXT_PHASE.md have been updated. Any later Sandbox phase needs a new baseline.

**Next:** Umer's acceptance of S-b and D0. M6.4 itself (SAMMI Trash / Recycle Bin delete, to be tested inside the Sandbox) has NOT started and needs Umer's explicit approval.

**M6.4 S-b and D0 acceptance (added 2026-11-13).** Umer FORMALLY ACCEPTED M6.4 S-b and D0 as **PASS** on 2026-11-13, based on the final report.
- **Checked on disk before this note was added:**
  - PROGRESS.md and HANDOFF_NEXT_PHASE.md matched the reported hashes.
  - All 13 records, the 7 evidence files, `V7_REMEDIATION_REPORT.md`, the validation logs, the attempt-1 archive, the staging folder and `m64_d0.wsb` are present and match.
  - review to review_v7 are all kept.
- **What remains not done:**
  - M6.4 as a whole is NOT complete. SAMMI Trash (delete) has NOT been designed or implemented.
  - The accepted limitations listed above remain.
  - Earlier open items are unchanged: M4 W-1 to W-8, the M6.2 status-name correction (not approved), the M6.3 D2 fixtures (cleanup not authorised), and spoken /mic file-command privacy (NOT MET).

**Next milestone: M6.4 SAMMI Trash (handoff, 2026-11-13).** It has NOT started. Each phase needs Umer's explicit approval. The full handoff is in HANDOFF_NEXT_PHASE.md, section 17.

## M6.4 SAMMI Trash: implementation and verification (2026-11-13, later)

**Status: implemented and verified offline and on the real laptop; NOT accepted; Sandbox D-phase NOT run.** Done by Claude under Umer's "M6.4 End-to-End Completion Authorization" (2026-11-13), which replaced the "design proposal only" step of the handoff. The line above ("It has NOT started") was true when written and is superseded by this record. The accepted S-b and D0 records above are unchanged, and none of their results was re-run or relabelled.

**What it does.** Typed `trash <folder name>\<path to file>` (or `delete ...`, which does the same) moves ONE file into the folder `SAMMI_Trash` directly inside the SAME authorized folder. It uses the UNCHANGED M6.3 `file_move.move()`: lock chain from the drive root, ReplaceIfExists FALSE, and the question-time `plan.identity` / `plan.dirs` passed unchanged. Nothing is ever deleted permanently, nothing is overwritten, and SAMMI_Trash is never emptied.

**Decisions** (pending items 1 to 6 of the handoff; the most conservative option each time). Full reasoning: `C:\Users\Umer\Documents\SAMMI\_testing\design\m64_trash_design_20261113.md`.
1. Trash means a SAMMI folder, not the Windows Recycle Bin. The shell APIs are path-based (A0 proved that path renames follow a swapped junction) and would need new native code, and Windows can empty the Recycle Bin by itself, which would be a permanent deletion outside SAMMI's control. SAMMI never creates SAMMI_Trash: if it is missing, the command is refused and the existing M6.2 command `create folder SAMMI_Trash in <folder name>` is shown on screen.
2. What can be trashed: exactly what M6.3 may move. That is one regular file with one name, not hidden, system, link, cloud or offline, not in SAMMI's protected places and not open in another program. Any type and size. Never folders, and never files that are already inside SAMMI_Trash.
3. There is no restore command. To restore, use the M6.3 command `move <folder>\SAMMI_Trash\<file> to <folder>\<place>`, which has its own SENSITIVE question. No origin is recorded anywhere (that would store names); the original place is printed on screen only.
4. Retention: SAMMI_Trash is never emptied. There is no "empty trash" command and no permanent deletion; that would need a separate milestone and approval.
5. Confirmation: SENSITIVE every time and never remembered, through the unchanged `confirm_permission`: typed yes, or `/mic` at the question with local Vosk exact "yes" (the M6.2/M6.3 rule). Spoken `/mic` commands are refused.
6. Sandbox: not run (see "Not done" below). Alternative validation: offline tests and mutation checks, plus a real `main.py` live check with the real native layer.

**Files.** Backup taken before any change: `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261113_231312` (86 files, 0 mismatches). Its manifest is `SAMMI_backup_20261113_231312_SHA256.txt` (`FFE53D723085488DFB49A9EEC3FCF07A5145EE112A8203B2D542382DF5D29A03`).

| File | Change | SHA-256 |
|---|---|---|
| `main.py` | +125 lines, 0 removed (trash section and one routing block) | `1CC789A588EC5ACE22E1DF0A9670E627BB22EBD0363E3EA87310E6556A267A19` (was `80B2DACF…68EA4A`) |
| `permissions.py` | +3 lines, 0 removed (`trash_file` SENSITIVE, docstring) | `0D308BB8AF13D4158E6AF50BF91B11E9D920DFA673E3B6FED17F9B3683A3F0F4` (was `2471A526…87D3C0`) |
| `test_main_file_trash.py` | new, 136 checks | `CC4F3A1BED2412FA0F3641F85F3DFBCEDEAEED03748554EEBD8DF89DE29E2895` |
| `file_move.py` | unchanged (checked by a test) | `1A71F791ADFE02AA92B0C4609781E970374D4E57003A37B864291C55357677D2` |

No other project file changed (compared against the backup manifest), and no package was installed.

**Commands and texts**
- Routing is fail-closed, as in M6.3: typed text whose lead word (after at most one fixed polite phrase) is `trash` or `delete` is handled locally and never sent to Gemini. Accepted false positive: "delete the meeting" gets the local help text.
- The action id is `trash_file:<folder name>`. Audit errors are fixed texts only.
- Spoken replies are fixed texts with no names or paths. Names and places are printed on screen only.

**Tests**
- **Pre-change regression** (runner v4 `7754A479…75AA`): 28 suites, all exit 0, the same counts as the M6.3 baseline. Log: `_testing\logs\test_run_20261113_231340_m64trash_prechange`.
- **New suite** `test_main_file_trash.py`:
  - Debug run 1: 133 PASS / 3 FAIL. All three were test defects: a miscounted SUCCESS total, and two static checks that matched words inside docstrings. The static checks were replaced by an AST walk of the real calls; no product code changed.
  - Final: 136 PASS / 0 FAIL.
  - Logs: `test_run_20261113_231956_m64trash_new_debug1`, `test_run_20261113_232020_m64trash_new_debug2`.
- **Mutation checks**: 26 of 26 planted defects caught, and the no-change control passed. Log: `_testing\logs\mutation_20261113_232119_m64trash`, script copy inside it, hash in `script_hash.txt`. The defects covered: SENSITIVE removed or kind swapped, mic refusal removed, lead-word rule, delete verb, grant check bypassed, run() re-check removed or weakened, plan recomputed, wrong destination, already-in-trash check, collision and missing texts, folder auto-created, names in speech or audit, uncertain and redirected and link-added outcomes, gate bypassed, and parser defects.
- **Full regression**: 29 suites, 3,321 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED, runner self-test 74/74. Log: `_testing\logs\test_run_20261113_232524_m64trash_regression`.
  - `test_permissions` went from 424 to 425 and `test_screenshot_permission` from 81 to 82. Both suites loop over every SENSITIVE kind, so they picked up `trash_file` automatically.
  - The 3 skips are the same symbolic-link skips as before.
- **Real-laptop live check** (D2 style): the real `main.py` with the REAL native layer of `file_move.py` and `file_create.py`. Fake brain, mic and Vosk, so no Gemini and no audio. SAMMI's settings, memory, permissions and action log were redirected to the run's evidence folder. An audit-hook guard refused writes outside the run folder and refused subprocesses and network use. A stop rule compared the whole fixture tree after every command.
  - Script folder: `_testing\live_checks\m64_trash_d2`.
  - **Run 1** (`C:\Users\Umer\SAMMI_M6_test\m64_trash_d2`): 13 PASS / 2 FAIL / 0 BLOCKED, recorded as it happened. Both FAILs were harness bugs:
    - Step 8: the script took its own snapshot while it held the file with no sharing, so SAMMI's step never ran.
    - Step 14: the script expected only `trash_file:t`, but the refused unauthorized alias is correctly logged as `trash_file:other`, the same pattern as M6.3.
    - Script `584DF32A…648F72`. Evidence is in `run1_harness_bug\`.
  - **Run 2** (fresh folder `C:\Users\Umer\SAMMI_M6_test\m64_trash_d2_run2`; script `67A6E31E8802A0BA7D5FDFD88D5255775A9D96AB981BA8DDFC9EFFC1505803DE`): **15 PASS / 0 FAIL / 0 BLOCKED**, exit 0, guard blocked 0, real native handles 70 opened / 70 closed. Covered:
    - missing SAMMI_Trash refused, then created with the M6.2 command
    - typed-yes trash keeps the same file id and bytes
    - no and cancel keep the file; `delete` with /mic and local-Vosk yes only moves it
    - name collision refused before the question, and a file appearing during the question is never overwritten
    - refusals: traversal, drive, stream, hard link, junction, already in trash, folder, missing file, unauthorized folder
    - read-only, unicode and .pdf files moved intact
    - a file held open with no sharing gives R_IN_USE
    - SAMMI_Trash swapped for a junction during the question: nothing reached the outside folder
    - restore with the M6.3 move
    - spoken /mic command refused; fail-closed routing works
    - action log has no names or paths and only fixed error texts
  - Run 2 evidence: `m64_trash_d2_result.json` `911E75FB0362DF3348AB2503123205B83812A955B5B99DF5E90EAF7A494A8EF5`, `sammi_action_log.json` `E68CFBF12076A7EECD5F554FD3DA9AF7284D1C83002FDA97A50E5FA2B16D80A2`, `transcript.txt` `B21409423AE9BF8C13C1B0E575EC576C78DC1E5DE05BD8A4A06693DAEBFC5B45`.
  - Integrity: the project had 0 differences before and after (`project_before.txt` = `project_after.txt` = `8D21378A…65A1`). The pre-existing `SAMMI_M6_test` fixtures had 0 differences (106 files, `455A31F9…D6`). Both run folders remain in place.

**Security review (self-review as an independent reviewer)**
- **Prevented:**
  - an unauthorized folder: the grant is checked before the question and again in run(), and the path must be equal
  - traversal, drive, stream and `/` in the path
  - overwriting
  - permanent deletion: there is no delete call in the trash code (AST-checked test), and file_move's native allow-list is unchanged
  - reuse of a confirmation
  - Gemini receiving file data
  - names or paths in the log
- **Detected and refused:** a changed or replaced file or folder after the question (R_CHANGED); a junction swapped in for SAMMI_Trash.
- **Not prevented (inherited M6.3 exceptions):** an empty held destination converted into a junction is detected and refused, not prevented; a hard link added during the rename is reported, not prevented.
- No new defect was found.

**Residual risks and limitations**
- Same-user races on folders SAMMI does not hold.
- NTFS on drive C: only. Not tested: ReFS, FAT, network drives, symbolic links, administrator/SYSTEM attackers, and a real ACL "access denied" (covered offline only, as R_FAILED).
- Trashed files stay visible to `find`.
- A name collision inside SAMMI_Trash must be resolved by Umer (rename first).
- Spoken /mic file-command privacy is NOT MET (unchanged).
- The confirmation question is printed, not spoken, as in M6.3.

**Not done / open**
- **The Windows Sandbox D-phase for Trash was NOT run.** It needs Umer personally: the staging approval text, the typed pre and post challenge lines, and starting and closing the Sandbox window. It also needs a reviewed new record namespace or a fresh workspace in the review_v7 tools, and a fresh T0 baseline taken AFTER this documentation update (any T0 taken earlier would be stale again at once).
- Because `file_move.py` is byte-identical to the version whose native behaviour was proven in B1b-p and inside the Sandbox in D0, the new code is pure Python routing in `main.py`. This is why the live check above was used as the alternative.
- Earlier open items are unchanged: M4 W-1 to W-8, the M6.2 status-name correction (not approved), the M6.3 D2 fixtures (cleanup not authorised), and spoken /mic privacy (NOT MET).

**Acceptance:** M6.4 is NOT accepted. Umer decides whether to accept it with the Sandbox D-phase as a documented exception, or to run the Sandbox cycle first.

## M6.4 SAMMI Trash: Windows Sandbox validation, cycles T1 (STOP) and T2 (PASS) (2026-11-14)

**Status:** the Sandbox D-phase for SAMMI Trash has now been run. Cycle **T1 ended STOP** and is preserved as it happened. Cycle **T2 PASSED** and is sealed. M6.4 is ready for Umer's acceptance; it is **NOT accepted** yet. The "Not done / open" item above was true when written and is superseded by this record. No SAMMI project code changed: `main.py`, `permissions.py`, `test_main_file_trash.py` and `file_move.py` have the same hashes as in the record above.

**Why new cycles were needed.** The v7 cycle is sealed (write-once records) and its T0 was stale. Each new cycle got a fresh workspace, a copy of the v7 tools with mechanical renames only (workspace path, tool folder, record prefix), and a fresh T0.

**Added to the harness for both cycles: step group C6.** It runs SAMMI's real `main.handle_trash` inside the Sandbox, with the real native layer, a real PermissionStore and ActionLog in the Sandbox test folder, and a scripted yes/no answer. The six steps are added to REQUIRED_STEPS in both `hostcheck.py` and `d0.py`:
- C6a: trash moves the file, same file id and bytes, after one SENSITIVE question
- C6b: "no" keeps the file
- C6c: a collision is refused without a question, both files unchanged
- C6d: a SAMMI_Trash junction is refused, nothing reaches the outside folder
- C6e: no names or paths in the log, and (T2) no guard block during C6
- C6f: handle count, a measurement only

The 23 accepted D0 steps are unchanged.

### Cycle T1: STOP (preserved, never resumed)
- **Workspace:** `C:\Users\Umer\Documents\SAMMI\_testing\m64_t1`. Validation logs: `_testing\m64_t1_validation`.
- **Before the run:** tool tests 114/0 and 326/0, mutation run 2 17/17 caught (run 1 16/17, a test crashed instead of failing; the test was fixed), C6 host dry run 6/6, but **with the guard NOT armed**.
- **T0** `07EAC733D83963E2773FC150E0542DE7547809C599E55F2D068B5D44C4E8D627`, inventory `010D86E620D2578CA25C2F8D1EBEB9EDC8C2B878499494A9DC20FEDF625C69E9`, approval `E2A532531499F895781C2C1D29631647A1EB46F2AF5CF44CCE75B2F29CABCBA4` (Umer's text; `test_action_log.py` dropped as in v7).
- **S phase clean:** manifest record `543313208663C525A943BC5C6E045E8895B5AC789309552EAEE9DF27BD148BD3` (9,068 files), staging scan clean (55 files) `35505F67B0E0575846C5FAAFF0FBE2BDA7C8D15E13B12DE3A8C8E37A985611AD`, post `39A6521D95CDF3C745571F78D0E4D40D70517B883C0F248515941D59E252EEBA`, S close `51E285AB323EE7ADA8CDC5CB064DD470E53F98F1B61453948FAD1B36B2E7426F`.
- **D phase:**
  - pre `4A74721B85B36D303729E14CDA575C613A66226201E8457EC7839B03487D1707`
  - the Sandbox ran at 21:41:50 UTC; Umer later typed the post challenge
  - post `48A94B78A6964C3AC302FA35E8389DA98BE9F3BA17CAD73AADC73DC1D663D3C6`
  - validate `B0F1E8C9CE9E6CA3B61493CE823C04CF073B0AFF7C0310BAA95829F904095BD6`
  - evidence scan clean (8 files) `EF5BE11F083511ABBA79D9538AA1CC026D074BD4E0EA138837A84DEFF0404252`
  - results **STOP** `066293042B7276B73514839C90A13302F382291AF5C1B986448F2F8C293C76BB`
  - close refused (seals only PASSED; nothing written)
- **Failure:** steps P1 to C4d passed; stopped at C6a with grants_ok [false, false], 0 questions, nothing moved. 3 guard blocks ("open", write outside allowed roots).
- **Root cause (harness defect, not a SAMMI defect):** SAMMI's atomic save writes through `os.fdopen(fd)` after `tempfile.mkstemp`. The harness guard accepted only string paths, so it refused the integer fd. This was reproduced with the guard itself outside the cycle.
- **Impact:** SAMMI failed safe (no grant, nothing moved, a fixed refusal text).
- **Disposition:** recovery after a Sandbox run is a manual decision. Umer instructed in chat to preserve T1 exactly and prepare a T2 recovery cycle. Recorded in `_testing\m64_t1_validation\T1_STOP_RECORD.md` (12 records and 8 evidence files listed with full hashes; evidence manifest `B004620E007A1ADDB7CAD0EB36A3EB9E3425D804295C91997861830138B24DCF`).

### Cycle T2: PASS (sealed)
- **Workspace:** `C:\Users\Umer\Documents\SAMMI\_testing\m64_t2`. Validation logs: `_testing\m64_t2_validation`.
- **Tools** `host_tools\review_t2`: built by `make_t2.py` (v7 + T2 renames + the reviewed T1 additions replayed line for line), then two changes.
  1. **Guard fix.** A write through an already-open numeric fd is allowed ONLY if `GetFinalPathNameByHandleW` of that fd's OS handle gives a local `C:\` path under ALLOWED_WRITE_ROOTS. An invalid, stale, console, UNC, non-local or outside fd is refused (fail closed). String-path rules are unchanged; rename and replace still need both string paths inside.
  2. **C6 diagnostics.** C6a records the grant messages and the guard blocks during C6; C6e fails on any guard block during C6.

| T2 tool | SHA-256 |
|---|---|
| `hostcheck.py` | `85EAB60882190FC4FAC8A995798ACE2ECEB658EBABEE5DB90408AF61C9248A28` |
| `secret_scan.py` | `B74924E4CAE379609DB68A79E9A673054E757EAD799092DE57E80E821AFECBC3` |
| `stage.py` | `C892565E4865DEBEEE4DDEFBE30DF9489B80FEE960957DEEEBB144B23E943E0B` |
| `harness\d0.py` | `36005AB64D2C5864715C5C46937069DEFD4A28A85549D4B65068126B0D64094F` |
| `harness\start_d0.cmd` | `788BD110845A44F4970D55C0BDEAE16F8DFD48E76D85D5B3508F1CA0A9A970B2` |
| `test_t2_security.py` | `CB074FD438650C32F6B91623BE069C4E8246053DBADEBF2CFE1ECDD5F18A37CD` |
| `test_hostcheck_governing.py` | `E63E79561F6E4FAB461723A27FC6DABD08C85975AC05EF6BA648F966867B6A65` |

- **Tool tests** (`python -I -S -B`, run in review_t2):
  - `test_hostcheck_governing.py`: 114 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED.
  - `test_t2_security.py`: 347 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED. That is 304 v7 tests, plus T2-01 to T2-11, plus FD01 to FD20.
  - The FD tests cover: an inside fd allowed; outside, stale, unopened, negative, bool and console fds blocked; a junction-redirected fd blocked; truncate by fd; rename never accepting an fd; UNC and non-prefixed real paths refused. FD16 judges SAMMI's real PermissionStore save AT EVENT TIME: all 3 events are allowed inside, and all 3 are blocked outside (FD17).
  - Debug run 1 was 343/1: FD16 v1 replayed the events after the fd was closed. That was a test defect; the log was kept as `run_test_t2_security_debug1_FD16_test_defect.txt`.
- **Mutation** (`mutation_check_t2.py`, copies only): M01 to M22, all detected except **M19 (equivalent)**. Dropping the UNC check is unobservable because the drive-letter check also rejects UNC; it is not counted. M23, which removes both checks, is detected (FD18, FD19). Result: **22 of 22 non-equivalent mutants caught.**
- **Diff review** (`tool_diff_review_t2.txt`): stage, secret_scan, start_d0.cmd and the governing tests are rename-only. hostcheck changes only the step lists. d0.py adds C6, the fd check and diagnostics. The test file is additions only.
- **Armed host dry run** (`armed_dryrun.py`: SAMMI main imported, the harness `_guard` ARMED, then C4 and C6, in the same order as inside the Sandbox):
  - the T1 harness **reproduces the T1 failure** (C6a grants [false, false], 3 blocks)
  - the T2 harness passes all C4/C6 steps with **0 guard blocks** and both grants "Folder authorized."
- **SAMMI regression before T0:** 29 suites, 3,321 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED, runner self-test 74/74. Log: `_testing\logs\test_run_20261114_030415_m64_t2_pre_cycle_regression`. The counts equal the 2026-11-13 run.
- **S-a:** T0 `634F3FFCC3AE2B82BDA7011E118987D375FDBC3E0B22DBAE523611517582AB13`, inventory `F30ED95DE67F823C4B422739FF1DA5A09F9120110552A1B55CF3D615960D8C17` (`s_a_t2.py` `F07AF752E4F828A0460935E5874941FE95BF3553F4FBB41F9D53C34C8B0ADD31`; 53 allow-listed files).
- **S phase (Umer's approval text quotes all five tool hashes):** all clean.

| Record | SHA-256 |
|---|---|
| `T2_S_allowlist_approved.json` | `47A54C1F03AB673A4F87A01B96254E17E9F3B764EB91BCEF5B62613C35CC79EF` |
| `T2_S_manifest_hash.txt` (9,068 files) | `4815B40C63F48F0572B51668322066CA09919CC79C705BCA20A93C48704DD438` |
| `T2_S_staging_secret_scan.json` (clean, 55 files, 0 findings) | `65C873D7547D7D64D59CED9E53E4AAAEB34ED8FB6D5D44D9E0DE94A7DE623F21` |
| `T2_S_post_baseline.json` (clean, no scope changed) | `B32BE1C79E9C314102259EDF2D21AC5AE6E8FE189BC03A32869C0B34EFA7454D` |
| `T2_S_close.sha256` (9,083 entries) | `15CA7FFC573FEC68DD5222DAAA1CA7E9B85C8DCB6910371EF402B3ED23013B6F` |

- **D phase:**
  - Umer typed the pre challenge (accepted 22:13:11 UTC).
  - Umer started `m64_d0.wsb` and closed the Sandbox himself, and typed the post challenge.
  - The evidence was written 22:14:50–51 UTC. No Sandbox process remained before the post challenge was issued.

| Record | Result | SHA-256 |
|---|---|---|
| `T2_D0_pre.json` | clean | `5D3C5C7FB506DB2C78B4331083C7A8F53B9FED1284821817FCFF8280E3E4E07A` |
| `T2_D0_post.json` | clean | `CA387CEF6A836D0FA529B89F1C7A88E7777F6059DE6A170471D6BFF58F1E9F24` |
| `T2_D0_evidence_validation.json` | clean | `DD20A03B4B5918DCF2EAC8C84F058D90BC024072D3BA835453CB2775A3D68B92` |
| `T2_D0_secret_scan.json` | clean, 7 files, 0 findings | `1929950BC97EECE2EFEA4927D4AAA2A1764C8807DC8E7D031148F6043D1C6790` |
| `T2_D0_results_check.json` | **PASS**, no problems | `C83B2997588FFEC97938F52FED37F479DE29B0CF799ED35D0E04D14D30115F56` |
| `T2_D0_close.sha256` | sealed, 9,089 entries | `A4364AF59111E1A5B66BDA5FAB1B15111978F6B790B42157467233E4CB660B14` |

- **What the run showed (all 29 required steps OK, status complete):**
  - the 23 accepted D0 steps again: Python runs on its own, manifest 9,068/9,068, local modules and DLLs, build 22621 / UBR 4317 equal to the host, network off (TCP and DNS failed, no routable address), read-only share, NTFS Sandbox disk, SAMMI main imported from the local copy, file_move identity kept, collision refused, junction refused, directory symlink refused (measured)
  - **C6a**: grants "Folder authorized." x2, one question, same file id and bytes, the done text
  - **C6b**: kept after "no"
  - **C6c**: collision refused without a question, both files unchanged
  - **C6d**: junction refused, the outside folder empty
  - **C6e**: 0 names in the log, ids trash_file:tok / trash_file:tj, results PENDING, SUCCESS, DENIED x3, 0 guard blocks during C6
  - **C6f**: handles 295 -> 295
  - C5: all 4 guard probes blocked; these 4 are the only guard blocks of the run
- **Evidence** `_testing\m64_t2\evidence_20261114_030904`:

| File | SHA-256 |
|---|---|
| `d0_results.json` | `C5E05CFC959675123EFCF21FC09D6D989677EBD583C372762906A0B025FA7F3A` |
| `DONE.json` | `796446E115C053072F63ADD2A3D7257B7C996207B230CDF197EECD3A05360058` |
| `EVIDENCE_MANIFEST.sha256` | `1E252D3327A5472A09A10C8DDEF032CAF49904BE39B27F6310C133F5CF53B6A2` |

  The four `raw_*.txt` files are listed in `_testing\m64_t2_validation\T2_EVIDENCE_HASHES.txt`. All record hashes are in `T2_RECORD_HASHES.txt`.
- **Cosmetic evidence quirk:** C6a's details field "sensitive" shows `[]` because the harness cleared that list after the step. The pass condition (`asked == [True]`) was evaluated at step time and passed, which "questions": 1 confirms. Recorded, not relabelled.

**Integrity after T2 (checked 2026-11-14):**
- The v7 cycle (13 records) and the T1 cycle (12 records, 8 evidence files) are unchanged.
- The project has 87 files; the code hashes are as above.
- Backup `SAMMI_backup_20261113_231312`: 86 of 86 files match its manifest `FFE53D723085488DFB49A9EEC3FCF07A5145EE112A8203B2D542382DF5D29A03`.
- The T0/S scopes were unchanged through the T2 close.

**Remaining limitations (accepted or carried):**
- Inherited from M6.3: an empty held destination converted to a junction is detected and refused, not prevented; a hard link added during a rename is reported, not prevented; NTFS drive C: only; symbolic links, administrator attackers, ReFS/FAT/network not tested.
- Sandbox: a typed challenge is not proof of identity; the process check is a heuristic; the Sandbox user is an administrator; staging\python is not content-scanned; empty folders are not in the close manifests.
- The harness guard is a best-effort Python audit hook; native calls bypass it.
- T1's guard gap shows that host dry runs must arm the guard; T2 adopted that.
- Trashed files stay visible to `find` (deliberate, for restoring). Collisions inside SAMMI_Trash need a manual rename. There is no restore command and no "empty trash" command (deliberate).
- Separate open items, not part of M6.4: spoken /mic file-command privacy NOT MET (pre-existing M6.3 exception); M4 W-1 to W-8; the M6.2 status-name correction (not approved); the M6.3 D2 fixtures (cleanup not authorised); the dry-run folders `m64_trash_d2`, `m64_trash_d2_run2`, `m64_t1_c6_dryrun`, `m64_t2_armed_t1harness` and `m64_t2_armed_t2harness` remain in `SAMMI_M6_test` (no cleanup done).

**M6.4 status: ready for Umer's formal acceptance. NOT accepted.** M7 has not started. After acceptance, the planned M6 performance and speed audit comes first, and it waits for Umer's review before M7.

**M6.4 acceptance (added 2026-11-14).** Umer FORMALLY ACCEPTED M6.4 (SAMMI Trash, including the T2 Sandbox validation) in chat on 2026-11-14 ("I accept M6.4"). Cycle T1 stays recorded as STOP; T2 is the governing PASS. The limitations and open items listed above remain. M6 (File Management) M6.1 to M6.4 are now all accepted (M6.3 with documented exceptions). Next: the M6 performance and speed audit; M7 has NOT started and needs Umer's explicit approval.

## Full system audit (2026-11-14, after M6.4 acceptance; audit only, no code changes)
Report: `C:\Users\Umer\Documents\SAMMI\_testing\full_system_audit\reports\SAMMI_FULL_SYSTEM_AUDIT_REPORT.md` (hashes in `AUDIT_EVIDENCE_SHA256.txt` beside it).
- **Regression:** 29 offline suites 3,321 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED (log `_testing\logs\test_run_20261114_033049_full_system_audit`); T2 Sandbox tool suites 114/0 and 347/0. The live scripts test_personality / test_mic / test_voice are BLOCKED offline by design (they need Gemini, the network or the microphone).
- **End-to-end** real main() across 6 sessions: 36 checks PASS. The first run was 35/1 because one audit check was too broad (it matched `open_app:notepad`); a precise re-check passed; both are recorded.
- **Permission matrix:** 74 rows from permissions.decide(); all security properties hold.
- **Real laptop:** Notepad opened in 361 ms; "close notepad" is refused (D-04); volume read 7.7 ms.
- **Performance:** startup about 2.0 s (google.genai import 1.92 s, 87%); local commands 0.02–20 ms; Trash end-to-end 13.6 ms median; search about 17 µs per file; idle CPU 0.0%, about 108 MB working set; graceful exit 214 ms; TTS first audio 1.6–2.4 s; Gemini 1.6 s / 19.8 s OK and 2 x 504 DEADLINE_EXCEEDED.
- **Defects:** 0 critical, 0 high. MEDIUM: D-01 (Gemini 504 not retried), D-02 (Gemini latency variance). LOW: D-03 (eager google.genai import), D-04 (Notepad close unsupported). INFO: D-05 to D-11.
- **Not tested:** live microphone, playback, website launch, installed-app launch, screenshot capture (privacy, no sound, no browser). These remain manual.
- **Audit incidents (recorded in the report):** test_mic.py ran once in live mode (the microphone opened briefly; the upload was blocked and nothing was saved); one probable Gemini request containing the word "exit" (stdin BOM in the harness); Windows 11 Notepad restored a session tab (`vosk_confirmation.py`, verified unchanged). Gemini calls used by the audit: at most 8.
- **Status:** waiting for Umer's (and ChatGPT's) review. No fixes made. M7 NOT started.

## Remediation and hardening (2026-11-14, after the full audit; M7 NOT started)
Reports (folder `C:\Users\Umer\Documents\SAMMI\_testing\remediation_20261114`): `SAMMI_REMEDIATION_REPORT.md`, `SAMMI_REMEDIATION_TEST_RESULTS.md`, `SAMMI_REMAINING_ISSUES.md`; hashes in `REMEDIATION_SHA256.txt`. The earlier audit, review and proposal documents are unchanged.
- **Backup before changes:** `C:\Users\Umer\Documents\SAMMI\SAMMI_backup_20261114_220247` (88 files, 0 mismatches; manifest `1324D9E3B3C8DBA5CBB3BA875927DE6ACDA40ECABDDE7FA4D97FF120E5FED8EA`).
- **Privacy (D-07):**
  - Chat requests no longer carry `about_umer.txt` (no longer read), all notes, or the whole session.
  - New `privacy_context.py` and three settings, all defaulting to the most private choice: `privacy_profile` off (on = a short approved `profile_summary.txt`), `privacy_memory` off (relevant = at most 3 locally selected matching notes), `history_turns` 6 (0–20; Gemini is told when older messages were left out).
  - New local `/privacy` command (status, profile/memory/history, preview with numbers only, last). Enabling needs a typed YES; it is refused from spoken /mic.
- **/forget:** speaks a fixed text (P-1). Memory error replies no longer include OS paths.
- **Gemini retry:**
  - One retry only for 429/503/connection errors that fail fast (budget 15 s). 504 and client timeouts are never resent.
  - Worst case is about 45 s (was about 105 s and 3 requests). A failed attempt never changes the history.
  - `SAMMI_GEMINI_TIMEOUT` (10–60 s). A "still thinking" notice after 6 s.
  - Streaming was investigated and not implemented (reason documented).
- **Startup:** google-genai is loaded on the first chat. `import main` median 2,458 → 375 ms; process start → prompt 2.0 → 0.40 s; idle memory 108.5 → 28.1 MB.
- **Audio safety:**
  - `mic.record_pcm` refuses unless the interactive app enabled live audio and stdin is a console.
  - `test_mic` / `test_voice` (`--live-audio`) and `test_personality` (`--live`) are opt-in.
  - Runner v5 (`_testing\runner\offline_runner_v5.py` `AFA5BAB0B49BDE3DFF6B12BB435358E898D6EA0C9E4B14517DA6C2B963CB4D22`) refuses audio-library imports; self-test 79/79. Runner v4 is unchanged.
- **Input:** BOM / zero-width characters stripped (D-05). `.gitignore` extended (D-10).
- **Tests:**
  - Final regression 34 suites, **3,457 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED** (log `_testing\logs\test_run_20261114_222356_remediation_final_regression`). The change from the 3,321 baseline is explained in the test-results report.
  - Mutation 30/30 caught (after 2 tests were strengthened).
  - E2E v2: 40/40, proven by 3 planted defects.
- **Files changed:** privacy_context.py (new), brain.py, main.py, memory.py, mic.py, personality.py, settings.py, .gitignore; new tests test_privacy_context.py (45), test_brain_retry.py (39), test_audio_safety.py (19), test_main_privacy.py (30); updated test_brain_thinking.py, test_memory.py, test_main_settings.py, test_mic.py, test_voice.py, test_personality.py. file_move.py and the permission / file-safety modules are unchanged.
- **Not verified live:** real Gemini chat after the change (one manual message recommended, then /privacy last); live microphone and playback. Spoken /mic privacy (D-11) remains NOT MET.
- **Status:** ready for Umer's (and ChatGPT's) review; NOT accepted. M7 NOT started.

## Remediation final review: gap closure and evidence consolidation (2026-11-14; M7 NOT started; NOT accepted)
Reports: `C:\Users\Umer\Documents\SAMMI\_testing\final_review_20261114\`:
- `SAMMI_FINAL_REMEDIATION_REPORT.md`, `SAMMI_FINAL_TEST_RESULTS.md`, `SAMMI_FINAL_REMAINING_ISSUES.md`
- `SAMMI_FINAL_CHANGED_FILES.txt`, `SAMMI_FINAL_SHA256.txt`, `SAMMI_M6_4_IMPACT_ASSESSMENT.md`

The earlier remediation documents are unchanged; the final report lists its corrections to them.
- **Backup before changes:** `SAMMI_backup_20261114_224011` (93 files, 0 mismatches; manifest `1318EDE16708359135A75E914E08E1667699010D907B6A298DBE476BCD454EB4`).
- **M6.4:** Case A. The Trash call closure in `main.py` is AST-identical to the T2-staged version. The Sandbox C6 steps call `main.handle_trash` directly. The T2 approval stays applicable; no Sandbox re-run.
- **Fixed:**
  - `/privacy` profile/memory changes are audited (PERMISSION GRANT/REVOKE `privacy:profile` / `privacy:memory`; enabling fails closed; `action_log.py` unchanged)
  - the outdated `/remember` privacy warning
  - 4 suites (`test_memory`, `test_tools`, `test_mic`, `test_voice`) now exit non-zero on failure
  - a static check that every test running `main.main()` fakes `mic`
  - a new driver `run_regression_v5_nostdin.ps1` (empty-file stdin)
  - E2E v2.1 (P3 strengthened, new P5)
- **Corrected:**
  - retry timing is nominal (~30/45 s), not a hard bound; at most 3 requests per reply, only the last processable
  - the mutation set was 29 mutants + 1 control, and the old run killed 27, not "30/30"
  - performance re-measured with n=20/10, old vs new in the same session (no estimates)
- **Tests:**
  - regression 34 suites, **3,476 / 0 / 3 / 0** (log `_testing\logs\test_run_20261114_230206_final_review_full_regression_B`)
  - mutation one complete run: **29/29 original + 8/8 new killed**, control PASS
  - E2E v2.1 **41/41** twice; 5/5 planted defects caught
  - Startup 2,318 → 353 ms (median, n=10); the first chat message pays ~2.0 s locally (moved, not removed)
- **Not verified live:** real Gemini chat, microphone and playback; no cold start measured.
- **Status:** waiting for Umer's (and ChatGPT's) review; NOT accepted. M7 NOT started.

## Final pending-work closure (2026-11-15; M7 NOT started; NOT accepted)
Reports: `C:\Users\Umer\Documents\SAMMI\_testing\final_closure_20261115\`:
- `SAMMI_FINAL_CLOSURE_REPORT.md` (summarises the M6.4 impact assessment, the final test results and the remaining issues)
- `SAMMI_FINAL_CLOSURE_TEST_RESULTS.md`, `SAMMI_FINAL_CLOSURE_REMAINING_ISSUES.md`
- `SAMMI_FINAL_CLOSURE_CHANGED_FILES.txt`, `SAMMI_FINAL_CLOSURE_SHA256.txt`

The final-review documents are unchanged.
- **Backup before changes:** `SAMMI_backup_20261115_020827` (93 files, 0 mismatches).
- **Changed:** `/privacy history N` is now audited. A larger window is a PERMISSION GRANT and fails closed; a smaller one is a REVOKE and is never blocked. The id is `privacy:history`; the number is never logged. Files: `main.py`, `test_main_privacy.py` (+9 checks; one earlier "history is not audited" check replaced).
- **Real Gemini check (one request, authorised):** OK.
  - 1 `send_message` call, normal answer.
  - `/privacy last`: no profile, no notes, 0 earlier messages.
  - Only `generativelanguage.googleapis.com` contacted.
- **TTS synthesis check (one, no playback):** a valid MP3 from `speech.platform.bing.com`; the player was blocked; 0 playback calls. **Microphone and speaker playback: NOT tested** (needs Umer present).
- **`/mic`:** behaviour re-verified and documented; the D-11 limitation is unchanged.
- **M6.4:** Case A again. The Trash closure (21 definitions) is AST-identical to the T2-accepted `main.py`; no Sandbox re-run.
- **Tests:**
  - regression 34 suites **3,484 / 0 / 3 / 0** (log `_testing\logs\test_run_20261115_021346_final_closure_full_regression_A`)
  - mutation **29/29 + 8/8 + 3/3** killed, control PASS (one equivalent candidate dropped and recorded)
  - E2E v2.1 **41/41** twice; 5/5 planted defects caught
- **Status:** waiting for Umer's review; NOT accepted. M7 NOT started.

## Final comprehensive security remediation (2026-11-15; M7 NOT started; NOT accepted)
Reports: `C:\Users\Umer\Documents\SAMMI\_testing\final_security_remediation\`:
- `SAMMI_FINAL_SECURITY_REMEDIATION_REPORT.md`, `SAMMI_FINAL_SECURITY_TEST_RESULTS.md`, `SAMMI_FINAL_SECURITY_REMAINING_ISSUES.md`
- `SAMMI_FINAL_SECURITY_CHANGED_FILES.txt`, `SAMMI_FINAL_SECURITY_SHA256.txt`, `SAMMI_FINAL_SECURITY_FINDINGS_REGISTER.md`

- **Backup before changes:** `SAMMI_backup_20261115_194922` (93 files, 0 mismatches; manifest `815A19F2…`).
- **D-11 fixed: local-first `/mic`.**
  - `mic.listen` records and transcribes with the offline Vosk model; the audio never leaves the laptop.
  - It checks the app gate and the model **before** recording.
  - Vosk missing or failing gives a fixed message; there is **no cloud fallback**.
  - `Brain.transcribe` is disabled: it fails closed, with no client and no request.
  - `mic.voice_to_command` turns "slash forget two" into `/forget 2`.
  - Only ordinary chat **text** goes to Gemini.
- **R-23 fixed:** a spoken `/forget …` or `/untrust …` needs a fresh **typed YES**.
  - The question shows a note number only; note text is never spoken.
  - Typed commands are unchanged.
  - A spoken "slash mic" is not sent to Gemini.
  - Spoken file and `/privacy` commands are still refused; the refusal text was updated.
- **Corrected record:** R-19 is not reproducible (chat errors are printed, never spoken).
- **Files changed:**
  - production: `main.py`, `mic.py`, `memory.py` (`select_for_forget` extracted; `forget()` behaviour identical), `brain.py`
  - tests: `test_brain_retry.py`, `test_main_permissions.py`, `test_mic.py`; new `test_mic_local.py` and `test_main_voice_guard.py`
- **M6.4:** Case A. The Trash closure (21 definitions) is AST-identical to T2; `vosk_confirmation.py`, `file_move.py` and the other dependencies are byte-identical; `test_main_file_trash` 136/0.
- **Tests:**
  - regression 36 suites **3,544 / 0 / 3 / 0** (log `_testing\logs\test_run_20261115_200053_final_security_full_regression_A`)
  - mutation **29 + 8 + 3 + 11 killed**, control PASS
  - E2E v2.2 **46/46** twice; 7/7 planted defects caught
  - real local Vosk on synthetic speech **5/5 exact**, 0 network attempts, about 0.6 s per utterance
  - startup unchanged (265 vs 261 ms median, n=10)
- **Still manual:** the live microphone and speaker check (needs Umer).
- **Status:** waiting for Umer's review; NOT accepted. M7 NOT started.

## Manual test results and pre-M7 performance audit (2026-11-16; M7 NOT started)

### Manual checks completed by Umer (USER-REPORTED PASS; not re-run by Claude)
| Check | Result |
|---|---|
| Speaker output | **PASS** |
| Local `/mic` transcription | **PASS** |
| SAMMI's response after transcription | **PASS** |
| Spoken `/forget` typed-confirmation protection | **PASS** |
| Typing `no` cancels the deletion | **PASS** |

- This closes R-9 (live microphone and speaker) as user-reported.
- Remediation status: **READY FOR ACCEPTANCE**. Umer's explicit acceptance has not been received yet, so it is NOT recorded as accepted.
- The M6.4 Sandbox approval stays unchanged.

### Pre-M7 performance audit
Reports: `C:\Users\Umer\Documents\SAMMI\_testing\pre_m7_performance_audit\`:
- `SAMMI_PERFORMANCE_AUDIT_REPORT.md`, `SAMMI_PERFORMANCE_BENCHMARKS.md`, `SAMMI_GEMINI_LATENCY_ANALYSIS.md`
- `SAMMI_PERFORMANCE_CHANGED_FILES.txt`, `SAMMI_PERFORMANCE_SHA256.txt`

- **Backup:** `SAMMI_backup_20261116_020711`. No code was changed.
- **Warm start** (n=10; no cold start, the laptop was not rebooted):
  - ready for input 334.5 ms median
  - idle working set 28.2 MB, idle CPU 0 %, exit 20 ms
  - same as the final-review baseline (353 ms, 28.3 MB)
- **Local commands** (real `main()`, n=10 each): all medians ≤ 11.4 ms. The slowest are the unknown-app Start Menu scan (11.4 ms) and the volume read (10.6 ms).
- **Local `/mic` (Vosk):**
  - 0.59–0.80 s per 2–3 s utterance after recording stops (synthetic speech, 5/5 exact)
  - model load 0.68 s once per session
  - the model adds about 146 MB of working set while loaded
- **Gemini** (6 synthetic requests, SAMMI's real settings `gemini-3.5-flash`, thinking minimal):
  - reply 0.82 s median (0.64–1.07 s), 0 thinking tokens, 1 attempt each
  - SAMMI's own processing 0.5 ms per request
  - the first chat of a session pays 2.19 s to import google-genai, plus 0.11 s for the client
- **TTS (edge-tts):** first audio ready 1.47 s median (chunked); a short full reply takes 1.80 s.
- **Conclusion:** the perceived slowness comes from the first-chat import (about 2.2 s), cloud TTS (about 1.5 s before speech starts) and Gemini's variable latency (earlier samples up to 19.8 s). SAMMI's local processing is not the cause.
- **No verified local defect was found.** Optional optimisations are documented, not implemented: pre-loading google-genai in the background, caching the Vosk recogniser, streaming TTS or Gemini.
- **Status:** waiting for Umer's review. M7 NOT started and stays blocked until Umer's explicit approval.

## Official acceptance decisions and M7 start (2026-11-16)
Umer's explicit decisions, given in chat on 2026-11-16 and recorded as given:

| # | Item | Decision |
|---|---|---|
| 1 | Final security remediation (2026-11-15) | **ACCEPTED** |
| 2 | Pre-M7 performance audit (2026-11-16) | **ACCEPTED** |
| 3 | User-reported manual checks (speaker, local `/mic`, reply, spoken `/forget` typed YES, `no` cancels) | **PASS** |
| 4 | Code changes from the performance audit | **None** |
| 5 | M7 (Messaging) | **AUTHORIZED TO BEGIN** within its documented scope |

- This supersedes the "NOT accepted" / "READY FOR ACCEPTANCE" status lines of the earlier sections; those lines stay as history.
- The M6.4 Sandbox approval and all evidence are unchanged. The optional performance optimisations were not approved and were not implemented.
- **M7 documented scope:**
  - "drafts only; sending needs explicit approval every time"
  - HANDOFF section 8: "Needs a connector/API decision before any code"
- **First M7 step:** the design proposal and connector decision (`_testing\design\m7_messaging_design_20261116.md`). **No M7 code was written.** Implementation waits for Umer's decisions D1 to D6 in that proposal.
- **Before this step:** backup `SAMMI_backup_20261116_021729` (101 files). The source and tests match the accepted security-verified hashes; only `PROGRESS.md` and `HANDOFF_NEXT_PHASE.md` differ (their appended sections).

## M7 decision D1 approved: Option A, local drafts (2026-11-16)
- **Umer's decision (in chat, 2026-11-16):** "I approve Option A — Local Drafts as the M7 connector decision."
- **Option A means:**
  - drafts are stored only on this laptop
  - a SENSITIVE handoff opens the default mail app with a `mailto:` link, after a full preview and a fresh typed YES every time
  - **SAMMI never sends**; Umer presses Send in his mail app
  - no accounts, keys, new dependencies or paid services
- **Still open:** D2 (Gemini help with drafts), D3 (handoff target), D4 (voice rules), D5 (storage and retention), D6 (recipients). The recommendations are in the design proposal.
- **M7 implementation has NOT started.** Umer asked to continue M7 in the next chat. No M7 code was written; the design proposal is unchanged (only an addendum was appended).

## M7 local drafts implemented and verified (2026-11-16; READY FOR UMER'S REVIEW, NOT accepted)
**Authority:** Umer's "M7 Master Execution Directive" (in chat, 2026-11-16) set D2–D6 and authorized Phases A–E.
- D2: no Gemini for draft content.
- D3: `mailto:` handoff only after a read-only handler check; block it if the handler is a privacy problem.
- D4: by voice only `/drafts` and a spoken YES/NO to a pending handoff.
- D5: at most 50 drafts, kept until deleted.
- D6: one recipient.

The full design as built is in `_testing\design\m7_messaging_design_20261116.md` (addendum "D2 to D6 … as implemented"). Evidence is in `_testing\m7_drafts_20261116\`.

**Backup before any change:** `SAMMI_backup_20261116_025707` (103 files, SHA-256 list `SAMMI_backup_20261116_025707_SHA256.txt`, 0 mismatches at creation).

**Baseline (before M7, same chain as the accepted security verification):**
- regression: 36 suites + self-test, all exit 0; 3,623 PASS lines / 0 FAIL / 3 SKIP / 0 BLOCKED
- security mutation: 51 killed + control
- E2E v2.2: 46/46 twice; its 7 mutants all caught

The counting method here is PASS lines in the suites' output, including the runner self-test. It is not the method behind the earlier headline figure of 3,544.

**What was built:**
- `drafts.py` (new; standard library only; no sending, launching or network code):
  - store `sammi_drafts.json`, atomic writes with fsync;
  - a broken file is moved to `sammi_drafts.corrupt-<time>.json`; an unreadable or unmovable file is never overwritten; duplicate ids are treated as broken;
  - ids are stable and never reused; at most 50 drafts;
  - validation (one plain address; subject ≤200, body ≤1,500; no line breaks, control or bidi characters; subject or body required; link ≤2,000; never truncated);
  - an unambiguous parser and a `mailto:` builder (percent-encoded; only subject/body parameters);
  - a read-only `mailto:` handler check (allow-list of desktop email apps).
- `main.py` (additions only, plus one routing block before `/privacy`):
  - any first word containing `/draft` is handled locally, never by Gemini;
  - spoken replies are fixed texts (numbers and counts only);
  - by voice, only `/drafts` is allowed (numbers only, nothing else printed);
  - `/draft delete N`: preview, then a typed `yes` (no `/mic`), audited as `draft_delete:draft`;
  - `/draft open N`: the full draft printed, then the standard SENSITIVE question (typed `yes`, or `/mic` with local Vosk exact `yes`), audited as `mail_handoff:draft`;
  - before opening, SAMMI checks that the content is the same (SHA-256), the answer came within 120 s and the handler is unchanged; the handoff then uses `os.startfile(mailto)`;
  - a browser, an unknown or an unlisted handler is refused before any question;
  - the drafts store opens on the first `/draft` command.
- `permissions.py`: two SENSITIVE kinds added (`mail_handoff`, `draft_delete`), nothing else.
- New tests: `test_drafts.py` (189 checks), `test_main_drafts.py` (105 checks, through the real `main()` loop).

**D3 handler finding (read-only):** the `mailto:` UserChoice is **ChromeHTML** (`chrome.exe --single-argument %1`), and Chrome has no web-mail `mailto` handler registered. Handing off would give the full draft to the browser (command line; history if a web-mail handler is ever added). **The handoff is therefore BLOCKED on this laptop.** SAMMI says so and keeps the draft. Windows settings were not changed. The real launch has never been executed here.

**Results:**
| Check | Result |
|---|---|
| Phase A `test_drafts.py` | 187/0 at first green run (after 3 test-arithmetic fixes); 189/0 final |
| Phase B `test_main_drafts.py` | 37/0; 14 main-loop suites unchanged |
| Phase C `test_main_drafts.py` | 104/0 (after 2 test-input fixes); permission, action-log, screenshot, folder and trash suites pass |
| M6.4 Trash closure | `main.py` closure 21 definitions, 0 changed; `permissions.py`: only `SENSITIVE_KINDS`, add-only (`draft_delete`, `mail_handoff`); `file_move`, `action_log`, `file_manager`, `vosk_confirmation` and the trash tests byte-identical to T2 |
| Phase D (guarded live, real `main()`, real registry; state in a temp folder, voice off, network blocked, launcher recorded) | run 1 **found a defect**; runs 2 and 3: create/list/show/edit, one-recipient refusal, unknown commands kept local, ChromeHTML handoff refused, delete with yes/no/maybe, persistence after restart, draft 51 refused; 0 network attempts, 0 launches, no drafts file in the project, action log ids only |
| Final regression (38 suites + self-test) | all exit 0; 3,921 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED |
| Security mutation set | 51 killed + control |
| M7 mutation set | 24 killed + control (4 kills also crashed after their FAIL assertions) |
| E2E v2.2 | 46/46 twice; its 7 mutants caught |

**Defect found and fixed in Phase D:** piped input began with a UTF-8 byte-order mark decoded as `ï»¿`, so `ï»¿/draft new …` was not recognised as a draft command and went to Gemini. The guard blocked the network; nothing left the laptop. Fix: `is_draft_command` matches a first word that contains `/draft`, and the parser refuses anything else locally. Regression tests were added in both suites, plus the mutant `bom_routing_regression`. Run 1 evidence is kept (`run1_*_BEFORE_FIX`).

**Performance (fair comparison: compiled caches for both, alternating, warm):**
- `import main` 152.9 ms median vs 151.2 ms before M7;
- start→exit 178.9 ms vs 176.1 ms;
- draft create/edit/delete about 1.3 ms; loading 50 drafts about 6–9 ms (39 KB file).
- Records are NamedTuples and `hashlib`/`urllib.parse` load lazily, so startup loads nothing extra.
- An earlier comparison run with `-B` was unfair (only the backup had `.pyc` files) and is superseded.

**Not tested / limitations:**
- the real mail-app launch (no allowed handler on this laptop);
- live `/mic` Vosk confirmation of a handoff (needs Umer);
- Vosk is transcription, not speaker verification;
- drafts are plaintext, not encrypted;
- the handler allow-list is by ProgId;
- a subject cannot contain `|`;
- emoji are allowed, but bidi controls are refused;
- the same mis-decoded-BOM effect could affect other typed commands with piped stdin (pre-existing, outside M7; not changed).

**Protected files:** `brain.py`, `mic.py`, `vosk_confirmation.py`, `file_move.py`, `action_log.py` are unchanged (see `SAMMI_M7_CHANGED_FILES.txt`).

**Status: M7 implementation READY FOR UMER'S REVIEW. NOT accepted.**

## M7 desktop email handler setup and handoff verification (2026-11-16; NOT accepted)
**Authority:** Umer's directive "Desktop Email Handler Setup & Complete Manual Verification" (in chat) and his follow-up asking Claude to finish testing on its own. Evidence: `_testing\m7_drafts_20261116\` (files `handler_*`, `m7_vosk_handoff_*`, `thunderbird_compose_uia_evidence.txt`, `cleanup_*`, `m7_verification_log_HANDLER_*`). **No source code was changed.**

**Environment:** Windows 11 Pro 10.0.22621.
- **Baseline before any change:** the project was identical to the M7 SHA-256 record (106 files). Full chain `HANDLER_BASE`: 39 runs, 3,921 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED; security mutation 51 killed + control; M7 mutation 24 killed + control; E2E 46/46 twice.
- **Thunderbird 160.0** was installed machine-wide with `winget install Mozilla.Thunderbird`:
  - installer from `download-installer.cdn.mozilla.net`, SHA-256 verified by winget;
  - Umer approved the UAC prompt; there is no per-user installer;
  - the executable is signed (Valid) by Mozilla Corporation;
  - it registers the ProgId `Thunderbird.Url.mailto`, which is **already in SAMMI's allow-list**, so no code change was needed.
- **Windows Mail** (`microsoft.windowscommunicationsapps`) is also present but was not registered for `mailto:` and was not used.

**MAILTO handler:**
- before: `ChromeHTML`;
- after: `Thunderbird.Url.mailto`.

How it was changed:
- Umer used Windows Settings himself. Three attempts (the Thunderbird page, "Choose defaults by link type", Thunderbird's own "Set as Default") did NOT persist: the key was last written 13 Sept, checked outside the sandbox. The UCPD service is running.
- After a Windows restart, "Choose defaults by link type" persisted.
- No registry edits were made by Claude.
- http/https/.htm/.html stay ChromeHTML and .pdf stays ChromePDF (unchanged).

**Email account:**
- First handoff (no account): Thunderbird showed its "Add your email address" account setup instead of a compose window. Result: **not passed** at that point.
- Umer then **added his own Gmail account to Thunderbird himself** (IMAP, OAuth2, Google sign-in done by Umer). Claude never saw or handled credentials. This was Umer's decision and overrides the directive's "no personal account" expectation for this test.

**Results (live = real laptop):**
| Test | Kind | Result |
|---|---|---|
| D1 create / D2 show test draft (`sammi-m7-test@example.invalid`, "SAMMI M7 Handoff Verification") | live, real `main()` loop | PASS |
| D3 preview + fresh SENSITIVE question; typed `no` and `maybe` opened nothing | live | PASS |
| D4 typed `yes` → Thunderbird compose with recipient, subject and body | live; Umer confirmed; fields read via UI Automation | PASS |
| Draft 2 `yes` opened only draft 2 | live (launch log) | PASS |
| E1 spoken-style YES → real Vosk heard "yes" → handoff of draft 1; compose fields correct (UI Automation) | real Vosk + real launch, **synthetic SAPI audio instead of the microphone** | PASS |
| E2 NO / silence (empty) / "maybe" → nothing opened | same, synthetic audio | PASS |
| E2 expired: YES after a real 125 s wait → "came too late", nothing opened | same | PASS |
| E2 YES for draft 2 → only draft 2 opened | same | PASS |
| Browser / unknown handler blocked; changed-draft, expiry and handler-recheck binding | automated (`test_main_drafts.py`) + earlier live ChromeHTML refusal | PASS |
| **Live microphone with Umer's own voice** | needs Umer to speak | **PENDING** (not performed) |

Guards in every live run: 0 network attempts from SAMMI; launches counted: exactly one per approved handoff, 2 + 1 + 2 in the three SAMMI launch runs. The first run (2 launches) was before the account existed and showed account setup. A separate earlier `thunderbird -compose` diagnostic was not a SAMMI run.; the action log held ids and outcomes only (no address, subject or body); no drafts file in the project. Real Vosk transcripts: `yes, no, '', maybe, yes, yes`. Action log: SUCCESS, DENIED, CANCELLED, CANCELLED, FAILED (expired), SUCCESS, plus 3 PENDING intents.

**No email was sent:**
- SAMMI has no sending code; Send was never pressed.
- The compose windows were closed with the UI Automation Close command (no save prompt appeared).
- Thunderbird's Outbox ("Unsent Messages") is empty; the synced Gmail folders "All Mail" and "Important" contain 0 matches for "SAMMI M7" (as of their last local sync).

**Cleanup:**
- All test drafts of this task were deleted through SAMMI's own `/draft delete N` + typed `yes` (three temp stores, now 0 drafts each).
- No production `sammi_drafts.json` exists; no real drafts were touched.
- The temp data folders and action logs are kept as evidence.
- Thunderbird and Umer's account remain installed (Umer's choice).

**Final regression (`HANDLER_FINAL`, after all live tests):**
- 39 runs, 3,921 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED;
- security mutation 51 killed + control; M7 mutation 24 killed + control;
- E2E v2.2 46/46 twice; its 7 mutants caught.

Identical to the baseline.

**Integrity:** source and tests are identical to the M7 SHA-256 record. Only `PROGRESS.md`, `HANDOFF_NEXT_PHASE.md` and a compiled cache `__pycache__\drafts.cpython-314.pyc` (from a quick check run without `-B`; not source) differ.

**Status:** all automated and live checks PASS. The live-microphone test with Umer's own voice is PENDING. M7 is ready for Umer's decision and is **NOT accepted**.

## M7 final verification: Umer's live microphone test and cleanup (2026-11-16, documented by Claude)
**Scope:** documentation only. No source, tests, permissions or draft data were changed by Claude in this step. Claude checked the available evidence read-only.

**1. LIVE MICROPHONE TEST: USER-REPORTED PASS.**
- **Umer reports:** he created a temporary test draft, typed `/draft open 1`, then `/mic`, and said "YES" through the real laptop microphone with his own voice. The Thunderbird compose window opened, and he closed it without sending.
- **Evidence found by Claude:** the production action log has two approved handoffs:
  - `mail_handoff:draft`, SENSITIVE: PENDING intent + SUCCESS at 14:58:54/55;
  - again at 15:01:28;
  - no recipient, subject or body in the log, and no unresolved intents.
- **Limits of that evidence:** the log does not record whether an approval was typed or spoken, so the spoken YES itself is **user-reported**, not independently observed or reproduced.
- This test is **separate** from the earlier synthetic-WAV tests. Those used the real Vosk model with computer-generated audio instead of the microphone, 13/13 PASS.
- Vosk is speech-to-text; it is **not** speaker verification.
- No email was sent (Umer's report; SAMMI has no sending code).

**2. TEMPORARY DRAFT CLEANUP: USER-REPORTED PASS, NOT CONFIRMED BY THE FILES (discrepancy, open).**
- **Umer reports:** he deleted the test draft with `/draft delete 1` + the typed confirmation, and `/drafts` then showed zero drafts.
- **What the files show (read-only, checked 2026-11-16 after 15:01):**
  - `SAMMI\sammi_drafts.json` (created 14:58:07 by the live session) still contains **1 draft**: draft 1, recipient domain `example.invalid`, subject "M7 Voice Test", created 14:58; `next_id` 2, so it is the only draft ever created there.
  - The action log contains **no `draft_delete:draft` entry** of any kind (a confirmed, refused or unclear deletion would each have logged one).
  - No other drafts or action-log file under `Documents\SAMMI` changed after 14:00.
- The cause is unknown. Claude did **not** delete or change this production draft (out of scope).
- **To resolve:** Umer deletes draft 1 with `/draft delete 1` + `yes` and checks with `/drafts`, or authorizes Claude to do it.
- It is a synthetic test draft with no personal content; it is not a code defect.

**3. Earlier M7 results (reconciled with the evidence files; unchanged):**
- final regression `HANDLER_FINAL`: 39 runs, 3,921 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED;
- security mutation 51/51 killed + control; M7 mutation 24/24 killed + control;
- E2E v2.2 46/46 twice (its 7 mutants caught);
- Thunderbird handoff PASS (live; Umer + UI Automation read of recipient, subject, body);
- synthetic-WAV + real Vosk confirmation path PASS; negative cases (no, silence, "maybe", expired after a real 125 s wait, wrong draft) did not authorize;
- 0 network attempts in every guarded run; action logs hold ids and outcomes only;
- startup: `import main` 152.9 ms vs 151.2 ms before M7, start→exit 178.9 ms vs 176.1 ms (fair comparison with compiled caches);
- the 3 skips are the same as before M7: one symbolic-link test each in `test_file_manager.py`, `test_installed_apps.py` and `test_screen_capture.py`. This Windows account cannot create symlinks (OSError). They are pre-existing and not related to M7.

**4. Files that differ from the M7 SHA-256 record (generated or data, not source):**
- `PROGRESS.md`, `HANDOFF_NEXT_PHASE.md` (documentation);
- `sammi_drafts.json` (new) and `sammi_action_log.json` (appended), both from Umer's live session;
- `__pycache__\drafts.cpython-314.pyc` (new) and `__pycache__\permissions.cpython-314.pyc` (rewritten 14:56), compiled caches from runs without `-B`.

Every `.py` file is identical to the record.

**Status: M7 — READY FOR UMER'S FINAL ACCEPTANCE** (not accepted). One open cleanup item: the test draft is still in `sammi_drafts.json`. **M8 — NOT STARTED, NOT AUTHORIZED.**

**Cleanup resolved (2026-11-16 19:14, Umer authorized in chat: "Yes, delete draft 1"):**
- Claude ran the real SAMMI `main()` loop on the production files (voice off, network blocked, launching disabled): `/drafts` (1 draft), `/draft delete 1`, preview, typed `yes` → "Draft 1 deleted.", then `/drafts` → "You have no saved drafts."
- `sammi_drafts.json` now holds 0 drafts (`next_id` 2). The action log gained `draft_delete:draft` SENSITIVE PENDING + SUCCESS, with no content. 0 network attempts.
- An evidence copy of the file before deletion is `_testing\m7_drafts_20261116\production_sammi_drafts_BEFORE_cleanup.json` (SHA-256 C65D3C5A…A65D). The script is `delete_production_test_draft.py`; its output is `delete_production_test_draft_output.txt`.
- All `.py` files are still identical to the M7 record.
- **The cleanup discrepancy is closed. Status: M7 — READY FOR UMER'S FINAL ACCEPTANCE (not accepted). M8 — NOT STARTED, NOT AUTHORIZED.**

## M7 formal acceptance (2026-11-16)
- **Umer's explicit decision (in chat, 2026-11-16):** "I formally ACCEPT SAMMI Milestone 7 (M7)."
- **Basis stated by Umer:**
  - the final live microphone handoff test was completed;
  - Thunderbird compose behaviour was verified;
  - the production draft cleanup was completed through SAMMI's own deletion workflow;
  - the production draft store has zero drafts;
  - the action log records the approved deletion and SUCCESS without draft content;
  - the pre-cleanup evidence copy is preserved.
- **Recorded results (unchanged, see the sections above):**
  - regression 3,921 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED (39 runs);
  - security mutation 51/51 caught; M7 mutation 24/24 caught; E2E 46/46 twice;
  - live Thunderbird handoff PASS; live microphone YES user-reported PASS; synthetic-WAV Vosk path PASS;
  - no email sent.
- **Known limitations carried forward (accepted with M7):**
  - drafts are plaintext (not encrypted);
  - a subject cannot contain `|`;
  - Vosk is transcription, not speaker verification;
  - the handoff opens only allow-listed desktop mail apps (by ProgId);
  - Thunderbird needs an account before it opens a compose window.
- **Status: M7 — ACCEPTED BY UMER. M8 — NOT STARTED; reserved for a NEW chat**, which must begin by reviewing the latest PROGRESS.md and HANDOFF_NEXT_PHASE.md. No M8 planning, design or code exists.

## M8 local wake word "Hey SAMMI" (2026-11-16; IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE — NOT accepted)
**Authority:** in a new chat, Umer first asked for a read-only M8 planning report (delivered), then gave the "SAMMI M8 — Full End-to-End Implementation Authorization" (in chat, 2026-11-16): research, isolated install, model download, implementation, testing, documentation; foreground mode; "Hey SAMMI"/"Hey Sammy"; off at start; any-key stop; 30-minute timeout; `mic.py` and `vosk_confirmation.py` byte-identical. Design and evaluation record: `_testing\design\m8_wake_word_design_20261116.md`. Evidence: `_testing\m8_wake_20261116\`.

**Before any change:** project identical to the M7 SHA-256 record for every `.py` (only docs, data files and caches differed). Backup `SAMMI_backup_20261116_194349` (108 files, list `SAMMI_backup_20261116_194349_SHA256.txt` `B7BC4C59…470D`, 0 mismatches). Initial hashes: `M8_INITIAL_HASHES.txt`. Baseline chain `M8_BASE` (M7 driver): 39 runs exit 0, 3,921 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED, mutants 51 + 24 caught, E2E 46/46 twice — identical to the M7 final record.

**Engine evaluation** (synthetic SAPI voices, files only, no microphone; 40 positives, 200 near-miss negatives, clean / 20 dB / 10 dB noise, ~21 min of continuous ordinary speech; scripts `make_wake_wavs.ps1`, `kws_eval.py`, results `eval\*.json`):

| Engine | Positives found (of 40) clean / 20 dB / 10 dB | Near-miss false wakes (of 200) | 21-min false | CPU, one core |
|---|---|---|---|---|
| **sherpa-onnx KWS fp32 (chosen)** | **40 / 40 / 33** | **0 / 1 / 3** | **0** | **2.2 %** |
| sherpa-onnx KWS int8 | 38 / 38 / 32 | 0 / 3 / 3 | 0 | 2.1 % |
| Vosk restricted grammar | 40 / 40 / 40 | **71 / 74 / 74** (rejected) | 0 | 1.4 % |

Thresholds 0.15–0.35 gave identical results; 0.50 lost wakes; score 1.5 added false wakes → threshold 0.25, score 1.0. Every sherpa false wake was "Okay Sammy" with noise; every miss was the fastest speaking rate. openWakeWord (training needed, NC models, last release 2024) and Porcupine (free tier reportedly ended 30 June 2026, online key) were rejected. **Synthetic speech is not real-world accuracy.**

**Dependency and model:**
- `sherpa-onnx==2.0.1` + `sherpa-onnx-core==2.0.1` (Apache-2.0, official `cp314-win_amd64` wheel). Evaluated first in the isolated venv `_testing\m8_wake_20261116\venv_eval`, then installed into SAMMI's Python with `python -m pip install --only-binary=:all: sherpa-onnx==2.0.1`; pip-list diff: only these two packages (`pip_list_BEFORE_install.txt` / `_AFTER_`). No numpy.
- Model `sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01` from the official k2-fsa GitHub release `kws-models` (README license Apache 2.0; trained on GigaSpeech, see the design record for the dataset note). Archive 17,626,723 bytes, SHA-256 `f170013b…6561a` = the release's `checksum.txt`. Extracted to `C:\Users\Umer\Downloads\SAMMI_KWS\sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01\` (override `SAMMI_KWS_MODEL_PATH`). wake.py checks the SHA-256 of tokens/encoder/decoder/joiner (fp32) at every load; all file hashes in `KWS_MODEL_FILES_SHA256.txt`.
- `requirements.txt`: added `vosk==0.3.45` (already required by /mic but missing from the list) and `sherpa-onnx==2.0.1`.

**What was built:**
- `wake.py` (new): speech gate (self-wake), lazy sherpa-onnx adapter with hash check and fixed error texts, a bounded in-memory chunk queue (2 s), the microphone stream (sounddevice, released on every path), any-key detection, the same gates as mic.py (Windows, the app's live-audio permission, an interactive console), and `listen()` (wake stage → close stream, clear, discard detector state → NEW stream for the command → `vosk_confirmation.transcribe_pcm` → `mic.voice_to_command`). Command end: 1 s quiet after speech, max 8 s, no speech within 4 s = no command. Microphone lost (2 s without audio) or only digital silence (3 s) → wake off with a fixed text. `listen()` never raises (Ctrl+C included).
- `main.py` (additions): `/wake on` (typed only), `/wake off` (typed or spoken), `/wake status`; foreground listening while on; a wake command is handled with `from_voice=True` (every /mic restriction); "go to sleep"/"stop listening" → off; a spoken "exit" never quits (fixed hint); `say()` wraps speaking in the speech gate. AST diff vs the pre-M8 backup: changed `say`, `main`, imports; 9 names added; **M6.4 Trash closure 21 definitions, 0 changed** (`m64_trash_closure_ast_diff_main_M8.json`).
- Unchanged (byte-identical): `mic.py`, `vosk_confirmation.py`, `brain.py`, `permissions.py`, `action_log.py`, `file_move.py`, `voice.py`, `voice_fast.py`, `settings.py`. No new permission id, no action-log entry, no setting.
- Tests: new `test_wake.py` (76 checks), `test_main_wake.py` (84 checks through the real `main()` loop).
- Tooling: offline runner **v6** = v5 + a guard refusing `sherpa_onnx` imports in ordinary tests (native onnxruntime code the audit hooks cannot see); generated by `_testing\runner\make_runner_v6.py` from the approved v5 hash; `offline_runner_v6.py` `32165F30…5010`; self-test 82/82 (79 + 3). `run_regression_v6_nostdin.ps1`. Driver from now on: `_testing\m8_wake_20261116\m8_verification.ps1 -Tag <new tag>` (M7 chain + the 2 M8 suites + M8 mutation set).

**Defects found and fixed during M8 (recorded, not hidden):**
1. Command-stage noise floor was taken from too few wake-stage chunks (including the wake phrase), so an immediate "Hey SAMMI" could make the command inaudible → floor only from ≥10 chunks (10th percentile), threshold capped at 1500. Found by test_wake; mutant `noise_floor_regression` first SURVIVED (test too weak), test strengthened, now killed.
2. An earlier draft changed the existing `exit` line; chain M8_A then showed the accepted E2E mutant `empty_input_to_gemini` NOT APPLIED → line restored; spoken "exit" handled inside the wake branch instead. Chain M8_B is clean.
3. Test/harness defects (fixed, evidence kept): test hooks bound to delivered chunks; two tests attempted real imports the runner counts as blocked (exit 3) → simulated by patching `__import__`; a mutant pattern used escaped text; a tight-loop mutant hung → runaway guard in the fake stream; real-engine check run 1 (self-wake gate on a separate clock) and guarded run 1–2 (evidence write blocked by its own guard) — all passed on re-run, earlier outputs kept.

**Results:**
| Check | Result |
|---|---|
| Final chain `M8_B` (runner v6, 40 suites + self-test) | all 41 runs exit 0; **4,084 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED** (3,921 + 76 + 84 + 3 self-test) |
| Security mutation set | 51/51 killed + control |
| M7 mutation set | 24/24 killed + control |
| **M8 mutation set** (30 mutants: keywords, hash check, fresh stream, speech gate, pause, timeout, key, live/console gates, Vosk failure, silent/lost mic, device release, no printing/writing, noise floor, 8 s limit, default off, typed-only on, from_voice parity, spoken exit, gate in say(), errors end wake, routing, sleep phrase, wake phrase ≠ yes) | **30/30 killed** + control |
| E2E v2.2 | 46/46 twice; 7/7 E2E mutants caught |
| Real engine + real fp32 model + real Vosk, synthetic audio through `wake.listen` (`m8_real_engine_check.py`, run 2) | wake→command 16/20 (the 4 misses = fastest rate); near-miss false wakes 0/200; self-wake case ignored SAMMI's own "Hey Sammy" and reopened a fresh stream; 30-min stability: TIMEOUT at 1,800 s, 0 false wakes, CPU 2.4 % of one core, memory +1.7 MB, stream released; 0 network connections |
| Guarded REAL `main()` run (`m8_main_guarded_run.py`, run 3; real engine, Vosk, permission gate, volume read; audio = synthetic WAVs in real time) | 10/10: off at start; "Hey Sammy" → "what's the volume" → read-only volume via the gate (PENDING + SUCCESS); "Hey SAMMI" → "slash drafts" → /drafts; key → stopped, typed prompt back; 5 streams opened/closed, never two at once; 0 network/process/outside writes; no wake log entry |
| Startup (fair, compiled caches both sides, n=10) | `import main` 160 → 164 ms; start→exit 186 → 187 ms; idle 28.2 → 29.4 MB; sherpa/sounddevice loaded at startup: 0 of 20 runs |
| First `/wake on` per session | sherpa import 25 ms + hash check & engine load 966 ms + Vosk load 693 ms; +54 MB |
| Detection / command latency (guarded run, real time) | both wake phrases were detected before their test clip ended (clips include SAPI trailing silence, so the exact delay after the last spoken word was not measured); the command recording ended ~0.5 s after its clip (1 s of quiet after speech), then Vosk took 0.6–0.9 s |
| Protected files | `mic.py` `BD534949…5239`, `vosk_confirmation.py` `9FAA14F7…F873` identical |

**Privacy facts:** wake detection and command transcription run only on this laptop; there is no cloud engine or fallback; audio is held only in memory (≤ 2 s queue, command ≤ 8 s) and never written or logged; wake.py never prints the transcript (main.py shows it like /mic); the only file wake.py writes is a temporary two-line keyword file at engine load (deleted at once). `import vosk` (pre-existing, also /mic) makes urllib3 bind a loopback socket to `::1` to probe IPv6 — no traffic.

**Not verified / limitations:** real microphone, real voice, accent, distance and room noise (needs Umer); fast speech was missed; "Okay Sammy" with noise can wake it; not speaker verification; foreground only; console required; command end rule not tuned on the real microphone; self-wake protection covers SAMMI's own speech only; Windows Notepad close is refused (D-04), so the live sensitive test uses Chrome.

**Umer's remaining action:** the 13-step live test in `_testing\m8_wake_20261116\M8_USER_LIVE_TEST.md` (about 10 minutes). **BLOCKED / AWAITING USER TEST.**

### M8 fix after Umer's first live try (2026-11-16, 21:00–22:20; DONE, authorized by Umer: "fix it, all permissions granted")
(The bullets below were first written as an interim record; the final state is in "M8 fix — final" right after them.)
- **Umer's screen recording (frames read by Claude):** `/mic` turned "Hey Sammy …" into "usa me a"; `/wake on` printed "Listening…" and about 3 s later "Wake mode stopped." (in M8 that text meant a key event or Ctrl+C, not an engine/microphone error).
- **Diagnostics (evidence `_testing\m8_fix_20261116\`):** microphone = Intel Smart Sound array (MME default, 6 raw channels, 44.1 kHz; SAMMI opens 1 ch/16 kHz); Windows input level 93 %, not muted. A speaker→microphone loopback test is NOT usable on this laptop: the array's echo cancellation and noise suppression remove the speaker sound (room noise ~0.5 RMS; levels 4–1,289 RMS for the same playback). Real-voice accuracy therefore needs Umer's own voice clips.
- **Fix 1 — stop key:** `wake.key_pressed` now uses the console input events and stops only on a deliberate key (a typed character, Space, Enter, Esc without Ctrl/Alt/Win); Windows/Alt/Ctrl shortcuts (e.g. a screen-recorder hotkey), modifier keys, key-up, mouse and focus events are ignored; keys typed before listening are flushed. The stop texts now say why ("…because a key was pressed" / "(Ctrl+C)").
- **Fix 2 — stronger local speech recognition:** new `local_asr.py` (sherpa-onnx `OfflineRecognizer`, model `sherpa-onnx-moonshine-base-en-quantized-2026-02-27`, official k2-fsa release `asr-models`, archive SHA-256 `43232c1d…0e891` = release checksum, English models MIT; files SHA-256 pinned; `Downloads\SAMMI_ASR`). Synthetic clips: WER 0.000 vs Vosk 0.042, 0.05 s vs 0.71 s per command. `/mic` and the command after "Hey SAMMI" use it with automatic fallback to the existing local Vosk; no cloud. Sensitive yes/no confirmations keep the unchanged Vosk path.
- **Protected module change (authorized, minimal):** `mic.py` gained an optional `set_transcriber()` hook (default None = the old Vosk path; only `main.main()` installs `local_asr.best_transcript`) and one changed line `text = (_transcriber or vosk_confirmation.transcribe_pcm)(pcm)`. The gate, the Vosk-before-recording check, `record_pcm` (used by sensitive confirmations) and every line matched by the security mutation set are unchanged. `vosk_confirmation.py` unchanged.
- **Tests:** `test_wake.py` 88 (stop-key rules, flush), `test_main_wake.py` 86, new `test_local_asr.py` 23. Chain `M8FIX_A`: 42 runs exit 0, **4,121 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED**; mutants 51 + 24 + 30 killed; E2E 46/46 ×2. Guarded real `main()` run 4 (real KWS + real Moonshine, synthetic audio): 10/10 (its check label still says "real Vosk"; the engine was Moonshine). Backup before the fix: `SAMMI_backup_20261116_211447` (112 files).
- **Still open (at that point):** Umer's own-voice clips to choose the final recognizer and tune the wake detection.

### M8 fix — final (2026-11-16, 22:20; IMPLEMENTATION COMPLETE / AWAITING UMER'S LIVE TEST; NOT accepted)
- **Umer's own voice clips** (with his consent; guided recorder; 21 prompts, 19 usable, 2 silent because Enter was pressed twice; kept only in `_testing\m8_fix_20261116\voice_umer\`, never sent anywhere; he may ask for them to be deleted). Two recorder bugs of Claude's (numpy-only `sd.rec`, `wave.open(..., "xb")`) were fixed and the recorder was dry-run end-to-end before his third try.
- **Engines on his voice** (`asr_eval_umer_run2.json`; WER inflated because some clips caught the neighbouring phrase): Vosk small 0.75 ("he a mean", "flesh draft"); **Moonshine 0.95 — empty text for short phrases → rejected** (it had been perfect on synthetic voices); Whisper base 0.49 ("Here Sammy"); **Parakeet TDT-CTC 110M 0.36, 0.11 s → chosen**; Parakeet TDT 0.6B v2 0.40, 0.38 s, ~700 MB (better on "take a screenshot", worse on "Hey Sammy"/"slash drafts") → not used.
- **Wake detection on his voice:** the M8 keyword spotter found "Hey Sammy" in **1 of 9** clips at any threshold (boost/variants: at best 6/9, only with a bare "Sammy" variant → rejected). **Second local wake path added**: Parakeet transcribes a rolling 2 s window every 0.5 s, only while there is sound (energy gate 300 RMS), regex `(hey|he|hay|hi) (sammy|sammi|sami|samy|sammie|semmy)`; the window is used only for detection and discarded; the keyword spotter stays. Parakeet window alone: 8/9 of his wake clips, 0 false on his non-wake clips, synthetic 40/40 positives, 2/200 near-misses ("Okay Sammy", slow), 0 in 21 min; worst-case CPU 21.8 % of one core during continuous speech, ~0 in a quiet room (his array's noise suppression gives ~0.5 RMS).
- **Command clean-up** (`local_asr.clean_command`): a leading repeated "hey sammy" is removed; a transcript clearly close (≤ 0.34 character edit ratio, measured) to a FIXED non-"open" SAMMI phrase is snapped ("take a stream shirt" → "take a screenshot", "slage drafts" → "slash drafts"); a misheard "open" verb is fixed and the app name is left to the existing tools.py typo matching ("openpen chrom" → "open chrom" → Chrome). Look-alikes ("take a shower", "open drive", "go to school", "volume up") are unchanged. Snapping never approves anything.
- **Model:** `sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8` (official k2-fsa release `asr-models`; archive 99.5 MB, SHA-256 `17f945007b52ccd8b7200ffc7c5652e9e8e961dfdf479cefcabd06cf5703630b` = release checksum.txt); files `model.int8.onnx` `9177A914…FC1A`, `tokens.txt` `450E56BD…CD10` (pinned in local_asr.py); **license CC-BY-4.0, attribution NVIDIA NeMo / Suno.ai** ([model card](https://huggingface.co/nvidia/parakeet-tdt_ctc-110m)). Location `C:\Users\Umer\Downloads\SAMMI_ASR\` (override `SAMMI_ASR_MODEL_PATH`). The other downloaded candidates (Moonshine, Whisper base, Parakeet 0.6B; ~1.2 GB with archives) are not used and may be deleted.
- **Real end-to-end on his clips** (`umer_wake_e2e_run2.json`; real `wake.listen`, real keyword spotter + Parakeet path + Parakeet command transcription, his recordings through a fake stream): **wake → command 6/7** (texts: "take a screenshot", "tell me a joke", "open chrom", "/drafts", "take a screenshot", "tell me a joke"); **false wakes on his non-wake clips 0/7**; 0 network.
- **Files (vs backup `SAMMI_backup_20261116_211447`):** new `local_asr.py`, `test_local_asr.py` (33); changed `wake.py` (stop key, flush, second wake path, clearer stop texts), `main.py` (+`import local_asr`; installs the transcriber hook, `wake.command_transcriber`, `wake.asr_wake_detector`, `wake.asr_preload`), **`mic.py` (authorized minimal change: `set_transcriber` hook + one line)**, `test_wake.py` (98), `test_main_wake.py` (86), PROGRESS/HANDOFF. `vosk_confirmation.py`, `brain.py`, `permissions.py`, `action_log.py`, `file_move.py`, `requirements.txt` unchanged (sherpa-onnx already listed).
- **Final chain `M8FIX_B`** (runner v6, 41 suites + self-test): all exit 0, **4,141 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED**; security mutants 51/51, M7 24/24, **M8 41/41** (11 new; `open_phrases_snapped` dropped as equivalent — two independent safeguards; `stop_key_any_event` first survived → test strengthened → killed); E2E 46/46 ×2, 7/7 E2E mutants. Guarded real `main()` run 5 (Parakeet): 10/10, 0 network/process/outside writes.
- **Known limitations:** still not speaker verification; the Parakeet path costs CPU while people talk nearby (TV/music); "Okay Sammy" can wake it; very fast speech may be missed; `/mic` and the wake still pre-load the Vosk model (fallback; its LOG lines still appear the first time); sensitive yes/no confirmation stays on Vosk (worked for his "yes"/"no" clips); live microphone behaviour of the second path is verified on his recordings, not yet live.
- **Umer's remaining action:** the short live test in `_testing\m8_fix_20261116\M8_FIX_LIVE_TEST.md`. **Status: M8 — IMPLEMENTATION COMPLETE (with fix) / AWAITING USER LIVE TEST AND ACCEPTANCE. NOT accepted.**
- **Update 2026-11-17: live test USER-REPORTED PASS.** Umer: "I run the test, and tests are successfully done. They are passed." (no per-step details or wake count given; not observed by Claude). **M8 is NOT recorded as accepted** — that needs Umer's explicit acceptance.

**Status: M8 — IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE. NOT accepted.**

## M8 formal acceptance (2026-11-17)
- **Umer's explicit decision (in chat, 2026-11-17):** "I formally accept SAMMI Milestone 8 (M8)."
- **Basis:** the M8 implementation and its fix after Umer's first live try (sections above), Umer's live test reported as PASS (2026-11-17, user-reported), and the recorded verification.
- **Recorded results (unchanged, see above):**
  - final chain `M8FIX_B`: 42 runs exit 0, 4,141 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED;
  - mutants: security 51/51, M7 24/24, M8 41/41; E2E v2.2 46/46 twice (7/7 E2E mutants);
  - on Umer's own recorded voice: wake → command 6/7, false wakes 0/7; guarded real `main()` run 10/10; 0 network attempts.
- **Accepted design:** foreground wake mode (`/wake on`, typed only; off at every start); local keyword spotter (sherpa-onnx 2.0.1, gigaspeech KWS fp32, `Downloads\SAMMI_KWS`) + second local wake path and command/`/mic` transcription with Parakeet TDT-CTC 110M (CC-BY-4.0, NVIDIA NeMo / Suno.ai; `Downloads\SAMMI_ASR`), local Vosk fallback; sensitive yes/no confirmation unchanged (Vosk exact "yes"); minimal authorized `mic.py` hook.
- **Known limitations accepted with M8:** foreground only (needs the SAMMI terminal; background runtime is a later, separately approved milestone); not speaker verification; "Okay Sammy" can occasionally wake it; the second wake path uses CPU while people talk nearby; very fast speech may be missed; Vosk still loads as the fallback (its LOG lines appear once).
- **Housekeeping done 2026-11-17 (Umer's request):** unused trial speech models + archives, the evaluation venv and the pip cache deleted (2.28 GB); the four old M6.4 Windows Sandbox staging copies deleted (1.20 GB; records, hash lists, evidence and validation logs kept — `_testing\M64_STAGING_DELETED_20261117.txt`). SAMMI's kept models re-verified (SHA-256 checks pass).
- **Status: M8 — ACCEPTED BY UMER.** M1 to M8 are all accepted. **M9 — NOT STARTED; it begins only with Umer's explicit approval.** (A read-only background-runtime review was delivered on 2026-11-16; its proposed milestone split is not yet approved.)

## M9 Interaction Layer Refactor (2026-11-17; IMPLEMENTED / AWAITING USER ACCEPTANCE — NOT accepted)
**Authority:** after the read-only M9 design proposal, Umer's "SAMMI M9 — Full Implementation Authorization" (in chat, 2026-11-17): P0–P6 in one execution; decisions D1 (M9→M10→M11→M12), D2 (wake listening shall start automatically after every Windows login — M10/M11, not M9), D3 (four confirmation kinds; typed YES never by voice), D4 (mic.py / vosk_confirmation.py changeable only if necessary — not needed), D5 (GUI deferred to M11), D6 (Edge TTS kept behind an interface). M9 only; M10–M12 not authorized. Design as built: `_testing\design\m9_interaction_layer_20261117.md`. Evidence: `_testing\m9_interaction_20261117\`.

**P0 baseline:** project identical to the accepted M8 record (11 recorded files). Backup `SAMMI_backup_20261117_031010` (115 files, list `74F4DF98…22CC`, 0 mismatches). Chain `M9_BASE` (M8 driver): 42 runs exit 0, **4,141 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED**, mutants 51 + 24 + 41, E2E 46/46 ×2 (reproduced, not copied). M6.4 Trash closure snapshot (21 members, `P0_trash_closure_snapshot.json`). **Golden terminal transcripts** recorded from the unchanged M8 code (`main.py` `CC2CBA62…654B`): 48 scripted sessions through the real `main()` (every command family, permission questions incl. yes/no/maybe/cancel/Ctrl+C/EOF//mic, typed-YES flows, drafts, voice and wake paths, Urdu speech, exits); fixed clocks; deterministic (two runs identical); `golden\terminal_golden_v1.json` `063A86B2…00BC`.

**What was built:**
- `interaction.py` (new): confirmation kinds `COMMAND, YES_NO, PERMISSION, TYPED_YES, TYPED_YES_NO_CANCEL`; output kinds `SCREEN_ONLY, SPOKEN`; sources `TYPED, MIC, WAKE`; `UserInterface`, `TerminalUI` (calls builtins.print/input at call time → byte-identical terminal), `FakeUI` (scripted, records every event), and safe module functions: an unknown kind is refused; a broken or missing interface or a non-text answer becomes "no answer" (EOFError → callers cancel/keep), never a yes; if the text before a question could not be shown, the question is not asked.
- `sammi_core.py` (new): generated by `make_sammi_core.py` (deterministic, refuses anything but the accepted M8 main.py): 78 `print(` → `_out(`, 9 `input(` → `_ask(interaction.<KIND>, …)` (kind by function), `say()` → `_out(…, kind=SPOKEN)` + replaceable speaker `(_speaker or _speak)` (D6, `set_speaker`), `main()` → `SammiSession` (`__init__` = the old setup, `next_turn()` = reading typed / `/mic` / wake input, `handle_turn(text, source)` = the old routing block copied verbatim with its 32 loop-level `continue` → `return`, `close()`), plus a thin `main()` loop. `run_wake_session` passes `interaction.wake_options()` to `wake.listen` (TerminalUI → none → wake.py's own console defaults incl. the M8 key flush).
- `main.py`: the thin launcher; `import main` returns the sammi_core module object itself (all names, patches and accepted evidence keep working).
- **Unchanged:** `mic.py`, `vosk_confirmation.py`, `wake.py`, `local_asr.py`, `brain.py`, `permissions.py`, `action_log.py`, `file_move.py`, all feature modules, `requirements.txt`, all data files (byte-identical; `SAMMI_M9_CHANGED_FILES.txt`). No dependency added.
- **Tests:** new `test_interaction.py` (29: kinds, TerminalUI exactness incl. flush, broken-UI safety, FakeUI, static architecture: the core has no print/input/console access, main.py is a launcher, protected modules untouched), `test_sammi_core.py` (36: the real core through FakeUI with input() forbidden and stdout empty — every command family, question kinds, typed-YES never by voice, screen-only never spoken, sensitive approval, cancellation audit, wake ≠ approval, broken/missing UI, session API), `test_terminal_golden.py` (240 = 48 sessions × 5 parts, byte-identical). Adapted (documented, not weakened): `test_main_file_trash.py` (+2 checks proving `_out` is output-only; `_out` added to the allowed calls next to `print`), `test_main_wake.py` (M8 source slice ends at the new M9 section), `test_audio_safety.py` (the single microphone switch-on now checked in `sammi_core.py`'s session setup, none in main.py).
- **Tooling (versioned; accepted originals unchanged):** `mutation_security_v9.py`, `m7_mutation_v9.py`, `m8_mutation_v9.py`, `e2e_v23_mutation.py` (mutants of module `main` retargeted to `sammi_core` by `make_versioned_tools.py`: only mechanical rewrites, every pattern exactly once; 2 reviewed manual mappings for code that moved into the session — `M9_VERSIONED_TOOLS_REPORT.json`), new `m9_mutation.py` (18 planted bugs), `m9_verification.ps1` (runner v6).

**Defects found and fixed during M9:**
1. `reply_with_notice` uses `print(…, flush=True)`; after the rewrite `_out()` had no `flush` parameter, so the "still thinking" notice was lost in its timer thread. Found by chain `M9_A` (test_main_privacy), not by the golden sessions (they have no slow reply). Fixed: `flush` passes through `_out` → `interaction.show` → every interface exactly like print; new test + mutant `flush_dropped`.
2. Test/tool issues (fixed, kept as evidence): two static checks read `main.py`/the old section boundaries (adapted as above); my golden recorder first ran with `-I` (no import path) and needed fixed clocks for drafts/memory dates; a sensitive word in my own test data; an unknown-kind test that crashed instead of failing under a planted bug; the tool builder needed the indent rewrite and two manual mappings. Superseded tool builds are kept in `superseded_tools_M9_A\`.

**M6.4 Trash closure** (`P3_trash_closure_io_equivalence_FINAL.json`): same 21 members; 16 byte-identical; 5 differ ONLY by the I/O routing (`_log_action`, `_warn_permission_audit`, `confirm_permission`, `execute_with_permission`, `handle_trash`); **0 semantic changes**. Whole module: 106 identical, 28 I/O-only; intended changes only `main`, `run_wake_session`, `say`. No new Windows Sandbox run is required for safety: no security-relevant decision, check, audit call or file operation changed. Targeted trash suite 138/0.

**Results:**
| Check | Result |
|---|---|
| Final chain `M9_B` (runner v6, 44 suites + self-test) | all 45 runs exit 0; **4,448 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED** (4,141 + 2 trash + 29 + 36 + 240); 0 blocked actions outside the runner's own self-test |
| Security mutants (v9) | 51/51 killed + control |
| M7 mutants (v9) | 24/24 killed + control |
| M8 mutants (v9) | 41/41 killed + control |
| **M9 mutants (new)** — typed YES by voice, screen-only spoken, sensitive without approval, cancel → yes, cancel audit changed, wake phrase approves, broken UI → yes, blind question after failed preview, non-text answer, unknown kind, core prints directly, terminal output changed, prompt changed, flush dropped, wake options ignored, wake not voice, speaker ignored | **17/17 killed** + control (debug run: `unknown_kind_allowed` first ERROR → test fixed → killed) |
| E2E v2.2 (harness unchanged) | 46/46 twice; E2E mutants v2.3 7/7 caught |
| Golden terminal transcripts | 48 sessions, 240/240 byte-identical |
| Real launcher `python main.py` (piped `/voice list`, `/wake status`, `exit`) | correct output, exit 0, data files unchanged (voice was on: "Wake mode is off." was spoken via Edge TTS) |
| Guarded real `main()` wake run (real KWS + Parakeet + permission gate) | 10/10 through the M9 structure |
| Startup (fair, compiled caches, n=10, old = P0 code) | `import main` 152.0 → 151.5 ms; start→exit 172.2 → 171.6 ms; idle 29.6 → 29.6 MB; no engine/audio import at startup |

**Known limitations:** voice capture (`/mic`) and the sensitive voice confirmation still stop by a console key inside the protected modules (M10 background recorder, D4); the golden sessions cover terminal text, not timing-dependent output (the timer notice is covered by test_main_privacy); `import main` is an alias of `sammi_core` (deliberate compatibility shim); D2 auto-start is not implemented (M10/M11); no GUI.
**Umer's remaining manual check (optional, 2 minutes):** start SAMMI as usual and try `hello`, `/memories`, `/mic`, `/wake on` + "Hey Sammy", one sensitive action answered `no`, `exit` — everything must look and behave exactly as before.
**Status: M9 — IMPLEMENTED / AWAITING USER ACCEPTANCE. NOT accepted. M10 NOT started.**

### Gemini model switch (2026-11-17, Umer's request; configuration only, no code change)
- **Why:** Umer's live test showed Gemini 504 DEADLINE_EXCEEDED and 503 "high demand" on `gemini-3.5-flash` (Google side; SAMMI handled both correctly and the M9 "still thinking" notice appeared). Umer asked to try an older model; he plans to move SAMMI to a paid ChatGPT or Claude API when the project is complete (a separate, future approved task — needs a new brain backend in protected `brain.py`).
- **Checked:** `list_models.py` (1 request): 49 chat models available. One "hello" each through SAMMI's own Brain: `gemini-2.5-flash` → 404 "no longer available to new users"; **`gemini-3.1-flash-lite` → OK in 1.2 s**.
- **Changed:** `.env` — the two old lines `GEMINI_MODEL=gemini-3.8-flash` / `GEMINI_MODEL=gemini-3.5-flash` (the second one was in effect) replaced by ONE line `GEMINI_MODEL=gemini-3.1-flash-lite`; every other line unchanged (no BOM, same line endings). Backup (contains the API key, kept local, never shown): `_testing\gemini_switch_20261117\env_BEFORE_switch.bak` (SHA-256 `2E59006B…1847`).
- **Verified:** SAMMI's Brain reports `gemini-3.1-flash-lite`; real `python main.py` (voice off): "hello" → "Hey Umer! How's it going today?", exit 0. Gemini requests used today for this: 3 (one listing, two hellos) + this check.
- **Undo:** put `GEMINI_MODEL=gemini-3.5-flash` back in `.env` (or restore the backup). No code depends on the model name; the default in brain.py stays `gemini-3.5-flash`.

## M9 formal acceptance (2026-11-17)
- **Umer's explicit decision (in chat, 2026-11-17):** "I formally accept SAMMI Milestone 9 (M9). My manual laptop smoke test passed successfully. The reported automated verification results are also accepted."
- **Accepted results (unchanged, see "M9 Interaction Layer Refactor" above):** final chain `M9_B` 4,448 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED; mutants security 51/51, M7 24/24, M8 41/41, M9 17/17; E2E 46/46 twice + 7/7 E2E mutants; golden terminal transcripts 240/240 byte-identical; M6.4 Trash closure 0 semantic changes; startup unchanged; Umer's manual smoke test PASS (user-reported).
- **Accepted design:** `interaction.py` (TerminalUI / FakeUI, question kinds YES_NO, PERMISSION, TYPED_YES, TYPED_YES_NO_CANCEL, COMMAND; safe ask/show) → `sammi_core.py` (SammiSession) → `main.py` (thin launcher; `import main` is `sammi_core`). `mic.py`, `vosk_confirmation.py`, `wake.py`, `permissions.py`, `action_log.py`, `file_move.py` unchanged.
- **Known limitations accepted with M9:** `/mic` and the sensitive voice confirmation still stop by a console key (inside the protected modules); golden sessions check text, not timing; `import main` is an alias of `sammi_core`; D2 auto wake listening after login and any GUI are not implemented (M10/M11).
- **Configuration in effect at acceptance:** `GEMINI_MODEL=gemini-3.1-flash-lite` (see "Gemini model switch" above).
- **Status: M9 — ACCEPTED BY UMER.** M1 to M9 are all accepted. **M10 (Background Runtime and Lifecycle) — NOT STARTED; reserved for a NEW chat**, which must begin by inspecting the latest PROGRESS.md and HANDOFF_NEXT_PHASE.md. No M10 planning, design or code exists.

## M10 Background Runtime and Lifecycle (2026-11-21; IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE — NOT accepted)
**Authority:** in a new chat, Umer first asked for a read-only M10 inspection report (delivered), then gave "SAMMI M10 — FULL IMPLEMENTATION, TESTING, BUG FIXES & COMPLETION" (in chat, 2026-11-21): implement, test, fix and document all of M10 in one execution; D1, D2, D4, D5, D6 preserved; no M11/M12. No `M10_DESIGN_PROPOSAL.md` existed; the open details were decided under that authorization. Design as built: `_testing\design\m10_background_runtime_20261121.md`. Evidence: `_testing\m10_runtime_20261121\`.

**P0:** project identical to the M9 acceptance hashes (9/9) and to `M9_FINAL_HASHES.txt` (all source + 51 evidence files; only PROGRESS/HANDOFF differ, as recorded at acceptance). Backup `SAMMI_backup_20261121_034941` (95 files, 0 mismatches, list `SAMMI_backup_20261121_034941_SHA256.txt` `67C1588D…AA6B`). Baseline chain `M10_BASE` (accepted M9 driver): 45 runs exit 0, **4,448 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED**, mutants 51 + 24 + 41 + 17, E2E 46/46 ×2 + 7/7 — identical to M9_B (`P0_BASELINE.txt`; `count_regression.py` gives 4,448/0/3/0 for both logs).

**What was built:**
- `sammi_runtime.py` (new; run `python sammi_runtime.py` in a console window): `SammiRuntime` owns the single-instance lock, the ONE `SammiSession` (created once, driven only through `next_turn` / `handle_turn`, always `close()`d) and an explicit state model `STARTING → INITIALIZING → READY → LISTENING ⇄ MUTED / RECOVERING / DISABLED`, any → `FAILED` → `STOPPING → STOPPED` (`TRANSITIONS`; invalid transitions raise `RuntimeStateError`; the state is reconciled with the session's `wake_mode["on"]` after every turn). No command handling of its own: every M1–M9 rule is the core's, unchanged.
  - **Wake listening starts by itself** when the runtime starts (D2 foundation; never saved, never by voice). **Mute** with the existing mechanisms only: a deliberate key / Ctrl+C while listening, `/wake off`, a spoken sleep phrase (`WAKE_SLEEP_PHRASES`); while MUTED no listener runs (microphone closed). Typed `/wake on` listens again.
  - **Microphone problems** (unavailable/busy, lost, only silence, unexpected): bounded retry after 5 s, 15 s, 45 s (a key during the wait → MUTED; a normal session resets the count), then **LISTENING DISABLED** with the reason; problems a retry cannot fix (engine/model missing or invalid, Vosk missing, no console, live audio off) → DISABLED at once. `/wake on` tries again.
  - **30-minute wake session:** renewed silently in the runtime (logged `WAKE_RENEWED`); the terminal program keeps the accepted M8 stop.
  - **Visible console (D5):** `[SAMMI status] …` lines (SCREEN_ONLY, once per change, never spoken) and the window title (`SAMMI - LISTENING`, `SAMMI - MUTED (not listening)`, `SAMMI - microphone problem, retrying`, `SAMMI - LISTENING DISABLED`, …; restored at the end). No interactive console → refuses (exit 3).
  - **Single instance:** Windows named mutex `Local\SAMMI.Runtime.SingleInstance.v1` (kernel object: freed when the process ends for any reason, no stale lock); a second runtime is refused (exit 2); an unusable lock → refuses (exit 1) and points to `python main.py`.
  - **Shutdown (deterministic, idempotent, each step isolated):** STOPPING → listening off → `session.close()` → console handler removed → lock released → STOPPED → title restored → log closed. Exit codes 0 / 1 / 2 / 3. Unexpected errors: fixed message with the exception type only, command not retried, 3 in a row → FAILED. Window close / logoff / shutdown: `SetConsoleCtrlHandler` logs `CONSOLE_END`, releases the lock, flushes the log (Windows then ends the process; the OS closes the microphone stream and handles). No runtime thread exists.
  - **Diagnostics:** `sammi_runtime.log` next to the code (rotating 256 KB × 3, git-ignored): lifecycle events only, every field from a fixed vocabulary (states, reason codes, outcome kinds, integers, exception type names); free text → `?`, key-like values → `OtherError`; a log failure never prints into the console.
- `sammi_core.py` (2 minimal changes): `run_wake_session` records `wake_mode["last"] = (kind, fixed message)` (never the command text) and renews a TIMEOUT only when `wake_mode["renew"]` is set (only the runtime sets it); `SammiSession.close()` is safe after a failed setup and twice (it raised AttributeError before — M10 bug fix). AST diff vs the backup: only `run_wake_session` and `SammiSession.close` (and their class) changed; **M6.4 Trash closure: 21 members, 0 changed** (`m10_ast_closure_result.json`). Lines matched by the accepted M8/M9 mutants unchanged.
- `.gitignore`: `sammi_runtime.log*`. `test_sammi_runtime.py` (new, 117 checks).
- **Unchanged (byte-identical to the M9 acceptance hashes):** `main.py`, `interaction.py`, `mic.py`, `vosk_confirmation.py`, `wake.py`, and `brain.py`, `permissions.py`, `action_log.py`, `file_move.py`, `local_asr.py`, `requirements.txt`, `.env`, all data files, the golden file. **No dependency added.** **D4:** no recorder change was necessary — the approved presentation is a visible console, so `/mic` and the sensitive voice confirmation work unchanged (the confirmation records ≤ 5 s and needs no key; a stray key → short → "unclear" → cancelled); the microphone is never owned twice (the wake stream is closed before any command or confirmation).
- **Not done (by the milestone boundary):** no Windows login registration (startup = M11), no GUI/tray/packaging.

**Defects found and fixed during M10 (recorded, not hidden):**
1. `SammiSession.close()` crashed (AttributeError) after a failed setup (no `app_tracker`): fixed with `getattr`; test + mutant `close_unsafe_after_failed_setup`.
2. Runtime shutdown step WAKE_OFF raised AttributeError after a failed setup (the session has no `wake_mode` yet): found by test_sammi_runtime run 1 (114/1), fixed (only a dict is touched); now 0 `SHUTDOWN_STEP_FAILED` on that path.
3. Static check: an unused `import main` in the new test (removed).
4. Real-native check run 1: 14/1 — WM_CLOSE posted to the default console host's window did not close it (on this Windows 11 that window belongs to a pseudo console), a harness limitation; run 2 uses the classic `conhost.exe` window: 15/15 (both result files kept).
5. Test-harness hang: under mutant `mute_keeps_listening` the real-session part of test_sammi_runtime looped forever (the fake listener always answered "key"), so chain `M10_C`'s M10 mutation set hit the 900 s timeout and crashed (`M10_C_MUTATION_HANG_NOTE.txt`; why the dev run did not hang was not determined). Fixed with a runaway guard + explicit check; the mutant is now KILLED in 1 s. Chain `M10_B` was stopped when the Claude session ended during its M10 mutation set (`M10_B_INCOMPLETE_NOTE.txt`). Both kept as records; the governing chain is `M10_D`.

**Results:**
| Check | Result |
|---|---|
| Final chain `M10_D` (runner v6, 45 suites + self-test; driver `m10_verification.ps1`) | all 46 runs exit 0; **4,565 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED** (= 4,448 + 117) |
| test_sammi_runtime.py (targeted, in M10_D) | 117 / 0 |
| Security / M7 / M8 / M9 mutants (accepted tools, unchanged) | 51/51, 24/24, 41/41, 17/17 + controls |
| **M10 mutants (new, 25)** — renew ignored/always, transcript kept, unsafe close, unbounded/no-backoff retry, non-recoverable retried, mute keeps listening, key during wait ignored, state-only listening, second session, session not closed, lock kept, lock before close, double shutdown, second instance allowed, no console check, free text/key in log, status spoken, error text shown, unlimited errors, Ctrl+C swallowed, busy wait, disabled shown as muted | **25/25 killed** + control |
| E2E v2.2 / E2E mutants v2.3 | 46/46 twice; 7/7 caught |
| Golden terminal transcripts | 240/240 byte-identical; `golden\terminal_golden_v1.json` `063A86B2…00BC` unchanged |
| Real-native check (`m10_native_check.py`, run 2; real mutex, console, lifecycle; scripted listener, no microphone, empty temp data) | **15/15**: second process refused; released → next acquires; owner KILLED → no stale lock; no console → exit 3; new console: STARTING…LISTENING → RECOVERING → LISTENING → renewal → MUTED → STOPPED, titles shown and restored, handler installed, only MainThread left; conhost window closed → `CONSOLE_END event=CLOSE`, lock free afterwards |
| Static check (stdlib; pyflakes/ruff not installed, not added) | PASS (no unused imports, no bare excepts, no print/input in the runtime); `-X dev -W error::DeprecationWarning` import OK |
| Startup (`m10_bench.ps1`, n=10, fair caches, old = backup) | `import main` 164.9 → 161.1 ms; terminal start→exit 182.1 → 187.1 ms; idle 29.2 → 29.3 MB; `import sammi_runtime` 67.3 ms; runtime start→LISTENING 202 ms, 29.8 MB; no engine/audio import at startup |

**Known limitations:** the live microphone/voice inside the runtime is NOT verified (needs Umer: `_testing\m10_runtime_20261121\M10_USER_LIVE_TEST.md`); `python main.py` does not take the single-instance lock (its accepted static check and the offline runner's native-call block), so running the terminal program and the runtime together is not prevented (shared data files) — M11; the runtime keeps listening while the screen is locked (no session-lock detection; M11); sleep/resume not tested (a lost microphone after resume goes through RECOVERING); window close is best effort (Windows ends the process ~5 s after the handler; the default Windows 11 console host was not closable by the harness); a key press while listening mutes (by design, as in M8); spoken "exit" never quits (unchanged).
**Status: M10 — IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE. NOT accepted. M11 NOT started.**

### M10 automated live verification (2026-11-21 / 2026-11-24; Umer asked for every check that can run automatically)
- **Re-run on the unchanged final code:** chain `M10_E` (`m10_verification.ps1 -Tag M10_E`): 46 runs exit 0, **4,565 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED**, mutants 51 + 24 + 41 + 17 + 25 killed + controls, E2E 46/46 ×2, 7/7 E2E mutants — identical to `M10_D`. Real-native check run 3: 15/15. `M10_FINAL_HASHES.txt` re-verified (0 mismatches) before this round; no SAMMI source changed in it.
- **New: `m10_live_auto.py`** executes all 11 steps of `M10_USER_LIVE_TEST.md` on this laptop. REAL: `SammiRuntime` in a new classic console window (conhost) with the real lock, title, close handler, console check and input() prompt; the real `wake.listen()` with the REAL local engines (keyword spotter + Parakeet wake path + Parakeet command transcription); real key detection fed by console key events (WriteConsoleInputW); the real permission gate, audit and read-only volume read; a real WinRAR window; a real second `python sammi_runtime.py`. SYNTHETIC: Windows SAPI speech pushed in real time through wake.py's `stream_factory` (no microphone opened; `make_live_wavs.ps1`), a silent speaker (no Edge TTS), injected keystrokes, WM_CLOSE instead of a mouse click, temp data files; network/process launch/project writes blocked inside the runtime.
- **Result: `m10_live_auto_results_3.json` 15/15 PASS, repeated `_4.json` 15/15 PASS.** Auto LISTENING + title; "Hey Sammy" + "What's the volume" → real volume read spoken, still listening; "Go to sleep" → MUTED (USER_COMMAND); 4 s muted with no audio stream opened; typed `/wake on` → LISTENING; Space → real key stop → MUTED (USER_KEY); 7a typed `close winrar` with a real WinRAR window → fresh PERMISSION question → "no" → window stays; 7b spoken "close chrome" through the real engines → fresh PERMISSION question → "no" → Chrome untouched (audit DENIED, never PENDING); real second runtime → exit 2, LOCK_REFUSED, never INITIALIZING; `exit` → STOPPED, exit 0, original title back, lock released, only MainThread; never two audio streams; WM_CLOSE on the window → `CONSOLE_END event=CLOSE`, immediate restart acquires the lock; every log value from the fixed vocabulary, no words.
- **Harness defects found and fixed (no SAMMI defect found; every attempt kept in `m10_live_auto_attempt*` / `m10_live_auto_run_1..2` with notes):** an event-field name collision in the harness's display recorder (SAMMI then correctly refused to ask a question whose preview failed — the accepted M9 fail-closed rule); the driver staying attached to a closing console; the driver's invalid console handles after FreeConsole (WinError 6, twice); the second instance started with `python -I` (isolated mode: import failed) instead of the user's plain command; a log check that matched the fixed value `event=CLOSE` as a word (replaced by a stricter exact-vocabulary check); Chrome assumed to have a window (it only had background processes in one run and a window in another — step 7b now accepts both real states). Leftover runtimes were always ended normally by typing `exit` into their console.
- **Observation (M8 engine, not M10):** on synthetic speech the local Parakeet engine often hears "close" as "clothes" (David voice ≤ 1/4 with room-noise padding; Zira slow 4/4: `pick_close_clip_padded.py`); "WinRAR"/"WordPad" are never transcribed as the Start Menu names. A misheard command becomes ordinary chat, never an action.
- **Observed, not run by Claude:** the project log `sammi_runtime.log` records real runs of `python sammi_runtime.py` on 2026-11-21 14:37–14:46: auto LISTENING, key → MUTED, window closed (CONSOLE_END), restart without a stale lock, LISTENING → MUTED (USER_COMMAND, only reachable through a command after "Hey SAMMI"), `/wake on` → LISTENING, a second instance refused (exit 2). No words in the log. The real action log `sammi_action_log.json` has, from the same session, `read_volume:current` PENDING+SUCCESS at 14:42:44 and `open_site:youtube` PENDING+SUCCESS at 14:44:46 — both inside LISTENING periods (14:42:13–14:43:42 and from 14:44:30), when the typed prompt is hidden, so both came from commands recognised after "Hey SAMMI" with the real microphone (inferred from the logs; Claude did not observe the runs; the logs do not record what was said).
- **Still manual only (genuinely not automatable here):** Umer's real voice on the real microphone; audible speaker output; the physical X button / keyboard on the default Windows Terminal host (the harness used the classic console window; a WM_CLOSE to the default host's window is ignored); unplugging the microphone; sleep/resume and screen lock (not tested).
**Status unchanged: M10 — IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE. NOT accepted. M11 NOT started.**

## M10 formal acceptance (2026-11-24)
- **Umer's explicit decision (in chat, 2026-11-24):** "M10 is officially accepted by Umer (24 November 2026)."
- **Accepted results (unchanged, see "M10 Background Runtime and Lifecycle" and "M10 automated live verification" above):**
  - chain `M10_D` and its re-run `M10_E`: 46 runs exit 0, 4,565 PASS / 0 FAIL / 3 SKIP / 0 BLOCKED;
  - mutants: security 51/51, M7 24/24, M8 41/41, M9 17/17, M10 25/25 (+ controls); E2E v2.2 46/46 twice; E2E mutants v2.3 7/7;
  - golden terminal transcripts 240/240 byte-identical; M6.4 Trash closure 0 changes;
  - real-native check 15/15 (runs 2 and 3); automated 11-step live check `m10_live_auto.py` 15/15 twice (results 3 and 4);
  - static check PASS; no dependency added.
- **Accepted design:** `sammi_runtime.py` (`python sammi_runtime.py`, visible console): explicit state model, wake listening on at start, mute by key / `/wake off` / sleep phrase, typed `/wake on`, bounded microphone retry (5/15/45 s) then LISTENING DISABLED, silent renewal of the 30-minute wake session, Windows named-mutex single instance, console close/logoff/shutdown handler, lifecycle-only rotating log, deterministic shutdown; `sammi_core.py` hooks (`wake_mode["last"]`/`"renew"`, safe `close()`). `main.py`, `interaction.py`, `mic.py`, `vosk_confirmation.py`, `wake.py` and the protected modules unchanged.
- **Known limitations accepted with M10:** Umer's real voice/microphone, audible speaker output, the physical X button / keyboard on the default Windows Terminal host, a microphone unplug, and sleep/resume / screen lock were not verified by Claude (automated checks used synthetic speech, a silent speaker, injected keys and the classic console window); `python main.py` does not take the single-instance lock; the runtime keeps listening while the screen is locked; no Windows login start, GUI or tray (M11).
- **Final hash record before this acceptance note:** `_testing\m10_runtime_20261121\M10_FINAL_HASHES_20261124_final.txt` (SHA-256 `E09592486C0AEBC0F1D59C1820FAD46E9C78A52139FCDB542AA31DD519BF9C9D`). Only PROGRESS.md and HANDOFF_NEXT_PHASE.md changed afterwards (this documentation).
- **Status: M10 — ACCEPTED BY UMER.** M1 to M10 are all accepted. **M11 (Desktop GUI, System Tray and Windows Startup) — NOT STARTED; it will be started in a separate NEW chat**, which must begin by inspecting the latest PROGRESS.md and HANDOFF_NEXT_PHASE.md (Section 38). No M11 planning, design or code exists.

## M11 planning and GUI mockup approval (2026-11-24; design only, NO implementation)
- **Scope of this chat:** read-only M11 planning plus visual design. No source code, test, dependency, data or configuration file was changed. The only changes are this documentation, HANDOFF_NEXT_PHASE.md Section 39, and the new design folder `_testing\design\m11_gui_mockup_approved_20261124\`.
- **Umer's decisions (in chat, 2026-11-24):**
  - "I approve the proposed M11 direction in principle: PySide6 + Qt Quick/QML, a modern dashboard, and a separate GUI bridge that preserves the existing SAMMI architecture and security boundaries … this is not approval for implementation yet."
  - The first six mockups were rejected. Concepts A (Presence), B (Reactor) and C (Spine) were presented; C was dropped.
  - Final: "I want Concept B to be the final foundation, with only ONE specific modification": Concept A's conversation section replaces B's conversation column.
  - "The M11 GUI mockup is officially APPROVED. However, we will begin the actual M11 development work in the next separate step/session."
- **Approved design:** Concept B (central SAMMI orb with the SAMMI name band, instrument rings and state readout; left panels Runtime / This PC system monitoring / Leaves this laptop) with Concept A's conversation section (fading "Earlier" cards, the current exchange in large text, a dock with quick actions and the input bar).
  - Saved exactly as approved: `_testing\design\m11_gui_mockup_approved_20261124\M11_GUI_MOCKUP_APPROVED.html` (SHA-256 `9CE92B95…4DDE`).
  - Full record: `m11_gui_design_record_20261124.md` in the same folder. It covers the design, the decision history, the open decisions and the binding security rules.
  - All system-monitoring numbers in the mockup are labelled demo values, not real data.
- **Still open (need Umer's explicit decision; recommendations recorded in the design record):**
  - D11-2 to D11-13 and D11-15;
  - system monitoring as M11 scope;
  - one or two Mute/Listen buttons;
  - the permission card, typed-YES card, tray and settings screens in the approved style.
- **Preserved:** the M10 baseline (4,565 / 0 / 3 / 0; source hashes in `M10_FINAL_HASHES_20261124_final.txt`) and every carry-forward security and privacy rule.
- **Status: M11 — GUI MOCKUP APPROVED; IMPLEMENTATION NOT STARTED.** It starts only in the next separate session with Umer's explicit go-ahead. That session must first read this section, HANDOFF Section 39 and the design record.
- (Superseded on 2026-11-25 by "M11 Desktop GUI, System Tray and Windows Startup (implementation)" below.)

## M11 Desktop GUI, System Tray and Windows Startup (implementation, 2026-11-25)
- **Authorization:** Umer's "SAMMI M11 — full autonomous development & delivery mission" (2026-11-25): implement, test and launch M11 end to end; resolve D11-2..D11-13, D11-15, monitoring scope, Mute/Listen and the remaining screens; accepted files may change only if genuinely necessary. M11 must NOT be marked accepted by Claude.
- **Status: M11 — IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE. NOT accepted.** The real desktop app was launched and left running for Umer's live test (`_testing\m11_gui_20261125\M11_USER_LIVE_TEST.md`).
- **Start-of-work gate (Section 39):** M10 hashes re-verified (116 match; only PROGRESS.md / HANDOFF changed, as expected); backup `SAMMI_backup_20261125_023432` (98 files, 0 mismatches, manifest SHA-256 `990918DC…2017`); baseline `M11_BASE` = **4,565 / 0 / 3 / 0** (46 suites exit 0), mutants security 51/51, M7 24/24, M8 41/41, M9 17/17, M10 25/25, E2E 46/46 ×2, E2E mutants 7/7 (log `_testing\m10_runtime_20261121\m10_verification_log_M11_BASE.txt`).
- **How to run:** `pythonw sammi_gui.py` in `C:\Users\Umer\Documents\SAMMI\SAMMI` (no console window). Also: `python sammi_gui.py --startup-setup on|off|status` (start with Windows, typed YES), `python sammi_gui.py --quit`. `python main.py` and `python sammi_runtime.py` are unchanged.
- **What was built** (details: `_testing\m11_gui_20261125\M11_IMPLEMENTATION_RECORD.md`):
  - `sammi_gui.py` — the desktop app: Qt Quick window (the approved mockup), system tray (orb icon coloured by state; menu SAMMI · state / Show / Mute or Listen / Settings / Quit), close-to-tray, single instance with bring-to-front, `--quit`, Windows session lock/unlock and log-off/shut-down handling, sign-in start mode (tray only, runtime after 20 s), monitoring timer, dark title bar, fatal-start message box.
  - `sammi_gui_bridge.py` — the GUI bridge (pure Python): `GuiInterface` (`interaction.UserInterface`), approval rules, the window's state model (five orb states from runtime state + command handling + speaking), Mute / Listen / typing / screen-lock logic, `SessionProxy`, `GuiConsoleHost`, `RuntimeHost` (the unchanged `SammiRuntime` on a worker thread), `GuiPrefs` (`sammi_gui_settings.json`: reduced motion, monitoring only).
  - `sammi_startup.py` — one HKCU Run value `SAMMI` = `"…\pythonw.exe" "…\sammi_gui.py" --startup`, written / removed only after an exact typed YES.
  - `sammi_sysmon.py` — "This PC" numbers via built-in Windows functions (GetSystemTimes, GlobalMemoryStatusEx, GetDiskFreeSpaceExW, GetProcessTimes / GetProcessMemoryInfo, GetNetworkConnectivityHint, GetSystemPowerStatus, WTSQuerySessionInformationW logon time). Every 2 s only while the window is visible; never logged, stored or sent.
  - `gui\qml\` (19 QML files + qmldir): the orb is a line-by-line port of the mockup's canvas engine; HUD rings, perspective grid, glass panels, conversation (Concept A's section at B's positions), dock, Approval card, Typed-YES card, Activity / Approvals / Settings pages. All text is plain text; no URL, no network, no rich text.
  - `gui\fonts\` — Michroma, Sora, Manrope, Chakra Petch, JetBrains Mono (Google Fonts repository, SIL OFL; licences included). No font is loaded from the network.
  - `test_sammi_gui_bridge.py` — 231 offline checks (runner v6).
  - `requirements.txt` — added `PySide6-Essentials==6.11.3` (installed for Python 3.14).
- **Accepted files changed: NONE.** `sammi_runtime.py`, `sammi_core.py`, `main.py`, `interaction.py`, `wake.py`, `mic.py`, `vosk_confirmation.py`, `brain.py`, `permissions.py`, `action_log.py`, `file_move.py`, `local_asr.py` and the golden file are byte-identical to their M10 hashes. The only changed pre-existing files: `requirements.txt` (one line), this file and HANDOFF_NEXT_PHASE.md.
- **Decisions finalized:** D11-2 PySide6-Essentials 6.11.3 pinned; D11-3 the app hosts the unchanged SammiRuntime (the console runtime and main.py stay; app and console runtime share the runtime mutex, never both); D11-4 HKCU Run + typed YES + 20 s delay (left OFF for Umer to decide); D11-5 (a) /mic and sensitive voice confirmation terminal-only; D11-6 buttons for YES_NO/PERMISSION, exact typed YES for typed kinds; D11-7 typing mutes (M10); D11-8 lock pauses / unlock resumes only if the lock paused it — implemented in the GUI layer without changing sammi_runtime.py (the log records the pause as `USER_KEY`); D11-9 memory only; D11-10 orb from state only; **D11-11 deferred to M12** (main.py is byte-pinned by accepted tests); D11-12 close hides to tray; D11-13 run from source; D11-15 second start brings the window to the front; monitoring in scope with real values; both Mute/Listen buttons kept; remaining screens drawn in the Reactor style.
- **Deviations from the mockup** (all documented in the implementation record): wake readout "Sherpa · local" instead of "Vosk · local" (correct engine); Network readout 29 px right and the state readout 14 px lower (the mockup overlaps live values / the big state word there); "Demo values" → "LIVE · 2 S"; one added row VOICE in "Leaves this laptop" (Edge TTS sends reply text — truthfulness); glass backdrop blur not reproduced; grain and glows approximated; native dark title bar; the core's Mute/Listen confirmations are status lines and not spoken in the window (the GUI only removes speech).
- **Verification (all actual output; logs in `_testing\m11_gui_20261125\`):**
  - Final chain `M11_B` (`m11_verification.ps1`): regression **4,796 / 0 / 3 / 0** (47 suites exit 0; = 4,565 + 231 new; runner blocked 0; log `_testing\logs\test_run_20261125_033558_m11_full_regression_M11_B`); golden 240/240 (hash `063A86B2…00BC` unchanged); mutants security 51/51, M7 24/24, M8 41/41, M9 17/17, M10 25/25, **M11 25/25** (+ controls); E2E 46/46 ×2; E2E mutants 7/7 caught. (Earlier run `M11_A`: 4,794 / 0 / 3 / 0 with the 229-check version of the suite; same mutant results.)
  - M11 mutation development: the first run left 2 survivors (`buttons_answer_typed`, `closed_window_ignored`) = two real test gaps; both tests were strengthened and both mutants are now killed.
  - QML harness (`m11_qml_harness.py`, real Main.qml + fake backend): 12 scenarios (5 orb states, disabled, approval card, typed card, settings, activity, approvals, minimum size) with **0 QML warnings**, ~59 fps, 1–2 % of the PC's CPU while animating; screenshots in `shots_final\`.
  - Live check on the REAL app (`m11_live_check.ps1`, Windows UI Automation, real runtime and microphone, voice replies off during the test): **23 / 23** — start → LISTENING by itself; one process (hidden-console child); Mute → MUTED; typed-YES card opens, the command field is read-only while it is open, lower-case `yes` does nothing, Cancel closes it and nothing is written to the action log; Listen → LISTENING; X hides to tray and SAMMI keeps listening; a second start brings the window back and exits; synthetic screen lock → MUTED, unlock → LISTENING; typing while listening mutes first; `--quit` stops cleanly in 0.6 s.
  - Startup check (`m11_startup_check.ps1`, REAL HKCU Run value): **11 / 11** — `yes` refused, exact `YES` writes the exact value, the Run command starts SAMMI tray-only and the runtime listens 21 s later, `--quit`, removal with `YES` (registry back to its state before the test).
  - Exclusivity (`m11_exclusive_check.ps1`, real mutex): **5 / 5** — app refuses while a runtime holds the lock (FAILED ALREADY_RUNNING, exit 2, no microphone opened), console runtime cannot take the lock while the app runs, lock free afterwards.
  - Monitoring (`m11_sysmon_check.py`): **12 / 12** — memory, disk, own memory and battery match independent Windows sources; one sample 0.2 ms.
  - M10 real-Windows checks re-run (unchanged files): `m10_native_check.py` **15 / 15** (results_4), `m10_live_auto.py` **15 / 15** (results_5).
  - Real backend run attached to a shell: no QML or Python warning (only Vosk's own model-loading lines on stderr).
- **Bugs found and fixed during M11 (before the final chain):** `--quit` took ~7 s (the local server read the command only on a late readyRead) → reads buffered data at once (0.6–1.1 s); fractional CSS font sizes → Qt point sizes; QML property / id name clashes; MultiEffect mask parameters (alpha used linearly); a single card Loader could build the wrong card for a moment → one Loader per card type; cards restart their 0.5 s lock per question id.
- **Known limitations:** /mic and the sensitive voice confirmation are terminal-only; some core texts keep terminal wording; `python main.py` is not single-instance (D11-11 deferred); when the console runtime already runs, the app window shows the runtime's "this one will close" message but stays open until quit; SAMMI's process uses ~650 MB while listening (local speech models, as in M10); started with `python` from a terminal, closing the terminal ends SAMMI (use `pythonw`).
- **Manual testing still required (Umer):** real voice "Hey SAMMI" with his accent, audible speech, real Win+L lock/unlock, sleep/resume, microphone unplug, tray menu with the mouse, a real sign-in start (optional), and the visual comparison with the approved mockup — checklist `_testing\m11_gui_20261125\M11_USER_LIVE_TEST.md`.
- **Hashes:** `_testing\m11_gui_20261125\M11_HASHES_20261125.txt` (new/changed files, the unchanged accepted modules, the M11 tools, the unchanged approved mockup `9CE92B95…4DDE`).
- **Voice fix after Umer's first live test (2026-11-25, later; requested by Umer: "click mic again and again", "said time, shows dame"):**
  - Diagnosis (actual measurements, numbers only): the microphone works (Umer's voice reaches SAMMI at RMS 3,000–5,800; on this HP EliteBook a quiet room reads ~0.5 because of the laptop's noise reduction — normal). SAMMI's Activity page showed "I heard 'Hey SAMMI' but no command" twice and a command heard as "dame"; Umer then pressed Mute/Listen to retry (log: `LISTEN_ENDED stopped / USER_KEY` pairs). Umer's own consented M8 clips (`_testing\m8_fix_20261116\voice_umer`) replayed through the REAL wake pipeline in real time (`umer_replay.py`, scratch) reproduced it: (1) the wake word is often recognised just before "Hey SAMMI" is over, so the command recording began with ~0.1 s of "…mmy" and his natural pause ended the recording → "no command" (wake_01: 3/3); (2) the command clean-up `local_asr.clean_command` snapped different real words: "what's the time/date/name/problem" → "what's the volume", "start/keep listening" → "stop listening", "slash wake on" → "slash wake off", "go to slack" → "go to sleep".
  - **Accepted modules changed (necessary, requested):** `wake.py` (only `_command_stage`: speech that starts in the first 0.3 s and lasts ≤ 0.2 s before 1 s of quiet is the leftover of the wake phrase and is dropped; the 4 s start limit still counts from the cue; constants `WAKE_TAIL_SECONDS = 0.3`, `WAKE_TAIL_CHUNKS = 2`) and `local_asr.py` (a snap now also needs a word-by-word match: same word, a near-miss of the same word ≤ 0.4, a split/merged word of similar length ≤ 0.5, or a filler word; `WORD_SNAP_MAX_RATIO`, `SPLIT_SNAP_MAX_RATIO`, `SNAP_FILLER_WORDS`). Every M8 mutant text, the audio rules (memory only, no file, no network) and the fresh-command-stream design are unchanged. New hashes: `wake.py` `3008E46D…DEDE` (was `EF41EF16…EEBE0`), `local_asr.py` `47602EF2…3966` (was `44965C65…8AB2`). Backup of the six touched files: `_testing\backups\voice_fix_20261125_081226`.
  - **Tests:** `test_wake.py` section J (+8), `test_local_asr.py` A3 (+6), `test_sammi_gui_bridge.py` pins the two new hashes (+1); the `wake.py` hash pin in the accepted `test_sammi_runtime.py` was updated to the new hash with the old one recorded in a comment (the M10 "no recorder change by the runtime" statement still holds). M11 planted bugs +6 (`wake_tail_ends_command`, `wake_tail_any_length`, `wake_tail_any_time`, `snap_word_rule_removed`, `snap_missing_word_guessed`, `snap_any_word_swapped`), all killed.
  - **Results:** Umer's clips, wake + 1.5 s pause + command: 14/15 correct (was 11/15; the miss is a "Hey SAMMI" the engines do not recognise at all). Chain `M11_VOICEFIX`: regression **4,811 / 0 / 3 / 0** (47 suites exit 0; log `_testing\logs\test_run_20261125_081831_m11_full_regression_M11_VOICEFIX`); mutants security 51/51, M7 24/24, M8 41/41, M9 17/17, M10 25/25, **M11 31/31** (+ controls); E2E 46/46 ×2; E2E mutants 7/7 caught.
  - **Still open (needs Umer's decision, NOT implemented):** saying "Hey SAMMI, what's the time" in ONE breath can still lose the first words when the wake word is recognised late (Umer's clip: "what's the volume" → "yout"), because the accepted M8 design (test_wake.py D and I) records the command only from a fresh stream after the cue and never uses wake-stream audio. Fixing it means changing that accepted design (keep the audio after the wake phrase). → **Decided and done in the smooth-conversation fix below.**
- **Smooth-conversation fix (2026-11-25, afternoon; Umer: "I want smooth conversation… see how others who build Jarvis do it", with a 43 s screen recording):**
  - **What the recording showed** (frames + the runtime log; the recording's audio held only SAMMI's own voice, not Umer's): at ~5 s SAMMI heard "open prom" (most likely "open chrome") → "I could not find an app with that name in the Start Menu."; for the remaining ~35 s Umer kept saying "open YouTube / open Chrome" while SAMMI waited for "Hey SAMMI" again (orb "Say Hey SAMMI", no reply). Earlier the log shows 12 Mute/Listen pairs between 13:49 and 13:54 (retries). Two earlier "I heard 'Hey SAMMI' but no command" replies were also on screen.
  - **Umer's decision:** his request ("please fix this… I want smooth conversation") answered the open M8 question → change the "fresh recording only" design.
  - **Other assistants (checked, one web search):** the common pattern is wake word → VAD end-of-turn → a follow-up window that keeps listening after a reply without the wake word (OVOS "hybrid listen" timeout, Halo's follow-up gate, Home Assistant users asking for the same). SAMMI now does the same, locally.
  - **1. Follow-up window (`wake.py`):** after a spoken COMMAND was handled and SAMMI has finished speaking (+ the existing 1 s pause), SAMMI listens `FOLLOW_UP_SECONDS = 6` s for the next command without "Hey SAMMI" (window cue: "Say your next command (no “Hey SAMMI” needed)"). Silence, a filler ("uh", "hmm") or a closing word ("thanks", "never mind", "ok", "stop"…) quietly returns to waiting for "Hey SAMMI" — no "no command" message. Only after a COMMAND; never after Mute / a key / an error; not when the next listen starts > `FOLLOW_UP_MAX_GAP_SECONDS = 180` s later (e.g. after a long approval); automatic only with the real clock (tests opt in). A follow-up command is handled exactly like a command after "Hey SAMMI" (from_voice=True, every voice restriction, never an approval).
  - **2. One-breath commands (`wake.py` + `local_asr.py`):** when the local transcriber is installed (the app), the command is recorded from the SAME open stream (reopening the microphone loses ~0.14 s here — measured 5×: 0.129–0.140 s — which garbled one-breath commands in the replay) plus the last 2 s of wake-stage audio (`WAKE_PREFIX_CHUNKS = 20`, memory only). `local_asr.transcript_after_wake` keeps ONLY the words after the LAST wake phrase (also the measured near-misses "hey ammy", "hease emy"); words before it (TV, other people) are thrown away; when the text holds no wake phrase, only the fresh recording is used (the M8 way). Without the local transcriber (Vosk fallback, tests) the M8 two-stream path is unchanged. Small extra: the "open" verb fix also accepts "oen"/"opn".
  - **Measured with Umer's own clips (real pipeline, real time):** one breath ("Hey SAMMI" + command, no pause): **12/13** usable when the wake word is recognised (exact or app-matched, e.g. "open chrom" → Chrome; the miss is "open groom"); with the fresh recording only (before) 2/13 were lost ("no command") and 2 carried wake-phrase leftovers ("hease emy open chrome"); 1 clip's wake word is not recognised by either engine. With a 1.5 s pause: 14/15 (unchanged). Follow-up without the wake word: 4/4 ("what's the volume", "open chrome", "tell me a joke", and one starting 4.5 s late); silence → back to the wake word, then "Hey SAMMI, open chrome" worked.
  - **Not fixed (known):** "chrome" heard as "prom"/"groom" in Umer's accent is not matched to Chrome (the accepted app matching in tools.py allows 1 typo); with the follow-up window he can simply say it again at once. A wake phrase the engines do not recognise at all (1 of Umer's clips) still needs a second try.
  - **Tests:** `test_wake.py` K (+27: one breath, prefix bound, after-wake failure, key stop, M8 path kept without the local transcriber, follow-up command / silence / closers / engine failure / Mute / late start / waits for SAMMI's speech / arming rules / app wiring), `test_local_asr.py` E (+14), `test_sammi_gui_bridge.py` (+6: follow-up cue, view, Mute clears it). Hash pins updated (old ones recorded in comments): `wake.py` `BC20C10C…C1AA` (was `3008E46D…DEDE`), `local_asr.py` `338EAD8A…1BD2` (was `47602EF2…3966`). M11 planted bugs +12 (after-wake ×3, one-breath ×2, follow-up ×6, bridge ×1), all killed — the first run showed one survivor (`follow_up_no_speech_gate`: the test compared absolute clock values), the test was fixed and then killed it. Every M8 mutant text is unchanged and still applies.
  - **Results:** chain `M11_SMOOTH`: regression **4,858 / 0 / 3 / 0** (47 suites exit 0; log `_testing\logs\test_run_20261125_142559_m11_full_regression_M11_SMOOTH`); mutants security 51/51, M7 24/24, M8 41/41, M9 17/17, M10 25/25, **M11 43/43** (+ controls); E2E 46/46 ×2; E2E mutants 7/7 caught. SAMMI restarted with the fix (pid 3064, LISTENING 14:32:36). Not yet tried with Umer's live voice.
- **Pause fix + short app reply (2026-11-25, ~15:00; Umer: "after Hey SAMMI I take a break, and 5–6 s later it says 'I heard Hey SAMMI but there is no command'… and when Chrome opens it should not say 'if it does not open tell me'; it should say 'open Chrome'; don't talk much"):**
  - **`wake.py`:** after "Hey SAMMI" SAMMI now waits **10 s** for the command (`COMMAND_START_SECONDS`, was 4 s). "Hey SAMMI" without a command is **never answered** any more: `listen(quiet_no_command=True)` (the default) simply goes back to waiting for "Hey SAMMI" within the same 30-minute session (MSG_NO_COMMAND is no longer spoken or shown by the app; the core and runtime are unchanged — they just never receive NO_COMMAND). A command that starts late still gets ≥ 6 s (`COMMAND_SPEAK_SECONDS`; the 8 s limit is counted from 2 s before the speech starts); only the last 1 s of quiet before the command is kept (`COMMAND_PREROLL_CHUNKS = 10`). A bug found by the new tests and fixed before delivery: the 8 s limit counted from the cue cut a command that started after 8 s.
  - **Reply texts:** opening an app or site now says just **"Opening Chrome."** / "Opening YouTube." (`app_control.open_developer_app`, `tools.run_action`, `tools.open_installed_app`); failures keep their failure text. "Opening" (not "Opened") because SAMMI only knows Windows accepted the start command.
  - **Tests:** `test_wake.py` L (+10) and the M8 recording tests moved to the 10 s limit (scripts lengthened; they run with `quiet_no_command=False` to check the recording itself, section L checks the app default); `test_installed_apps.py` +2 and its "old tools.py block" hash pin updated (old `8a8d126b…6abc` → `68af9419…6c5d`, two reply texts only); `test_app_control.py` expects "Opening Chrome."; hash pins of `wake.py` → `9CD2DD2B…004B` (was `BC20C10C…C1AA`). M11 planted bugs +6 (all killed; the first run showed one survivor, `quiet_rounds_renew_session` — the test's audio ran long enough to time out anyway; the test was tightened and then killed it).
  - **Measured with Umer's own clips:** "Hey SAMMI" + **6 s pause** + command: **14/15** correct (the miss is the clip whose wake word is never recognised); "Hey SAMMI" and then nothing for 12 s: nothing said, back to "Say Hey SAMMI".
  - **Results:** chain `M11_PAUSE`: regression **4,870 / 0 / 3 / 0** (47 suites exit 0; log `_testing\logs\test_run_20261125_145611_m11_full_regression_M11_PAUSE`); mutants security 51/51, M7 24/24, M8 41/41, M9 17/17, M10 25/25, **M11 49/49**; E2E 46/46 ×2; 7/7. SAMMI restarted (pid 5000, LISTENING 15:03:31). Not yet tried with Umer's live voice.
- **Status: M11 — IMPLEMENTATION COMPLETE / AWAITING USER ACCEPTANCE. NOT accepted.** M12 (Final Integration and Acceptance) NOT started.

## Gmail sending (OAuth), email by voice and 30-second commands (2026-11-26; IMPLEMENTED / AWAITING USER ACCEPTANCE — NOT accepted)
- **Why (Umer, 2026-11-26, with screenshots):** "write an email for me" by voice → SAMMI asked what it was about, then refused ("drafts can only be created … by typing"); his spoken sentence about his leave also looked cut off. Umer chose **Gmail API OAuth ("Tareeqa 2")**, not an App Password, approved the plan ("Haan, shuru karo") and the download of `google-auth-oauthlib` 1.5.0 (+ `oauthlib` 4.0.1, `requests-oauthlib` 2.0.0; `google-auth` and `requests` were already installed with google-genai).
- **Backup before coding:** `SAMMI_backup_20261126_154817` (+ `_SHA256.txt`, 139 files).
- **What changed:**
  - **`gmail_send.py` (new):** permission scope **`gmail.send` only** (setup refuses a sign-in that granted anything else). `/gmail setup` opens Google's own sign-in page (installed-app flow, loopback, PKCE, 5-minute limit). Only the **refresh token** is stored, in **Windows Credential Manager** (`SAMMI/Gmail`, via ctypes); the access token lives in memory only. The client file `gmail_client_secret.json` (gitignored) is checked: Desktop-app client, Google's own sign-in and token addresses only. Sending is ONE HTTPS request to `gmail.googleapis.com`; an expired access token gets one retry after Google refused it (nothing was sent); a send with no answer is **UNKNOWN** and never retried; a header line break is refused. **Tests can never use the real Gmail:** only `main.py`, `sammi_gui.py`, `sammi_runtime.py` and `gmail_send.py` are live entry points; everything else gets an off-vault that reads and writes nothing.
  - **`sammi_core.py`:** `/gmail setup` (typed only, audited GRANT), `/gmail status`, `/gmail disconnect` (also by voice, audited REVOKE, also revokes at Google); `/draft send N`; `handle_draft_send` = action **`send_email:gmail`** (kind `send_email` was already SENSITIVE in the accepted permissions.py: asked every time, never remembered, write-ahead log). It shows the FULL email, asks, and sends only the shown version (content fingerprint) within 120 s. Logs hold only the action id and outcome, never the address, subject or body. Spoken: `/draft send N` allowed (the click is still needed); other spoken draft commands still refused (new refusal text).
  - **`tool_executor.py` / `tool_registry.py`:** `write_email` now works **by voice**; the email is shown on screen, never spoken; **a spoken address is never used** (the address is always typed); with Gmail connected the Send question follows at once, otherwise it is saved as a draft with the hint to run `/gmail setup`. New tool `send_draft` (14 tools). Router rules: email works by voice; call write_email at once when the topic is given; never ask for the address; never claim it was sent.
  - **`drafts.py`:** parses `/draft send N`; help lines updated.
  - **`wake.py`:** a command may last **30 s** (was 8 s; still ends after 1 s of quiet). In a room so loud that quiet can never be detected (3 × room noise above the 1500 cap) the old **8 s** limit stays (`LOUD_ROOM_MAX_SECONDS`), so SAMMI never waits 30 s there.
  - **GUI (QML, not hash-pinned):** the Gmail send card shows **"Send"** instead of "Yes" (`ApprovalCard.qml`); the "Leaves this laptop" panel has a GMAIL row (`LeftColumn.qml`). QML harness: 0 warnings.
  - **`GMAIL_SETUP_GUIDE.md` (new):** Umer's step-by-step Google Cloud steps (project, Gmail API, consent screen External + **In production** to avoid the 7-day expiry of testing apps, Desktop client, JSON → `gmail_client_secret.json`, `/gmail setup`, first test).
- **Tests:** `test_gmail_send.py` (new, 47 offline + 3 with `--live-vault`: a Credential Manager round trip on a separate unique test entry; the regression runner blocks Windows API calls from tests, so that part is opt-in). `test_brain_router.py` 108 → 131 (voice email, the whole Send flow with a fake Gmail: yes / no / no answer / unknown / failed / changed draft / late click / not connected; `/gmail` commands; router rules). `test_drafts.py` +1, `test_main_drafts.py` (2 checks reworded), `test_wake.py` +1 net (30 s, late start 28 s, 12 s kept whole, loud room 8 s). `test_terminal_golden.py`: the golden file was NOT rewritten; three approved text changes are listed in `INTENDED_CHANGES` and applied before comparing. Hash pins: `wake.py` `8D95EC70…C2A6` (was `9CD2DD2B…004B`) in test_sammi_gui_bridge.py and test_sammi_runtime.py; `sammi_core.py` `6B36CDA2…0A0E` (was `CDF40971…E6FC`).
- **New planted-bug set `gmail_mutation.py`** (`..\_testing\gmail_20261126\`): **22/22 killed** + control. Two mutants of the accepted M7 set were briefly "not applied" because `handle_draft_send` repeated two lines of `handle_draft_open`; the send code now uses its own names, and M7 is 23 killed + 1 not applied (the old one-line voice refusal no longer exists; `voice_draft_commands_acted` covers it). M8's "no 8 s limit" mutant no longer applies (the line changed on purpose); `command_limit_removed` / `command_limit_8s_again` cover it.
- **Live Gemini probe** (`email_router_probe.py/.log`, nothing executed): 6/6 as intended — "write an email for me" → one question "What should the email say?"; the topic → write_email with `to` empty; "send my second draft" → send_draft(2); "what is an email" → plain answer.
- **Regression driver:** `..\_testing\gmail_20261126\gmail_verification.ps1 -Tag <new tag>` (= Phase 1 chain + test_gmail_send.py + the Gmail mutation set). Results: see HANDOFF section 43.
- **Later the same day:** Claude did the Google Cloud setup and the sign-in in Umer's Chrome at his request (project `sammi-515911`, `gmail.send` only, app in Testing with Umer as test user → re-sign-in about every 7 days); test email arrived; **Umer's live SAMMI send PASSED 17:48** (log `send_email:gmail` PENDING → SUCCESS). Not formally accepted yet.

## One-click screenshot switch-on (2026-11-26, after Gmail; IMPLEMENTED — NOT accepted)
- **Why (Umer):** "screenshot ke liye likhna pare ga q" — a spoken "take a screenshot" said "Screenshots are off. Type /screenshot on".
- **What changed (`sammi_core.py`, `tool_executor.py`):** while screenshots are off, any screenshot request (typed, spoken, the window's button, the brain) asks ONE question "Turn screenshots on?" (the same privacy warning as before) as a **YES_NO card = one click on Yes** in the window, a typed `yes` in the terminal. Only exactly "yes" (any case) switches on (audited GRANT, write-ahead, as before) and the screenshot is taken at once (TRUSTED capture). "No", an empty answer, "y" or no answer → nothing captured, the request is logged DENIED exactly as before, reply "Screenshots are off, so I did not take one." `/screenshot on` asks the same one-click question (was a typed YES). Voice still can never answer it (the listener is off while a question is open). `/screenshot off`, `/untrust`, `/permission-reset` unchanged.
- **Tests:** `test_main_screenshot.py` A/B/F rewritten for the new flow (+5: one click switches on and captures, audit order GRANT → TRUSTED, no question afterwards, 'YES' counts, GRANT not loggable → stays off); `test_sammi_core.py` (+1: the screenshot question is YES_NO). `test_terminal_golden.py`: the "screenshot" session's flow changed, so it is compared with a separate one-time recording `golden/terminal_golden_overrides_20261126.json` (`OVERRIDE_REASONS`, refuses to overwrite); the original golden file is untouched. The accepted E2E #13 ("/screenshot" while off → spoken "Screenshots are off", DENIED row) still holds. 3 new planted bugs in `gmail_mutation.py` (set `shot`): any answer enables / 'no' still enables / refusal not logged — all killed. `sammi_core.py` hash `A8CCAF88…D144`.
- **Not done:** Umer's live test. (18:09 Umer said "screenshot lo" and it was captured — screenshots were already on, so the card itself was not seen live.)

## Voice smoothness, step 1 (2026-11-26, Umer: "Yes, start"; IMPLEMENTED — NOT accepted)
- **Measured first** (`..\_testing\smooth_20261126\measurements.txt`): Edge TTS needs **1.1–3.2 s** to make even "Opening YouTube." (a new internet connection every time) — the biggest delay; Windows player start 0.03–0.09 s; Canary ~0.25 s; Gemini ~0.8 s.
- **1. Phrase cache (`voice_fast.py`):** SAMMI's FIXED short replies (`sammi_core.fixed_speech_phrases()`: "Opening <app/site>." for the developer list, "Screenshot saved.", "Sorry, I didn't catch that.", "Screenshots are off, so I did not take one.", "Okay, I will not do that.", "I could not confirm that, so I cancelled the action.") are made once in a background thread at start (`voice_fast.prewarm`, only in the real app: `gmail_send.live_allowed()`), kept in `%TEMP%\sammi_tts_cache`, and played at once. Only phrases listed by prewarm can ever hit (a file planted in the folder is ignored), per voice; never chat text, names or anything Umer said. Offline at start → those phrases are simply spoken the normal way. Measured: "Opening YouTube." first sound **1.12 s → 0.000 s**; the first warm-up takes ~29 s once (background), later starts find the files.
- **2. Pause after SAMMI speaks (`wake.py`):** `SPEECH_PAUSE_SECONDS` **1.0 → 0.4 s** (the player returns only after the sound ended; 0.4 s covers the sound card buffer and room echo). The follow-up window opens 0.6 s sooner.
- **Not changed (yet):** the 1.0 s of quiet that ends a command (shortening it risks cutting Umer's sentences; a smarter end-of-turn model needs a download), Gemini answers and other non-fixed replies still wait ~1.1–1.3 s for Edge TTS (a local voice would remove that; needs a download and Umer's choice of voice), "SAMMI stop".
- **Tests:** `test_voice_fast.py` +8 (cache), `test_wake.py` (pause 0.4 s), `test_brain_router.py` +2 (warm-up never in tests; real app uses only the fixed list). Hash pins: `wake.py` `CFA80F03…61BD`, `sammi_core.py` `4A278BBA…70CC`. Planted bugs (set `smooth` in `gmail_mutation.py`): cache serves any text / warm-up in tests / pause back to 1 s — all killed. Chain: tag `SMOOTH1`. Umer tested ~18:40: "haan sahi chal raha hai".

## Voice smoothness, step 2: laptop voice "Jenny" (2026-11-26 evening; IMPLEMENTED — NOT accepted)
- **Umer's choices:** "Yes, start" → downloaded both candidates (approved): Piper `vits-piper-en_GB-jenny_dioco-medium` (64.1 MB, SHA-256 of the archive `A0888024…20C5`) and Kokoro `kokoro-int8-en-v0_19` (98.5 MB, `C9F0DD39…08BD`) from github.com/k2-fsa/sherpa-onnx releases into `Downloads\SAMMI_TTS`.
- **Blocker found:** SAMMI's sherpa-onnx **2.0.1** no longer turns English text into speech sounds (espeak-ng removed upstream, licence; error "no frontend available"). Umer chose the **separate small setup**: `Downloads\SAMMI_TTS\venv` with `sherpa-onnx==1.13.8` (+ core, ~18 MB, PyPI). SAMMI's own Python and sherpa-onnx 2.0.1 (wake word, Canary) are untouched.
- **Measured (nothing played):** Jenny load 1.8–2.6 s; "Opening YouTube." 0.08–0.11 s, "What should the email say?" 0.10 s, a 7 s answer 0.7 s (first piece 0.25 s). Kokoro: 3–5 s for a short line, 12–13 s for 7 s of speech → rejected. Umer heard Jenny and Sonia back to back on the laptop and chose **Jenny**. Kokoro folder deleted.
- **How it works (`local_tts.py`, `local_tts_worker.py`):** started in the background at SAMMI start (only in the real app, next to the warm-up); model files SHA-256 pinned (`MODEL_FILES`); the worker runs `-I` in the venv, gets one sentence piece per JSON line, writes a WAV into a private temp folder (names checked), SAMMI plays it with `winsound` and deletes it; the next piece is made while the current one plays. `sammi_core._speak` uses Jenny when ready and not in Urdu mode; any failure before the first sound → the online voice (Edge Sonia, with the phrase cache) for the rest of the session; a failure after some pieces just stops (nothing said twice). `SAMMI_VOICE_ENGINE=edge` in .env switches Jenny off. `SammiSession.close()` stops the process. Reply text no longer goes to the online voice service while Jenny works.
- **Tests:** new `test_local_tts.py` (34, fake process: request checks, file pins, start/stop, piece order, file cleanup, failure before/after first piece, timeout, fallback in `_speak`, Urdu, start only in the real app). `test_brain_router.py` F1d +1 (Jenny starts only in the real app; this test hung once because the real worker started inside it — fixed by faking the start). `sammi_core.py` hash `6FA344D0…B29F`. Planted bugs (set `jenny`): hash unchecked / repeats after a partial failure / files kept / not isolated / worker writes anywhere — 5/5 killed. Regression driver now includes `test_local_tts.py`. Chain: tag `JENNY1`.
- **Licence note:** Jenny dataset licence "see https://github.com/dioco-group/jenny-tts-dataset" (personal use).
## Smart end-of-turn and "SAMMI stop" (2026-11-26 night; IMPLEMENTED — NOT accepted)
- **Umer's choice:** "aage ka kaam shuru karo" → asked which open speed step → **"Both, one after another"** (the option named the ~10 MB download). Backup before coding: `SAMMI_backup_20261126_213536` (+ `_SHA256.txt`, 147 files). Evidence: `..\_testing\turn_stop_20261126\`.
- **Smart end-of-turn (`turn_end.py`, hooks in `wake._command_stage`, `_follow_up_stage`, `_listen`):** Silero VAD `Downloads\SAMMI_VAD\silero_vad.onnx` (643,854 bytes, SHA-256 `9E2449E1…1FD6`, from the k2-fsa `asr-models` release) runs in SAMMI's own sherpa-onnx 2.0.1 (~1 ms per 100 ms chunk). After 0.45 s of VAD quiet SAMMI makes the text with the SAME transcriber the command would get (one-breath: `transcript_after_wake` with the 2 s prefix), padded with 5 copies of the quietest chunk (measured: without padding Canary changed the words on 4/10 clips). Finished words → the command ends now and that text is reused (no second transcription). Unfinished (last word "and/the/to/my/…", or a dictation start "write/email/send/note/remind…") → keep listening, up to 1.8 s of quiet (old: 1.0 s). Speech again → cancelled. Any failure / no text → the old 1.0 s rule exactly. Only in the real app (`sammi_core._smart_turn_detector`); `SAMMI_SMART_TURN=off` in .env = old behaviour. The planned ~8 MB Pipecat turn model was NOT used: it needs onnxruntime + numpy (~60 MB more packages); SAMMI's own Canary words answer "is it finished?".
- **Probe (`turn_probe.py`, Umer's 10 far clips, real VAD + Canary):** recording stops 0.3–0.5 s sooner on normal clips and 1.3–2.2 s sooner where room noise kept the loudness rule from seeing quiet; same text 8/10 (the 2 others are noisy clips with a second mumble segment where Canary itself is unstable: "take a screenshot" vs "take a screen shirt …", "what is …" vs "words what is …").
- **"SAMMI stop" (`barge_in.py`):** while SAMMI speaks AND wake mode is on (real app only: `sammi_core._barge_switch`; plus `mic.live_audio_allowed()`), the microphone is open only for the duration of the speech. Two local detectors: the wake keyword model with ONLY "▁SA M M Y ▁ST O P" / "▁SA M M I ▁ST O P" (threshold 0.30 > wake 0.25), and Parakeet 110M (`local_asr.transcribe_pcm`) on a rolling 1.5 s window every 0.5 s while there is sound, looking only for "sammy/sammi stop". A hit sets one flag; Jenny (`local_tts._play_wav`: async PlaySound + 20 ms polling), Edge (`voice._play_mp3`: MCI play + polling, used only when barge_in is loaded) and `voice_fast` stop; unplayed Jenny pieces are deleted in the background. Screen shows "(stopped speaking: you said 'SAMMI stop')". Never transcribed for use, shown, logged or sent; never a command or an approval. `SAMMI_BARGE_IN=off` switches it off.
- **Probes:** `stop_probe2.py` (Jenny voice as echo): keyword only 3/4 caught, keyword + 110M **4/4 caught, 0/16 false stops** on SAMMI-style replies ("Sammy is listening.", "Please stop the music, Sammy said.", "The bus stop …"). `play_stop_check.py` on the laptop: Jenny stopped 0.03 s after the request, Edge 0.03 s; a normal Edge play ran fully (4.25 s).
- **Tests:** new `test_turn_end.py` (59) and `test_barge_in.py` (49). `test_brain_router.py` F1d: the real-app session now also stubs the VAD and restores the stop switch (the runner had blocked a `sherpa_onnx` import there, run `TURNSTOP1`). Hash pins updated: `wake.py` `56F62484…7DF4` (test_sammi_runtime, test_sammi_gui_bridge), `sammi_core.py` `74F9EB9B…33AE`. Planted bugs in `gmail_mutation.py`: set `turn` 5/5, set `stop` 7/7 killed. Changed lines were kept away from the M8/M11/jenny mutant patterns (one wake.py line moved back after `TURN_BASE`, one local_tts cleanup rewritten after `TURNSTOP1`). Regression driver now also runs the two new suites.
- **Chain `TURNSTOP2` (22:08–22:15):** 52/52 suites exit 0 (5,095 checks), no runner blocks, SECURITY 51/51 + control, M7 23 + 1 not applied, M8 40 + 1 not applied (both known), M9 17/17, M10 25/25, M11 49/49, GMAIL 22 + shot 3 + smooth 3 + jenny 5 + turn 5 + stop 7, E2E 46/46 ×2, E2E mutants 7/7. (`TURN_BASE` overlapped with the coding and is not a clean baseline; its suites ran before the first edit and were all green.)
- **Not done:** Umer's live test (a short command should be answered sooner; "SAMMI stop" during a long answer on the laptop speakers — watch for false stops).
- **Live test (2026-11-26 ~22:24):** Umer tested both and said "haan test kar liya, sahi chal raha hai" (works fine). Not formally accepted.
- **ACCEPTED by Umer (2026-11-26 ~22:31):** "Yes, accepted" (smart end-of-turn + "SAMMI stop").

## Dexter plan, Phase A: SAMMI on the taskbar (2026-11-27; IMPLEMENTED — NOT accepted)
- **Umer:** "Dexter plan shuru karo" (plan `DEXTER_PLAN_20261127.md`, D1-D7 approved earlier). Backup before coding: `SAMMI_backup_20261127_034709` (+ `_SHA256.txt`, 155 files; the only hash difference was `sammi_runtime.log`, held open by the running SAMMI). Baseline chain `DEXA_BASE`: suites 53/53 exit 0, finished 03:48:53, before the first code edit.
- **Already there from M11 (unchanged):** tray icon with Show / Mute / Settings / Quit, close button hides to the tray, single instance (a second start brings the window to the front), start-with-Windows switch (`sammi_startup.py`, one HKCU Run value, typed YES / one click on the card).
- **What was missing:** SAMMI runs as python.exe, so Windows grouped its window under "Python" (Python icon), there was no SAMMI shortcut or icon file, and "Pin to taskbar" would have pinned plain Python.
- **New `sammi_shortcut.py`:** one Windows app identity `SAMMI.Desktop` (AppUserModelID). `set_process_app_id()` (never raises); `link_spec()` = pythonw.exe `"<SAMMI>\sammi_gui.py"` (no --startup, so a click shows the window), work folder = SAMMI, icon `gui\sammi.ico`, identity; `create` / `status` / `remove` for `<Start Menu>\Programs\SAMMI.lnk` and `<Desktop>\SAMMI.lnk` (current user only, no admin rights; remove deletes only a SAMMI.lnk that carries SAMMI's identity); `ico_bytes` / `parse_ico` / `render_png` / `build_icon` (the tray orb, 9 sizes 16-256 as PNG, drawn locally with Qt). CLI: `python sammi_shortcut.py status | create | remove | icon`. Errors are fixed text without paths.
- **`sammi_gui.py`:** calls `sammi_shortcut.set_process_app_id()` before `QApplication` (the window and the pinned shortcut share the identity); never writes shortcuts itself. Not hash-pinned.
- **New `gui\sammi.ico`** (73,880 bytes, 9 PNG images).
- **Done on the laptop (2026-11-27 ~03:52):** both shortcuts created (`python sammi_shortcut.py create` → Start Menu and Desktop "present"); a real write + read-back through the Windows shell matched target, arguments, icon and identity. Windows' app list (`shell:AppsFolder`) shows "SAMMI" with id `SAMMI.Desktop`; `set_process_app_id()` → S_OK and reads back `SAMMI.Desktop`. SAMMI was quit and started FROM the new Start Menu shortcut at 03:53 (pid 3492, LISTENING, Jenny worker running). The taskbar button itself was not seen (a full-screen video covered the taskbar).
- **Tests:** new `test_sammi_shortcut.py` (44 checks; Windows shell, identity setter and icon renderer are fakes; the committed .ico is parsed). Regression driver `gmail_verification.ps1` now also runs it; `gmail_mutation.py` new set `shortcut` (7 planted bugs, all killed in a quick run).
- **Chain `DEXA1` (03:56–04:04):** 54/54 suites exit 0 (QUICK4's 53 + test_sammi_shortcut 44/0), SECURITY 51/51 + control, M7 23 + 1 not applied, M8 40 + 1 not applied (both known), M9 17/17, M10 25/25, M11 49/49, GMAIL 22 + shot 3 + smooth 3 + jenny 5 + turn 5 + stop 7 + **shortcut 7/7**, E2E 46/46 ×2, E2E mutants 7/7 caught. (`DEXA_BASE` was identical except the new suite; its GMAIL step already included the shortcut set, because the mutant table was edited before that step ran.)
- **Not done (needs Umer):** start with Windows is still OFF (it needs Umer's own yes); the taskbar pin is one right-click by Umer (Windows 11 blocks programs from pinning themselves); a laptop restart test.

## Dexter plan, overnight run: Phases C, B, D, E, I, F, G, H, K, L (2026-11-27 04:20-06:xx; IMPLEMENTED — NOT accepted)
- **Umer (HANDOFF 47):** all remaining phases in one overnight run, backup + chain per phase, roll back a failed phase; J (ChatGPT) waits for Monday. Evidence folder `..\_testing\dexter_20261127\` (RUN_NOTES.md = the full timeline). Driver `dexter_verification.ps1 -Tag <t> -Extra <dexter suites>` = the Gmail chain unchanged + the Dexter suites + `dexter_mutation.py`. Backups: START `SAMMI_backup_20261127_042133`, B `..._044036`, DEI `..._050450`, FG `..._052336`, H `..._053711` (each + `_SHA256.txt`, 0 mismatches; `sammi_runtime.log` is held open by the running SAMMI). Baseline `DEX_BASE` = DEXA1.
- **Phase C — writing:** `writing.py` (WRITING_RULES: tone by person, greeting, 4-8 sentences, closing, one paragraph because drafts allow no line breaks; `parse_edit` for "make it longer / more emotional / add that ... / translate to Urdu / rewrite it"; `too_thin` -> ONE expand pass; rewrite = `brain.compose`, a separate request with no history, no tools, never the address). `contacts.py` + `/contacts add|remove` (typed only; email via drafts rules; phone only with + country code, a local 0300... number is refused). `write_email` got `contact`; "email my mom" uses the address Umer typed into the book, then the normal Send card. An edit after the Send card makes a new draft + a NEW Send card. Live probe (real Gemini, nothing sent): 10/10 requests -> warm 4-6 sentence emails, router 0.8-1.2 s, rewrite 1.6 s (`writing_live_probe.log`; 2/10 added a mild filler sentence).
- **Phase B — personality:** `greeting.py`, `weather.py` (Open-Meteo, no key; only the city name / coordinates leave), `dexter_state.py` (`sammi_dexter.json`: style mixed, brief on, tips on, city). "good morning / evening SAMMI", "wake up", "I'm back" -> greeting by time of day with "sir" (D1); in the morning (4 AM-2 PM) the first one of the day is the morning brief (time, weather, one top headline, today's reminders; D2). The brief is also spoken once a day ~8 s after the real app starts (announcer thread, started from the first `next_turn()`, never in tests). A plain "hello / hi / salam" stays normal Gemini chat (the accepted tests use "hello" as their chat example). `/style mixed|sir|bro`, `/brief [now|on|off]`, `/city <name>` (changes typed only). Tool `get_weather`.
- **Phases D/E/I — control:** `desktop_control.py` (side by side, maximize, switch to, hide everything = Win+D, bring back = Win+Shift+M, media keys, volume keys up/down/mute/set; D3; `laptop_control.py` stays read-only), `store_apps.py` (fixed list of 17 Store apps incl. WhatsApp Desktop via `shell:AppsFolder\<id>`; Terminal / Quick Assist / Power Automate deliberately not listed), `site_search.py` (16 sites' own search pages + Google Maps directions), "play my music" = Music folder with VLC's own folder verb. tools.py: the 13 D4 sites in a NEW block at the end (`DEXTER_SITES`), the old part byte-identical. permissions.py: exact developer-trusted ids (`open_site:*`, `site_search:*`, `open_store_app:*`, `window_arrange:*`, `desktop_view:*`, `media_key:*`, `volume_change:*`, `play_music:vlc`); ids use "-" (the id rules allow no "_"). Tools `arrange_windows`, `media_control`, `change_volume`, `play_music`, `search_site`; `open_app` also opens Store apps.
- **Phases F/G — WhatsApp, proactive:** `whatsapp.py`: chat link / message link with the contact's number from the book only; sending = `send_message:whatsapp` (SENSITIVE: asked every time); after the click WhatsApp opens with the text and Enter is pressed ONCE only if WhatsApp's own program is in front twice in a row, else the text is left ready (D5). `reminders.py` (`sammi_reminders.json`, max 30, 7 days; "remind me at 9 to study", "in 20 minutes", "tomorrow at 8 am", "timer 10 minutes"; due ones spoken by the announcer, missed ones said once at the next start; `/reminders [remove N|clear]`, "what are my reminders"). Tips (D6, max one per 10 min, `/tips on|off`, real app only). "show me that article" / "open the second one" -> a link from SAMMI's own last news answer (https only). Tools `send_whatsapp`, `open_whatsapp_chat`, `set_reminder`.
- **Phase H — window:** status chips (Brain, Mic, Gmail, Internet, Voice, Wake), Voice / Chat mode switch, "Tap to talk" (arms wake's own follow-up window, then the normal typed `/wake on`; SAMMI says "Go ahead."), "Open link" (Python opens only SAMMI's own "  Source: / YouTube:" https link; QML still never opens addresses, M11 rule), Settings rows for style / morning brief / tips / weather city (each sends the typed command), a Windows notification for a reminder while the window is hidden. `dexter_gui.py` holds the testable parts. Offscreen load check of the real Main.qml (all pages): 0 QML errors (`qml_load_check.py`).
- **Phase K — speed:** `speed_probe.py`. Local Dexter sentences: 2-8 ms median inside SAMMI before the action (target < 0.8 s). Gemini (3 samples each): route 0.7-1.0 s, write_email 1.08 s, WhatsApp text 0.60 s, news answer 2.28 s; the FIRST request of a session took 3.09 s (library import ~1.9 s) -> the real app now loads the Gemini library in the background at start (no request sent). New fixed replies are cached as audio too.
- **Safety incidents found and fixed during the run:** (1) a direct (unguarded) test run pressed the REAL volume-up key 5x (82% -> 92%); put back to 82%; now every real Windows / browser / app / key action of the Dexter modules works ONLY in the real app (`gmail_send.live_allowed()`), tests B2 prove it, and no mutant removes that guard (it would press real keys). (2) Two direct test runs wrote `sammi_dexter.json` and fetched real news; the file was deleted; settings are memory-only outside the real app.
- **Intended changes to accepted tests (each with a comment):** test_brain_router (26 tools; "send" tools = send_draft + send_whatsapp, D5), test_installed_apps (SITES = 4 + D4 list), test_main_volume ("volume up" is D3), test_terminal_golden (`/permissions` list via explicit `_DEXTER_TRUSTED`), test_sammi_gui_bridge pins (sammi_core 77A4941E..A6B6, brain 75175D80..BACD, permissions 42082228..3EE1).
- **Chains:** DEXC1, DEXB1, DEXDEI2 (+ DEXDEI2b DEXTER relabel), DEXFG1 green; DEXDEI1 stopped after one failing suite (fixed). Final chain: see HANDOFF section 48.
- **Not done:** Phase J (ChatGPT, Monday, needs Umer's key). Live voice tests of every new feature, the restart test, the contacts (Umer types them), `/city`, start with Windows (his yes) and all acceptances.
- **2026-11-27 afternoon (Umer: "restart karo, dekho kuch reh tu nahi gaya, sab plan mutabiq, test karo, bug fix karo"):** gap check against the plan found two missing items, now built: **routines** (plan D5: `/routine add study: chrome, vs code, documents, youtube` typed only; "open my study setup" / "study mode" opens every part through the normal gate with "On it." first; `/routine`, `/routine remove`; tool `run_routine`) and **"close all games"** (closes each open game window SAMMI can identify safely through the existing close path, which asks every time; Steam and Counter-Strike 1.6 fail the accepted M4 program checks on this laptop, so SAMMI says it cannot close those). Caption / bio / post texts now follow the writing rules (router rule; SAMMI never posts). Bug found in my own new test: the routine's folder step used the real Explorer opener (one direct run opened an Explorer window on a temp folder) -> the test now uses a fake. Live READ-ONLY checks (`live_check.py` / `live_check.log`): window list + screen size readable, all 17 Store app ids exist, whatsapp:// handler and VLC's folder verb registered, Music folder found, Open-Meteo Lahore weather and a news headline returned. test_dexter_control 127 checks; Dexter mutants + routine_by_voice + games_refusal_hidden. SAMMI restarted from its Start Menu shortcut at 13:51 (pid 21884, LISTENING); the real app gave today's morning brief (announcer, `last_brief` 2026-11-27).

## HANDOFF 49 fixes: wake word heard only sometimes, voice OFF, contacts (2026-11-28 02:25-03:17; IMPLEMENTED — NOT accepted)
- **Request:** Umer: "HANDOFF 49 fix karo" (the 3 problems from his first live test, HANDOFF section 49). Backup `SAMMI_backup_20261128_022626` (178 files, 0 mismatches). Evidence `..\_testing\h49_fix_20261128\`.
- **Research first (local only, Umer's own consented recordings from M8 / ears research):** the keyword spotter hears 0 of Umer's real "Hey SAMMI" clips (40/40 synthetic); the Parakeet 2 s window decides and hit 69% of his near tries at the 0.5 s hop. Every 2 s window of 10 wake clips and 234 non-wake clips was transcribed once (`wake_window_eval.py`, 17.7 min) and rules / hops simulated (`wake_window_analyse.py`): hop 0.3 s + his measured forms = 27/27, 0/234 false wakes; adding "a" as a greeting woke on "a semi truck" (rejected). Real `wake.listen()` on a continuous timeline (`repeat_wake_probe.py` runs 1-3): 3/5 -> 5/5 wakes in a row, follow-up 4/5 -> 5/5. Screenshots + runtime log showed listening MUTED 02:08:10-02:14:03 (typing pauses it until Listen) and "Voice replies OFF" (Chat/Voice toggle race, sammi_dexter.json 02:08:23).
- **Changed:** `wake.py` (ASR_HOP_CHUNKS 3, ASR_GATE_CHUNKS 5, `_only_wake_phrase` + `_WOKE` in the follow-up), `local_asr.py` (WAKE_NEAR_RE; the old WAKE_PHRASE_RE line unchanged so the M8 mutant still applies), `sammi_gui_bridge.py` (resume_after_typing, pause_for_typing, end_turn resume, keep_listening), `sammi_gui.py` (/voice off|on, pause_for_typing, Chat mode switches resume off), `gui/qml/Conversation.qml` (hint text), `sammi_core.py` (/voice on|off, VOICE_MAX_FAILURES 3, local contact-correction answer, honest_reply on chat answers), `contacts.py` (name_from_sentence, rename + merge, family word inside a name, correction_reply, recent_save, clearer saved message), `tool_registry.py` (no-save router rule, honest_reply), `tool_executor.py` + `dexter.py` (missing contact named as "mom", not "mom singhi"), `whatsapp.py` (misheard send forms, only with a name AND "saying/that ..." text).
- **Tests:** `test_live_test_fixes.py` 110/0 (new), `test_wake.py` 152/0, `test_local_asr.py` 66/0; hash pins in test_sammi_gui_bridge.py / test_sammi_runtime.py re-set. Mutation set `h49_mutation.py`: 26/26 killed + control pass. Chain **H49B: 60/60 suites exit 0**, all mutation sets as before + H49 26/26, E2E 46/46 x2, 7/7.
- **Restart:** 03:17 with `sammi_gui.py --quit` + Start Menu shortcut (before 04:00, so no morning brief was spoken): pid 4476 LISTENING.
- **Not done:** Umer's live test; his contacts file still holds "ali" (mom's number) and "this is my mom email" (he types the two `/contacts rename` commands, or tells Claude to); far-voice wake (no headset) remains weak; acceptances.
## Open-all-apps fix: "open my vs code" + Windows' own app list (2026-11-28 04:17-04:47; IMPLEMENTED — NOT accepted)
- **Request:** Umer: the apps-opening fix that Claude had said would be done in the next chat — "do it now". Research had been done earlier (memory: open-all-apps gap). Backup `SAMMI_backup_20261128_041738` (179 files; the only hash mismatch is the live `sammi_runtime.log`, in use). Evidence `..\_testing\apps_fix_20261128\`.
- **Cause:** `tools.find_installed_app` needs every spoken word in the Start Menu shortcut name ("vs code" misses "Visual Studio Code"); Store apps, AppData installs (WPS, uTorrent), Chrome web apps and shortcuts with options could not be opened at all.
- **New `windows_apps.py`:** reads Windows' own app list (shell:AppsFolder, pywin32 COM, read only) once in the background when the real app starts (measured 0.35-0.53 s, 142 apps); lookup ~3 ms. Nicknames ("vs code", "word" = WPS Docs, "excel", "idm", "explorer"), initials, words written together. `verdict()` refuses cmd / PowerShell / Python / Terminal / Registry Editor / msconfig / admin consoles (.msc) / Run box / Control Panel / Quick Assist / Power Automate / Windows Backup / Python manager / uninstallers / other C:\Windows tools, and shortcuts with unknown options (allowed: Chrome/Edge/Brave start-menu flag, Chrome web app id, WPS /prometheus). Help / manual / website entries are skipped. On Umer's laptop: **84 open, 42 refused, 16 skipped**. Opening: `os.startfile("shell:AppsFolder\\<app id>")` after re-checking the entry (same app id must still lead to the same program and pass verdict()); never outside the real app.
- **permissions.py:** new kind `open_windows_app` (asked once, "/trust" remembers it, tied to "<app id>|<program>"; form checked, hand-edited entries rejected; not sensitive, not developer-trusted).
- **sammi_core.py:** `find_app()` = old Start Menu lookup first, then again with Windows' exact name (keeps the existing `open_installed_app:visual studio code` approval and "close <app>"), else Windows' list; `open_windows_app()`; background read started with the announcer. `tool_executor.open_app` (the brain's tool) and `dexter.resolve_routine_item` (routines) use it too.
- **Tests:** `test_windows_apps.py` 167/0 (new); hash pins in `test_sammi_gui_bridge.py` re-set (permissions.py `2A710C3F…4BC1`, sammi_core.py `47F347C3…ABDC`). Mutation set `apps_mutation.py`: 27/27 killed + control pass (3 survivors in try 1 were second-wall checks; 3 tests added). Chain **APPS2: 61/61 suites exit 0**, SECURITY 51/51, M7 23 + 1 not applied, M8 40 + 1 not applied (both known), M9 17, M10 25, M11 49, GMAIL all, DEXTER 39, H49 26, APPS 27, E2E 46/46 x2, E2E mutants 7/7. (APPS1: only the two hash pins failed, as expected before re-pinning.)
- **Real-data dry run (nothing launched, permissions file unchanged):** "open my vs code" -> Visual Studio Code, TRUSTED (existing approval), 25 ms after the list is read; WPS Office / Word / Excel / NetMirror / Claude / Copilot / Steam / uTorrent / Task Manager -> found, asked once; cmd / PowerShell / Terminal / Registry Editor / Python -> refused with the reason; "spotify" -> not found -> Gemini as before.
- **Restart:** 04:46 with `sammi_gui.py --quit` + Start Menu shortcut: pid 13896 LISTENING, Jenny worker running.
- **Not done:** Umer's live test; acceptance.

## December 1 live-test fixes: Claude / side by side / minimize / local song / offline (2026-12-01 16:23-17:03; IMPLEMENTED — NOT accepted)
- **Request:** Umer tested HANDOFF 51 ("sab theak chala") and listed what did NOT work: "open Claude", minimize a tab, "open YouTube and VS Code side by side", "open media player and play intro song". He asked to hear the plan first; he approved it ("start") including the minimize scope change. Backup `SAMMI_backup_20261201_162326`. Evidence `..\_testing\dec1_fix_20261201\`.
- **Causes (from the screenshots, the action log and a read-only probe of the real app list / windows):** (1) the speech-to-text wrote "open Claude" as "open cloud": no app called "cloud", the brain answered "Sorry, I didn't catch that." (2) side by side only ARRANGED windows that were already open: VS Code was not open -> "I can't see a VS Code window right now" (log 16:14:53 FAILED); his second try was transcribed "to chrome and vs court side by side"; a one-app follow-up ("and put VS Code side by side") was not understood at all. (3) "minimize chrome" was refused (M5.3: only windows SAMMI opened; Chrome was already running, log 16:15:24) and "minimize your tab" had no handler -> Gemini -> internet was OFF -> only a printed "[error] ... [Errno 11001]". (4) "open my media player" DID open Media Player (log 2026-11-28 16:16:27); "play intro song" had no local handler -> Gemini -> offline error. The file is `Music\36. INTRO.mp3`. ("open vs code" worked: log 2026-11-29 01:24:07.)
- **Changed:** `windows_apps.py` (spoken forms: cloud / clod / clawed / claud ... -> Claude; vs court / vs cord / vs coat / bs code ... -> Visual Studio Code), `desktop_control.py` (Claude + YouTube windows, the misheard VS Code names, follow-up words "and / now / to / do"; `side_by_side` waits up to the given seconds for a just-opened window; `side_by_side_one`; `minimize(app | "front" | "sammi")`; `Win.app_windows()` skips tool / owned / cloaked windows; SAMMI's own windows are never "the front window"), `dexter.py` (an app with no window is OPENED first through the normal open path + gate, then arranged after up to 12 s; a refused / unknown app arranges nothing; minimize; `play_local_song`), new `local_songs.py` (song / video files only, Music -> Videos -> Downloads -> Desktop -> Documents, depth 3, 20,000 entries, 1.5 s; links / hidden / system / cloud placeholders skipped and re-checked before opening; default player; the file name is printed, never spoken or sent to Gemini; nothing found -> the sentence goes on as before), `permissions.py` (developer-trusted `window_arrange:minimize`, `play_song:local`), `sammi_core.py` ("minimize <known app>" works for any open window of it — minimize only, restore / close keep M5.3; outside the real app the M5.3 answer stays; spoken `MSG_OFFLINE` when Gemini cannot be reached, cached as audio).
- **Tests:** `test_live_command_fixes.py` 126/0 (new). Intended changes to accepted tests: test_sammi_gui_bridge.py hash pins (permissions.py `EF3827B8…CDAB`, sammi_core.py `3D096D71…8B94`), test_terminal_golden.py (`/permissions` lists `window_arrange:minimize`, `play_song:local`). Mutation set `dec1_mutation.py`: 30/30 killed + control pass (try 1: two crashes from a bad mutant text / an IndexError in the test, fixed; the DEXTER set's `untitled_window_used` no longer applies to the rewritten find_window -> re-aimed in DEC1, first survived, test added, killed). Chain **DEC1B: 62/62 suites exit 0**, SECURITY 51, M7 23 + 1 not applied, M8 40 + 1 not applied (both known), M9 17, M10 25, M11 49, GMAIL all, DEXTER 38 + 1 not applied (above), H49 26, APPS 27, DEC1 30, E2E 46/46 x2, E2E mutants 7/7. (DEC1A: only test_terminal_golden failed.)
- **Real-data dry run (read only, nothing pressed or opened):** "open cloud" -> Claude; "vs court" -> Visual Studio Code; Umer's transcript "to chrome and vs court side by side" -> Chrome + VS Code; "minimize your tab" -> SAMMI; "play intro song" -> `Music\36. INTRO.mp3`; the real window list (front to back) skips SAMMI correctly.
- **Restart:** 17:02 with `sammi_gui.py --quit` + Start Menu shortcut: pid 10360 LISTENING.
- **Not done:** Umer's live test; acceptance. Side by side is silent for up to 12 s while a just-opened app starts. A "play <name>" that is not on the laptop now searches the folders first (at most 1.5 s) before going to Gemini / YouTube.

## Urdu second ear: local Whisper (2026-12-01 18:00-19:55; IMPLEMENTED — NOT accepted)

**Asked by Umer:** better ears for Urdu before ChatGPT (due in 2-3 days). Free local Whisper first; then Gemini
hearing the audio was tested (10/10 on 10 Urdu clips) but Umer said no because Gemini is often busy; then local
Whisper again: "Haan, laga ke test karo". Backup `..\SAMMI_backup_20261201_192624`. Evidence
`..\_testing\whisper_20261201\` (RESULT.md = the measurements).

**Measured first:** Whisper small / turbo are no better than Canary in English and get only about half of Urdu.
So Whisper never replaces Canary.

**Built:** new `urdu_ears.py` (Whisper turbo int8, 4 threads, pinned SHA-256, in `Downloads\SAMMI_ASR`):
Canary first; a clear local command is used at once; else Whisper hears the same audio and its text is used ONLY
when it recognised Urdu or Hindi; any problem keeps Canary's text. Devanagari is turned into Roman Urdu (Urdu script
stays). `wake.py`: optional `second_ear` hook (command after the wake phrase, one-breath, follow-up).
`sammi_core.py`: installed and loaded in the background only in the real app. Off: `SAMMI_URDU_EARS=off` in `.env`.
Yes/no confirmations, the wake phrase and the terminal-only /mic are unchanged. Offline only.

**Found by replaying Umer's recordings through the real code (fixed):** the dotted-letter table was saved as two
characters per letter ("kar" came out "qar"; now built from code points); "youtube holo..." counted as a local
command (the rule now uses the same simple-open test as handle_turn).

**Replay result (`replay_real_path_2.json`):** Urdu 5/10 now reach SAMMI as Urdu (weather and "tum meri baat..."
in Urdu script; "ye windows minimize kar do", "mujhe ek jog sanau", "pakistan ka kaipital ja hai"; the last two are
imperfect); 5/10 unchanged (chrome, volume, screenshot, email, YouTube). English: 0 of 27 recordings changed. Clear
local commands: no delay; every other command: about 2-3 s extra.

**Tests:** new `test_urdu_ears.py` 88/0; mutation `urdu_mutation.py` 23/23 + control. Intended test changes: pins in
test_sammi_gui_bridge.py (wake.py `EEC0AB62…DE8F`, sammi_core.py `A1FC082E…6244`) and test_sammi_runtime.py
(wake.py); test_brain_router.py F1d now stubs the new background load and checks the install (135/0). Chain URDU1 was
stopped (wrong suite list); URDU2 showed those three test-side problems (runtime pin; two tests reaching the native
engine, blocked by the runner; M10 control failed because of the pin). **URDU3 green:** 63/63 suites exit 0, all older
mutation sets as in DEC1B, URDU 23/23, E2E 46/46 twice, E2E mutants as before.

**SAMMI restarted 19:50** (pid 720, microphone in use, about 2.0 GB memory, was about 0.94 GB).

**Not done / not tested:** no live voice test with the new ear yet; whether Gemini understands the imperfect Urdu
texts; Urdu spoken from far away or in noise. NOT accepted.


## Umer's "last job" list (HANDOFF 54, 2026-12-02) - IMPLEMENTED, NOT accepted

**Umer:** after the Urdu-ear live test "sab bigar diya"; one complete fix, then no more breakage; plan approved with
"start" (2026-12-02, model switched to Opus 5.5 by Umer). Backup before coding `SAMMI_backup_20261202_035408`
(+ `_SHA256.txt`, 185 files; the only mismatch is the live `sammi_runtime.log` held open by the running SAMMI).
Evidence `..\_testing\lastjob_20261202\`.

**Health check first (chain LASTJOB0, before any change):** 63/63 suites exit 0, all mutation sets as in URDU3, E2E
46/46 x2. Diff against both December 1 backups: only the HANDOFF 52/53 features and their tests; no weakened check.
Found by reproduction: Canary invents words for noise (10 of 24 synthetic noise clips became "commands", e.g. "i don't
know", "it's amazing", "the the the ..."; sherpa-onnx forces a token when the model would say nothing); the follow-up
window took any sentence without the name; "stop" was heard only as "SAMMI stop" and only while speaking, and the flag
was cleared before every answer; the brain's window_control never got the Dec 1 any-window minimize; urdu_ears could keep
words said before the wake phrase.

**What changed:**
- `wake.py`: `FOLLOW_UP_AFTER_COMMAND = False` (after an answer the name is needed again; "Tap to talk" still opens the
  window); no speech heard by the VAD in the command recording -> the noise is dropped (one breath: only words said with
  the name, e.g. "SAMMI stop", still count); `junk_text` (one word repeated / single letters); `after_wake` for the ear.
- `turn_end.py`: `TurnWatcher.voiced_chunks` (numbers only).
- `local_asr.py`: `BARE_NAME_RE` -- "sammy / sammi / sammie / samy" alone wakes ("SAMMI open chrome"); "I am / I'm
  Sammy" never. Command = words after the last greeting form, else after the FIRST bare name.
- `barge_in.py`: Urdu stop words ("ruk jao", "bas karo", "chup karo", "band karo", "SAMMI chup") and a short window of
  only stop words ("stop", "stop sammy"); `turn()` = one stop listener and one stop flag for the whole command
  (thinking + speaking); `cancelled()`.
- New `urdu_commands.py`: whole Roman Urdu commands -> the English command (minimize / maximize / close / open / volume
  / screenshot in Urdu word order); `is_stop()`.
- `sammi_core.py`: handle_turn = stop word -> nothing, `(stopped)` shown; Urdu rewrite; the command inside
  `barge_in.turn()`; say() silent after a stop; _try_brain drops the answer after a stop; "close this window" / "ye band
  kar do" -> the front app's normal close (asks every time; unknown app -> nothing closed); `command_cue()` short beep
  when a spoken command was heard (`SAMMI_CUE=off`).
- `tool_executor.py`: window_control minimize -> the Dec 1 any-window minimize (known app / this window / SAMMI);
  run_calls stops after a stop. `desktop_control.py`: `front_app_key()` (read only).
- `urdu_ears.py`: bare name; with audio from before the wake phrase, a Whisper text without the name is not used;
  stop words and Roman Urdu commands count as local (no 2 s wait).
- Window: `sammi_gui.py` `stopReply` slot; `Main.qml` Stop button (while speaking / working) and Esc.

**Measured on real audio (no microphone):** the real Silero VAD hears speech in all 38 of Umer's real recordings that
have sound (near, far, Urdu; the 2 others are empty files) and in 0 of 17 noise clips (white / brown / hum / clicks at
300-3000 RMS, his silence clip). Bare-name wake on the HANDOFF 49 window transcripts (0.3 s hop): 0 false wakes on every
non-wake clip without the name (salmon, semi, say me, same time, hey sam, hey tammy, his commands); it wakes on clips
that contain "sammy" (wanted) and on SAMMI's own "I am Sammy" (excluded by the rule).

**Tests:** new `test_last_job.py` 132/0. Intended test changes (rules changed on purpose): test_wake.py (a command no
longer arms the follow-up by default; the M11 follow-up checks run with the switch on), test_local_asr.py (the bare
name wakes; "I am sammy" stays rejected), test_barge_in.py ("stop" / "stop sammy" now stop; "the bus stop" still not),
pins in test_sammi_gui_bridge.py (wake.py `3FB6C920…7F8B`, local_asr.py `8FF9DB55…7D3A`, sammi_core.py
`4F873969…3862`) and test_sammi_runtime.py (wake.py). New mutation set `lastjob_mutation.py`: 36/36 killed + control
(two survivors of the first try were real test gaps and got tests; six older mutants whose code text changed today --
URDU empty_replaces / hook_main_removed / hook_without_head, M11 follow_up_any_text / follow_up_after_any_outcome, H49
near_forms_unused -- are re-aimed there as `_v2` and killed; in their own sets they now show NOT APPLIED).
Driver: `..\_testing\lastjob_20261202\lastjob_verification.ps1 -Tag <new> -Extra @(...the URDU list..., 'test_last_job.py')`.
**LASTJOB1 green** (04:07-04:19): 64/64 suites exit 0, SECURITY 51/51, M7 23 + 1 n/a, M8 40 + 1 n/a, M9 17/17, M10
25/25, M11 47 + 2 n/a (re-aimed), GMAIL all killed, DEXTER 38 + 1 n/a (known), H49 25 + 1 n/a (re-aimed), APPS 27/27,
DEC1 30/30, URDU 20 + 3 n/a (re-aimed), LASTJOB 33/33 (36/36 after the re-aims, run LASTJOB2), E2E 46/46 x2, E2E
mutants as before.

**SAMMI restarted 04:20** (pid 9908, LISTENING, window up; Main.qml compiles without errors).

**Not done / not proven:** no live test yet; the bare name and the stop words are NOT yet measured in Umer's own voice
(recording script `record_lastjob_voice.py` + `eval_lastjob_voice.py` ready); Urdu understanding is still limited by
the local models (about half of his Urdu sentences); a spoken stop can be missed because SAMMI's own voice reaches the
microphone (the Stop button and Esc always work); the two short MIC_LOST drops (18:03, 19:53 on 12-01) have no proven
cause. NOT accepted.

**Voice check in Umer's own voice (2026-12-02, after the first report):** SAMMI was quit for the recording (so it could
not act on "SAMMI open chrome"); 16 clips in `lastjob_voice\` (`record_lastjob_voice.py`), evaluated with
`eval_lastjob_voice.py` (eval_run1/2.json) and `urdu_ear_on_lastjob_voice.py`.
- First rules: the bare name woke 4/8, only the plain "stop" was caught. Parakeet writes his "SAMMI" as "sami",
  "saming", "samich", "sam me", "sem me", "semi"; added (each 0 false wakes on the non-wake clips; "a/i semi", "semi
  truck/final" and "s me" stay out because they woke). After: wake 6/8 (missed: the long "vs code ki window ..." and
  "awaz kam karo"), 0 wakes on his normal sentence and on silence. The self-voice clips that contain the name ("Sammy can
  open chrome", "moved to Sammy trash") would wake -- as with the strict rule; SAMMI never listens while it speaks.
- Stop words as the engine wrote them added ("look job", "bascardo", "chip garo", "sich chook", "sem me stop"):
  while speaking 4/6 caught (missed: his very quiet "bas karo", "SAMMI chup"); as a command 5/6.
- Urdu: Whisper's "prami yeh band kar do" (its spelling of SAMMI) -> the name-like first word is taken as the name ->
  "close this window"; Canary's "a window minimize kurtu" -> "minimize this window". Still not understood: "chrome
  kholo" ("crown purnam"), "awaz kam karo", the long VS Code sentence.
- Tests: test_last_job.py 155/0. **Chain LASTJOB3**: 64/64 suites exit 0, E2E 46/46 x2, all sets as LASTJOB1 except M7,
  M8, M9 which timed out because the laptop went into Modern Standby during the run (M8 took 3 h); re-run as LASTJOB4:
  M7 23 + 1 n/a, M8 40 + 1 n/a, M9 17/17, LASTJOB 39/39 (one mutant typo and one test gap fixed). local_asr.py pin
  `96043EA6…F45C`.
- SAMMI is running with this code (pid 8240, started 13:05, LISTENING).

**Live test 13:30 failed (Umer's screenshot):** "youtube polo" played a YouTube polo video, "hello prong polo" -> "Sorry, I
didn't catch that", no beep. Measured: Whisper forced to Hindi / Urdu does not fix his Urdu either ("chrome khol do" ->
"Croncoldo" / "kronpaldaldal"), ~4 s each. Fixed: the cue is now a WAV through the speakers (winsound.Beep was silent);
"<known app> polo/holo/kolo" (Canary's "kholo") -> "open <app>" (only for apps / sites SAMMI knows).
**Umer chose "Gemini 3 sec had"** (offered with options OpenAI-later / Gemini-3 s / laptop-only). New `gemini_ears.py`:
only for a spoken command whose laptop text no local rule understands, the command's audio (memory, inline WAV) goes to
Gemini; SAMMI waits at most 3 s (thread join), then Whisper as before; late answers are thrown away; Gemini's minimum
request deadline is 10 s ("Manually set deadline 3s is too short" -- first replay: all ClientError). Warm-up of the
connection at start (the first request took > 3 s). `urdu_ears.cloud_ear` (installed in the real app only,
`SAMMI_GEMINI_EARS=off`). /privacy and the window's "Leaves this laptop" AUDIO line say so.
**Replay with Gemini (gemini_ears_replay_2.json):** Urdu 16 of 17 clips that reached Gemini came back right (1.3-2.2 s;
the first one was late before the warm-up existed): "youtube kholo aur gaana chalao", "aaj ka mausam kaisa hai",
"pakistan ka capital kya hai", "SAMMI chrome kholo" -> open chrome, "SAMMI awaz kam karo" -> volume down, "SAMMI ye band
kar do" -> close this window. Clear local commands (open chrome / open youtube / stop) never left the laptop.
Tests: test_last_job.py 173/0; intended changes test_terminal_golden.py (/privacy line), test_brain_router.py (Gemini ear
installed + warm-up stubbed: the runner had blocked the real request), sammi_core pin `9698454C…06FF`.
SAMMI restarted 13:54 (pid 8552). Chain LASTJOB6 running.

**Final chain LASTJOB8 green (2026-12-02 ~14:35):** 64/64 suites exit 0, SECURITY 51/51, M7 23 + 1 n/a, M8 40 + 1 n/a, M9 17/17, M10 25/25, M11 47 + 2 n/a (re-aimed), GMAIL all killed, DEXTER 38 + 1 n/a, H49 25 + 1 n/a (re-aimed), APPS 27/27, DEC1 30/30, URDU 20 + 3 n/a (re-aimed), LASTJOB 45/45 + control, E2E 46/46 x2. (LASTJOB6's control had failed: a PowerShell edit had put a BOM into urdu_commands.py; removed, and test_last_job.py now checks for it.) SAMMI running since 13:54 (pid 8552) with the final app code. NOT accepted; next = Umer's live test.

**ACCEPTED by Umer 2026-12-02** after his live test (last-job fixes + Gemini 3 s Urdu ear; chain LASTJOB8).
