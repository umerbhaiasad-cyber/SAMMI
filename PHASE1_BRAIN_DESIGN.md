# SAMMI Phase 1 "Brain": design proposal (no code yet)

Status: DESIGN ONLY, written 2026-11-25. Nothing in this file is implemented. Umer must approve it before any code.

## 1. Goal

Umer speaks or types plain English ("open chrome and tell me the volume", "write an email to Ali about tomorrow's
meeting"). SAMMI understands it the way Siri does and acts **fast**. Umer no longer has to remember exact commands.

Out of scope for Phase 1:
- Roman Urdu speaking and understanding (deferred until the ChatGPT API, Umer 2026-11-25).
- Sending email (a separate step after Phase 1: Gmail SMTP + App Password + a Send button).
- New abilities such as timers, reminders, weather or music (possible Phase 1b).
- Audio going to the cloud. Speech-to-text stays on the laptop (Umer did not approve sending audio).

## 2. Decisions Umer has made

| Topic | Decision |
|---|---|
| Command text to Gemini | ALLOWED (Umer 2026-11-25). Gemini is replaced by a ChatGPT API later. |
| Priority | Fast replies |
| Roman Urdu | Later, with the ChatGPT API |
| Audio | Stays on the laptop |

## 3. How one request flows

```
Umer (voice -> local speech-to-text, or typed)
   |
   v
[1] LOCAL FAST PATH (unchanged): exact commands such as "open chrome", /drafts, /volume
   |   matched -> run at once, no internet, fastest
   v   not matched
[2] BRAIN ROUTER: ONE Gemini call = SAMMI's instructions + the tool list + the text
   |
   +-- plain answer (chat)       -> spoken / shown as today
   +-- one or more tool calls    -> [3]
   v
[3] LOCAL EXECUTOR: checks every tool call against SAMMI's own allow-lists, then runs the EXISTING handler
   |   (same permission gate, same action log, same voice rules, SENSITIVE asks every time)
   v
[4] REPLY: a fixed local sentence ("Opened Chrome.") -> NO second Gemini call
```

Why this is fast:
- Known commands never touch the internet (step 1).
- At most ONE Gemini call per request. The tool result is not sent back for a second call.
- Model: switch to `gemini-3.5-flash-lite` with thinking "minimal". Research 2026-11-25: 50/50 correct, median
  0.72 s, 0 errors, while the current `gemini-3.1-flash-lite` failed 32 of 50 calls with server errors. See
  `..\_testing\phase1_research_20261125\RESEARCH_REPORT.md`.
- The tool list stays small (about 12 tools). Google's docs suggest tool retrieval only at about 20 to 30 tools.
- Option: stream the chat answer so SAMMI starts speaking the first sentence before the whole answer arrives.
  This is measured first and is kept only if it is really faster on Umer's laptop.

Why this is safe:
- A Gemini tool call is only a suggestion. SAMMI checks the tool name and every argument locally. Unknown tools,
  apps or folders are refused with a help message.
- Gemini can never answer a permission question. The YES / Send step is always Umer's.
- Tool results (file lists, screenshots, draft text already saved) stay on the laptop.
- Typed-only settings stay typed-only and are NOT tools: /privacy, trust and untrust, /forget, /wake on.
- Voice rules stay exactly as today (for example, file actions are still refused when spoken). Changing a voice
  rule is a separate decision for Umer.
- A malformed tool call, a timeout or a Gemini error runs nothing. SAMMI says so; the local fast path still works.
- An action is never repeated automatically (the existing retry rule: only 429/503 that Gemini refused).

## 4. Phase 1 tools (only abilities SAMMI already has, plus email writing)

| Tool | Runs the existing code | Permission |
|---|---|---|
| `open_app(name)` / `open_site(name)` | tools.py allow-list | as today |
| `window_control(action, app)` minimize / restore / close | app_control.py | as today (close asks) |
| `volume_status()` | laptop_control.py (read only) | as today |
| `take_screenshot()` | screen_capture.py | as today |
| `find_files(query, folder)` | file_manager.py | as today |
| `create_item(kind, name, folder)` | file_create.py | SENSITIVE |
| `move_or_rename(...)` | file_move.py | SENSITIVE |
| `trash_file(...)` | SAMMI Trash | SENSITIVE |
| `list_drafts()` / `show_draft(n)` / `open_draft(n)` | drafts.py | as today |
| `write_email(to, subject, body)` **NEW** | Gemini writes the text; saved as a local draft and shown on screen | Umer reads it first |

`write_email` changes the M7 rule "draft text never goes to Gemini". Umer allowed this on 2026-11-25.

## 5. Ready for ChatGPT later

The tools are declared once in a provider-neutral list (a new `tool_registry.py`). `brain.py` gets a small Gemini
adapter now. Later a ChatGPT adapter replaces it, and the tools, executor, safety checks and tests stay the same.
The exact OpenAI model name ("ChatGPT 6") and its price are checked when that switch happens. The OpenAI API is paid.

Note for later: the ChatGPT API alone does not make SAMMI HEAR Roman Urdu. Speech-to-text is a separate part (the
"ears", today English-only on the laptop). Roman Urdu needs a new ears decision at that time.

## 6. Research before code (the next step, needs Umer's go-ahead)

Only test scripts in a scratch folder; no change to SAMMI's code.

| # | Check | Result Umer gets |
|---|---|---|
| R1 | `gemini-3.1-flash-lite` + function calling + thinking "minimal" work together with the installed google-genai | works / does not work |
| R2 | Baseline speed today (typed and voice), with the existing latency tools | seconds, before |
| R3 | 50 everyday English sentences: does Gemini pick the right tool and arguments? | hit rate + the failures |
| R4 | One Gemini call vs. two calls, streaming vs. no streaming | seconds, after |
| R5 | OpenAI's tool format matches the neutral tool list | yes / changes needed |
| R6 | Free-tier errors (429) during R3 and R4 | count |

Then one report to Umer, and code only after his approval.

## 7. How the code would be tested (after approval)

- Unit tests with fake Gemini replies for every tool, for refused arguments and for errors.
- The existing full regression must stay at 0 failures.
- An end-to-end run with real Gemini on the laptop, then Umer's live test.
