# SAMMI: Personal AI Voice Assistant for Windows 11

SAMMI is a personal AI assistant that runs on a Windows 11 laptop. You can type or speak to it, and it can reply by voice and do tasks on the computer. It is written in Python by Muhammad Umer, with AI coding tools as development partners.

## Features

- **Chat:** understands plain speech and text, using Google Gemini as its brain
- **Voice:** spoken replies, microphone input and a "Hey SAMMI" wake word
- **Apps and websites:** opens them, and can minimize, restore or close app windows
- **Files:** searches, creates, renames and moves files inside folders you have authorized
- **Memory:** remembers notes you ask it to remember
- **Messaging:** writes drafts and can send email through Gmail
- **Desktop app:** a window with a system tray icon (PySide6 / Qt Quick)

## Safety

- Sensitive actions ask for permission before they run
- Actions are recorded in a local log
- File actions work only inside authorized folders
- API keys, contacts, memory and other personal files are not part of this repository

**Privacy note:** chat text is sent to Google Gemini. Some spoken commands that the laptop cannot understand may also be sent to Gemini as audio.

## Built with

Python 3.14, Google Gemini API, edge-tts, Vosk, sherpa-onnx, PySide6

## Setup

1. Clone the repository:
   ```
   git clone https://github.com/umerbhaiasad-cyber/SAMMI.git
   cd SAMMI
   ```
2. Install the packages:
   ```
   pip install -r requirements.txt
   ```
3. Copy `.env.example`, rename the copy to `.env`, and add your own Gemini API key.
4. Run SAMMI:
   ```
   python main.py          (terminal)
   python sammi_gui.py     (desktop app)
   ```

The offline speech and wake word models are **not** included in this repository. Features that need them will not work until the models are downloaded. See `PROGRESS.md` for details. Gmail sending needs your own Google OAuth client (see `GMAIL_SETUP_GUIDE.md`).

## Project status

SAMMI was built step by step in milestones. Each milestone and its test results are recorded in `PROGRESS.md`, including the parts that have limitations. It is a personal learning project and has been developed for one laptop, so other computers may need changes.

## Main files

| File | Purpose |
|---|---|
| `main.py` | Terminal launcher |
| `sammi_core.py` | Core logic and commands |
| `brain.py` | Connection to Gemini |
| `permissions.py` | Permission system |
| `sammi_gui.py` | Desktop app |
| `test_*.py` | Tests |
