"""
sammi_core.py -- SAMMI's core (M9, 2026-11-17: moved here from main.py; main.py is now the thin launcher and
`import main` gives this module, so every existing name keeps working). The core never calls print()/input():
all interaction goes through interaction.py (TerminalUI = the terminal below, exactly as before).

Formerly main.py -- SAMMI's chat loop.

How to run:   python main.py
How to quit:  type  exit  (or press Ctrl+C)
Voice on/off: type  /voice
Voices:       type  /voice list   and   /voice 1  (or 2, 3)   (your choice is saved, see settings.py)
Mic input:    type  /mic   then speak, and press Space/Enter to stop. Speech is turned into text ON THIS LAPTOP
              (local Vosk, English); the audio is never sent anywhere. Say "slash" for a command: "slash memories".
              A spoken /forget or /untrust needs a typed YES; spoken file and /privacy commands are refused.
Memory:       /remember <text>   /memories   /forget <number or words>   /forget all
Volume:       /volume   volume status   what's the volume?   (read only: shows and says volume and mute state)
Screenshots:  /screenshot   take a screenshot   screenshot lo   (off until switched on: 2026-11-26 the first request
              asks once "Turn screenshots on?" -- one click on Yes / typed yes, never by voice; also
              /screenshot on|off|status)
App windows:  minimize|restore|close <app>   <app> minimize karo | restore karo | band karo   (only apps SAMMI opened)
              close <app> / <app> band karo also works for an app that was already running (asks every time)
Files (M6.1): /folders   /folders add <name> <path> (typed YES)   /folders remove <name>
              find files <words> [in <name>]   /find <words>   (read-only name search; results on screen only;
              never by /mic, never sent to Gemini)
Create (M6.2): create folder <name> in <folder name>[\\<subfolders>]   create file <name>.txt in <folder name>[\\...]
              (authorized folders only; asks every time; never overwrites; typed only, never by /mic)
Move (M6.3):  rename <folder name>\\<path>\\<file> to <new name>   move <folder name>\\<path>\\<file> to <folder name>[\\...]
              (quotes when a name contains "to"; asks every time, typed yes or /mic + local Vosk at the question;
              never overwrites; text starting with move/rename is never sent to Gemini; spoken /mic commands refused)
Fast voice:   on by default (voice_fast.py). To turn it off write SAMMI_FAST_VOICE=0 in .env
Wake (M8):    /wake on (typed only) -> say "Hey SAMMI" (or "Hey Sammy"), then your command; detected ON THIS LAPTOP
              (wake.py, local sherpa-onnx); the command is a fresh recording turned into text by local Vosk and has
              exactly the /mic restrictions. Any key or Ctrl+C stops listening; 30 minutes without the wake phrase
              stops it too. /wake off, /wake status. Off at every start; never saved.
Gmail (2026-11-26): /gmail setup (typed only; Google's own sign-in page, permission "send email only"),
              /gmail status, /gmail disconnect. "write an email ..." (typed or spoken) -> SAMMI writes it, you type
              the address, it is saved as a draft and shown; it is SENT only after you click Send (yes) on that
              preview. /draft send N sends a saved draft the same way. See GMAIL_SETUP_GUIDE.md.

Flow:
  Umer's text -> tools.py recognizes known app/site requests, then permissions.py decides:
    trusted -> run directly | new installed app -> ask, optionally remember | sensitive -> ask every time
    denied or unknown -> do not run
  Other text goes to Gemini (the brain), who talks back.
  SAMMI's answer is shown on screen and spoken aloud (if voice is on).

Phase 1 "Brain" (2026-11-25, PHASE1_BRAIN_DESIGN.md; Umer: command text may go to Gemini):
  exact commands stay local as above. A plain-language request that no local command understands (this includes typed
  file wording that the local parsers can only answer with help) makes ONE Gemini call that may ask for tools
  (tool_registry.py). tool_executor.py runs them through the same handlers, permission gate and voice rules.
  Text starting with "/" is never given to the tool router; spoken file requests are still refused before it.
  SAMMI_BRAIN=off in .env switches the router off (the old behaviour).
"""

import inspect
import os
import re
import sys
import threading
import time
import unicodedata

import app_control
import barge_in
import contacts
import desktop_control
import dexter
import drafts
import file_create
import file_manager
import file_move
import gemini_ears
import gmail_send
import interaction
import local_tts
import memory
import mic
import action_log
import laptop_control
import local_asr
import permissions
import privacy_context
import quick_actions
import screen_capture
import settings
import tool_executor
import tool_registry
import tools
import turn_end
import urdu_commands
import urdu_ears
import voice
import voice_fast
import vosk_confirmation
import wake
import windows_apps
import writing
from brain import Brain, BrainError

# Words that count as "yes" (English and Roman Urdu both work)
YES_WORDS = {
    "yes", "y", "yeah", "yep", "sure", "ok", "okay", "do it",
    "haan", "han", "ha", "haa", "kar do", "kardo", "theek hai",
}
NO_WORDS = {"no", "n", "nope", "nah", "nahi", "nahin"}
# Voice approval accepts only short, direct answers. Anything else is unclear and fails closed.
VOICE_YES_WORDS = {"yes", "yeah", "yep", "haan", "han"}
VOICE_NO_WORDS = {"no", "nope", "nah", "nahi", "nahin"}

# Voice switch. Type "/voice" to turn it on or off.
# If speaking fails, it turns itself off (the chat keeps working).
voice_on = True

# Fast speaking (voice_fast.py): the answer is spoken in sentence pieces, so the sound starts
# earlier. Turn it off with SAMMI_FAST_VOICE=0 in .env (then the old way is used).
# If it breaks by surprise, it turns itself off and the old way (voice.speak) takes over.
fast_ok = True


# ---- M9 interaction layer (2026-11-17): the core never calls print()/input() itself --------------------------------
# All screen output goes through interaction.show() and every question through interaction.ask(kind, ...); the
# installed interface (interaction.TerminalUI by default) decides how. TerminalUI reproduces the old terminal exactly.
def _out(*args, sep=" ", end="\n", flush=False, kind=interaction.SCREEN_ONLY):
    interaction.show(*args, sep=sep, end=end, flush=flush, kind=kind)


def _ask(kind, prompt):
    return interaction.ask(kind, prompt)


# Speech (D6): Edge TTS stays the default (_speak below); a different speaker -- for example a local TTS to evaluate
# later -- can be installed with set_speaker(fn), fn(spoken_text, urdu_mode). None restores the default.
_speaker = None


def fixed_speech_phrases():
    """SAMMI's own fixed short replies that are worth caching as audio (voice_fast.prewarm). Never chat text."""
    labels = [info.get("label") for table in (getattr(tools, "APPS", {}), getattr(tools, "SITES", {}))
              for info in table.values() if isinstance(info, dict)]
    labels += [key.capitalize() for key in sorted(permissions.OPEN_FOLDER_STANDARD)]
    return [f"Opening {label}." for label in labels if isinstance(label, str) and label] + [
        screen_capture.MSG_SAVED, tool_registry.NOT_CAUGHT, SCREENSHOT_OFF_DECLINED, "Okay, I will not do that.",
        "I could not confirm that, so I cancelled the action.", quick_actions.MSG_FINDING, quick_actions.MSG_PLAYING,
        MSG_FOLDER_OPENED_OWN, ACK_ON_IT, ACK_CHECKING] + dexter.fixed_phrases() + [MSG_OFFLINE]  # Dexter K; 2026-12-01
    # (MSG_OFFLINE is cached while online, so it can be spoken when the internet is off)


def set_speaker(fn):
    global _speaker
    _speaker = fn if callable(fn) else None


def _speak(spoken: str, urdu: bool) -> None:
    """Speak with the fast way when allowed, otherwise with the normal voice.speak()."""
    global fast_ok
    # 2026-11-26: the laptop voice (Piper "Jenny", local_tts.py) when it is ready and not in Urdu mode; any failure
    # before the first sound falls back to the online voice below for the rest of the session.
    if not urdu and local_tts.ready():
        try:
            local_tts.speak(spoken)
            return
        except local_tts.LocalTtsError:
            _out(f"[voice] {local_tts.MSG_FAILED}\n")
    wanted = os.getenv("SAMMI_FAST_VOICE", "1").strip().lower() not in {"0", "off", "no", "false"}
    if fast_ok and wanted and not urdu:
        try:
            voice_fast.speak_chunked(spoken)
            return
        except voice.VoiceError:
            raise  # a normal voice problem (internet etc.): handled by say()
        except Exception as e:  # noqa: BLE001  something unexpected inside voice_fast
            fast_ok = False
            _out(f"[voice] Fast speaking failed ({e}). Using the normal way from now on.\n")
    voice.speak(spoken)


# 2026-11-26 "SAMMI stop" (barge_in.py): the session's wake-mode switch, set ONLY in the real app. While wake mode is on,
# SAMMI listens for "SAMMI stop" during its own speech; tests, tools and the typed-only mode never open the microphone.
_barge = {"wake_mode": None}


def _barge_active():
    wake_mode = _barge["wake_mode"]
    return bool(wake_mode is not None and wake_mode.get("on"))


def _barge_switch(wake_mode):
    """The wake-mode switch "SAMMI stop" follows: the session's own in the real app, None (never listen) elsewhere."""
    return wake_mode if gmail_send.live_allowed() else None


def _smart_turn_detector():
    """2026-11-26 smart end-of-turn: the local VAD in the real app; None (the fixed 1.0 s rule) in tests and tools."""
    return turn_end.default_detector() if gmail_send.live_allowed() else None


# Dexter plan (2026-11-27): reminders and the morning brief may speak from SAMMI's announcer thread, so one answer is
# always finished before the next one starts (the body of say() is unchanged in _say_now()).
_say_lock = threading.RLock()


def say(message: str, brain) -> None:
    """Show SAMMI's answer on screen and speak it too if voice is on (one answer at a time)."""
    with _say_lock:
        _say_now(message, brain)


VOICE_MAX_FAILURES = 3
_voice_failures = {"n": 0}


def _say_now(message: str, brain) -> None:
    """Show SAMMI's answer on screen and speak it too if voice is on.

    Default (English mode): the answer is spoken as it is, with the names fixed
    for pronunciation (Umer -> Omer). With SAMMI_SPEECH=ur in .env, the answer is first
    converted to Urdu script and spoken by an Urdu voice."""
    global voice_on
    _out(f"SAMMI: {message}\n", kind=interaction.SPOKEN)
    if not voice_on or barge_in.cancelled():  # 2026-12-02: after "stop" nothing more is spoken for this command
        return
    urdu = os.getenv("SAMMI_SPEECH", "en").strip().lower() == "ur"
    if urdu:
        spoken = brain.speech_text(message)
        if not spoken:
            _out("[voice] Could not prepare the speech text, so I did not speak this answer.\n")
            return
    else:
        spoken = voice.fix_pronunciation(message)
    try:
        with wake.speech_gate.speaking():  # M8: wake listening pauses while SAMMI speaks (and 1 s after)
            with barge_in.guard(active=_barge_active()):  # 2026-11-26: "SAMMI stop" while speaking (wake mode only)
                (_speaker or _speak)(spoken, urdu)  # M9 (D6): replaceable speaker; default Edge TTS
        if barge_in.requested():
            _out("(stopped speaking: you said 'SAMMI stop')\n")
        _voice_failures["n"] = 0
    except voice.VoiceError as e:
        # HANDOFF 49 (2026-11-28): one failed reply (a network hiccup, the laptop voice restarting) no longer switches
        # the voice off for good -- Umer saw "Voice replies OFF" and did not know why. Off only after VOICE_MAX_FAILURES
        # failures in a row.
        _voice_failures["n"] += 1
        if _voice_failures["n"] >= VOICE_MAX_FAILURES:
            voice_on = False
            _voice_failures["n"] = 0
            _out(f"[voice] {e}\n[voice] Voice turned off. Type '/voice' to turn it on again.\n")
        else:
            _out(f"[voice] {e}\n[voice] I could not speak this answer. Voice stays on.\n")
    except KeyboardInterrupt:
        _out("(stopped speaking)\n")


def apply_saved_voice(prefs) -> None:
    """Use the voice saved in sammi_settings.json (if Umer ever chose one with /voice N).
    If nothing is saved, voice.py decides as before (SAMMI_VOICE in .env, then the default)."""
    if not prefs.is_saved("voice"):
        return
    names = [name for name, _label in voice.VOICE_CHOICES]
    try:
        voice.set_voice(names.index(prefs.get("voice")) + 1)
    except ValueError:  # the saved voice is no longer in VOICE_CHOICES: keep the normal voice
        _out("[settings] The saved voice is not in the voice list any more. Using the normal voice.\n")


_shown_warning = ""


def show_brain_warning(brain) -> None:
    """Show the brain's warning (e.g. thinking setting not accepted) once per new text."""
    global _shown_warning
    warning = getattr(brain, "thinking_warning", "")
    if warning and warning != _shown_warning:
        _shown_warning = warning
        _out(f"[brain] {warning}\n")


