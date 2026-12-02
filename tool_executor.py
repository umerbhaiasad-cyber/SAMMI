"""
tool_executor.py -- Phase 1 "Brain" (2026-11-25): run checked tool calls with SAMMI's EXISTING handlers.

Every call goes through the same code as a typed command: the same allow-lists, the same permission gate and action
log, the same confirmation questions (which only Umer can answer) and the same voice rules (file actions and draft
contents are refused when the request was spoken; 2026-11-26: a new email may be written by voice -- it is shown on
screen only, its address must be typed and it is sent only after a click on Send). The spoken replies are the handlers' own local texts: no result,
file name, path, screenshot or saved draft is sent back to the model.

`core` is the sammi_core module and `session` the running SammiSession; both are passed in (no import cycle).
"""

import datetime
import os
import re
import time

import app_control
import barge_in
import contacts
import desktop_control
import dexter
import drafts
import permissions
import reminders
import store_apps
import tools
import writing

MSG_NOTHING_RUN = "I could not turn that into a safe action, so I did nothing. Please say it another way."
MSG_UNKNOWN_FOLDER = "That is not a folder name I know. Type /folders to see your folders."
MSG_UNKNOWN_APP_WINDOW = "I cannot identify that app, so I did not touch any window."
MSG_NEED_MOVE_PART = "I need both the file and where it should go, so I did not change anything."
MSG_EMAIL_NEEDS_ADDRESS = ("I wrote the email. It is on the screen. Type the email address, and I will show it to you "
                           "before sending. If you type something else, I will drop it.")
MSG_EMAIL_SAVED = ("I wrote the email and saved it as draft {n}. Please read it on the screen. I did not send it. "
                   "To open it in your email app, type /draft open {n}.")
MSG_EMAIL_SAVED_NO_GMAIL = ("I saved the email as draft {n}. It is on the screen. Gmail is not connected yet, so I did "
                            "not send it. Type /gmail setup once, then /draft send {n}.")
MSG_EMAIL_DROPPED = "(The unsaved email was dropped.)"
MSG_EMAIL_NO_CONTACT = ("I wrote the email. It is on the screen. I don't have {name}'s email address yet: type it now, "
                        "or save it once with /contacts add {name} and the address.")
MSG_EMAIL_CHANGED_NEEDS_ADDRESS = ("I changed the email. It is on the screen. Type the email address, and I will show "
                                   "it to you before sending.")
MSG_NO_WEB = "I could not look that up on the internet right now."
MSG_VOLUME_LEVEL = "Tell me a volume from 1 to 100."
MSG_REMINDER_WHEN = "When should I remind you? Say something like 'in 20 minutes' or 'at 9 pm'."
_PLACEHOLDER_ADDRESS = "someone@example.com"  # only used to check subject and body before an address is known

# Words that may surround a simple "open <name>" command without changing what it asks for.
_SIMPLE_EXTRA = frozenset({"sammi", "sammy", "hey", "ok", "okay", "up", "browser", "website", "site", "page", "new"})
_FILE_TOOLS = frozenset({"find_files", "create_item", "move_or_rename", "trash_file"})


_FRONT_WORDS = frozenset({"this", "this window", "it", "window", "current window", "the window", "this tab", "tab",
                          "front window", "the current window", "this app", "current app", "active window"})


def _minimize_target(app):
    """desktop_control's minimize target for the model's app name, or None (then the M5.3 path answers)."""
    name = " ".join(str(app or "").lower().replace("-", " ").split())
    if name in _FRONT_WORDS:
        return desktop_control.FRONT
    if name in ("sammi", "sammy", "yourself", "you", "your window", "your tab"):
        return "sammi"
    return desktop_control.app_key(name)


