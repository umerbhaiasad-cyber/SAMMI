# SAMMI x Dexter: full feature plan (2026-11-27)

Status (2026-11-27 morning): **Phases A, B, C, D, E, F, G, H, I, K, L IMPLEMENTED (not accepted); J waits for
Monday's ChatGPT key.** See HANDOFF section 48 and PROGRESS.md "Dexter plan, overnight run".
Original status: PLAN ONLY. Umer said: plan now, build in the NEXT chat
(new chat), "saare features daal do", ChatGPT API comes on Monday, then a speed check at the end.

Source of the ideas: Dexter Copilot ad + dextercopilot.ai (notes: `..\_testing\dexter_research_20261126.md`).
Umer has no Twitch or OBS, so the streamer-only features are dropped. They are replaced with Umer's own apps,
folders, websites, social media and WhatsApp.

Already done (HANDOFF sections 44-45): wake word, smart end-of-turn, "SAMMI stop", Jenny voice, Gmail send,
screenshots, folders by voice, YouTube video, news answers, "On it.", and the 2026-11-27 speed fix.

---

## 0. Rules that stay the same in every phase
- Backup + baseline chain before coding; tests + full chain (`gmail_verification.ps1 -Tag <new>`) after every phase;
  HANDOFF + PROGRESS updated; Umer live-tests; Umer alone says "accepted".
- **Sending anything to another person** (email, WhatsApp, social post) always shows the full text first and
  needs Umer's own click on **Send**, every single time. SAMMI never sends by itself.
- Never: passwords, card numbers, bank details, getting around CAPTCHAs or bot checks, reading private messages.
- File CHANGES (delete/move/rename/create) by voice stay refused. Opening and showing is fine.
- New downloads, accounts and settings: Claude asks Umer first (one line, what and why).

## 1. Umer's installed apps (checked 2026-11-27)
Chrome, Brave, Edge, WhatsApp Desktop (Store app), Steam, Call of Duty MW2, Counter-Strike 1.6, CapCut,
VLC, Thunderbird, VS Code, WPS Office, Internet Download Manager, uTorrent Web, Ollama, VMware, NetMirror,
OneDrive, Python, File Explorer, Task Manager, Settings. Not installed: Spotify, Telegram, Discord, OBS.
Taskbar now: File Explorer, Chrome, NetMirror, On-Screen Keyboard, VS Code, WPS Office (no SAMMI).

---

## PHASE A. SAMMI always ready on the taskbar (first, small)
Goal: Umer opens the laptop and SAMMI is already there. He never has to know how to start it.
1. **Start with Windows:** the existing `sammi_startup.py` Run value (`pythonw sammi_gui.py --startup`).
   SAMMI starts hidden, listening for "Hey SAMMI", with its icon on the taskbar.
   The existing rule says switching it on needs Umer's typed YES. He types it once, or one click.
2. **SAMMI shortcut with its own icon** (`SAMMI.lnk` in the Start Menu + Desktop, `gui\sammi.ico`).
3. **Pin to taskbar:** Windows 11 does not let programs pin themselves (Microsoft blocks it). Claude opens the
   Start Menu entry and Umer does right-click → "Pin to taskbar" once (1 click). After that it stays.
4. Tray icon (next to the clock) with Show / Mute / Quit, so closing the window does not kill SAMMI.
5. Test: restart the laptop, SAMMI is running and listening within ~20 s, and the icon is on the taskbar.

## PHASE B. Personality: greeting, "sir" or "bro" style, smarter talk
1. "Wake up" / "Good morning SAMMI" / "Hey SAMMI, I'm back" → greeting that depends on the time of day
   ("Good evening Umer, what are we doing today?").
2. One style for all fixed replies, chosen by Umer (**decision D1**: "sir" Jarvis style, "bro" friend style, or mixed).
3. Optional **morning brief** when the laptop starts (decision D2): time, weather, one news headline, today's note
   ("your exam is on Friday"), all in 2-3 sentences.
4. Weather from Open-Meteo (free, no key, no account). Only the city goes out.