def confirm(question: str) -> bool:
    """Ask yes/no. Anything else, or just pressing Enter, counts as 'no'."""
    try:
        answer = _ask(interaction.YES_NO, f"SAMMI: {question} (yes/no): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in YES_WORDS


def _confirmation_answer(text, from_voice=False, can_remember=False, exact_yes=False):
    """Interpret only a direct answer; a transcript or Gemini reply is never generally trusted."""
    answer = str(text or "").strip().lower().strip(" .,!?")
    if answer in {"cancel", "/cancel", "stop"}:
        return "cancel"
    if can_remember and not from_voice and answer == "/trust":
        return "trust"
    yes_words = {"yes"} if exact_yes else (VOICE_YES_WORDS if from_voice else YES_WORDS)
    no_words = VOICE_NO_WORDS if from_voice else NO_WORDS
    if answer in yes_words:
        return "yes"
    if answer in no_words:
        return "no"
    return "unclear"


def confirm_permission(question, brain, can_remember=False, sensitive=False):
    """Ask for a fresh typed answer or a separate /mic confirmation recording.

    Voice input is only compared as an exact short transcription. No call to brain.reply()
    is made, and any error, empty result, or other wording is treated as unclear.
    """
    suffix = "; /trust to remember this app" if can_remember else ""
    try:
        answer = _ask(interaction.PERMISSION, f"SAMMI: {question} (yes/no, /mic for voice, cancel{suffix}): ").strip()
    except (EOFError, KeyboardInterrupt):
        return "cancel"
    if answer.lower() in {"/mic", "/listen"}:
        try:
            # Sensitive approvals use local Vosk only. Normal /mic and non-sensitive
            # permission prompts retain their existing Gemini transcription path.
            spoken = vosk_confirmation.listen_for_confirmation() if sensitive else mic.listen(brain)
        except Exception as e:  # noqa: BLE001  any speech-recognition failure fails closed
            _out(f"[mic] I could not confirm that clearly ({type(e).__name__}); the action was cancelled.\n")
            return "unclear"
        return _confirmation_answer(spoken, from_voice=True, exact_yes=sensitive)
    return _confirmation_answer(answer, can_remember=can_remember, exact_yes=sensitive)


def _log_action(action_log_store, action_id, level, result, requested=False, granted=None, error="", invocation_id=None, intent_id=None):
    """Record an action and surface log failures without exposing raw action text."""
    ok, note = action_log_store.record(
        action_id, level, result, requested, granted, error,
        invocation_id=invocation_id, intent_id=intent_id,
    )
    if not ok:
        _out(f"[action log] {note}\n")
    return ok


def _begin_permission_audit(action_log_store, operation, action_id):
    """Start a permission-change audit intent without exposing logger errors or user input."""
    try:
        return action_log_store.begin_permission_change(operation, action_id)
    except Exception:  # noqa: BLE001  permission callers apply operation-specific failure policy
        return False, "", None


def _finish_permission_audit(action_log_store, operation, action_id, outcome, invocation_id):
    try:
        return action_log_store.finish_permission_change(operation, action_id, outcome, invocation_id)
    except Exception:  # noqa: BLE001  durable intent remains unresolved
        return False, ""


def _warn_permission_audit(message):
    _out(f"[action log] {message}\n")


def _run_reducing_permission_change(operation, action_id, mutation, action_log_store):
    """Audit a REVOKE/RESET, but never block a requested privilege reduction on logging."""
    logged, _note, invocation_id = _begin_permission_audit(action_log_store, operation, action_id)
    if not logged:
        _warn_permission_audit("Audit logging was unavailable; the requested permission reduction will still be attempted and will not be recorded.")
    try:
        changed, message = mutation()
    except KeyboardInterrupt:
        if logged:
            _warn_permission_audit("Permission change was interrupted; its outcome is unknown and its audit intent remains unresolved. It will not be retried automatically.")
        else:
            _warn_permission_audit("Permission change was interrupted; its outcome is unknown and audit logging was unavailable.")
        return True, "The permission change was interrupted. Its outcome is unknown; review permissions and the audit log before acting again."
    except Exception:  # noqa: BLE001  never put exception details in permission audit records
        changed, message = False, "I could not update the permissions. Nothing was changed."

    if logged:
        outcome = action_log.RESULT_SUCCESS if changed else action_log.RESULT_FAILED
        finished, _finish_note = _finish_permission_audit(
            action_log_store, operation, action_id, outcome, invocation_id,
        )
        if not finished:
            _warn_permission_audit("The permission change outcome could not be logged; its intent remains unresolved. No automatic retry was made.")
    if not changed:
        if operation == "RESET" and message == "You have not approved anything yet.":
            message = "You have not approved anything yet."
        else:
            message = "I could not update the permissions. Nothing was changed."
    if logged and not finished:
        message = f"{message} The audit outcome could not be recorded; review the unresolved audit entry."
    elif not logged and changed:
        message = f"{message} Audit logging failed, so this permission change was not documented."
    return True, message


def _confirm_permission_reset():
    """Require a fresh typed YES for reset; voice can invoke but cannot confirm the reset."""
    try:
        answer = _ask(interaction.TYPED_YES, "SAMMI: Remove all your saved app approvals? Developer trusted actions stay. Type YES to confirm: ").strip()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.lower() == "yes"


class _OutcomeUnknown:
    """M6.3 marker for run() results: the action may have happened but its result could not be proven.
    Falsy on purpose: if it were ever not recognised, the action would be logged FAILED, never SUCCESS."""
    __slots__ = ()

    def __bool__(self):
        return False

    def __repr__(self):
        return "OUTCOME_UNKNOWN"


OUTCOME_UNKNOWN = _OutcomeUnknown()


def execute_with_permission(action, permission_store, action_log_store, brain):
    """The single permission gate for tool actions. `run` must be a fixed, local callback.
    run() returns (ok, message); ok is True, False, or OUTCOME_UNKNOWN (M6.3: with a PENDING record the record is left
    unresolved and "uncertain" is returned; without one it is logged FAILED). Every other value behaves as before."""
    action_id = action.get("action_id")
    target = action.get("target")
    label = action.get("label") or "this action"
    forced_denial = action.get("denied_reason", "")
    forced_level = action.get("denied_level")
    decision = permission_store.classify(action_id, target)
    requested = False
    granted = None

    if forced_denial or decision.level in (permissions.DENIED, permissions.UNKNOWN):
        reason = forced_denial or decision.reason
        level = forced_level if forced_level in (permissions.DENIED, permissions.UNKNOWN) else decision.level
        _log_action(action_log_store, action_id, level, action_log.RESULT_DENIED, error=reason)
        return "denied", reason

    if decision.ask_user:
        requested = True
        answer = confirm_permission(
            f"Allow {label}?" if decision.level == permissions.NEW_ACTION else f"Confirm sensitive action: {label}?",
            brain,
            can_remember=decision.can_remember,
            sensitive=decision.level == permissions.SENSITIVE,
        )
        if answer == "no":
            granted = False
            _log_action(action_log_store, action_id, decision.level, action_log.RESULT_DENIED, requested, granted)
            return "denied", "Okay, I will not do that."
        if answer in {"cancel", "unclear"}:
            _log_action(action_log_store, action_id, decision.level, action_log.RESULT_CANCELLED, requested, None)
            return "cancelled", "I could not confirm that, so I cancelled the action."
        granted = True
        if answer == "trust":
            logged, _audit_note, permission_invocation_id = _begin_permission_audit(
                action_log_store, "GRANT", action_id,
            )
            if not logged:
                _warn_permission_audit("The permission grant and requested action were blocked because the audit intent could not be written.")
                return "denied", "The permission was not saved because its audit intent could not be recorded."
            try:
                saved, note = permission_store.approve(action_id, target)
            except KeyboardInterrupt:
                _warn_permission_audit("Permission grant was interrupted; its outcome is unknown and its audit intent remains unresolved. It will not be retried automatically.")
                return "interrupted", "The permission grant was interrupted. Its outcome is unknown; the requested action was not run."
            except Exception:  # noqa: BLE001  do not log exception text
                saved, note = False, "I could not save the permission. I did not grant it."
            permission_outcome = action_log.RESULT_SUCCESS if saved else action_log.RESULT_FAILED
            audit_finished, _finish_note = _finish_permission_audit(
                action_log_store, "GRANT", action_id, permission_outcome, permission_invocation_id,
            )
            if not audit_finished:
                _warn_permission_audit("The permission grant outcome could not be logged; its intent remains unresolved. The requested action was not run.")
                if saved:
                    return "failed", "The permission was saved, but its audit outcome could not be recorded. The app was not launched."
            if not saved:
                return "denied", "I could not save the permission. It was not granted, and the requested action was not run."
            _out(f"[permissions] {note}\n")

    invocation_id = None
    intent_id = None
    if decision.level == permissions.SENSITIVE:
        logged, note, invocation_id = action_log_store.begin_sensitive(action_id)
        if not logged:
            _out(f"[action log] {note}\n")
            return "denied", "The sensitive action was not run because its approval could not be logged."
    elif decision.level == permissions.TRUSTED:
        logged, note, intent_id = action_log_store.begin_trusted(action_id)
        if not logged:
            _out(f"[action log] {note}\n")
            return "denied", "The trusted action was not run because its intent could not be logged."

    try:
        run = action.get("run")
        if not callable(run):
            raise RuntimeError("No safe action handler is available.")
        ok, message = run()
        if ok is OUTCOME_UNKNOWN and (invocation_id is not None or intent_id is not None):
            _out("[action log] The outcome of this action could not be confirmed; it stays PENDING and will not be retried automatically. Review the action log.\n")
            return "uncertain", message
        result = action_log.RESULT_SUCCESS if ok else action_log.RESULT_FAILED
        error = "" if ok else "The action did not complete."
    except Exception as e:  # noqa: BLE001  action failures are recorded without raw exception text
        ok, message = False, f"The action could not be completed ({type(e).__name__})."
        result, error = action_log.RESULT_FAILED, "The action did not complete."

    except KeyboardInterrupt:
        if decision.level != permissions.SENSITIVE:
            raise
        _out("[action log] Sensitive action interrupted; its outcome is unknown and remains PENDING. It will not be retried automatically.\n")
        return "interrupted", "The sensitive action was interrupted. Its outcome is unknown, so I will not retry it."

    _log_action(action_log_store, action_id, decision.level, result, requested, granted, error, invocation_id, intent_id)
    return ("success" if ok else "failed"), message


def handle_permission_command(text, permission_store, action_log_store):
    """Handle local permission commands; these never reach Gemini."""
    command, _, arg = text.strip().partition(" ")
    command, arg = command.lower(), arg.strip()
    if command == "/permissions" and not arg:
        return True, (
            "Permission rules: trusted actions run directly; new installed apps ask once and can be remembered; "
            "sensitive actions ask every time; denied and unknown actions never run. Type /trusted to list approvals."
        )
    if command == "/trusted" and not arg:
        lines = ["Developer trusted actions:"]
        lines.extend(f"  {item}" for item in permission_store.developer_ids())
        entries = permission_store.user_entries()
        lines.append("Your installed-app approvals:")
        if entries:
            lines.extend(f"  {i}. {item['action_id']}" for i, item in enumerate(entries, 1))
        else:
            lines.append("  (none)")
        return True, "\n".join(lines)
    if command == "/trust" and not arg:
        return True, "Use /trust while SAMMI is asking about a new installed app."
    if command == "/untrust":
        if not arg:
            return True, "Use /untrust <number> from /trusted."
        entries = permission_store.user_entries()
        if not arg.isdigit():
            _ok, message = permission_store.revoke(arg)
            return True, message
        try:
            index = int(arg)
        except (TypeError, ValueError):
            _ok, message = permission_store.revoke(arg)
            return True, message
        if not 1 <= index <= len(entries):
            _ok, message = permission_store.revoke(arg)
            return True, message
        action_id = entries[index - 1]["action_id"]
        return _run_reducing_permission_change(
            "REVOKE", action_id, lambda: permission_store.revoke(arg), action_log_store,
        )
    if command == "/permission-reset" and not arg:
        if not _confirm_permission_reset():
            return True, "Okay, I kept your saved approvals."
        return _run_reducing_permission_change(
            "RESET", "permission_reset:all", permission_store.reset, action_log_store,
        )
    return False, ""


SCREENSHOT_ACTION = "take_screenshot:screen"
SCREENSHOT_HELP = "Use /screenshot to take one, or /screenshot on, /screenshot off, /screenshot status."


SCREENSHOT_OFF_DECLINED = "Screenshots are off, so I did not take one."
SCREENSHOT_ENABLE_QUESTION = (
    "SAMMI: Turn screenshots on? A screenshot captures everything visible on your screen (passwords, messages, pages). "
    "It is saved only on this laptop, unencrypted, in Pictures\\SAMMI Screenshots, and is never sent to Gemini. "
    "Screenshots then stay on until you type /screenshot off. (yes/no): ")


def _confirm_screenshot_enable():
    """2026-11-26 (Umer: "why do I have to type for screenshots"): ONE click on Yes in the window (a YES_NO card) or a
    typed 'yes' in the terminal. A voice transcript can ask for this but can never answer it (the listener is not
    running while a question is open). Only exactly 'yes' (any case) switches it on; anything else keeps it off."""
    try:
        answer = _ask(interaction.YES_NO, SCREENSHOT_ENABLE_QUESTION).strip()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.lower() == "yes"


def _enable_screenshots(permission_store, action_log_store):
    """Switch screenshots on after Umer confirmed: audited GRANT (write-ahead). Returns the message to say."""
    logged, _note, invocation_id = _begin_permission_audit(action_log_store, "GRANT", SCREENSHOT_ACTION)
    if not logged:
        _warn_permission_audit("Screenshots were not turned on because the change could not be recorded in the action log.")
        return "Screenshots stay off because the change could not be recorded in the action log."
    saved, _message = permission_store.enable_feature(SCREENSHOT_ACTION)
    outcome = action_log.RESULT_SUCCESS if saved else action_log.RESULT_FAILED
    finished, _finish_note = _finish_permission_audit(action_log_store, "GRANT", SCREENSHOT_ACTION, outcome, invocation_id)
    if not saved:
        return "I could not save the permission, so screenshots are still off."
    if not finished:
        _warn_permission_audit("Screenshots were turned on, but the audit outcome could not be recorded; review the unresolved audit entry.")
    return "Screenshots are on. Type /screenshot to take one, and /screenshot off to stop."


def take_screenshot_request(permission_store, action_log_store, brain):
    """A screenshot request (typed, spoken, the window's button or the brain). While screenshots are off, SAMMI first
    offers to switch them on with ONE click; a 'no' (or no answer) is logged DENIED exactly as before and nothing is
    captured. Then the capture runs through the permission gate as the TRUSTED action take_screenshot:screen."""
    capture = {"action_id": SCREENSHOT_ACTION, "label": "screenshot", "run": _screenshot_action}
    if not permission_store.feature_enabled(SCREENSHOT_ACTION):
        if not _confirm_screenshot_enable():
            execute_with_permission(capture, permission_store, action_log_store, brain)  # off -> DENIED row, nothing runs
            return SCREENSHOT_OFF_DECLINED
        message = _enable_screenshots(permission_store, action_log_store)
        if not permission_store.feature_enabled(SCREENSHOT_ACTION):
            return message
    _status, message = execute_with_permission(capture, permission_store, action_log_store, brain)
    return message


def _screenshot_action():
    """The action callback: capture and save locally. The file name is shown on screen only (never logged, never spoken)."""
    ok, message, path = screen_capture.take_screenshot()
    if ok and path is not None:
        _out(f"[screenshot] Saved as {path.name} in Pictures\\SAMMI Screenshots.\n")
    return ok, message


def handle_screenshot_setting(sub, permission_store, action_log_store):
    """/screenshot on | off | status | <anything else>. Returns the message to say. Never sends anything to Gemini."""
    enabled = permission_store.feature_enabled(SCREENSHOT_ACTION)
    if sub == "status":
        if enabled:
            return "Screenshots are on. Type /screenshot off to turn them off."
        return "Screenshots are off. Type /screenshot on to turn them on."
    if sub == "on":
        if enabled:
            return "Screenshots are already on."
        if not _confirm_screenshot_enable():
            return "Okay, screenshots stay off."
        return _enable_screenshots(permission_store, action_log_store)
    if sub == "off":
        if not enabled:
            return "Screenshots are already off."
        logged, _note, invocation_id = _begin_permission_audit(action_log_store, "REVOKE", SCREENSHOT_ACTION)
        if not logged:
            _warn_permission_audit("Audit logging was unavailable; screenshots are still being turned off, but this change was not recorded.")
        saved, message = permission_store.disable_feature(SCREENSHOT_ACTION)  # off in this session either way
        if logged:
            outcome = action_log.RESULT_SUCCESS if saved else action_log.RESULT_FAILED
            finished, _finish_note = _finish_permission_audit(action_log_store, "REVOKE", SCREENSHOT_ACTION, outcome, invocation_id)
            if not finished:
                _warn_permission_audit("The screenshot revocation outcome could not be logged; its intent remains unresolved.")
        if not saved:
            _out(f"[permissions] Warning: {message}\n")
            return "Screenshots are off for now, but this may not be remembered after a restart. If they come back on, type /screenshot off again."
        return "Screenshots are off."
    return SCREENSHOT_HELP


APP_CONTROL_KINDS = {"minimize": "window_minimize", "restore": "window_restore", "close": "app_close"}
CLOSE_CHECK_SECONDS = 2.0
_session_app_names = set()  # names of installed apps SAMMI started this session (for the control commands)


def _open_developer_app(action, app_tracker):
    """Developer apps/sites: tracked launch for chrome/brave when everything checks out, otherwise tools.run_action
    exactly as before (app_control decides; this runs only after the permission gate approved the action)."""
    validate = getattr(tools, "validate_installed_target", None)
    if validate is None:
        return tools.run_action(action)
    return app_control.open_developer_app(action, app_tracker, tools.run_action, validate)


# ---- 2026-11-26 (Umer, after the Dexter video): open a folder by voice, play a YouTube video, short acknowledgements --
MSG_FOLDER_OPENED_OWN = "Opening your folder."  # an authorized folder's name is never spoken (M6.1 rule)
ACK_ON_IT = "On it."             # said at once before several actions from one sentence run (voice only)
ACK_CHECKING = "Let me check."   # said at once before an internet search answer (it takes a few seconds)


def handle_open_folder(name, permission_store, action_log_store, brain):
    """Open ONE folder in File Explorer: a standard Windows folder or one Umer authorized. Allowed by voice: it only
    shows the folder (nothing is read, changed or sent). Goes through the permission gate and the action log."""
    key = quick_actions.standard_folder_key(name)
    if key is not None:
        path, label, alias = quick_actions.standard_folder_path(key), key.capitalize(), key
        done = quick_actions.MSG_FOLDER_OPENED.format(label=label)
    else:
        place = tool_executor.resolve_folder(name, permission_store.folders())
        if place is None or place[1]:
            return quick_actions.MSG_FOLDER_UNKNOWN
        alias = place[0]
        path, label, done = permission_store.folders().get(alias), "your folder", MSG_FOLDER_OPENED_OWN
    if not path:
        return quick_actions.MSG_FOLDER_MISSING

    def run():
        ok, problem = quick_actions.open_folder_path(path)
        return ok, (done if ok else problem)

    _status, message = execute_with_permission(
        {"action_id": permissions.make_action_id(permissions.OPEN_FOLDER_KIND, alias), "label": f"open {label}",
         "run": run}, permission_store, action_log_store, brain)
    return message


def handle_play_youtube(query, search_page, permission_store, action_log_store, brain, announce=True):
    """Find the first YouTube video for the words and open it (or YouTube's search page). The words go to YouTube's
    own search, exactly like typing them there. announce: say "Finding it on YouTube." first (the search takes ~1 s)."""
    if quick_actions.clean_query(query) is None:
        return quick_actions.MSG_YT_FAILED
    if announce and not search_page:
        say(quick_actions.MSG_FINDING, brain)
    _status, message = execute_with_permission(
        {"action_id": "play_youtube:video", "label": "play a YouTube video",
         "run": lambda: quick_actions.play_youtube(query, search_page, out=_out)},
        permission_store, action_log_store, brain)
    return message


def _open_installed_app(item, app_tracker):
    """Installed apps: tools.open_installed_app does all M4 checks, then starts the app through the tracking launcher
    (falls back to os.startfile exactly as before if no process could be started)."""
    if "launcher" not in inspect.signature(tools.open_installed_app).parameters:
        return tools.open_installed_app(item.target, item.label)
    key = str(item.action_id).split(":", 1)[1]
    _session_app_names.add(key)
    return tools.open_installed_app(item.target, item.label, launcher=app_control.tracked_launcher(app_tracker, key))


def find_app(name):
    """2026-11-28 (Umer: "open my vs code" failed). Returns (kind, found):
    - ("installed", tools.find_installed_app result): the unchanged M4 Start Menu path. Used first, and again with
      Windows' exact app name ("vs code" -> "Visual Studio Code"), so earlier approvals and "close <app>" keep working.
    - ("windows", windows_apps.find result): an app only Windows' own app list has (Store apps, WPS, AppData
      installs ...), or a clear refusal from it ("open registry editor").
    When Windows' list knows nothing either, the old result comes back unchanged (e.g. not_found -> the brain)."""
    finder = getattr(tools, "find_installed_app", None)
    found = finder(name) if callable(finder) else None
    if found is not None and found.status in ("ok", "ambiguous"):
        return "installed", found
    try:
        win = windows_apps.find(name)
    except Exception:  # noqa: BLE001  the old answer stays
        win = None
    if win is None or win.status in ("not_found", "invalid", "error"):
        return "installed", found
    if win.status == "ok" and callable(finder):
        again = finder(win.label)
        if again is not None and again.status == "ok":
            return "installed", again
    if win.status == "refused" and found is not None and found.status == "refused":
        return "installed", found
    return "windows", win


def open_windows_app(found, permission_store, action_log_store, brain):
    """The message for one windows_apps.find result, through the same permission gate (asked once, /trust remembers)."""
    if found.status == "ok":
        _status, message = execute_with_permission(
            {"action_id": found.action_id, "target": found.target, "label": found.label,
             "run": lambda item=found: windows_apps.open_app(item)},
            permission_store, action_log_store, brain)
        return message
    if found.status == "refused" and found.action_id:
        _status, message = execute_with_permission(
            {"action_id": found.action_id, "label": found.label, "denied_level": permissions.DENIED,
             "denied_reason": found.reason},
            permission_store, action_log_store, brain)
        return message
    return found.reason


def _controllable_names():
    return set(getattr(tools, "APPS", {})) | set(app_control.CONTROLLABLE_DEVELOPER_APPS) | _session_app_names


def _wait_until_closed(app_tracker, name, seconds=CLOSE_CHECK_SECONDS):
    """After WM_CLOSE: give the app a moment, then report how many tracked windows are provably still open."""
    deadline = time.monotonic() + seconds
    while True:
        still = app_tracker.open_window_count(name)
        if still == 0 or time.monotonic() >= deadline:
            return still
        time.sleep(0.2)


def _close_target(name):
    """(label, program_path, refusal) for 'close <name>'. path and refusal both None -> not an app: the sentence goes
    to Gemini as before. chrome/brave: App Paths + M4 validation; others: the exact Start Menu name (M4 checks)."""
    known = name in _controllable_names()
    exe_name = app_control.CONTROLLABLE_DEVELOPER_APPS.get(name)
    validate = getattr(tools, "validate_installed_target", None)
    if exe_name is not None:
        try:
            path = app_control.read_app_path(exe_name)
            ok, _why, canon = validate(path) if (path and validate) else (False, "", None)
        except Exception:  # noqa: BLE001
            ok, canon = False, None
        if ok and canon and os.path.basename(str(canon)).lower() == exe_name:
            return name, canon, None
        return name, None, f"I could not identify {name}'s program safely, so I will not close it."
    finder = getattr(tools, "find_installed_app", None)
    found = finder(name) if finder is not None else None
    exact = f"open_installed_app:{name}"
    if found is not None and found.status == "ok" and found.action_id == exact and found.target:
        return found.label, found.target, None
    if found is not None and found.status == "refused" and found.action_id == exact:
        return found.label or name, None, f"I found {found.label or name}, but its program did not pass my safety checks, so I will not close it."
    if known:
        return name, None, f"I can only close apps whose program I can identify safely, and I cannot do that for {name}."
    return name, None, None


def _wait_until_gone(targets, windows, seconds=CLOSE_CHECK_SECONDS):
    """After WM_CLOSE: give the app a moment, then report how many of the confirmed windows still exist."""
    deadline = time.monotonic() + seconds
    while True:
        still = app_control.still_open(targets, windows)
        if still == 0 or time.monotonic() >= deadline:
            return still
        time.sleep(0.2)


def handle_app_close(name, app_tracker, permission_store, action_log_store, brain):
    """close <name> (M5.3 revision 2026-11-11): the app's windows, whether SAMMI opened it or not. SENSITIVE
    (a fresh confirmation every time). WM_CLOSE only; dialogs and busy windows are left alone; never kills.
    Returns None when <name> is not an app SAMMI can identify (the sentence then goes to Gemini as before)."""
    label, exe, refusal = _close_target(name)
    action_id = permissions.make_action_id("app_close", name)
    if action_id is None or (exe is None and refusal is None):
        return None

    def deny(reason):
        _status, message = execute_with_permission(
            {"action_id": action_id, "label": label, "denied_level": permissions.DENIED, "denied_reason": reason},
            permission_store, action_log_store, brain)
        return message

    if exe is None:
        return deny(refusal)
    windows, processes = app_tracker.windows, app_tracker.processes
    try:
        targets, busy = app_control.find_app_windows(exe, windows, processes)
    except Exception:  # noqa: BLE001
        return deny(f"I could not read the list of open windows, so I did not close {label}.")
    if not targets:
        return deny(f"{label} has a dialog open, so I left it for you." if busy else f"I found no open {label} window.")

    def run():
        report = app_control.close_app_windows(exe, targets, windows, processes)
        still = _wait_until_gone(targets, windows) if report.requested else app_control.still_open(targets, windows)
        return (report.requested > 0 and report.refused == 0), app_control.app_close_message(label, report, len(busy), still)

    count = len(targets)
    question = f"close {label} ({count} window{'s' if count != 1 else ''})"
    if busy:
        question += f"; {len(busy)} with a dialog open will be left alone"
    _status, message = execute_with_permission({"action_id": action_id, "label": question, "run": run},
                                               permission_store, action_log_store, brain)
    return message


# ---- M6.1: authorized folders and read-only file-name search -----------------------------------
# Privacy: file commands are handled here, on this laptop. No file command, file name, path, search result or file
# detail is ever sent to Gemini. Spoken replies carry counts only (names and paths are printed on screen), because
# spoken text goes to the speech service (and, with SAMMI_SPEECH=ur, through Gemini). A spoken file command is refused
# (the transcript is not acted on). Since the final security remediation (2026-11-15) /mic is transcribed LOCALLY by
# Vosk, so the refusal is now about mishearing (a wrong name or folder), not about Gemini.
FOLDERS_HELP = "Use /folders, /folders add <name> <path>, or /folders remove <name>."
FIND_HELP = "To search your authorized folders, type: find files <words>, optionally ending with: in <folder name>."
MIC_FILE_REFUSAL = ("I can't do file commands by voice, because speech recognition can mishear a file or folder name. "
                    "Please type the command instead.")
_FIND_PREFIXES = ("/find ", "find files ", "find file ", "search files ", "search file ")
_FIND_WORDS = frozenset({"find", "search", "locate", "dhoondo", "dhundo", "dhoondho"})
_FILE_WORDS = frozenset({"file", "files", "folder", "folders", "document", "documents"})


def parse_find_command(text):
    """(query, alias_or_None) for 'find files <words> [in <name>]', '/find <words>', 'search files <words>'; else None."""
    t = " ".join(str(text or "").split())
    low = t.lower()
    if low == "/find":
        return "", None
    for prefix in _FIND_PREFIXES:
        if low.startswith(prefix):
            rest = t[len(prefix):].strip()
            m = re.match(r"^(.*\S)\s+in\s+([A-Za-z0-9_\-]+)$", rest)
            if m and permissions.valid_folder_alias(m.group(2).lower()):
                return m.group(1).strip(), m.group(2).lower()
            return rest, None
    return None


def is_file_command(text):
    """True for /folders, a find command, or a request that clearly asks to find/search files (kept local)."""
    t = str(text or "").strip()
    if t.split(" ", 1)[0].lower() == "/folders" or parse_find_command(t) is not None:
        return True
    words = re.findall(r"[a-z]+", t.lower())
    return bool(words) and words[0] in _FIND_WORDS and any(w in _FILE_WORDS for w in words)


def _confirm_folder_add(alias, path):
    """A fresh typed YES (input(), so a /mic transcript can never answer it)."""
    try:
        answer = _ask(interaction.TYPED_YES, 
            f"SAMMI: Authorize folder '{alias}' = {path} ? SAMMI will be able to search the names of files and folders in "
            "it (read-only). SAMMI's own folders inside it are always skipped, and nothing is sent to Gemini. "
            "Type YES to confirm: "
        ).strip()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.lower() == "yes"


def handle_folders_command(text, permission_store, action_log_store):
    """/folders | /folders add <name> <path> | /folders remove <name>. Returns (message_to_say, lines_to_print).
    The spoken message never contains a folder name or path; details are printed."""
    parts = str(text).strip().split(None, 2)
    sub = parts[1].lower() if len(parts) > 1 else ""
    folders = permission_store.folders()
    if sub in ("", "list"):
        if not folders:
            return "No folders are authorized yet. Type /folders add <name> <path> to add one.", []
        lines = [f"  {alias}: {path}" for alias, path in folders.items()]
        return f"You have {len(folders)} authorized folder{'s' if len(folders) != 1 else ''}. They are on screen.", lines
    if sub == "add":
        alias, _, path = (parts[2] if len(parts) > 2 else "").partition(" ")
        alias, path = alias.strip().lower(), path.strip().strip('"').strip()
        if not alias or not path:
            return "Use /folders add, then a short name, then the folder path.", []
        if not permissions.valid_folder_alias(alias):
            return "Folder names may use a-z, 0-9, _ and - (at most 24 characters), and cannot be 'all'.", []
        if alias in folders:
            return "That folder name is already used. Remove it first with /folders remove.", []
        check = file_manager.validate_folder(path)
        if not check.ok:
            return check.reason, []
        if any(os.path.normcase(p) == os.path.normcase(check.path) for p in folders.values()):
            return "That folder is already authorized under another name.", []
        if not _confirm_folder_add(alias, check.path):
            return "Okay, I did not authorize that folder.", []
        action_id = f"{permissions.FOLDER_ACCESS_KIND}:{alias}"
        logged, _note, invocation_id = _begin_permission_audit(action_log_store, "GRANT", action_id)
        if not logged:
            _warn_permission_audit("The folder was not authorized because the change could not be recorded in the action log.")
            return "The folder was not authorized because the change could not be recorded in the action log.", []
        saved, message = permission_store.enable_folder(alias, check.path)
        outcome = action_log.RESULT_SUCCESS if saved else action_log.RESULT_FAILED
        finished, _finish_note = _finish_permission_audit(action_log_store, "GRANT", action_id, outcome, invocation_id)
        if not saved:
            return message, []
        if not finished:
            _warn_permission_audit("The folder was authorized, but the audit outcome could not be recorded; review the unresolved audit entry.")
        return "Folder authorized. SAMMI's own folders inside it are always skipped.", [f"  {alias}: {check.path}"]
    if sub == "remove":
        alias = (parts[2] if len(parts) > 2 else "").strip().lower()
        if alias not in folders:
            return "There is no authorized folder with that name. Type /folders to see them.", []
        action_id = f"{permissions.FOLDER_ACCESS_KIND}:{alias}"
        logged, _note, invocation_id = _begin_permission_audit(action_log_store, "REVOKE", action_id)
        if not logged:
            _warn_permission_audit("Audit logging was unavailable; the folder is still being removed, but this change was not recorded.")
        saved, message = permission_store.disable_folder(alias)  # removed in this session either way
        if logged:
            outcome = action_log.RESULT_SUCCESS if saved else action_log.RESULT_FAILED
            finished, _finish_note = _finish_permission_audit(action_log_store, "REVOKE", action_id, outcome, invocation_id)
            if not finished:
                _warn_permission_audit("The folder removal outcome could not be logged; its intent remains unresolved.")
        if not saved:
            _out(f"[permissions] Warning: {message}\n")
            return "The folder is removed for now, but this may not be remembered after a restart. If it comes back, remove it again.", []
        return "Folder removed.", []
    return FOLDERS_HELP, []


def _print_search_result(result):
    """Names and paths go to the screen only."""
    if result.matches:
        _out("Search results (shown on screen only):")
        for i, m in enumerate(result.matches, 1):
            _out(f"  {i}. {m.alias}\\{m.relative}{chr(92) if m.is_dir else ''}")
    if result.folders_refused:
        _out(f"  Not searched (failed the safety check): {', '.join(result.folders_refused)}")
    _out()


def handle_find(query, alias, permission_store, action_log_store, brain):
    """Read-only file-name search through the permission gate (folder_search:<alias> or folder_search:all).
    Returns the message to say (counts only)."""
    if not query:
        return FIND_HELP
    if file_manager.normalize_query(query) is None:
        return file_manager.spoken_summary(None)
    action_id = permissions.make_action_id("folder_search", alias or permissions.FOLDER_ALL)

    def run():
        folders = permission_store.folders()
        chosen = {alias: folders[alias]} if alias else folders
        result = file_manager.search(chosen, query)
        if result is None:
            return False, file_manager.spoken_summary(None)
        _print_search_result(result)
        return True, file_manager.spoken_summary(result)

    _status, message = execute_with_permission({"action_id": action_id, "label": "file search", "run": run},
                                               permission_store, action_log_store, brain)
    return message


# ---- M6.2: create a folder or an empty .txt file (SENSITIVE: asks every time) ------------------------------------
# Same privacy rules as M6.1: handled here, never sent to Gemini; names and places are printed on screen only (the
# confirmation question is printed, not spoken); spoken replies are fixed texts; /mic create commands are refused.
CREATE_HELP = ("To create something in an authorized folder, type: create folder <name> in <folder name>, or create file "
               "<name>.txt in <folder name>. You can add a place inside that folder after a backslash.")
_CREATE_VERBS = frozenset({"create", "make", "new", "banao", "bana"})
_CREATE_OBJECTS = frozenset({"folder", "folders", "file", "files"})


def parse_create_command(text):
    """(kind, name, alias, parent) for 'create|make|new folder|file <name> in <alias>[\\<sub>\\...]'.
    kind is 'folder' or 'file'. Missing parts come back as '' / None (the caller shows the help). Not a create -> None."""
    t = " ".join(str(text or "").split())
    m = re.match(r"^(create|make|new)\s+(folder|file)\s+(.+)$", t, re.IGNORECASE)
    if not m:
        return None
    kind, rest = m.group(2).lower(), m.group(3)
    i = rest.lower().rfind(" in ")
    if i < 0:
        return kind, "", None, None
    name = rest[:i].strip().strip('"').strip()
    location = rest[i + 4:].strip().strip('"').strip()
    alias, _, parent = location.partition("\\")
    return kind, name, alias.lower(), parent


def is_create_request(text):
    """True for a create command, or a request that clearly asks to create/make a folder or file (kept local)."""
    if parse_create_command(text) is not None:
        return True
    words = re.findall(r"[a-z]+", str(text or "").lower())
    return bool(words) and words[0] in _CREATE_VERBS and any(w in _CREATE_OBJECTS for w in words)


def handle_create(kind, name, alias, parent, permission_store, action_log_store, brain):
    """create_folder:<alias> / create_file:<alias> through the permission gate (SENSITIVE). Returns the message to say."""
    if not name or alias is None:
        return CREATE_HELP
    if not permissions.valid_folder_alias(alias):
        return "That is not a folder name I know. Type /folders to see your folders."
    action_id = permissions.make_action_id(f"create_{kind}", alias)
    what = "folder" if kind == "folder" else "empty text file"

    def deny(reason):
        _status, message = execute_with_permission(
            {"action_id": action_id, "label": f"create {what}", "denied_level": permissions.DENIED, "denied_reason": reason},
            permission_store, action_log_store, brain)
        return message

    folders = permission_store.folders()
    if alias not in folders:
        return deny(permissions.FOLDER_OFF_REASON)
    plan = file_create.check_create(kind, folders[alias], parent, name)
    if not plan.ok:
        return deny(plan.reason)
    _out(f"  To be created ({what}): {alias}\\{plan.relative}\n")

    def run():
        current = permission_store.folders()
        if alias not in current:
            return False, permissions.FOLDER_OFF_REASON
        result = file_create.create(kind, current[alias], parent, name)
        if result.ok:
            _out(f"  Created: {alias}\\{result.relative}\n")
        return result.ok, file_create.spoken_result(result)

    _status, message = execute_with_permission(
        {"action_id": action_id, "label": f"create {what} {alias}\\{plan.relative}", "run": run},
        permission_store, action_log_store, brain)
    return message


# ---- M6.3: rename / move ONE file inside authorized folders (SENSITIVE: asks every time) -------------------------
# Routing is FAIL-CLOSED: typed text whose lead word (after at most one fixed polite phrase) is "move" or "rename" is
# handled here and never given to Gemini; help / ambiguous replies are fixed texts (examples are printed, not spoken).
# Spoken /mic COMMANDS are refused (their audio was already transcribed by Gemini -- privacy NOT MET for spoken
# commands). /mic typed as the ANSWER to the confirmation question is the separate M4 path (local Vosk only).
# The question-time plan (file_move.check_move) is made ONCE; its identity and dirs objects go unchanged to move().
MOVE_HELP = ("To rename a file, type rename, the folder name, a backslash and the file, then the word to and the new name. "
             "To move a file, type move and the file the same way, then the word to and the folder to move it into. "
             "If a name contains the word to, put both parts in double quotes. The examples are on screen. "
             "If this wasn't about a file, ask it another way, for example: Help me move the meeting to Friday.")
MOVE_AMBIGUOUS = ("I could not tell which part is the file and which is the target, because the word to appears more than "
                  "once or the quotes do not match. Put both parts in double quotes. An example is on screen.")
MOVE_EXAMPLES = ("  Examples:\n"
                 "    rename docs\\Work\\a.txt to b.txt\n"
                 "    move docs\\Work\\a.txt to desk\\Inbox\n"
                 "    rename \"docs\\Work\\a to b.txt\" to \"c.txt\"\n")
_MOVE_LEAD_PHRASES = tuple(sorted(("please", "pls", "plz", "kindly", "sammi", "can you", "could you", "would you", "will you",
                                   "i want to", "i'd like to", "i need to", "let's", "lets"), key=len, reverse=True))
_MOVE_VERBS = frozenset({"move", "rename"})
_MOVE_TO_RE = re.compile(r"\s+to\s+", re.IGNORECASE)
_MOVE_QUOTED_RE = re.compile(r'"([^"]*)"\s+to\s+"([^"]*)"', re.IGNORECASE)


def move_lead_word(text):
    """(lead word in lower case, text after at most ONE leading polite phrase). The lead word is the first word."""
    t = str(text or "").strip()
    low = t.lower()
    for phrase in _MOVE_LEAD_PHRASES:
        if low.startswith(phrase) and len(low) > len(phrase) and low[len(phrase)] in " ,\t":
            t = t[len(phrase):].lstrip(" ,\t")
            break
    m = re.match(r"[A-Za-z']+", t)
    return (m.group(0).lower() if m else ""), t


def is_move_request(text):
    """Fail-closed: True whenever the lead word is move or rename (handled locally, never by Gemini)."""
    return move_lead_word(text)[0] in _MOVE_VERBS


def parse_move_command(text):
    """("ok", op, src_alias, src_rel, dst_alias, dst_parent, new_name) | ("ambiguous",) | ("help",); None if not a move.
    No 'to' -> help; two or more 'to' (unquoted) or malformed quotes -> ambiguous. Names are kept as typed."""
    lead, t = move_lead_word(text)
    if lead not in _MOVE_VERBS:
        return None
    rest = t[len(lead):]
    if rest and not rest[0].isspace():
        return ("help",)
    rest = rest.strip()
    if '"' in rest:
        m = _MOVE_QUOTED_RE.fullmatch(rest)
        if not m:
            return ("ambiguous",)
        src, dst = m.group(1), m.group(2)
    else:
        parts = _MOVE_TO_RE.split(rest)
        if len(parts) == 1:
            return ("help",)
        if len(parts) > 2:
            return ("ambiguous",)
        src, dst = parts[0].strip(), parts[1].strip()
    alias, sep, src_rel = src.partition("\\")
    alias = alias.lower()
    if not sep or not src_rel or not permissions.valid_folder_alias(alias):
        return ("help",)
    if lead == "rename":
        if not dst or "\\" in dst or "/" in dst:
            return ("help",)
        return ("ok", "rename", alias, src_rel, alias, "", dst)
    dst_alias, _, dst_parent = dst.partition("\\")
    dst_alias = dst_alias.lower()
    if not permissions.valid_folder_alias(dst_alias):
        return ("help",)
    return ("ok", "move", alias, src_rel, dst_alias, dst_parent, None)


def handle_move(op, src_alias, src_rel, dst_alias, dst_parent, new_name, permission_store, action_log_store, brain):
    """rename_file:<alias> / move_file:<alias> through the permission gate (SENSITIVE). Returns the message to say.
    Names and places are printed on screen only; the spoken message is always a fixed text."""
    kind, verb = ("rename_file", "rename") if op == "rename" else ("move_file", "move")
    action_id = permissions.make_action_id(kind, src_alias)
    if action_id is None:
        return MOVE_HELP

    def deny(reason):
        _status, message = execute_with_permission(
            {"action_id": action_id, "label": f"{verb} a file", "denied_level": permissions.DENIED, "denied_reason": reason},
            permission_store, action_log_store, brain)
        return message

    folders = permission_store.folders()
    if src_alias not in folders or dst_alias not in folders:
        return deny(permissions.FOLDER_OFF_REASON)
    src_root, dst_root = folders[src_alias], folders[dst_alias]
    if op == "rename":
        plan = file_move.check_move("rename", src_root, src_rel, new_name=new_name)
    else:
        plan = file_move.check_move("move", src_root, src_rel, dst_root, dst_parent)
    if not plan.ok:
        return deny(plan.reason)
    src_shown, dst_shown = f"{src_alias}\\{plan.src_relative}", f"{dst_alias}\\{plan.dst_relative}"
    modified = time.strftime("%Y-%m-%d %H:%M", time.localtime(plan.identity[3] / 1e9))
    _out(f"  To be {'renamed' if op == 'rename' else 'moved'}: {src_shown} -> {dst_shown} ({plan.identity[2]:,} bytes, modified {modified})\n")

    def run():
        current = permission_store.folders()
        if not all(a in current and os.path.normcase(current[a]) == os.path.normcase(folders[a]) for a in {src_alias, dst_alias}):
            return False, permissions.FOLDER_OFF_REASON
        if op == "rename":
            result = file_move.move("rename", src_root, src_rel, new_name=new_name, expected=plan.identity, expected_dirs=plan.dirs)
        else:
            result = file_move.move("move", src_root, src_rel, dst_root, dst_parent, expected=plan.identity, expected_dirs=plan.dirs)
        spoken = file_move.spoken_result(result)
        if result.ok:
            _out(f"  {'Renamed' if op == 'rename' else 'Moved'}: {src_shown} -> {dst_shown}\n")
            return True, spoken
        if result.reason == file_move.R_LINK_ADDED:
            _out(f"  Done, but another program gave the file a second name at the same time: {src_shown} -> {dst_shown}\n")
            return True, spoken
        if result.reason == file_move.R_REDIRECTED:
            _out(f"  NOT in the chosen folder. Planned: {src_shown} -> {dst_shown}. Check it; nothing was moved again or deleted.\n")
            return OUTCOME_UNKNOWN, spoken
        if result.reason == file_move.R_VERIFY:
            _out(f"  Not confirmed. Planned: {src_shown} -> {dst_shown}. Check the folder; nothing was undone or deleted.\n")
            return OUTCOME_UNKNOWN, spoken
        return False, spoken

    _status, message = execute_with_permission(
        {"action_id": action_id, "label": f"{verb} {src_shown} -> {dst_shown}", "run": run},
        permission_store, action_log_store, brain)
    return message


# ---- M6.4: SAMMI Trash -- move ONE file into SAMMI_Trash of the SAME authorized folder (SENSITIVE: asks every time) --
# NEVER a permanent delete: the file is moved with the UNCHANGED M6.3 file_move.move() (lock chain from the drive root,
# ReplaceIfExists FALSE, question-time binding of plan.identity / plan.dirs). Routing is FAIL-CLOSED like M6.3: typed
# text whose lead word (after at most one fixed polite phrase) is "trash" or "delete" is handled here and never given
# to Gemini; "delete" also only moves the file to SAMMI_Trash. SAMMI never creates SAMMI_Trash by itself (Umer creates
# it with the M6.2 create command), never empties it, and records no origin; restoring = the M6.3 move command.
# Spoken /mic COMMANDS are refused. Names and places are printed on screen only; spoken replies are fixed texts.
TRASH_FOLDER = "SAMMI_Trash"
TRASH_HELP = ("To move a file to SAMMI Trash, type trash, the folder name, a backslash and the file. Nothing is ever "
              "deleted permanently. The example is on screen. If this wasn't about a file, ask it another way.")
TRASH_EXAMPLES = ("  Example:\n"
                  "    trash docs\\Work\\old.txt\n"
                  "  (delete docs\\Work\\old.txt does the same: the file goes to docs\\SAMMI_Trash and is never deleted.)\n"
                  "  To take a file back out: move docs\\SAMMI_Trash\\old.txt to docs\\Work\n")
TRASH_MISSING = ("That authorized folder has no SAMMI Trash folder yet, so I did not change anything. "
                 "The command to create it is on screen.")
TRASH_EXISTS = ("A file with the same name is already in SAMMI Trash, so I did not change anything. "
                "Rename one of them first.")
TRASH_ALREADY = "That file is already in SAMMI Trash."
TRASH_DONE = "I moved the file to SAMMI Trash. Nothing was deleted."
_TRASH_VERBS = frozenset({"trash", "delete"})


def is_trash_request(text):
    """Fail-closed: True whenever the lead word is trash or delete (handled locally, never by Gemini)."""
    return move_lead_word(text)[0] in _TRASH_VERBS


def parse_trash_command(text):
    """("ok", alias, src_rel) | ("help",); None if not a trash request. Double quotes may wrap the whole target.
    Names are kept as typed."""
    lead, t = move_lead_word(text)
    if lead not in _TRASH_VERBS:
        return None
    rest = t[len(lead):]
    if not rest or not rest[0].isspace():
        return ("help",)
    rest = rest.strip()
    if len(rest) >= 2 and rest[0] == '"' and rest[-1] == '"' and rest.count('"') == 2:
        rest = rest[1:-1]
    elif '"' in rest:
        return ("help",)
    alias, sep, src_rel = rest.partition("\\")
    alias = alias.lower()
    if not sep or not src_rel or not permissions.valid_folder_alias(alias):
        return ("help",)
    return ("ok", alias, src_rel)


def _trash_folder_missing(root):
    """Only chooses the refusal text; every safety decision is made by file_move."""
    try:
        return not os.path.lexists(os.path.join(root, TRASH_FOLDER))
    except Exception:  # noqa: BLE001
        return False


def handle_trash(alias, src_rel, permission_store, action_log_store, brain):
    """trash_file:<alias> through the permission gate (SENSITIVE). Moves ONE file into <alias>\\SAMMI_Trash with
    file_move.move(); never deletes, never overwrites. Returns the message to say (always a fixed text)."""
    action_id = permissions.make_action_id("trash_file", alias)
    if action_id is None:
        return TRASH_HELP

    def deny(reason):
        _status, message = execute_with_permission(
            {"action_id": action_id, "label": "move a file to SAMMI Trash", "denied_level": permissions.DENIED, "denied_reason": reason},
            permission_store, action_log_store, brain)
        return message

    folders = permission_store.folders()
    if alias not in folders:
        return deny(permissions.FOLDER_OFF_REASON)
    root = folders[alias]
    if src_rel.split("\\", 1)[0].casefold() == TRASH_FOLDER.casefold():
        return deny(TRASH_ALREADY)
    plan = file_move.check_move("move", root, src_rel, root, TRASH_FOLDER)
    if not plan.ok:
        reason = plan.reason
        if reason == file_move.R_PLACE_MISSING and _trash_folder_missing(root):
            _out(f"  To create it, type: create folder {TRASH_FOLDER} in {alias}\n")
            reason = TRASH_MISSING
        elif reason == file_move.R_EXISTS:
            reason = TRASH_EXISTS
        return deny(reason)
    src_shown, dst_shown = f"{alias}\\{plan.src_relative}", f"{alias}\\{plan.dst_relative}"
    modified = time.strftime("%Y-%m-%d %H:%M", time.localtime(plan.identity[3] / 1e9))
    _out(f"  To be moved to SAMMI Trash (not deleted): {src_shown} -> {dst_shown} ({plan.identity[2]:,} bytes, modified {modified})\n")

    def run():
        current = permission_store.folders()
        if alias not in current or os.path.normcase(current[alias]) != os.path.normcase(root):
            return False, permissions.FOLDER_OFF_REASON
        result = file_move.move("move", root, src_rel, root, TRASH_FOLDER, expected=plan.identity, expected_dirs=plan.dirs)
        if result.ok:
            _out(f"  Moved to SAMMI Trash: {src_shown} -> {dst_shown}\n")
            return True, TRASH_DONE
        if result.reason == file_move.R_LINK_ADDED:
            _out(f"  Done, but another program gave the file a second name at the same time: {src_shown} -> {dst_shown}\n")
            return True, result.reason
        if result.reason in (file_move.R_REDIRECTED, file_move.R_VERIFY):
            _out(f"  Not confirmed. Planned: {src_shown} -> {dst_shown}. Check the folder; nothing was undone or deleted.\n")
            return OUTCOME_UNKNOWN, result.reason
        return False, TRASH_EXISTS if result.reason == file_move.R_EXISTS else file_move.spoken_result(result)

    _status, message = execute_with_permission(
        {"action_id": action_id, "label": f"move {src_shown} to SAMMI Trash (not a permanent delete)", "run": run},
        permission_store, action_log_store, brain)
    return message


def _minimize_known_app(name, permission_store, action_log_store, brain):
    """2026-12-01 (Umer's live test: "minimize chrome" was refused because Chrome was already running; approved by Umer
    before the change): minimize every open window of a KNOWN app (desktop_control.KNOWN_APPS), not only the ones SAMMI
    opened. Minimize only hides a window. Restore / close keep their M5.3 rules. None = not a known app, or outside
    the real app (where no real window is ever touched): the M5.3 answer stays."""
    key = desktop_control.app_key(name)
    if key is None or key == "sammi":
        return None
    try:
        desktop_control.find_window(key)
    except desktop_control.NotHere:
        return None
    _status, message = execute_with_permission(
        {"action_id": "window_arrange:minimize", "label": f"minimize {desktop_control.label(key)}",
         "run": lambda: desktop_control.minimize(key)},
        permission_store, action_log_store, brain)
    return message


MSG_STOPPED_TURN = "SAMMI: (stopped)\n"
FRONT_CLOSE_PHRASES = frozenset({"close this window", "close this", "close it", "close this tab", "close the window",
                                 "close this app", "close window"})
MSG_CLOSE_FRONT_UNKNOWN = ("I can't tell which app is in front, so I did not close anything. Say the app's name, "
                           "for example: close chrome.")


def handle_close_front(app_tracker, permission_store, action_log_store, brain):
    """2026-12-02 ("SAMMI ye band kar do"): close the app whose window is in front, through the unchanged close rule
    (app_control: a known app, asked EVERY time, never a forced kill). Unknown front window: nothing is closed.
    None outside the real app (no real window is ever looked at): the sentence then goes on as before."""
    try:
        key = desktop_control.front_app_key()
    except desktop_control.NotHere:
        return None
    if key is None or key in ("sammi", "youtube"):
        return MSG_CLOSE_FRONT_UNKNOWN
    name = app_control.parse_close_command(f"close {desktop_control.label(key).lower()}")
    if not name:
        return MSG_CLOSE_FRONT_UNKNOWN
    return handle_app_close(name, app_tracker, permission_store, action_log_store, brain) or MSG_CLOSE_FRONT_UNKNOWN


def handle_app_control(act, name, app_tracker, permission_store, action_log_store, brain):
    """minimize / restore / close <name> (M5.3). Only windows SAMMI opened this session (app_control re-proves this
    right before acting). Everything goes through execute_with_permission and the action log; close is SENSITIVE
    (a fresh confirmation every time). Never terminates a process, never touches another window."""
    action_id = permissions.make_action_id(APP_CONTROL_KINDS[act], name)
    if action_id is None:
        return "I cannot control that."
    owned = app_tracker.verified_windows(name)
    if not owned and act == "minimize":
        any_window = _minimize_known_app(name, permission_store, action_log_store, brain)
        if any_window is not None:
            return any_window
    if not owned:
        _status, message = execute_with_permission(
            {"action_id": action_id, "label": name, "denied_level": permissions.DENIED,
             "denied_reason": f"I can only {act} windows that I opened myself in this session, and I have no open {name} window."},
            permission_store, action_log_store, brain,
        )
        return message
    count = len(owned)
    windows_text = f"{count} window{'s' if count != 1 else ''}"

    def run():
        try:
            result = app_tracker.control(name, act)
        except app_control.NotOwned:
            return False, f"I can no longer prove that the {name} window is mine, so I did not {act} it."
        if act == "close":
            still = _wait_until_closed(app_tracker, name)
            return result.refused == 0, app_control.close_message(name, result, still)
        done = result.requested
        verb = "Minimized" if act == "minimize" else "Restored"
        return True, f"{verb} {name} ({done} window{'s' if done != 1 else ''})."

    label = f"close {name} ({windows_text})" if act == "close" else f"{act} {name} ({windows_text})"
    _status, message = execute_with_permission({"action_id": action_id, "label": label, "run": run},
                                               permission_store, action_log_store, brain)
    return message


# 2026-12-01 (Umer's live test: with the internet off, only "[error] No answer from Gemini ... [Errno 11001]" appeared):
# a plain spoken answer when Gemini cannot be reached at all. The [error] line is still printed as before.
MSG_OFFLINE = "I'm offline right now. Apps, windows, songs and volume still work."  # <= 80 chars: cached as audio


def is_offline_error(error):
    """True for brain.py's "no connection" error (DNS / network down), not for busy / timeout / refused."""
    return "(no connection)" in str(error)


# ---- remediation 2026-11-14: input cleaning, "still thinking" notice, privacy controls ---------------------------
THINKING_NOTICE_SECONDS = 6
PRIVACY_VOICE_REFUSAL = "Privacy settings can only be changed by typing /privacy."
PRIVACY_HELP = ("Type /privacy to see what can leave this laptop. Change it with /privacy profile on or off, "
                "/privacy memory relevant or off, or /privacy history and a number from 0 to 20. "
                "/privacy preview and a message shows what that message would carry, without sending anything.")


def clean_input(text):
    """Strip spaces and invisible format characters (BOM, zero-width) at both ends, so 'exit' with a BOM is 'exit'."""
    t = str(text or "").strip()
    while t and unicodedata.category(t[0]) == "Cf":
        t = t[1:].lstrip()
    while t and unicodedata.category(t[-1]) == "Cf":
        t = t[:-1].rstrip()
    return t


def reply_with_notice(brain, text, ask=None):
    """brain.reply(text) (or ask(text)), printing a 'still thinking' line (screen only) if it takes longer than
    THINKING_NOTICE_SECONDS."""
    timer = threading.Timer(THINKING_NOTICE_SECONDS, lambda: _out("SAMMI: still thinking...\n", flush=True))
    timer.daemon = True
    timer.start()
    try:
        return (ask or brain.reply)(text)
    finally:
        timer.cancel()


def brain_router(brain):
    """The brain's tool router (Phase 1), or None: a brain without route(), or SAMMI_BRAIN=off in .env."""
    if os.getenv("SAMMI_BRAIN", "on").strip().lower() in {"0", "off", "no", "false"}:
        return None
    route = getattr(brain, "route", None)
    return route if callable(route) else None


def _confirm_privacy_enable(what):
    """A fresh typed YES before MORE personal data may leave the laptop (input(), so /mic can never answer it)."""
    try:
        answer = _ask(interaction.TYPED_YES, f"SAMMI: This sends {what} to Gemini (Google). Type YES to confirm: ").strip()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.lower() == "yes"


def _privacy_set(prefs, key, value, done_text):
    ok, note = prefs.set(key, value)
    if ok:
        return done_text, []
    return done_text + " It works until SAMMI closes, but it could not be saved.", [f"[settings] {note}"]


# Final review 2026-11-14: profile/memory consent changes are recorded in the action log with the existing
# PERMISSION GRANT/REVOKE events (action_log.py unchanged). Only the fixed action id is stored -- never note text,
# profile text or the message. Turning MORE context on fails closed (no audit intent -> no change); turning it OFF
# is never blocked by logging (same rule as /screenshot and the other permission reductions).
PRIVACY_AUDIT_IDS = {"privacy_profile": "privacy:profile", "privacy_memory": "privacy:memory"}
PRIVACY_AUDIT_REFUSED = {
    "privacy_profile": "Profile context stays off because the change could not be recorded in the action log.",
    "privacy_memory": "Memory context stays off because the change could not be recorded in the action log.",
}
# Final closure 2026-11-15: /privacy history changes are audited the same way, with the fixed id privacy:history.
# A larger window (more earlier messages go to Gemini) is a GRANT and fails closed; a smaller one is a REVOKE and is
# never blocked. Only the id and the direction are recorded -- never the number, the message or conversation text.
PRIVACY_AUDIT_IDS["history_turns"] = "privacy:history"
PRIVACY_AUDIT_REFUSED["history_turns"] = ("The history setting was not changed because the change could not be "
                                          "recorded in the action log.")


def _privacy_change_audited(prefs, key, value, done_text, action_log_store, enabling):
    """_privacy_set, wrapped in a PERMISSION GRANT (enabling) or REVOKE audit event when the value really changes."""
    if action_log_store is None:
        return _privacy_set(prefs, key, value, done_text)
    try:
        unchanged = prefs.get(key) == value
    except Exception:  # noqa: BLE001  unknown state: treat it as a change, so it is audited
        unchanged = False
    if unchanged:
        return _privacy_set(prefs, key, value, done_text)
    action_id = PRIVACY_AUDIT_IDS[key]
    event = "GRANT" if enabling else "REVOKE"
    logged, _note, invocation_id = _begin_permission_audit(action_log_store, event, action_id)
    if not logged:
        if enabling:
            _warn_permission_audit("The privacy setting was not changed because the change could not be recorded in the action log.")
            return PRIVACY_AUDIT_REFUSED[key], []
        _warn_permission_audit("Audit logging was unavailable; the privacy setting is still being turned off, but this change was not recorded.")
    message, lines = _privacy_set(prefs, key, value, done_text)
    if logged:
        try:
            effective = prefs.get(key) == value
        except Exception:  # noqa: BLE001
            effective = False
        outcome = action_log.RESULT_SUCCESS if effective else action_log.RESULT_FAILED
        finished, _finish_note = _finish_permission_audit(action_log_store, event, action_id, outcome, invocation_id)
        if not finished:
            _warn_permission_audit("The privacy setting change outcome could not be logged; its intent remains unresolved.")
    return message, lines


# ---- final security remediation 2026-11-15 (R-23): spoken commands that change saved state ---------------------
VOICE_GUARDED_COMMANDS = frozenset({"/forget", "/untrust"})
VOICE_CHANGE_CANCELLED = "Okay, nothing was changed."
VOICE_MIC_AGAIN = "To record again, type /mic."


def voice_needs_typed_yes(text):
    """True for a spoken command that would delete a note or remove a saved approval."""
    return str(text).strip().split(" ", 1)[0].lower() in VOICE_GUARDED_COMMANDS


def _confirm_voice_change(question):
    """A fresh TYPED YES (input(), so a voice transcript can never answer it). The question is printed, never spoken."""
    try:
        answer = _ask(interaction.TYPED_YES, f"SAMMI: {question} You said this by voice, so type YES to confirm: ").strip()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.lower() == "yes"


def handle_voice_guarded_command(text, store, permission_store, action_log_store):
    """A spoken /forget ... or /untrust ...: preview the target, ask for a typed YES, then run the normal typed path.
    Returns the message to show. Spoken texts are fixed; a note's text is never part of a single-line message."""
    command, _, arg = str(text).strip().partition(" ")
    command, arg = command.lower(), arg.strip()
    if command == "/forget":
        if arg.lower() == "all":
            if not store.items:
                return "I have nothing saved."
            if not _confirm_voice_change(f"Forget ALL {len(store.items)} saved notes?"):
                return VOICE_CHANGE_CANCELLED
            _ok, message = store.forget_all()
            return message
        index, problem = store.select_for_forget(arg)
        if index is None:
            return problem  # fixed texts, or a multi-line list that main prints (never speaks)
        if not _confirm_voice_change(f"Forget note {index + 1} (see /memories)?"):
            return VOICE_CHANGE_CANCELLED
        _ok, message = store.forget(str(index + 1))
        return message
    # /untrust: only a real removal is asked about; help and "no such entry" answers change nothing
    if arg and not _confirm_voice_change(f"Remove the saved approval '{arg}' (see /trusted)?"):
        return VOICE_CHANGE_CANCELLED
    _handled, message = handle_permission_command(text, permission_store, action_log_store)
    return message


PRIVACY_ROUTER_LINES = (
    "  Brain (on): a plain-language request that no exact command handles goes to Gemini as text, also when it asks for",
    "    an action and names files, folders, apps or an email. Results, file lists, screenshots and saved drafts stay",
    "    on this laptop. Text starting with / and spoken file requests are not sent. Off: SAMMI_BRAIN=off in .env.",
    "  YouTube (Google): the search words of a 'play ... on YouTube' request (like typing them on youtube.com).",
    "  News feeds (Google News, else Bing News): the words of a question that needs fresh news; the headlines then go",
    "    to Gemini with the question (plus profile/notes only if you switched them on above).",
)


def _privacy_status_lines(policy, router_on=False):
    profile = "on" if policy.profile_on() else "off"
    if profile == "on" and not policy.profile_file_exists():
        profile += " (no profile_summary.txt, so nothing is sent)"
    lines = [
        "What can leave this laptop (shown on screen only):",
        "  Gemini (Google), ONLY for ordinary chat that no local command handles:",
        "    - SAMMI's instructions (no personal facts) and your message",
        f"    - profile summary (profile_summary.txt): {profile}",
        f"    - saved notes: {policy.memory_mode()} (relevant = at most {privacy_context.MAX_NOTES} matching notes, chosen on this laptop)",
        f"    - earlier messages of this session: at most the last {policy.history_turns()} exchange(s)",
        "  /mic recordings never leave this laptop: they are turned into text locally (Vosk); only ordinary chat TEXT goes on.",
        "  A spoken command after 'SAMMI' that the laptop cannot understand (Urdu): its audio goes to Gemini (at most 3 s,",
        "    not saved); a clear local command never leaves. Switch off: SAMMI_GEMINI_EARS=off in .env.",
        "  Gemini also gets, only with SAMMI_SPEECH=ur, the text SAMMI speaks.",
        "  Microsoft's online voice service gets: the text SAMMI speaks aloud (English voice, when voice is on).",
        "  Never sent: about_umer.txt, the action log, permissions, settings, file names and paths from file commands.",
        "  Change: /privacy profile on|off, /privacy memory relevant|off, /privacy history 0-20, /privacy preview <message>.",
    ]
    if router_on:  # Phase 1: the two older lines about file names are about local commands only
        lines[1:1] = PRIVACY_ROUTER_LINES
    return lines


def handle_privacy_command(text, prefs, store, brain, action_log_store=None):
    """/privacy [status|profile on|off|memory relevant|off|history N|preview <message>|last]. Local only.
    Returns (message_to_say, lines_to_print). Spoken texts are fixed; details (never note text) are printed.
    action_log_store (main passes SAMMI's ActionLog): profile/memory/history changes are audited (PERMISSION GRANT/REVOKE)."""
    parts = str(text).strip().split(None, 2)
    sub = parts[1].lower() if len(parts) > 1 else ""
    arg = parts[2].strip() if len(parts) > 2 else ""
    policy = privacy_context.ContextPolicy(prefs, store)
    if sub in ("", "status"):
        return "Your privacy settings are on screen.", _privacy_status_lines(policy, brain_router(brain) is not None)
    if sub == "profile":
        value = arg.lower()
        if value == "off":
            return _privacy_change_audited(prefs, "privacy_profile", "off", "Profile context is off. No profile is sent.",
                                           action_log_store, enabling=False)
        if value == "on":
            if not policy.profile_file_exists():
                return ("There is no approved profile summary yet. First write a short summary you are happy to share "
                        "in profile_summary.txt next to SAMMI.",
                        [f"  profile_summary.txt: at most {privacy_context.PROFILE_MAX_CHARS} characters; about_umer.txt is never sent."])
            if not _confirm_privacy_enable("your short profile summary with every chat message"):
                return "Okay, profile context stays off.", []
            return _privacy_change_audited(prefs, "privacy_profile", "on",
                                           "Profile context is on. Your approved summary goes with chat messages.",
                                           action_log_store, enabling=True)
        return PRIVACY_HELP, []
    if sub == "memory":
        value = arg.lower()
        if value == "off":
            return _privacy_change_audited(prefs, "privacy_memory", "off", "Memory context is off. No saved notes are sent.",
                                           action_log_store, enabling=False)
        if value == "relevant":
            if not _confirm_privacy_enable(f"up to {privacy_context.MAX_NOTES} saved notes that match your message "
                                           "(chosen on this laptop) with chat messages"):
                return "Okay, memory context stays off.", []
            return _privacy_change_audited(prefs, "privacy_memory", "relevant", "Memory context is on for matching notes only.",
                                           action_log_store, enabling=True)
        return PRIVACY_HELP, []
    if sub == "history":
        if arg.isdigit() and 0 <= int(arg) <= privacy_context.MAX_HISTORY_TURNS:
            n = int(arg)
            done_text = f"Gemini will get at most the last {n} exchange(s) of a conversation."
            before = policy.history_turns()  # the effective value (the default when nothing is saved)
            # unchanged values are not audited (_privacy_change_audited compares first); only direction matters here
            return _privacy_change_audited(prefs, "history_turns", str(n), done_text, action_log_store,
                                           enabling=n > before)
        return PRIVACY_HELP, []
    if sub == "preview":
        if not arg:
            return "Type /privacy preview and a message. Nothing is sent.", []
        plan = policy.plan(arg)
        available = len(getattr(brain, "history", None) or []) // 2
        notes = ", ".join(str(n) for n in plan.note_numbers) or "none"
        return "The preview is on screen. Nothing was sent.", [
            "Preview (nothing was sent; shown on screen only):",
            f"  profile summary: {'included' if plan.profile_included else 'not included'}",
            f"  saved notes: {notes} (of {plan.notes_total}; numbers as in /memories)",
            f"  earlier exchanges: {min(plan.history_turns, available)} (setting {plan.history_turns}, this session has {available})",
            f"  personal context: {len(plan.extra_text)} characters",
        ]
    if sub == "last":
        last = getattr(brain, "last_request", None)
        if not last:
            return "No chat message was sent to Gemini in this session yet.", []
        notes = ", ".join(str(n) for n in last.get("note_numbers", [])) or "none"
        return "Details of the last chat request are on screen.", [
            "Last chat request to Gemini (counts only):",
            f"  profile summary: {'included' if last.get('profile_included') else 'not included'}",
            f"  saved notes: {notes}",
            f"  earlier messages sent: {last.get('history_items_sent', 0)} (older ones left out: {'yes' if last.get('older_left_out') else 'no'})",
        ]
    return PRIVACY_HELP, []


# ---- M7 local email drafts (Option A) + 2026-11-26 Gmail sending (only after a click on the preview) -------------
# /draft... commands are handled here and never reach Gemini. Spoken replies are fixed texts (numbers and counts
# only): an address, subject or body is printed on screen and never spoken (speech goes to an online voice service,
# and in Urdu mode the spoken text goes to Gemini first). By voice: /drafts (numbers only) and /draft send N (it
# still needs the click / typed yes on the preview); a new email may be written by voice through the brain.
DRAFT_VOICE_REFUSAL = ("For your privacy, drafts can only be shown, changed, opened or deleted by typing. By voice I "
                       "can write a new email, send a draft after you click Send, or list their numbers.")
DRAFT_HELP_SPOKEN = "The draft commands are on the screen."
DRAFT_SHOWN = "Draft {n} is on the screen."
DRAFT_LIST_NONE = "You have no saved drafts."
DRAFT_VOICE_LIST_MAX = 10
DRAFT_DELETE_ACTION = "draft_delete:draft"
MAIL_HANDOFF_ACTION = "mail_handoff:draft"
HANDOFF_EXPIRY_SECONDS = 120  # a confirmation given later than this after the preview no longer opens anything
DRAFT_DELETE_REFUSED = "Deleting drafts is not allowed right now, so nothing was deleted."
DRAFT_DELETE_NOT_LOGGED = "Draft {n} was not deleted, because the deletion could not be written to the action log."
DRAFT_KEPT = "Okay, draft {n} is kept."
DRAFT_KEPT_UNCLEAR = "I could not confirm that, so draft {n} is kept."
HANDOFF_DONE = ("I asked Windows to open draft {n} in your email app. Nothing was sent: check it there and press Send "
                "yourself if you want to.")
HANDOFF_CHANGED = "Draft {n} changed or was deleted before I could open it, so I did not open anything."
HANDOFF_EXPIRED = ("That confirmation came too late, so I did not open draft {n}. Type /draft open {n} again if you "
                   "still want it.")
HANDOFF_HANDLER_CHANGED = ("The app Windows uses for email links changed during the question, so I did not open "
                           "draft {n}.")
HANDOFF_FAILED = "Windows could not open your email app, so draft {n} was not handed off. The draft is still saved."


def _draft_store(box):
    """The DraftStore, created on the first /draft command (so startup does not read the drafts file)."""
    store = box.get("store")
    if store is None:
        store = drafts.DraftStore()
        box["store"] = store
        if store.warning:
            _out(f"[drafts] {store.warning}\n")
    return store


def _short(text, limit=60):
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _print_draft(draft):
    """The full draft, on screen only."""
    _out(f"  Draft {draft.id} (created {draft.created}, updated {draft.updated})")
    _out(f"    To:      {draft.to}")
    _out(f"    Subject: {draft.subject or '(no subject)'}")
    _out(f"    Body:    {draft.body or '(no body)'}\n")


def _numbers_text(ids):
    shown = [str(i) for i in ids[:DRAFT_VOICE_LIST_MAX]]
    words = shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]
    more = len(ids) - len(shown)
    return words + (f", and {more} more" if more else "")