def is_simple_open(text, action):
    """True when the sentence says nothing more than 'open <this app or site>'. Such a command runs locally at once.
    Anything with extra words ('... and tell me the volume') goes to the brain, so no part of it is silently lost."""
    table = tools.APPS if action["kind"] == "app" else tools.SITES
    alias_words = {w for alias in table[action["key"]]["aliases"] for w in alias.split()}
    used = set()
    for word in re.findall(r"[a-z0-9']+", str(text or "").lower()):
        if word in tools._FILLER_WORDS or word in _SIMPLE_EXTRA or tools._OPEN_WORDS.fullmatch(word):
            continue
        match = word if word in alias_words else next((a for a in alias_words if tools._is_close(word, a) is not None), None)
        if match is not None:
            if match in used:
                return False
            used.add(match)
            continue
        if any(tools._is_close(word, w) is not None for w in tools._OPEN_LIST):
            continue
        return False
    return True


def resolve_folder(spoken, folders):
    """('docs', 'Work') for 'documents\\Work' when exactly one authorized folder is meant, else None. The match is
    made here on the laptop: folder names and paths are never sent to the model."""
    head, _, rest = str(spoken or "").replace("/", "\\").strip().strip("\\").partition("\\")
    head = " ".join(head.lower().split())
    for prefix in ("my ", "the "):
        if head.startswith(prefix):
            head = head[len(prefix):]
    if head.endswith(" folder"):
        head = head[:-len(" folder")]
    if not head:
        return None
    if head in folders:
        return head, rest
    forms = {head, head + "s", head[:-1] if head.endswith("s") else head}
    found = [alias for alias, path in folders.items()
             if os.path.basename(str(path).rstrip("\\")).lower() in forms]
    return (found[0], rest) if len(found) == 1 else None


def _join(*parts):
    return "\\".join(p.strip("\\") for p in parts if p and p.strip("\\"))