## PHASE C. Intelligent writing (emails and messages)
Umer's example: "write an email for my mom wishing her happy birthday" must NOT give a bare "Happy birthday".
1. New writing rules for the model: warm, detailed, natural, a proper greeting and closing, 4-8 sentences,
   personal details from Umer's words, the right tone (family = loving, teacher/boss = polite, friend = casual).
   Example target: "Dear Mom, happy birthday! You are the best mother anyone could ask for…".
2. **Edit by voice:** "make it longer", "more emotional", "add that I'll come home on Sunday", "translate to Urdu".
3. **Contacts book** (`sammi_contacts.json`, on the laptop only): "mom" → her email / WhatsApp number. Umer types
   each address/number ONCE (`/contacts add mom ...`); after that "email my mom" fills it in. A spoken address
   is never used (it could be misheard).
4. The same writing quality for WhatsApp messages (phase F) and captions.
5. Tests: fake model + 20 real live samples that Umer rates.

## PHASE D. Every app and window by voice
1. **All installed apps, including Store apps** (WhatsApp Desktop is a Store app; today's lookup only reads
   Start Menu .lnk files). Asked once per new app, then remembered (existing M4 rule).
2. **Window control** (Dexter: "open twitch and OBS side by side", "hide everything"):
   - "put Chrome and VS Code side by side" (snap left/right), "maximize Chrome", "switch to WhatsApp",
   - "hide everything" / "show desktop", "bring everything back",
   - "close Chrome" (exists; asks every time).
3. **Media keys:** "pause", "next song", "previous" (works for YouTube in Chrome, VLC, etc.).
4. **Volume change** (decision D3): today volume is READ-ONLY by an accepted decision (M5.1). Dexter does
   "unmute my mic and turn the game down". Allowing "volume up/down/mute" needs Umer's yes.
5. "Close all games" / "open my study setup" (one phrase opens several apps + folder: a saved **routine**).

## PHASE E. Websites and social media
1. Approved site list grows (decision D4: Umer confirms the list): Instagram, Facebook, WhatsApp Web,
   X/Twitter, TikTok, LinkedIn, Netflix, ChatGPT, Gmail inbox, Google Drive, Google Maps, Wikipedia, Amazon, Daraz.
2. **Search inside sites:** "search cricket on Google", "open Cristiano's Instagram", "search shoes on Daraz",
   "show me directions to Lahore on Maps" (opens the site's own search URL).
3. **Honest limit:** Instagram/Facebook/TikTok have no official way for a personal assistant to read or post
   for a normal account. Clicking around inside them automatically breaks their rules and can get the account
   blocked. So SAMMI OPENS the right page; Umer reads/posts himself.

## PHASE F. WhatsApp
1. "Open WhatsApp" (Desktop app).
2. **"Send a WhatsApp to Ali: I'm coming at 8"** → SAMMI writes the message (phase C quality) → finds Ali's
   number in the contacts book → opens WhatsApp with that chat and the text ready
   (`whatsapp://send?phone=...&text=...`) → **Umer presses Send** in WhatsApp (decision D5: or SAMMI shows a
   Send card and presses Enter after his click).
3. "Open my chat with Mom" (same link, no text).
4. **Honest limit:** reading WhatsApp messages aloud is not possible safely (no official personal API).

## PHASE G. Proactive and context (the "Dexter feel")
1. **One short tip after some commands**, max once every few minutes, never during dictation:
   opening YouTube → "by the way, X is trending"; morning → exam reminder from notes.
   `/tips on|off` (decision D6: on by default or off).
2. **"Show me that article"** → opens the source of the last news answer (only from SAMMI's own last answer;
   only https; shown on screen first).
3. **Follow-ups:** "play that", "open the second one", "make it shorter" refer to the last thing SAMMI did.
4. **Notes and reminders:** "remind me at 9 to study" → SAMMI speaks + Windows notification at 9;
   "timer 10 minutes"; saved on the laptop, survive a restart.

## PHASE H. GUI like Dexter
1. **Status chips** at the top: Gemini/ChatGPT ✓, Mic ✓, Gmail ✓, Internet ✓, Voice (Jenny) ✓, Wake on/off.
2. **Voice / Chat mode** switch (chat mode = type only, no listening, no speaking).
3. Big **"Tap to talk"** button (no wake word needed).
4. Sources and YouTube titles as clickable links in the conversation.
5. A **Settings** page: style (D1), tips (D6), morning brief (D2), start with Windows, voice choice.

## PHASE I. Music and media
1. Music by voice through YouTube (exists) + "play my music" → VLC with the Music folder.
2. Media keys from phase D (pause/next).
3. (Spotify only if Umer installs it later.)

## PHASE J. ChatGPT API (Monday, needs Umer's API key + billing)
1. `brain.py` gets a second provider behind the same `tool_registry` (it was built provider-neutral for this).
   `.env`: `SAMMI_PROVIDER=openai`, `OPENAI_API_KEY=...` (Umer pastes the key himself; Claude never handles it).
2. OpenAI's own **web search** tool for fresh facts and research (replaces the news-RSS workaround, better
   "trending" and recommendation answers); Gemini stays as automatic fallback.