def _draft_voice_list(store):
    """Spoken /drafts: draft NUMBERS and a count only. No address, subject or body is spoken or printed."""
    ids = store.ids()
    if not ids:
        return DRAFT_LIST_NONE
    noun = "draft" if len(ids) == 1 else "drafts"
    return f"You have {len(ids)} {noun}, number {_numbers_text(ids)}. To see them, type /drafts."


def _draft_list(store):
    """Typed /drafts: number, recipient and a shortened subject on screen; the spoken text is a count."""
    items = store.list()
    if not items:
        return DRAFT_LIST_NONE
    _out(f"  Your drafts ({len(items)} of {drafts.MAX_DRAFTS}; they stay on this laptop):")
    for d in items:
        _out(f"    {d.id}. to {d.to} | {_short(d.subject) or '(no subject)'} | updated {d.updated}")
    _out()
    noun = "draft" if len(items) == 1 else "drafts"
    return f"You have {len(items)} {noun}. They are on the screen."


def handle_draft_command(text, from_voice, box, permission_store, action_log_store, brain):
    """One /draft... command, handled locally (never by Gemini). Prints what is needed and returns the fixed
    message to say."""
    command = drafts.parse_draft_command(text)
    if from_voice:
        if command.action == "list":
            return _draft_voice_list(_draft_store(box))
        if command.action == "send":  # the full preview is on screen and only a click / typed yes sends it
            return handle_draft_send(_draft_store(box), command.draft_id, permission_store, action_log_store, brain)
        return DRAFT_VOICE_REFUSAL
    if command.action == "error":
        for line in drafts.HELP_LINES:
            _out(line)
        _out()
        return command.error
    if command.action == "help":
        for line in drafts.HELP_LINES:
            _out(line)
        _out()
        return DRAFT_HELP_SPOKEN
    store = _draft_store(box)
    if command.action == "list":
        return _draft_list(store)
    if command.action == "show":
        draft = store.get(command.draft_id)
        if draft is None:
            return drafts.msg_no_such_draft(command.draft_id)
        _print_draft(draft)
        return DRAFT_SHOWN.format(n=draft.id)
    if command.action in {"new", "edit"}:
        if command.action == "new":
            result = store.create(command.to, command.subject, command.body)
        else:
            result = store.edit(command.draft_id, command.field, command.value)
        if result.ok:
            _print_draft(result.draft)
        return result.message
    if command.action == "delete":
        return handle_draft_delete(store, command.draft_id, permission_store, action_log_store)
    if command.action == "send":
        return handle_draft_send(store, command.draft_id, permission_store, action_log_store, brain)
    return handle_draft_open(store, command.draft_id, permission_store, action_log_store, brain)