class _Run:
    """One request: the core, the session, whether it was spoken and the words Umer used."""

    def __init__(self, core, session, from_voice, user_text):
        self.core, self.session = core, session
        self.from_voice, self.user_text = from_voice, user_text

    # ---- apps, sites, windows ---------------------------------------------------------------------------------
    def _gate(self, action):
        s = self.session
        _status, message = self.core.execute_with_permission(action, s.permission_store, s.action_log_store, s.brain)
        return message

    def _open_listed(self, kind, key):
        info = (tools.APPS if kind == "app" else tools.SITES)[key]
        action = {"kind": kind, "key": key, "label": info["label"]}
        action["target" if kind == "app" else "url"] = info["target" if kind == "app" else "url"]
        tracker = self.session.app_tracker
        return self._gate({
            "action_id": permissions.make_action_id("open_app" if kind == "app" else "open_site", key),
            "target": action.get("target"), "label": action["label"],
            "run": lambda: self.core._open_developer_app(action, tracker),
        })

    def open_app(self, args):
        name = " ".join(args["name"].lower().split())
        for kind, table in (("app", tools.APPS), ("site", tools.SITES)):
            for key, info in table.items():
                if name == key or name in info["aliases"]:
                    return self._open_listed(kind, key)
        store_key = store_apps.find(name) if "D" in dexter.PHASES else None
        if store_key is not None:  # Dexter Phase D: Store apps (WhatsApp Desktop ...) have no Start Menu .lnk
            return dexter.open_store_app(self.core, self.session, store_key)
        finder = getattr(self.core, "find_app", None)  # 2026-11-28: Windows' own app list as well ("vs code", WPS ...)
        app_kind, found = finder(name) if callable(finder) else ("installed", tools.find_installed_app(name))
        if app_kind == "windows":
            s = self.session
            return self.core.open_windows_app(found, s.permission_store, s.action_log_store, s.brain)
        tracker = self.session.app_tracker
        if found.status == "ok":
            return self._gate({"action_id": found.action_id, "target": found.target, "label": found.label,
                               "run": lambda: self.core._open_installed_app(found, tracker)})
        if found.status == "refused" and found.action_id:
            return self._gate({"action_id": found.action_id, "label": found.label,
                               "denied_level": permissions.DENIED, "denied_reason": found.reason})
        return found.reason

    def open_site(self, args):
        return self._open_listed("site", args["name"])

    def window_control(self, args):
        core, s = self.core, self.session
        act, app = args["action"], " ".join(args["app"].lower().split())
        if act == "minimize":  # 2026-12-02 (Umer: "I cannot identify that app"): the same any-window minimize as the
            target = _minimize_target(app)  # local path (Dec 1): a known app, "this window" or SAMMI itself
            if target is not None:
                return dexter.desktop_action(core, s, ("minimize", target))
        if act == "close":
            name = app_control.parse_close_command(f"close {app}")
            reply = None if name is None else core.handle_app_close(
                name, s.app_tracker, s.permission_store, s.action_log_store, s.brain)
            return reply or MSG_UNKNOWN_APP_WINDOW
        parsed = app_control.parse_control_command(f"{act} {app}", core._controllable_names())
        if parsed is None:
            return MSG_UNKNOWN_APP_WINDOW
        return core.handle_app_control(parsed[0], parsed[1], s.app_tracker, s.permission_store, s.action_log_store,
                                       s.brain)

    def volume_status(self, _args):
        return self._gate({"action_id": "read_volume:current", "label": "volume status",
                           "run": self.core.laptop_control.volume_status})

    def take_screenshot(self, _args):  # while off: one click switches on and captures (sammi_core)
        s = self.session
        return self.core.take_screenshot_request(s.permission_store, s.action_log_store, s.brain)

    # ---- 2026-11-26: folders on screen, YouTube, fresh answers (allowed by voice) ------------------------------
    def open_folder(self, args):
        s = self.session
        return self.core.handle_open_folder(args["name"], s.permission_store, s.action_log_store, s.brain)

    def play_youtube(self, args):
        s = self.session
        return self.core.handle_play_youtube(args["query"], args["search_page"], s.permission_store,
                                             s.action_log_store, s.brain)

    def web_answer(self, args):
        """A second, separate Gemini request with Google Search (only the question goes; plus Umer's profile / notes
        if HE switched them on in /privacy). The answer is spoken; the sources are only printed."""
        core, brain = self.core, self.session.brain
        ask = getattr(brain, "web_answer", None)
        if not callable(ask):
            return MSG_NO_WEB
        if self.from_voice:
            core.say(core.ACK_CHECKING, brain)
        try:
            answer, sources = ask(args["question"])
        except core.BrainError as e:
            core._out(f"[error] {e}\n")
            return MSG_NO_WEB
        for title, url in sources[:3]:
            core._out(f"  Source: {title}  {url}")
        self.session.last_sources = list(sources[:3])  # Dexter Phase G: "show me that article" (https only)
        return answer

    # ---- 2026-11-27 Dexter plan (allowed by voice; every action goes through dexter.py and the permission gate) -----
    def get_weather(self, _args):
        return dexter.weather_message(self.session)

    def _desktop(self, parsed):
        return dexter.desktop_action(self.core, self.session, parsed)

    def arrange_windows(self, args):
        act = args["action"]
        if act in ("hide_all", "show_all"):
            return self._desktop(("desktop", "show" if act == "hide_all" else "restore"))
        first = desktop_control.app_key(args["app"])
        if first is None:
            return desktop_control.MSG_UNKNOWN_APP
        if act == "side_by_side":
            second = desktop_control.app_key(args["second_app"])
            if second is None or second == first:
                return desktop_control.MSG_UNKNOWN_APP
            return self._desktop(("side_by_side", first, second))
        return self._desktop((act, first))  # maximize / focus

    def media_control(self, args):
        return self._desktop(("media", args["action"]))

    def change_volume(self, args):
        act, level = args["action"], args.get("level") or 0
        if act == "set":
            if not 1 <= level <= 100:
                return MSG_VOLUME_LEVEL
            return self._desktop(("volume", "set", level))
        return self._desktop(("volume", act, None))

    def play_music(self, _args):
        return dexter.play_music(self.core, self.session)

    def search_site(self, args):
        return dexter.search_site(self.core, self.session, args["site"], args["query"])

    def run_routine(self, args):
        return dexter.run_routine(self.core, self.session, args["name"], self.from_voice)

    def send_whatsapp(self, args):  # the Send card (a click) decides; the number comes from the contacts book only
        return dexter.whatsapp_send(self.core, self.session, args["contact"], args["message"])

    def open_whatsapp_chat(self, args):
        return dexter.whatsapp_chat(self.core, self.session, args["contact"])

    def set_reminder(self, args):
        now = dexter._now()
        label = reminders.clean_label(args["about"]) or "your reminder"
        minutes, at, day = args.get("minutes_from_now") or 0, args.get("at_time") or "", args.get("day") or ""
        if minutes:
            if minutes > reminders.MAX_DAYS * 1440:
                return reminders.MSG_TOO_FAR
            due = now + datetime.timedelta(minutes=minutes)
        else:
            m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", at)
            if not m:
                return MSG_REMINDER_WHEN
            due = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
            if day == "tomorrow":
                due += datetime.timedelta(days=1)
            if due <= now:
                return reminders.MSG_PAST
        kind = "timer" if label.lower() in ("timer", "a timer") else "reminder"
        if kind == "timer":
            label = f"{minutes} minutes timer" if minutes else "timer"
        return dexter.set_reminder(self.core, self.session, due, label, kind, now)

    # ---- files (typed only; _FILE_TOOLS are refused for voice before they get here) ---------------------------
    def _folder(self, spoken):
        return resolve_folder(spoken, self.session.permission_store.folders())

    def find_files(self, args):
        s, alias = self.session, None
        if args["folder"]:
            place = self._folder(args["folder"])
            if place is None:
                return MSG_UNKNOWN_FOLDER
            alias = place[0]
        return self.core.handle_find(args["query"], alias, s.permission_store, s.action_log_store, s.brain)

    def create_item(self, args):
        s, kind, name = self.session, args["kind"], args["name"]
        place = self._folder(args["folder"])
        if place is None:
            return MSG_UNKNOWN_FOLDER
        if kind == "file" and "." not in name:
            name += ".txt"
        return self.core.handle_create(kind, name, place[0], place[1], s.permission_store, s.action_log_store, s.brain)

    def move_or_rename(self, args):
        s, op = self.session, args["operation"]
        place = self._folder(args["folder"])
        if place is None:
            return MSG_UNKNOWN_FOLDER
        src_rel = _join(place[1], args["source"])
        if not src_rel:
            return MSG_NEED_MOVE_PART
        if op == "rename":
            new_name = args["new_name"]
            if not new_name or "\\" in new_name or "/" in new_name:
                return MSG_NEED_MOVE_PART
            return self.core.handle_move("rename", place[0], src_rel, place[0], "", new_name,
                                         s.permission_store, s.action_log_store, s.brain)
        if not args["destination_folder"]:
            return MSG_NEED_MOVE_PART
        target = self._folder(args["destination_folder"])
        if target is None:
            return MSG_UNKNOWN_FOLDER
        return self.core.handle_move("move", place[0], src_rel, target[0], target[1], None,
                                     s.permission_store, s.action_log_store, s.brain)

    def trash_file(self, args):
        s = self.session
        place = self._folder(args["folder"])
        if place is None:
            return MSG_UNKNOWN_FOLDER
        return self.core.handle_trash(place[0], _join(place[1], args["name"]), s.permission_store,
                                      s.action_log_store, s.brain)

    # ---- email drafts -----------------------------------------------------------------------------------------
    def _draft(self, command):
        s = self.session
        return self.core.handle_draft_command(command, self.from_voice, s.draft_box, s.permission_store,
                                              s.action_log_store, s.brain)

    def list_drafts(self, _args):
        return self._draft("/drafts")

    def show_draft(self, args):
        return self._draft(f"/draft show {args['number']}")

    def open_draft(self, args):
        return self._draft(f"/draft open {args['number']}")

    def send_draft(self, args):
        """By voice too: the full draft is shown and only a click on Send (or a typed yes) sends it."""
        s = self.session
        return self.core.handle_draft_send(self.core._draft_store(s.draft_box), args["number"], s.permission_store,
                                           s.action_log_store, s.brain)

    def write_email(self, args):
        # 2026-11-26 (Umer): an email may be written by voice too. The text is shown on screen, never spoken; the
        # address must be typed; nothing is sent without the click on Send.
        to, subject, body = args["to"], args["subject"], args["body"]
        # The model must never invent an address: it is used only if Umer TYPED exactly it (a spoken address may be
        # misheard, so by voice the address is always asked for on screen).
        typed = set() if self.from_voice else {
            a.rstrip(".").lower() for a in re.findall(r"[A-Za-z0-9_.+\-]+@[A-Za-z0-9.\-]+", self.user_text)}
        if to.lower() not in typed:
            to = ""
        # Dexter plan Phase C (2026-11-27): "email my mom" -> the address Umer TYPED once into his contacts book
        # (/contacts add). The book stays on the laptop; the Send preview shows the address before anything is sent.
        missing_name = ""
        if not to and args.get("contact"):
            name, address = self.core.contacts_book(self.session).email_for(args["contact"])
            if address:
                to = address
            else:  # HANDOFF 49: "mom singhi" (misheard extra word) is reported as "mom", the name Umer should add
                missing_name = name or contacts.display_name(args["contact"])
        if writing.too_thin(body, self.user_text):  # a bare "Happy birthday" gets ONE fuller version
            try:
                better = writing.expand_email(self.session.brain, subject, body, self.user_text)
            except self.core.BrainError:
                better = None
            if better:
                subject, body = better
        problem = drafts.validate_fields(to or _PLACEHOLDER_ADDRESS, subject, body)
        if problem:
            return problem
        remember_written(self.session, subject, body, to)
        if to:
            return save_email(self.core, self.session, to, subject, body)
        show_pending(self.core, subject, body)
        self.session.pending_email = (subject, body)
        if missing_name:
            return MSG_EMAIL_NO_CONTACT.format(name=missing_name)
        return MSG_EMAIL_NEEDS_ADDRESS