3. Smarter answers: longer context, better writing (phase C), Roman Urdu understanding (deferred until now).
4. Model choice by speed test (fast model for commands, stronger one for writing/research).
5. Privacy screen (`/privacy`) updated to say OpenAI.

## PHASE K. Speed check and speed-up (after everything is in)
1. Measure every path 20× (voice end → first sound, and → action done): local commands, folder, app, YouTube,
   news, email writing, WhatsApp, chat.
2. Targets: local commands < 0.8 s, one model call < 1.8 s, YouTube < 2.5 s, writing < 4 s (text shown while
   writing).
3. Likely fixes: keep the HTTP connection to the model warm, speak the answer sentence by sentence while it is
   still arriving (streaming), run independent tool calls in parallel, more cached phrases, local fast paths for
   the most used sentences, warm-up at start.
4. Report with before/after numbers.

## PHASE L. Final
Full chain, live test list for Umer (every feature by voice), HANDOFF/PROGRESS, acceptance.

---

## Decisions Umer must give (before or during the build)
**2026-11-27: Umer approved Claude's suggestions for D1-D7** ("tumhare mashware theek hain, naye chat mein shuru
karenge"). D8 (ChatGPT key + billing) stays open until Monday; phase J waits for it.
| # | Question | Claude's suggestion |
|---|---|---|
| D1 | Style: "sir" (Jarvis), "bro" (friend), or mixed? | Mixed: "sir" in greetings, friendly in chat |
| D2 | Morning brief when the laptop starts? | Yes, short (2-3 sentences) |
| D3 | Allow volume up/down/mute by voice (today read-only)? | Yes |
| D4 | Which websites go on the approved list? | The list in phase E |
| D5 | WhatsApp: Umer presses Send in WhatsApp, or SAMMI presses it after his click on a Send card? | Send card + click (like Gmail) |
| D6 | Proactive tips on or off by default? | On, max one tip every 10 minutes |
| D7 | Start with Windows: on? (one typed YES or click) | Yes |
| D8 | ChatGPT API key ready Monday + billing on OpenAI? | Needed for phase J |

## Order of work (suggested)
1. **Next chat:** A (taskbar/startup) → C (intelligent writing, Umer's mom example) → B (greeting/style).
2. Then D (apps/windows/media) → E (websites) → F (WhatsApp).
3. Monday: J (ChatGPT API).
4. Then G (proactive/reminders) → H (GUI) → I (music).
5. Last: K (speed) → L (final).
Each phase = backup, code, tests, full chain, live test, Umer's OK, then the next phase.

## Not included (and why)
- Twitch, OBS, stream overlays, chat moderation, polls, stream analytics: Umer does not stream.
- Reading or posting on Instagram / Facebook / TikTok, reading WhatsApp messages: no safe official way for a
  personal account; automated clicking risks a ban.
- Anything with passwords or payments.