def _confirm_draft_delete(draft_id):
    """A fresh TYPED answer only (input(); no /mic option): 'yes', 'no' or 'cancel'. The question is printed, never spoken."""
    try:
        answer = _ask(interaction.TYPED_YES_NO_CANCEL, f"SAMMI: Delete draft {draft_id} for good? It cannot be undone. Type yes to delete it, "
                       "anything else keeps it: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return "cancel"
    if answer == "yes":
        return "yes"
    return "no" if answer in NO_WORDS else "cancel"


def handle_draft_delete(store, draft_id, permission_store, action_log_store):
    """draft_delete:draft (SENSITIVE): preview, a typed yes (never voice), a durable intent, then delete ONE draft.
    The action log gets the id and the outcome only."""
    draft = store.get(draft_id)
    if draft is None:
        return drafts.msg_no_such_draft(draft_id)
    decision = permission_store.classify(DRAFT_DELETE_ACTION)
    if decision.level != permissions.SENSITIVE:  # fail closed if the permission rules ever change
        _log_action(action_log_store, DRAFT_DELETE_ACTION, decision.level, action_log.RESULT_DENIED, error=decision.reason)
        return DRAFT_DELETE_REFUSED
    _out(f"  To be deleted: draft {draft.id} to {draft.to} | {_short(draft.subject) or '(no subject)'}\n")
    answer = _confirm_draft_delete(draft_id)
    if answer == "no":
        _log_action(action_log_store, DRAFT_DELETE_ACTION, permissions.SENSITIVE, action_log.RESULT_DENIED, True, False)
        return DRAFT_KEPT.format(n=draft_id)
    if answer != "yes":
        _log_action(action_log_store, DRAFT_DELETE_ACTION, permissions.SENSITIVE, action_log.RESULT_CANCELLED, True, None)
        return DRAFT_KEPT_UNCLEAR.format(n=draft_id)
    logged, note, invocation_id = action_log_store.begin_sensitive(DRAFT_DELETE_ACTION)
    if not logged:
        _out(f"[action log] {note}\n")
        return DRAFT_DELETE_NOT_LOGGED.format(n=draft_id)
    result = store.delete(draft_id)
    outcome = action_log.RESULT_SUCCESS if result.ok else action_log.RESULT_FAILED
    _log_action(action_log_store, DRAFT_DELETE_ACTION, permissions.SENSITIVE, outcome, True, True,
                "" if result.ok else "The action did not complete.", invocation_id)
    return result.message


def _launch_mailto(url):
    """Ask Windows to open a mailto: link with the registered email-link handler. Only called by handle_draft_open
    after a confirmed SENSITIVE handoff to an allowed desktop email app. It opens a compose window; it never sends."""
    os.startfile(url)


def handle_draft_open(store, draft_id, permission_store, action_log_store, brain):
    """mail_handoff:draft (SENSITIVE, asks every time): show the FULL draft, then a fresh confirmation (typed yes, or
    /mic with local Vosk and an exact 'yes'), then hand exactly that draft to an allowed desktop email app.
    The confirmation is bound to this draft's content and expires; a browser handler is refused. Never sends."""
    draft = store.get(draft_id)
    if draft is None:
        return drafts.msg_no_such_draft(draft_id)
    if drafts.validate_fields(draft.to, draft.subject, draft.body):
        return drafts.validate_fields(draft.to, draft.subject, draft.body)
    url = drafts.build_mailto(draft.to, draft.subject, draft.body)
    handler = drafts.check_mail_handler(drafts.read_mailto_progid())
    label = f"open draft {draft_id} in your email app (SAMMI never sends it; you press Send there)"
    if not handler.allowed:
        _status, message = execute_with_permission(
            {"action_id": MAIL_HANDOFF_ACTION, "label": label, "denied_level": permissions.DENIED,
             "denied_reason": handler.reason},
            permission_store, action_log_store, brain)
        return message
    _out(f"  This exact draft would be handed to your email app ({handler.progid}). SAMMI will NOT send it:")
    _print_draft(draft)
    fingerprint, asked_at = draft.fingerprint(), time.monotonic()

    def run():
        current = store.get(draft_id)
        if current is None or current.fingerprint() != fingerprint:
            return False, HANDOFF_CHANGED.format(n=draft_id)
        if time.monotonic() - asked_at > HANDOFF_EXPIRY_SECONDS:
            return False, HANDOFF_EXPIRED.format(n=draft_id)
        now = drafts.check_mail_handler(drafts.read_mailto_progid())
        if not now.allowed or now.progid != handler.progid:
            return False, HANDOFF_HANDLER_CHANGED.format(n=draft_id)
        try:
            _launch_mailto(url)
        except OSError:
            return False, HANDOFF_FAILED.format(n=draft_id)
        return True, HANDOFF_DONE.format(n=draft_id)

    _status, message = execute_with_permission(
        {"action_id": MAIL_HANDOFF_ACTION, "label": label, "run": run}, permission_store, action_log_store, brain)
    return message


# ---- 2026-11-26: send ONE draft from Umer's Gmail (gmail_send.py, OAuth, scope gmail.send only) ------------------
GMAIL_SEND_ACTION = "send_email:gmail"  # kind send_email is SENSITIVE in permissions.py: asked every time, never remembered
SEND_CHANGED = "Draft {n} changed or was deleted before I could send it, so nothing was sent."
SEND_EXPIRED = "That Send came too late, so draft {n} was not sent. Type /draft send {n} again if you still want it."
SEND_DONE = "Draft {n} was sent from your Gmail. The draft is still saved here; /draft delete {n} removes it."
GMAIL_HELP = "Use /gmail setup to connect Gmail (send only), /gmail status, or /gmail disconnect."
GMAIL_VOICE_REFUSAL = "Gmail can only be connected by typing /gmail setup."


def handle_draft_send(store, draft_id, permission_store, action_log_store, brain):
    """send_email:gmail (SENSITIVE, asks every time): show the FULL draft, then a fresh click on Send (GUI) / typed yes
    (or /mic + local Vosk exact 'yes' in the terminal), then send exactly that draft. The approval is bound to this
    draft's content and expires after HANDOFF_EXPIRY_SECONDS. A send whose result is unknown is never retried."""
    draft = store.get(draft_id)
    if draft is None:
        return drafts.msg_no_such_draft(draft_id)
    problem = drafts.validate_fields(draft.to, draft.subject, draft.body)
    if problem:
        return problem
    if not gmail_send.is_connected():
        return gmail_send.MSG_NOT_CONNECTED
    label = f"send draft {draft_id} from your Gmail now"
    _out("  This exact email would be SENT from your Gmail now (click Send / type yes to send it):")
    _print_draft(draft)
    shown_print, shown_at = draft.fingerprint(), time.monotonic()

    def run():
        to_send = store.get(draft_id)
        if to_send is None or to_send.fingerprint() != shown_print:  # changed or deleted after the preview
            return False, SEND_CHANGED.format(n=draft_id)
        if time.monotonic() - shown_at > HANDOFF_EXPIRY_SECONDS:  # the click came too late
            return False, SEND_EXPIRED.format(n=draft_id)
        outcome, message = gmail_send.send(to_send.to, to_send.subject, to_send.body)
        if outcome == gmail_send.SENT:
            return True, SEND_DONE.format(n=draft_id)
        if outcome == gmail_send.UNKNOWN:
            return OUTCOME_UNKNOWN, message
        return False, message

    _status, message = execute_with_permission(
        {"action_id": GMAIL_SEND_ACTION, "label": label, "run": run}, permission_store, action_log_store, brain)
    return message


def handle_gmail_command(text, from_voice, action_log_store):
    """/gmail setup | status | disconnect. Local only; never sent to Gemini. Setup is typed only (it grants a new
    power); status and disconnect (which only reduces) are allowed by voice too."""
    parts = text.split()
    sub = parts[1].lower() if len(parts) > 1 else "status"
    if len(parts) > 2 or sub not in {"setup", "status", "disconnect"}:
        return GMAIL_HELP
    if sub == "status":
        return gmail_send.status_message()
    if sub == "disconnect":
        if not gmail_send.is_connected():
            return gmail_send.MSG_STATUS_OFF
        logged, _note, invocation_id = _begin_permission_audit(action_log_store, "REVOKE", GMAIL_SEND_ACTION)
        if not logged:
            _warn_permission_audit("Audit logging was unavailable; Gmail is still being disconnected, but this change was not recorded.")
        changed, message = gmail_send.disconnect()
        if logged:
            outcome = action_log.RESULT_SUCCESS if changed else action_log.RESULT_FAILED
            finished, _finish_note = _finish_permission_audit(action_log_store, "REVOKE", GMAIL_SEND_ACTION, outcome, invocation_id)
            if not finished:
                _warn_permission_audit("The Gmail disconnect outcome could not be logged; its intent remains unresolved.")
        return message
    if from_voice:
        return GMAIL_VOICE_REFUSAL
    logged, _note, invocation_id = _begin_permission_audit(action_log_store, "GRANT", GMAIL_SEND_ACTION)
    if not logged:
        _warn_permission_audit("Gmail was not connected because the change could not be recorded in the action log.")
        return "Gmail was not connected because the change could not be recorded in the action log."
    connected, message = gmail_send.setup(out=lambda line: _out(f"SAMMI: {line}\n"))
    outcome = action_log.RESULT_SUCCESS if connected else action_log.RESULT_FAILED
    finished, _finish_note = _finish_permission_audit(action_log_store, "GRANT", GMAIL_SEND_ACTION, outcome, invocation_id)
    if connected and not finished:
        _warn_permission_audit("Gmail was connected, but the audit outcome could not be recorded; review the unresolved audit entry.")
    return message


# ---- M8 wake word (2026-11-16): foreground "Hey SAMMI" listening; no new permission route -------------------------
WAKE_ON = "Wake mode is on. Say 'Hey SAMMI', then your command. Press any key to stop."
WAKE_OFF = "Wake mode is off."
WAKE_STATUS_ON = "Wake mode is on."
WAKE_TALK = "Go ahead."  # Dexter Phase H: after the window's "Tap to talk"
WAKE_HELP = "Use /wake on to start listening for 'Hey SAMMI', /wake off to stop, or /wake status."
WAKE_VOICE_REFUSAL = "Wake mode can only be switched on by typing /wake on."
WAKE_EXIT_HINT = "To quit SAMMI, press any key to stop listening, then type exit."
WAKE_SLEEP_PHRASES = frozenset({"go to sleep", "sleep", "stop listening", "sammy sleep", "sammi sleep"})


def handle_wake_command(text, from_voice, wake_mode):
    """/wake on|off|status. Switching ON is typed only; switching OFF is allowed by voice too (it only reduces)."""
    parts = text.split()
    sub = parts[1].lower() if len(parts) > 1 else "status"
    if len(parts) > 2 or sub not in {"on", "off", "status"}:
        return WAKE_HELP
    if sub == "off":
        wake_mode["on"] = False
        return WAKE_OFF
    if sub == "status":
        return WAKE_STATUS_ON if wake_mode["on"] else WAKE_OFF
    if from_voice:
        return WAKE_VOICE_REFUSAL
    wake_mode["on"] = True  # the next loop turn starts the foreground listener (after this reply is spoken + 1 s)
    # Dexter Phase H (2026-11-27): the window's "Tap to talk" armed wake's follow-up window (speak without "Hey SAMMI"),
    # so a short "Go ahead." replaces the long instructions. Still a typed /wake on through the bridge.
    return WAKE_TALK if wake._follow_up.pop("talk", False) else WAKE_ON


CUE_HZ, CUE_MS = 880, 70


def command_cue(beep=None):
    """2026-12-02 (Umer had to repeat commands because he could not tell whether SAMMI got one): a very short soft beep
    the moment a spoken command was heard. Real app only (tests never make a sound); SAMMI_CUE=off switches it off.
    The microphone is already closed for the command, so the beep is never heard as speech."""
    if os.getenv("SAMMI_CUE", "on").strip().lower() in {"off", "0", "no", "false"}:
        return False
    if beep is None:
        if not gmail_send.live_allowed():
            return False
        beep = _play_tone  # 2026-12-02 live test: winsound.Beep made no sound on this laptop; a WAV through the speakers
    threading.Thread(target=lambda: _quiet_call(beep, CUE_HZ, CUE_MS), daemon=True, name="sammi-cue").start()
    return True


def _tone_wav(hz, ms, rate=16000, level=6000):
    """A short sine tone as WAV bytes (memory only), with a soft start and end."""
    import io
    import math
    import struct
    import wave as wave_mod
    n = int(rate * ms / 1000)
    ramp = max(1, n // 8)
    frames = b"".join(struct.pack("<h", int(level * min(1.0, i / ramp, (n - i) / ramp)
                                            * math.sin(2 * math.pi * hz * i / rate))) for i in range(n))
    buf = io.BytesIO()
    with wave_mod.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


def _play_tone(hz, ms):
    import winsound
    winsound.PlaySound(_tone_wav(hz, ms), winsound.SND_MEMORY)


def _quiet_call(fn, *args):
    try:
        fn(*args)
    except Exception:  # noqa: BLE001  no sound device: no cue, nothing else changes
        pass


def run_wake_session(wake_mode, brain):
    """One foreground listening session. Returns the command text (handled like a /mic transcript), or None.
    Wake mode switches off on a key, Ctrl+C, the 30-minute timeout and every device/engine problem."""
    # M9: the interface supplies wake.listen()'s output and stop check; TerminalUI supplies none, so wake.py keeps its
    # own console defaults (deliberate-key stop with input flush, print) exactly as accepted in M8.
    outcome = wake.listen(**interaction.wake_options())
    # M10 (2026-11-21): the background runtime (sammi_runtime.py) reads why a session ended -- the kind and wake.py's
    # fixed message only, never the command text -- and may ask for the 30-minute session to be renewed. The terminal
    # program never sets "renew", so its behaviour is unchanged.
    wake_mode["last"] = (outcome.kind, outcome.message)
    if outcome.kind == wake.COMMAND:
        command_cue()
        return outcome.text
    if outcome.kind == wake.TIMEOUT and wake_mode.get("renew"):
        return None  # M10 runtime: keep listening; a new 30-minute session starts on the next turn
    if outcome.kind not in wake.KEEP_LISTENING:
        wake_mode["on"] = False
    say(outcome.message, brain)
    return None


# ---- M9 (2026-11-17): the SAMMI core session ------------------------------------------------------------------------
# What main() set up and looped over before M9. The terminal (main() below), a test (interaction.FakeUI) or a later
# background/desktop interface drives it with next_turn() + handle_turn(); the core never reads the keyboard itself.
EXIT = object()  # next_turn(): SAMMI should close
ANNOUNCER_FIRST_DELAY_S = 8    # Dexter: the morning brief comes a few seconds after SAMMI is ready
ANNOUNCER_INTERVAL_S = 15      # Dexter: how often due reminders are checked


# ---- Dexter plan Phase C (2026-11-27): contacts book + changing the last written email by voice --------------------
def contacts_book(session):
    """The session's ContactBook (sammi_contacts.json), opened on first use."""
    book = getattr(session, "_contacts", None)
    if book is None:
        book = contacts.ContactBook()
        session._contacts = book
        if book.warning:
            _out(f"[contacts] {book.warning}\n")
    return book


def handle_edit_request(session, instruction):
    """Change the last written email as Umer asked ("make it longer", "add that ..."). One separate writing request
    (writing.rewrite_email: Umer's change + the text only; never the address). The result is SHOWN, never spoken; with
    a known address it gets a fresh Send question (a click), otherwise it waits for a typed address again."""
    last = session.last_written
    if last.get("kind") == "whatsapp":  # Dexter Phase F: a changed message gets a fresh Send card
        return dexter.edit_message(sys.modules[__name__], session, instruction)
    try:
        changed = writing.rewrite_email(session.brain, last["subject"], last["body"], instruction, last.get("to") or None)
    except BrainError as e:
        _out(f"[error] {e}\n")
        changed = None
    if changed is None:
        return writing.MSG_EDIT_FAILED
    subject, body = changed
    tool_executor.remember_written(session, subject, body, last.get("to") or "")
    if last.get("to"):
        return tool_executor.save_email(sys.modules[__name__], session, last["to"], subject, body)
    tool_executor.show_pending(sys.modules[__name__], subject, body, changed=True)
    session.pending_email = (subject, body)
    return tool_executor.MSG_EMAIL_CHANGED_NEEDS_ADDRESS


class SammiSession:
    def __init__(self):
        self.ready = False
        _session_app_names.clear()
        store = memory.MemoryStore()  # Umer's saved notes (never raises, see memory.py)
        if store.warning:
            _out(f"[memory] {store.warning}\n")
        # Umer's saved settings, e.g. the voice from /voice N (never raises, see settings.py)
        prefs = settings.SettingsStore(allowed={"voice": [name for name, _label in voice.VOICE_CHOICES]})
        if prefs.warning:
            _out(f"[settings] {prefs.warning}\n")
        apply_saved_voice(prefs)
        permission_store = permissions.PermissionStore()
        if permission_store.warning:
            _out(f"[permissions] {permission_store.warning}\n")
        action_log_store = action_log.ActionLog()
        if action_log_store.warning:
            _out(f"[action log] {action_log_store.warning}\n")
        unresolved = action_log_store.unresolved_intents()
        if unresolved:
            _out(f"[action log] Warning: {len(unresolved)} action(s) have unresolved PENDING records; their outcomes are unknown. SAMMI will not retry them automatically. Review the action log before deciding what to do.\n")
            for entry in unresolved[:5]:
                event = f" | {entry['event_type']}" if entry.get("event_type") else ""
                _out(f"  - {entry['time']} | {entry['action_id']}{event}\n")
            if len(unresolved) > 5:
                _out(f"  - and {len(unresolved) - 5} more unresolved record(s)\n")
        try:
            # Privacy remediation 2026-11-14: no notes are handed over here. What may go with a chat request is decided
            # per message by privacy_context (defaults: no profile, no notes, a bounded history window).
            brain = Brain(memory_text="")
        except BrainError as e:
            _out(f"[setup error] {e}")
            return
        try:
            brain.context_policy = privacy_context.ContextPolicy(prefs, store)
        except Exception:  # noqa: BLE001  a test stand-in without attributes: nothing personal is attached anyway
            pass

        show_brain_warning(brain)
        app_tracker = app_control.AppTracker()  # M5.3: session-only; windows of earlier sessions are never controllable
        # Audio safety (remediation 2026-11-14): only this interactive app may open the live microphone; tests never do.
        allow_live = getattr(mic, "allow_live_audio", None)
        if callable(allow_live):
            allow_live()
        # M8 fix (2026-11-16): /mic and the command after "Hey SAMMI" use the stronger LOCAL engine (local_asr), which falls
        # back to local Vosk by itself. Sensitive yes/no confirmations keep the unchanged vosk_confirmation path.
        # 2026-11-26 smoothness: make SAMMI's fixed short replies once in the background, so "Opening Chrome." etc. play
        # at once instead of after 1-3 s of Edge TTS. Only in the real app (gmail_send.live_allowed: started as main.py,
        # sammi_gui.py or sammi_runtime.py) -- a test never contacts the voice service.
        if voice_on and gmail_send.live_allowed():
            threading.Thread(target=voice_fast.prewarm, args=(fixed_speech_phrases(),), daemon=True,
                             name="sammi-tts-prewarm").start()
            local_tts.start_in_background()  # Umer's choice: the laptop voice "Jenny"; Edge speaks until it is ready
        set_transcriber = getattr(mic, "set_transcriber", None)
        if callable(set_transcriber):
            set_transcriber(local_asr.best_transcript)
        wake.command_transcriber = local_asr.best_transcript
        wake.asr_wake_detector = local_asr.wake_phrase_in  # second local wake path (accent); keyword spotter stays
        wake.asr_preload = local_asr.load
        # 2026-11-26 smart end-of-turn (turn_end.py, Silero VAD on this laptop): a finished short command ends after
        # ~0.5 s of quiet instead of 1.0 s; an unfinished sentence gets up to 1.8 s. Real app only (tests keep the fixed
        # rule unless they opt in); SAMMI_SMART_TURN=off, or a missing/changed model, keeps the old rule.
        wake.turn_detector = _smart_turn_detector()
        # 2026-12-01 (approved by Umer): a second LOCAL ear for Urdu (urdu_ears.py, Whisper): only for a command Canary's
        # text does not settle, and only used when Whisper recognised Urdu / Hindi. Real app only (about 1.4 GB).
        wake.second_ear = None
        urdu_ears.cloud_ear = None
        if gmail_send.live_allowed() and urdu_ears.enabled():
            wake.second_ear = urdu_ears.second_opinion
            urdu_ears.start_in_background()
            # 2026-12-02 (Umer: "Gemini 3 sec had"): a command the laptop cannot understand (his Urdu) is heard by
            # Gemini first, at most 3 s; otherwise the laptop's own text. SAMMI_GEMINI_EARS=off switches it off.
            if gemini_ears.enabled():
                urdu_ears.cloud_ear = gemini_ears.hear
                gemini_ears.warm_up_in_background()  # the first request was over 3 s (measured): connect early
        barge_in.set_asr(local_asr.transcribe_pcm)  # "SAMMI stop": second local path (only used while armed)

        _out("SAMMI online (text + voice). Type 'exit' to quit, '/voice' to turn voice on/off, '/mic' to talk, '/remember' to save a note, '/privacy' to see what can leave this laptop.\n")
        self.store, self.prefs, self.brain, self.app_tracker = store, prefs, brain, app_tracker
        self.permission_store, self.action_log_store = permission_store, action_log_store
        self.draft_box = {}  # M7: the drafts store is opened on the first /draft command
        self.pending_email = None  # Phase 1: (subject, body) written by the brain, waiting for a typed address
        self.last_written = None   # Dexter Phase C: the last written email (for "make it longer"), 15 minutes
        self._contacts = None      # Dexter Phase C: the contacts book, opened on first use
        self.wake_mode = {"on": False}  # M8: OFF at every start and never saved; only a typed /wake on switches it on
        _barge["wake_mode"] = _barge_switch(self.wake_mode)  # "SAMMI stop": real app only
        # Dexter plan (2026-11-27): the morning brief (once a day, D2) and due reminders are spoken by one announcer
        # thread, started by the first next_turn() of the real app (gmail_send.live_allowed: main.py / sammi_gui.py /
        # sammi_runtime.py). Tests drive handle_turn() and never start it.
        self._announcer_stop = threading.Event()
        self._announcer_started = False
        self.ready = True

    def _start_announcer(self):
        if self._announcer_started or not gmail_send.live_allowed():
            return
        self._announcer_started = True
        threading.Thread(target=self._announcer, daemon=True, name="sammi-dexter-announcer").start()
        # Dexter Phase K (2026-11-27, speed): load the Gemini library and make the client now, in the background (no
        # request is sent). Measured: the first request of a session took 3.1 s, ~1.9 s of it loading the library.
        threading.Thread(target=self._warm_brain, daemon=True, name="sammi-brain-warmup").start()
        # 2026-11-28: read Windows' app list once now (~0.3 s, COM, read only), so the first "open <app>" is instant.
        threading.Thread(target=windows_apps.warm_up, daemon=True, name="sammi-apps-list").start()

    def _warm_brain(self):
        try:
            _client = self.brain.client  # creates the client only; nothing is sent
        except Exception:  # noqa: BLE001  a failure here changes nothing: the first request simply loads it itself
            pass

    def reminders_today(self, now):
        """Today's reminder labels for the morning brief (Dexter Phase G), [] while that phase is off."""
        return dexter.reminder_book(self).today_labels(now) if "G" in dexter.PHASES else []

    def _announcer(self):
        if self._announcer_stop.wait(ANNOUNCER_FIRST_DELAY_S):
            return
        first = True
        while not self._announcer_stop.is_set():
            try:
                lines = []
                if first:
                    brief = dexter.maybe_morning_brief(self)
                    if brief:
                        lines.append(brief)
                if "G" in dexter.PHASES:
                    lines += dexter.due_announcements(self, first=first)
                for line in lines:
                    say(line, self.brain)
            except Exception as e:  # noqa: BLE001  the announcer never stops SAMMI; only the error type is shown
                _out(f"[announcer] {type(e).__name__}\n")
            first = False
            if self._announcer_stop.wait(ANNOUNCER_INTERVAL_S):
                return

    def next_turn(self):
        """Read the next command through the interaction layer (or one wake session). Returns (text, source), None
        (nothing to do this turn) or EXIT. source: interaction.TYPED / MIC / WAKE."""
        brain, wake_mode = self.brain, self.wake_mode
        if not getattr(self, "_announcer_started", True):
            self._start_announcer()  # Dexter: real app only (see __init__)
        if wake_mode["on"]:
            # M8: foreground listening (the typed prompt is not shown meanwhile; any key brings it back)
            text = run_wake_session(wake_mode, brain)
            if text is None:
                return None
            text = clean_input(text)
            if text.lower() in {"exit", "quit"}:  # a spoken "exit" never quits SAMMI and is not sent anywhere
                say(WAKE_EXIT_HINT, brain)
                return None
            if not text:
                return None
            return text, interaction.WAKE
        try:
            text = clean_input(_ask(interaction.COMMAND, "Umer: "))
        except (EOFError, KeyboardInterrupt):
            _out("\nSAMMI: See you later, bro.")
            return EXIT
        if not text:
            return None
        if text.lower() in {"exit", "quit"}:
            _out("SAMMI: See you later, bro.")
            return EXIT

        # Voice input: "/mic" records you, local Vosk turns it into text ON THIS LAPTOP (final security remediation
        # 2026-11-15: no audio is ever sent), and the text goes through the same steps below as if you had typed it.
        if text.lower() in {"/mic", "/listen"}:
            try:
                text = clean_input(mic.listen(brain))
            except (mic.MicError, BrainError) as e:
                _out(f"[mic] {e}\n")
                return None
            if not text:
                _out("SAMMI: I did not hear anything. Try /mic again.\n")
                return None
            _out(f"Umer (voice, turned into text on this laptop): {text}\n")
            if text.lower() in {"/mic", "/listen"}:  # a spoken "slash mic" is not a new recording
                say(VOICE_MIC_AGAIN, brain)
                return None
            return text, interaction.MIC
        return text, interaction.TYPED

    def _try_brain(self, text, from_voice, on_error=None):
        """Phase 1: give a sentence no exact command handles to the brain router. False = no router here (or a "/"
        command): the caller carries on exactly as before. Otherwise ONE request is made; nothing runs unless every
        tool call passes tool_registry.check_calls. on_error() gives the old local answer when Gemini fails."""
        brain = self.brain
        route = brain_router(brain)
        if route is None or text.startswith("/"):
            return False
        ask = (lambda t: route(t, spoken=True)) if from_voice else route  # spoken: Gemini knows it may be misheard
        try:
            reply = reply_with_notice(brain, text, ask=ask)
        except BrainError as e:
            _out(f"[error] {e}\n")
            if on_error is not None:
                on_error()
            elif is_offline_error(e):
                say(MSG_OFFLINE, brain)
            return True
        if barge_in.cancelled():  # 2026-12-02: "stop" while SAMMI was thinking: nothing is said or run
            _out(MSG_STOPPED_TURN)
            return True
        show_brain_warning(brain)
        if not reply.calls:
            say(tool_registry.honest_reply(reply.text), brain)  # HANDOFF 49: never a false "I will remember that"
            return True
        calls = tool_registry.check_calls(reply.calls)
        if calls is None:
            say(tool_executor.MSG_NOTHING_RUN, brain)
            return True
        if from_voice and len(calls) > 1:  # 2026-11-26: several actions from one sentence -> a short "On it." first
            say(ACK_ON_IT, brain)
        say(tool_executor.run_calls(sys.modules[__name__], self, calls, from_voice, text), brain)
        return True

    def contacts_book(self):
        return contacts_book(self)

    def _take_pending_email(self, text, source):
        """The turn after "write an email" with no address: a typed address saves it as a local draft. True = this
        turn was used for that. Any other typed command drops the unsaved email; a spoken turn leaves it waiting."""
        pending = getattr(self, "pending_email", None)
        if pending is None or source != interaction.TYPED:
            return False
        if drafts.address_problem(text) is None:
            self.pending_email = None
            say(tool_executor.save_email(sys.modules[__name__], self, text, *pending), self.brain)
            return True
        if "@" in text and " " not in text:  # a mistyped address: keep the email and say what is wrong
            say(drafts.address_problem(text), self.brain)
            return True
        self.pending_email = None
        _out(tool_executor.MSG_EMAIL_DROPPED)
        return False

    def handle_turn(self, text, source):
        """2026-12-02: one command inside barge_in.turn(): "stop" (spoken while SAMMI thinks or speaks, or the window's
        Stop button / Esc) ends the reply and skips the rest of the command. A command that IS a stop word ("stop",
        "ruk jao", "bas karo") does nothing and says nothing. Roman Urdu commands are rewritten to the English command
        SAMMI already knows (urdu_commands.normalize: whole sentences only), then routed exactly as before."""
        if source in interaction.VOICE_SOURCES and urdu_commands.is_stop(text):
            if source == interaction.WAKE:
                _out(f"Umer (voice after 'Hey SAMMI', turned into text on this laptop): {text}\n")
            _out(MSG_STOPPED_TURN)
            return None
        english = urdu_commands.normalize(text)
        if english != text:
            _out(f"  (understood as: {english})")
        with barge_in.turn(active=_barge_active()):
            return self._handle_turn(english, source)

    def _handle_turn(self, text, source):
        """Route ONE command exactly like the pre-M9 loop. MIC and WAKE commands get every voice restriction
        (from_voice=True); the wake phrase itself never reaches this point and is never an approval."""
        global voice_on
        store, prefs, brain, app_tracker = self.store, self.prefs, self.brain, self.app_tracker
        permission_store, action_log_store = self.permission_store, self.action_log_store
        draft_box, wake_mode = self.draft_box, self.wake_mode
        # M8: a command after "Hey SAMMI" is a fresh local transcript, handled EXACTLY like a /mic transcript.
        if source == interaction.WAKE:
            _out(f"Umer (voice after 'Hey SAMMI', turned into text on this laptop): {text}\n")
            if text.lower() in WAKE_SLEEP_PHRASES:
                wake_mode["on"] = False
                say(WAKE_OFF, brain)
                return
            if text.lower() in {"/mic", "/listen"}:  # a spoken "slash mic" is not a new recording
                say(VOICE_MIC_AGAIN, brain)
                return
        from_voice = source in interaction.VOICE_SOURCES  # file and /privacy commands by voice are refused; /forget
        #                                                   and /untrust need a typed YES (unchanged rules)
        # Dexter Phase C: "make it longer" / "add that ..." changes the email written in the last 15 minutes (spoken
        # or typed; checked BEFORE the pending address so a typed change does not drop the waiting email).
        instruction = writing.parse_edit(text)
        if instruction is not None and writing.fresh(getattr(self, "last_written", None)):
            say(handle_edit_request(self, instruction), brain)
            return
        if self._take_pending_email(text, source):
            return

        # Dexter Phase C: the contacts book. Local only, never sent to Gemini; changed by typing only.
        if text.split(" ", 1)[0].lower() == "/contacts":
            message, lines = contacts.handle_command(text, from_voice, contacts_book(self))
            for line in lines:
                _out(line)
            say(message, brain)
            return
        # HANDOFF 49: "no its my mom number" (a contact correction said in chat) is answered here, honestly and locally:
        # SAMMI cannot change the book from chat; the reply names the exact /contacts rename command.
        correction = contacts.correction_reply(text, contacts_book(self))
        if correction is not None:
            say(correction, brain)
            return

        # Dexter plan: /style /brief /city /tips /reminders (local only; settings changed by typing only)
        if text.startswith("/"):
            dexter_reply = dexter.handle_slash(sys.modules[__name__], self, text, from_voice)
            if dexter_reply is not None:
                for line in dexter_reply[1]:
                    _out(line)
                say(dexter_reply[0], brain)
                return

        # M8 wake mode control: local only, never sent to Gemini. ON is typed only; OFF also by voice.
        if text.split(" ", 1)[0].lower() == "/wake":
            say(handle_wake_command(text, from_voice, wake_mode), brain)
            return

        # 2026-11-26 Gmail connection: local only, never sent to Gemini. Setup typed only.
        if text.split(" ", 1)[0].lower() == "/gmail":
            say(handle_gmail_command(text, from_voice, action_log_store), brain)
            return

        # M7 local email drafts: any /draft... text is handled here, never sent to Gemini (also when it cannot be
        # parsed). By voice only /drafts (numbers only) and /draft send N (needs the click on the preview).
        if drafts.is_draft_command(text):
            say(handle_draft_command(text, from_voice, draft_box, permission_store, action_log_store, brain), brain)
            return

        # Privacy controls (remediation 2026-11-14): local only, never sent to Gemini; changed by typing only.
        if text.split(" ", 1)[0].lower() == "/privacy":
            if from_voice:
                say(PRIVACY_VOICE_REFUSAL, brain)
                return
            message, lines = handle_privacy_command(text, prefs, store, brain, action_log_store)
            for line in lines:
                _out(line)
            say(message, brain)
            return

        # M6.2 Create: handled locally, never sent to Gemini; SENSITIVE (asks every time); refused from /mic.
        if is_create_request(text):
            if from_voice:
                say(MIC_FILE_REFUSAL, brain)
                return
            create_request = parse_create_command(text)
            if create_request is None:
                # a request to create something in other words: the brain router (Phase 1), else the local help
                if not self._try_brain(text, from_voice, on_error=lambda: say(CREATE_HELP, brain)):
                    say(CREATE_HELP, brain)
                return
            say(handle_create(*create_request, permission_store, action_log_store, brain), brain)
            return

        # M6.3 Rename / move (fail-closed): lead word move/rename -> handled here, never by Gemini; SENSITIVE (asks
        # every time). A spoken /mic COMMAND is refused here; /mic as the answer to the confirmation question is the
        # separate local-Vosk path inside confirm_permission and is not affected by this check.
        if is_move_request(text):
            if from_voice:
                say(MIC_FILE_REFUSAL, brain)
                return
            move_request = parse_move_command(text)
            if move_request[0] != "ok":
                def move_help():
                    _out(MOVE_EXAMPLES)
                    say(MOVE_AMBIGUOUS if move_request[0] == "ambiguous" else MOVE_HELP, brain)
                if not self._try_brain(text, from_voice, on_error=move_help):
                    move_help()
                return
            say(handle_move(*move_request[1:], permission_store, action_log_store, brain), brain)
            return

        # M6.4 SAMMI Trash (fail-closed): lead word trash/delete -> handled here, never by Gemini; SENSITIVE (asks every
        # time); the file is only MOVED into SAMMI_Trash of the same authorized folder. A spoken /mic COMMAND is refused.
        if is_trash_request(text):
            if from_voice:
                say(MIC_FILE_REFUSAL, brain)
                return
            trash_request = parse_trash_command(text)
            if trash_request[0] != "ok":
                def trash_help():
                    _out(TRASH_EXAMPLES)
                    say(TRASH_HELP, brain)
                if not self._try_brain(text, from_voice, on_error=trash_help):
                    trash_help()
                return
            say(handle_trash(*trash_request[1:], permission_store, action_log_store, brain), brain)
            return

        # M6.1 Files: handled locally, never sent to Gemini. Refused from /mic (Gemini transcription).
        if is_file_command(text):
            if from_voice:
                say(MIC_FILE_REFUSAL, brain)
                return
            if text.split(" ", 1)[0].lower() == "/folders":
                message, lines = handle_folders_command(text, permission_store, action_log_store)
                for line in lines:
                    _out(line)
                say(message, brain)
                return
            find_request = parse_find_command(text)
            if find_request is not None:
                query, alias = find_request
                say(handle_find(query, alias, permission_store, action_log_store, brain), brain)
                return
            # a request to find files in other words: the brain router (Phase 1), else the local help
            if not self._try_brain(text, from_voice, on_error=lambda: say(FIND_HELP, brain)):
                say(FIND_HELP, brain)
            return

        # Final security remediation 2026-11-15 (R-23): a spoken /forget or /untrust would change saved state, so it
        # needs a fresh TYPED YES first; a misheard transcript can never delete a note or remove an approval by itself.
        if from_voice and voice_needs_typed_yes(text):
            message = handle_voice_guarded_command(text, store, permission_store, action_log_store)
            if "\n" in message:
                _out(f"SAMMI: {message}\n")  # lists (they may name notes) are printed, never spoken
            else:
                say(message, brain)
            return

        # Memory commands: /remember, /memories, /forget (see memory.py)
        handled, message, changed = memory.handle_command(text, store, confirm)
        if handled:
            if "\n" in message:
                _out(f"SAMMI: {message}\n")  # lists are printed, not spoken
            else:
                say(message, brain)
            # (changed notes need no hand-over any more: privacy_context reads the store for each request and, by
            # default, sends no notes at all -- remediation 2026-11-14)
            return

        handled, message = handle_permission_command(text, permission_store, action_log_store)
        if handled:
            if "\n" in message:
                _out(f"SAMMI: {message}\n")
            else:
                say(message, brain)
            return

        # 0) Voice on/off
        if text.lower().startswith("/voice"):
            arg = text[6:].strip().lower()
            if not arg:  # "/voice" alone: on/off
                voice_on = not voice_on
                _out(f"SAMMI: voice {'on' if voice_on else 'off'}.\n")
            elif arg in {"on", "off"}:  # HANDOFF 49: an exact switch (the window's Chat / Voice buttons use it, so two
                voice_on = arg == "on"  # quick clicks can never leave the voice in the wrong state)
                _voice_failures["n"] = 0
                _out(f"SAMMI: voice {arg}.\n")
            elif arg in {"list", "voices"}:  # "/voice list": show the choices
                current = voice.get_voice()
                for i, (name, label) in enumerate(voice.VOICE_CHOICES, start=1):
                    mark = "  <-- now" if name == current else ""
                    _out(f"  {i}. {label}{mark}")
                _out()
            elif arg.isdigit() and 1 <= int(arg) <= len(voice.VOICE_CHOICES):  # "/voice 2"
                label = voice.set_voice(int(arg))
                saved_ok, note = prefs.set("voice", voice.VOICE_CHOICES[int(arg) - 1][0])
                if not saved_ok:  # the voice still changes now; only remembering it failed
                    _out(f"[settings] {note}\n")
                voice_on = True
                say(f"Hi, this is my new voice: {label}.", brain)
            else:
                _out(f"SAMMI: use /voice, /voice list, or /voice 1-{len(voice.VOICE_CHOICES)}.\n")
            return

        # 0b) Volume status (read only). Runs as the developer-trusted action "read_volume:current"
        # through the same permission gate and action log as every other action. Nothing can change the volume.
        if laptop_control.is_volume_query(text):
            _status, message = execute_with_permission(
                {
                    "action_id": "read_volume:current",
                    "label": "volume status",
                    "run": laptop_control.volume_status,
                },
                permission_store, action_log_store, brain,
            )
            say(message, brain)
            return
        if laptop_control.is_volume_command_with_args(text):  # e.g. "/volume 50": answered locally, never Gemini
            say(laptop_control.MSG_READ_ONLY, brain)
            return

        # 0c) Screenshots (M5.2). Capture runs as "take_screenshot:screen" through the permission gate and the action
        # log: TRUSTED only after Umer switched it on (/screenshot on + typed YES), otherwise DENIED without a question.
        # The image stays on this laptop; nothing about it goes to Gemini.
        screenshot_request = screen_capture.screenshot_command(text)
        if screenshot_request == "capture":  # 2026-11-26: while off, one click switches on and captures
            say(take_screenshot_request(permission_store, action_log_store, brain), brain)
            return
        if screenshot_request is not None:
            say(handle_screenshot_setting(screenshot_request, permission_store, action_log_store), brain)
            return

        # 0d) App windows (M5.3): minimize / restore / close ONLY windows SAMMI itself opened this session.
        #     Revision 2026-11-11: close works for ANY running copy of a safely identified app (asks every time).
        if text.strip().lower() in FRONT_CLOSE_PHRASES:  # 2026-12-02: "SAMMI ye band kar do" (asks every time)
            front_reply = handle_close_front(app_tracker, permission_store, action_log_store, brain)
            if front_reply is not None:
                say(front_reply, brain)
                return
        close_name = app_control.parse_close_command(text)
        if close_name is not None:
            close_reply = handle_app_close(close_name, app_tracker, permission_store, action_log_store, brain)
            if close_reply is not None:
                say(close_reply, brain)
                return
        control_request = app_control.parse_control_command(text, _controllable_names())
        if control_request is not None and control_request[0] != "close":
            act, name = control_request
            say(handle_app_control(act, name, app_tracker, permission_store, action_log_store, brain), brain)
            return

        # 0d2) Dexter plan (2026-11-27): greetings, weather, windows / media / volume, Store apps, site search, music,
        #      WhatsApp, reminders -- clear sentences answered locally (no Gemini), each action through the permission
        #      gate and the action log (dexter.py; only the phases switched on in dexter.PHASES).
        dexter_reply = dexter.try_local(sys.modules[__name__], self, text, from_voice)
        if dexter_reply is not None:
            say(dexter_reply, brain)
            return

        # 0e) 2026-11-26: "open downloads" / "downloads folder kholo" -> File Explorer (by voice too: it only shows the
        #     folder), and "play <words> on youtube" / "youtube pe <words> chalao" -> that video. Local, no Gemini.
        folder_request = quick_actions.parse_open_folder(text)
        if folder_request is not None:
            name, _said_folder = folder_request  # anything else ("open chrome and my documents folder") goes on
            if (quick_actions.standard_folder_key(name) is not None
                    or tool_executor.resolve_folder(name, permission_store.folders()) is not None):
                say(handle_open_folder(name, permission_store, action_log_store, brain), brain)
                return
        # 2026-11-27 (Umer: "it opens, but slowly"): a misheard / wordy sentence ("open downloads like downloads
        # folder") went to Gemini first. A short sentence with open + exactly ONE standard folder now opens it locally.
        loose_key = quick_actions.loose_folder_key(text)
        if loose_key is not None:
            say(handle_open_folder(loose_key, permission_store, action_log_store, brain), brain)
            return
        youtube_request = quick_actions.parse_youtube_request(text)
        if youtube_request is not None:
            say(handle_play_youtube(*youtube_request, permission_store, action_log_store, brain), brain)
            return

        # 1) Is this a request to open an approved app/site?
        action = tools.match_action(text)
        # Phase 1: with the router, only a plain "open <name>" runs at once; a sentence that asks for more goes to the
        # brain so that no part of it is silently lost.
        if action and brain_router(brain) is not None and not tool_executor.is_simple_open(text, action):
            if self._try_brain(text, from_voice):
                return
        if action:
            kind = "open_app" if action["kind"] == "app" else "open_site"
            action_id = permissions.make_action_id(kind, action["key"])
            _status, message = execute_with_permission(
                {
                    "action_id": action_id,
                    "target": action.get("target"),
                    "label": action["label"],
                    "run": lambda picked=action: _open_developer_app(picked, app_tracker),
                },
                permission_store, action_log_store, brain,
            )
            say(message, brain)
            dexter.after_open(sys.modules[__name__], self, _status)  # Dexter G: a rare tip (real app only, D6)
            return

        # Installed apps use the validated Start Menu target and the same permission gate.
        extract_app_name = getattr(tools, "extract_app_name", lambda _text: None)
        app_name = extract_app_name(text)
        if app_name:
            app_kind, found = find_app(app_name)  # 2026-11-28: Windows' own app list as well ("vs code", WPS, Store apps)
            if app_kind == "windows":
                say(open_windows_app(found, permission_store, action_log_store, brain), brain)
                return
            if found.status == "ok":
                _status, message = execute_with_permission(
                    {
                        "action_id": found.action_id,
                        "target": found.target,
                        "label": found.label,
                        "run": lambda item=found: _open_installed_app(item, app_tracker),
                    },
                    permission_store, action_log_store, brain,
                )
                say(message, brain)
                return
            if found.status == "refused" and found.action_id:
                _status, message = execute_with_permission(
                    {
                        "action_id": found.action_id,
                        "label": found.label,
                        "denied_level": permissions.DENIED,
                        "denied_reason": found.reason,
                    },
                    permission_store, action_log_store, brain,
                )
                say(message, brain)
                return
            if found.status in {"not_found", "invalid"} and self._try_brain(
                    text, from_voice, on_error=lambda: say(found.reason, brain)):
                return  # e.g. "open my drafts": not an app name, so the brain works out what was meant
            if found.status in {"refused", "ambiguous", "error", "invalid", "not_found"}:
                say(found.reason, brain)
                return
            return

        # 2) Otherwise Gemini: the brain router (chat or tools, one call), or the plain conversation
        if self._try_brain(text, from_voice):
            return
        try:
            answer = reply_with_notice(brain, text)
            show_brain_warning(brain)
            say(tool_registry.honest_reply(answer), brain)
        except BrainError as e:
            _out(f"[error] {e}\n")
            if is_offline_error(e):
                say(MSG_OFFLINE, brain)

    def close(self):
        # M10 (2026-11-21): safe after a failed setup (no app_tracker yet) and safe to call more than once
        # (AppTracker.forget_all never releases a handle twice).
        stop = getattr(self, "_announcer_stop", None)
        if stop is not None:
            stop.set()  # Dexter: the announcer thread ends with the session
        tracker = getattr(self, "app_tracker", None)
        if tracker is not None:
            tracker.forget_all()  # M5.3: release every process handle; nothing tracked survives SAMMI closing
        local_tts.stop()  # 2026-11-26: the laptop voice process ends with SAMMI (safe if it never started)


def main():
    """The terminal program (unchanged behaviour): the installed interface (TerminalUI) asks, the session answers."""
    session = SammiSession()
    if not session.ready:
        return
    while True:
        turn = session.next_turn()
        if turn is EXIT:
            break
        if turn is None:
            continue
        session.handle_turn(*turn)
    session.close()

if __name__ == "__main__":
    main()