def show_pending(core, subject, body, changed=False):
    core._out("  Email changed for you (NOT saved yet):" if changed else "  Email written for you (NOT saved yet):")
    core._out(f"    Subject: {subject or '(no subject)'}")
    core._out(f"    Body:    {body or '(no body)'}\n")


def remember_written(session, subject, body, to):
    """Dexter plan Phase C: the last written email, so "make it longer" / "add that ..." can change it (15 minutes)."""
    session.last_written = {"kind": "email", "subject": subject, "body": body, "to": to, "at": time.monotonic()}


def save_email(core, session, to, subject, body):
    """Save a written email as a local draft (drafts.py checks everything). With Gmail connected, the send question
    follows at once (preview + click on Send); otherwise it only says how to connect. Never sends by itself."""
    store = core._draft_store(session.draft_box)
    result = store.create(to, subject, body)
    if not result.ok:
        return result.message
    n = result.draft.id
    if not core.gmail_send.is_connected():
        core._print_draft(result.draft)
        return MSG_EMAIL_SAVED_NO_GMAIL.format(n=n)
    return core.handle_draft_send(store, n, session.permission_store, session.action_log_store, session.brain)


def run_calls(core, session, calls, from_voice, user_text):
    """Run already-checked calls (tool_registry.check_calls) in order. Returns the text SAMMI should say."""
    run = _Run(core, session, from_voice, user_text)
    messages = []
    for call in calls:
        if barge_in.cancelled():  # 2026-12-02: "stop" was said: the remaining actions of this command never run
            break
        if from_voice and call.name in _FILE_TOOLS:
            message = core.MIC_FILE_REFUSAL
        else:
            message = getattr(run, call.name)(call.args)
        if message and message not in messages:
            messages.append(message)
    return " ".join(messages)
