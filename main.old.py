"""
main.py -- SAMMI's chat loop.

How to run:   python main.py
How to quit:  type  exit  (or press Ctrl+C)
Voice on/off: type  /voice
Voices:       type  /voice list   and   /voice 1  (or 2, 3)
Mic input:    type  /mic   then speak, and press Space/Enter to stop
Memory:       /remember <text>   /memories   /forget <number or words>   /forget all
Fast voice:   on by default (voice_fast.py). To turn it off write SAMMI_FAST_VOICE=0 in .env

Flow:
  Umer's text -> tools.py first checks: is this "open an approved app/site"?
    yes -> SAMMI asks "Open it? (yes/no)" -> opens it only on yes
    no  -> the text goes to Gemini (the brain), who talks back
  SAMMI's answer is shown on screen and spoken aloud (if voice is on).
"""

import os

import memory
import mic
import tools
import voice
import voice_fast
from brain import Brain, BrainError

# Words that count as "yes" (English and Roman Urdu both work)
YES_WORDS = {
    "yes", "y", "yeah", "yep", "sure", "ok", "okay", "do it",
    "haan", "han", "ha", "haa", "kar do", "kardo", "theek hai",
}

# Voice switch. Type "/voice" to turn it on or off.
# If speaking fails, it turns itself off (the chat keeps working).
voice_on = True

# Fast speaking (voice_fast.py): the answer is spoken in sentence pieces, so the sound starts
# earlier. Turn it off with SAMMI_FAST_VOICE=0 in .env (then the old way is used).
# If it breaks by surprise, it turns itself off and the old way (voice.speak) takes over.
fast_ok = True


def _speak(spoken: str, urdu: bool) -> None:
    """Speak with the fast way when allowed, otherwise with the normal voice.speak()."""
    global fast_ok
    wanted = os.getenv("SAMMI_FAST_VOICE", "1").strip().lower() not in {"0", "off", "no", "false"}
    if fast_ok and wanted and not urdu:
        try:
            voice_fast.speak_chunked(spoken)
            return
        except voice.VoiceError:
            raise  # a normal voice problem (internet etc.): handled by say()
        except Exception as e:  # noqa: BLE001  something unexpected inside voice_fast
            fast_ok = False
            print(f"[voice] Fast speaking failed ({e}). Using the normal way from now on.\n")
    voice.speak(spoken)


def say(message: str, brain) -> None:
    """Show SAMMI's answer on screen and speak it too if voice is on.

    Default (English mode): the answer is spoken as it is, with the names fixed
    for pronunciation (Umer -> Omer). With SAMMI_SPEECH=ur in .env, the answer is first
    converted to Urdu script and spoken by an Urdu voice."""
    global voice_on
    print(f"SAMMI: {message}\n")
    if not voice_on:
        return
    urdu = os.getenv("SAMMI_SPEECH", "en").strip().lower() == "ur"
    if urdu:
        spoken = brain.speech_text(message)
        if not spoken:
            print("[voice] Could not prepare the speech text, so I did not speak this answer.\n")
            return
    else:
        spoken = voice.fix_pronunciation(message)
    try:
        _speak(spoken, urdu)
    except voice.VoiceError as e:
        voice_on = False
        print(f"[voice] {e}\n[voice] Voice turned off. Type '/voice' to turn it on again.\n")
    except KeyboardInterrupt:
        print("(stopped speaking)\n")


_shown_warning = ""


def show_brain_warning(brain) -> None:
    """Show the brain's warning (e.g. thinking setting not accepted) once per new text."""
    global _shown_warning
    warning = getattr(brain, "thinking_warning", "")
    if warning and warning != _shown_warning:
        _shown_warning = warning
        print(f"[brain] {warning}\n")


def confirm(question: str) -> bool:
    """Ask yes/no. Anything else, or just pressing Enter, counts as 'no'."""
    try:
        answer = input(f"SAMMI: {question} (yes/no): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in YES_WORDS


def main():
    global voice_on
    store = memory.MemoryStore()  # Umer's saved notes (never raises, see memory.py)
    if store.warning:
        print(f"[memory] {store.warning}\n")
    try:
        brain = Brain(memory_text=store.prompt_text())
    except BrainError as e:
        print(f"[setup error] {e}")
        return

    show_brain_warning(brain)

    print("SAMMI online (text + voice). Type 'exit' to quit, '/voice' to turn voice on/off, '/mic' to talk, '/remember' to save a note.\n")
    while True:
        try:
            text = input("Umer: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSAMMI: See you later, bro.")
            break
        if not text:
            continue
        if text.lower() in {"exit", "quit"}:
            print("SAMMI: See you later, bro.")
            break

        # Voice input: "/mic" records you, Gemini turns it into text,
        # and the text goes through the same steps below as if you had typed it.
        if text.lower() in {"/mic", "/listen"}:
            try:
                text = mic.listen(brain).strip()
            except (mic.MicError, BrainError) as e:
                print(f"[mic] {e}\n")
                continue
            if not text:
                print("SAMMI: I did not hear anything. Try /mic again.\n")
                continue
            print(f"Umer (voice): {text}\n")

        # Memory commands: /remember, /memories, /forget (see memory.py)
        handled, message, changed = memory.handle_command(text, store, confirm)
        if handled:
            if "\n" in message:
                print(f"SAMMI: {message}\n")  # lists are printed, not spoken
            else:
                say(message, brain)
            if changed:
                try:
                    brain.set_memory(store.prompt_text())
                except Exception as e:  # the note IS saved; only the live chat could not be updated
                    print(f"[memory] Saved, but I could not update this chat ({e}). It will work after a restart.\n")
            continue

        # 0) Voice on/off
        if text.lower().startswith("/voice"):
            arg = text[6:].strip().lower()
            if not arg:  # "/voice" alone: on/off
                voice_on = not voice_on
                print(f"SAMMI: voice {'on' if voice_on else 'off'}.\n")
            elif arg in {"list", "voices"}:  # "/voice list": show the choices
                current = voice.get_voice()
                for i, (name, label) in enumerate(voice.VOICE_CHOICES, start=1):
                    mark = "  <-- now" if name == current else ""
                    print(f"  {i}. {label}{mark}")
                print()
            elif arg.isdigit() and 1 <= int(arg) <= len(voice.VOICE_CHOICES):  # "/voice 2"
                label = voice.set_voice(int(arg))
                voice_on = True
                say(f"Hi, this is my new voice: {label}.", brain)
            else:
                print(f"SAMMI: use /voice, /voice list, or /voice 1-{len(voice.VOICE_CHOICES)}.\n")
            continue

        # 1) Is this a request to open an approved app/site?
        action = tools.match_action(text)
        if action:
            if confirm(f"Open {action['label']}?"):
                _ok, message = tools.run_action(action)
                say(message, brain)
            else:
                say("Okay, I won't open it.", brain)
            continue

        # 2) Otherwise, normal conversation with Gemini
        try:
            answer = brain.reply(text)
            show_brain_warning(brain)
            say(answer, brain)
        except BrainError as e:
            print(f"[error] {e}\n")


if __name__ == "__main__":
    main()
