"""
brain.py -- SAMMI's brain.

This module talks to the AI model. The rest of the project only needs to know:
    brain = Brain()
    answer = brain.reply("hello sammi")

Gemini runs inside. If you want another model later, only this file changes
(or write a new brain and plug it in here). main.py stays the same.

Remediation 2026-11-14 (privacy, reliability, startup):
- PRIVACY: a chat request carries SAMMI's instructions + ONLY the personal context that privacy_context allows for
  that message (defaults: no profile, no notes) + at most `history_turns` earlier exchanges. The whole session is
  kept on this laptop (bounded to MAX_LOCAL_HISTORY_ITEMS) and is never sent in full. When older messages are left
  out, Gemini is told so (privacy_context.window_note), so the conversation does not break silently.
- RETRY POLICY (explicit, bounded; see classify_error):
    429 / 503 (refused before processing) and connection failures (request never sent) -> at most ONE more try,
        only if the first failure came quickly (elapsed + pause <= EXTRA_BUDGET_S); pauses 5 s (429) / 2 s (other).
    504 DEADLINE_EXCEEDED (the server enforced SAMMI's own deadline) and read/write timeouts (Gemini MAY already
        have the request) -> never repeated automatically: a duplicate could be processed twice.
    Anything else -> no retry.
  Nominal wait for one reply: about timeout_s (one slow try) or EXTRA_BUDGET_S + timeout_s (fast refusal + one
  retry); default about 30 s / 45 s. This is NOT a hard wall-clock limit (final review 2026-11-14): httpx applies
  timeout_s to each phase separately (connect, each write, each read between received bytes), and the 30 s server
  deadline (X-Server-Timeout) is enforced by Gemini, not by SAMMI. Per reply at most 3 requests are sent (a refused
  thinking setting 400 + one 429/503/connect retry), and only the last one can have been processed by Gemini.
  The google-genai library's own retry stays OFF (no HttpRetryOptions are passed).
  A failed try never changes the local history (only a received answer is added).
- STARTUP: google-genai (about 1.9 s to import) is loaded on the first request, not when SAMMI starts.
- PHASE 1 "Brain" (2026-11-25, PHASE1_BRAIN_DESIGN.md): route(text) sends ONE request that also offers the tools in
  tool_registry.py. It returns either a chat answer or tool calls; this module never runs a tool, and no tool result
  is ever sent back. Same privacy window and retry policy as reply().
- The server deadline is SAMMI's timeout: google-genai sends it as the X-Server-Timeout header. Change it with
  SAMMI_GEMINI_TIMEOUT (seconds, MIN_TIMEOUT_S..MAX_TIMEOUT_S) in .env.
"""

import os
import re
import time
from collections import namedtuple

from dotenv import load_dotenv

import privacy_context
from personality import SYSTEM_PROMPT

# What route() returns: either a chat answer (text, no calls) or tool calls [(name, args), ...] (text "").
RouteReply = namedtuple("RouteReply", "text calls")
MSG_ROUTE_EMPTY = "Gemini gave no usable answer, so nothing was done. Please say it another way."

# Read secrets from the .env file (never write the API key inside the code)
load_dotenv()

# You can change the model name in .env. This is the default.
# (gemini-2.5-flash gave a 404 error for Umer, gemini-3.5-flash works.)
DEFAULT_MODEL = "gemini-3.5-flash"

# How much the model "thinks" before it answers. Measured on Umer's laptop (2026-11-03):
# default = about 380 thinking tokens and 3.6 s; "minimal" = 0 thinking tokens and about 1.4 s
# (same short answer). Change it with SAMMI_THINKING in .env:
#   minimal (default here) | low | medium | high  -> that thinking level
#   default (or off / none) -> send no thinking setting at all (how SAMMI worked before)
DEFAULT_THINKING = "minimal"
_THINKING_OFF = {"default", "off", "none", "no", "0", "false"}
_THINKING_LEVELS = {"minimal", "low", "medium", "high"}  # names in Google's docs (not every model accepts all)

DEFAULT_TIMEOUT_S = 30
MIN_TIMEOUT_S = 10
MAX_TIMEOUT_S = 60
MAX_ATTEMPTS = 2           # the first try + at most one retry (only for retry-safe errors)
EXTRA_BUDGET_S = 15        # a retry is allowed only if the first failure + pause took at most this long
RETRY_PAUSE_S = {429: 5.0, 503: 2.0, "connect": 2.0}
MAX_LOCAL_HISTORY_ITEMS = 80  # 40 exchanges kept on the laptop for the window; older ones are dropped locally too

genai = None  # loaded lazily by _load_genai() (startup speed)
types = None


def _load_genai():
    """Import google-genai on first use. Returns (genai, types)."""
    global genai, types
    if genai is None or types is None:
        from google import genai as _g
        from google.genai import types as _t
        genai, types = _g, _t
    return genai, types


def read_thinking_level(value):
    """Turn the SAMMI_THINKING text into a level, or None (= send no thinking setting)."""
    v = (value or "").strip().lower()
    if not v:
        return DEFAULT_THINKING
    if v in _THINKING_OFF:
        return None
    return v


def read_timeout_seconds(value):
    """SAMMI_GEMINI_TIMEOUT -> seconds (int) within MIN_TIMEOUT_S..MAX_TIMEOUT_S, else DEFAULT_TIMEOUT_S."""
    try:
        seconds = int(str(value).strip())
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT_S
    return seconds if MIN_TIMEOUT_S <= seconds <= MAX_TIMEOUT_S else DEFAULT_TIMEOUT_S


def _status_code(error):
    code = getattr(error, "code", None)
    if isinstance(code, int) and not isinstance(code, bool):
        return code
    m = re.match(r"\s*(\d{3})\b", str(error))
    return int(m.group(1)) if m else None


def classify_error(error):
    """One of: 'thinking' (the model refused the thinking setting), 'retry' (429/503: refused before processing),
    'connect' (the request never reached Gemini), 'deadline' (504: server deadline), 'uncertain' (timed out while
    waiting: Gemini may have it), 'fatal' (everything else)."""
    names = {c.__name__ for c in type(error).__mro__}
    code = _status_code(error)
    text = str(error)
    if "thinking" in text.lower() and code in (400, None) and not names & {"TimeoutException", "TimeoutError"}:
        return "thinking"
    if names & {"ConnectError", "ConnectTimeout"}:
        return "connect"
    if code in (429, 503):
        return "retry"
    if code == 504 or "DEADLINE_EXCEEDED" in text:
        return "deadline"
    if names & {"ReadTimeout", "WriteTimeout", "PoolTimeout", "TimeoutException", "TimeoutError"} or "timed out" in text.lower():
        return "uncertain"
    return "fatal"


# Only used when SAMMI_SPEECH=ur in .env: converts text to Urdu script so an Urdu voice
# can speak it. With the normal English mode this is not used.
SPEECH_PROMPT = """Convert the text below into Urdu script (Urdu alphabet) so a text-to-speech engine pronounces it correctly.
Rules:
- Output ONLY the converted text. No explanation, no quotes, no Roman letters.
- English words -> written in Urdu script the way Pakistanis say them (Chrome -> کروم, Notepad -> نوٹ پیڈ, YouTube -> یوٹیوب).
- Names: Umer -> عمر, SAMMI -> سیمی.
- Write numbers as words. Remove emoji and markdown. Use ۔ ، ؟ for punctuation.

Text:
"""


# Voice input: Gemini turns a recording into text (used by mic.py)
TRANSCRIBE_PROMPT = """Transcribe this audio exactly as spoken.
The speaker may mix Urdu and English. Write Urdu words in Roman Urdu (English letters) and
English words in English, for example: "chrome kholo" or "mujhe YouTube open karna hai".
Output ONLY the transcript. No explanation, no quotes, no Urdu script.
If there is no clear speech, output exactly: NO_SPEECH"""


TRANSCRIBE_DISABLED = ("Sending recordings to Gemini is switched off: /mic speech is turned into text on this laptop "
                       "(local Vosk). Nothing was sent.")


class BrainError(Exception):
    """Raised when the brain gives no answer. It carries a clear message."""


class Brain:
    def __init__(self, memory_text: str = ""):
        # memory_text: legacy, used ONLY when no context_policy is set (tools/tests that pass notes explicitly).
        # main.py passes "" and sets brain.context_policy (privacy_context.ContextPolicy).
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise BrainError(
                "GEMINI_API_KEY not found. Copy .env.example to .env "
                "and write your key in it."
            )
        self._api_key = api_key
        self.model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
        self.timeout_s = read_timeout_seconds(os.getenv("SAMMI_GEMINI_TIMEOUT"))
        self._client = None  # created on the first request (startup speed)
        self.memory_text = memory_text
        self.context_policy = None
        # Thinking level (see DEFAULT_THINKING above). thinking_warning is shown by main.py if set.
        self.thinking_level = read_thinking_level(os.getenv("SAMMI_THINKING"))
        self.thinking_warning = ""
        self.history = []  # this run's conversation, kept on the laptop; only a window of it is ever sent
        self.last_request = None  # counts only (no text): what the last chat request carried

    # ---- the client (lazy) -----------------------------------------------------
    @property
    def client(self):
        if self._client is None:
            g, t = _load_genai()
            # Never wait longer than the timeout; google-genai also sends it as the server deadline.
            self._client = g.Client(api_key=self._api_key, http_options=t.HttpOptions(timeout=int(self.timeout_s * 1000)))
        return self._client

    @client.setter
    def client(self, value):
        self._client = value

    # ---- configuration ---------------------------------------------------------
    def _chat_config(self, extra_text="", instructions=SYSTEM_PROMPT, **more):
        """SAMMI's instructions + this request's permitted context + the thinking level."""
        _g, t = _load_genai()
        kwargs = {"system_instruction": instructions + extra_text, **more}
        if self.thinking_level:
            try:
                if self.thinking_level not in _THINKING_LEVELS:
                    raise ValueError(self.thinking_level)
                kwargs["thinking_config"] = t.ThinkingConfig(thinking_level=self.thinking_level)
            except Exception:  # noqa: BLE001  old google-genai package, or a level that does not exist
                self.thinking_warning = (
                    f"Thinking level '{self.thinking_level}' is not accepted (try: pip install -U google-genai, "
                    "or check SAMMI_THINKING in .env). SAMMI works without it, just slower."
                )
                self.thinking_level = None
        return t.GenerateContentConfig(**kwargs)

    def _new_chat(self, history=None, extra_text=""):
        """A chat object for ONE request: the permitted history window and context only."""
        return self.client.chats.create(
            model=self.model,
            config=self._chat_config(extra_text),
            history=history,
        )

    def set_memory(self, memory_text: str) -> None:
        """Legacy: notes used only when no context_policy is set. Nothing is sent here."""
        self.memory_text = memory_text

    def _plan(self, text):
        if self.context_policy is not None:
            return self.context_policy.plan(text)
        return privacy_context.ContextPlan(self.memory_text or "", False, [], 0, privacy_context.DEFAULT_HISTORY_TURNS)

    # ---- retry policy ----------------------------------------------------------
    def _message(self, kind, error, attempts):
        short = " ".join(str(error).split())[:160]
        friendly = {
            "deadline": f"Gemini did not finish within {self.timeout_s} seconds (504 DEADLINE_EXCEEDED). I did not send it "
                        "again. Please try again, maybe with a shorter question.",
            "uncertain": f"Gemini did not answer within {self.timeout_s} seconds. I did not send it again, because Gemini "
                         "may already have received it. Please try again.",
            "retry": f"Gemini is busy or the free limit was reached (503/429). I tried {attempts} time(s). Please try "
                     "again in a minute.",
            "connect": "I could not reach Gemini (no connection). Check the internet and try again.",
        }.get(kind, "Gemini refused or could not answer this request.")
        return f"No answer from Gemini: {friendly} [{short}]"

    def _call(self, attempt_fn):
        """Run attempt_fn under the retry policy. Returns its result or raises BrainError."""
        start = time.monotonic()
        attempts = 0
        thinking_dropped = False
        while True:
            attempts += 1
            try:
                return attempt_fn()
            except Exception as e:  # noqa: BLE001
                kind = classify_error(e)
                if kind == "thinking" and self.thinking_level and not thinking_dropped:
                    # The model refused the thinking setting: drop it and try again at once (nothing was processed).
                    self.thinking_warning = (
                        f"Gemini did not accept thinking level '{self.thinking_level}', so SAMMI uses "
                        "no thinking setting now (slower). You can set SAMMI_THINKING=default in .env."
                    )
                    self.thinking_level = None
                    thinking_dropped = True
                    attempts -= 1
                    continue
                if kind in ("retry", "connect") and attempts < MAX_ATTEMPTS:
                    pause = RETRY_PAUSE_S.get(_status_code(e), RETRY_PAUSE_S["connect"])
                    if time.monotonic() - start + pause <= EXTRA_BUDGET_S:
                        time.sleep(pause)
                        continue
                raise BrainError(self._message(kind, e, attempts)) from e

    # ---- requests --------------------------------------------------------------
    def _window(self, text):
        """(plan, history window, window note, extra instructions) for ONE request. reply() and route() both use it,
        so the privacy window is decided in exactly one place."""
        plan = self._plan(text)
        turns = plan.history_turns
        window = list(self.history[-2 * turns:]) if turns > 0 else []
        note = privacy_context.window_note(turns, len(self.history) // 2)
        extra = plan.extra_text + note
        return plan, window, note, extra

    def reply(self, text: str) -> str:
        plan, window, note, extra = self._window(text)

        def attempt():
            chat = self._new_chat(history=list(window), extra_text=extra)
            return chat, chat.send_message(text)

        chat, response = self._call(attempt)
        answer = (response.text or "").strip() or "(empty answer)"
        try:
            new_items = list(chat.get_history(curated=True))[len(window):]
        except Exception:  # noqa: BLE001  history is a convenience; the answer still counts
            new_items = []
        self._remember(new_items)
        self._note_request(plan, window, note)
        return answer

    def _remember(self, items):
        self.history.extend(items)
        if len(self.history) > MAX_LOCAL_HISTORY_ITEMS:
            del self.history[:len(self.history) - MAX_LOCAL_HISTORY_ITEMS]

    def _note_request(self, plan, window, note):
        self.last_request = {"profile_included": plan.profile_included, "note_numbers": list(plan.note_numbers),
                             "history_items_sent": len(window), "older_left_out": bool(note),
                             "history_turns_setting": plan.history_turns}

    # ---- Phase 1: one request that may answer with words OR with tool calls --------------------------------------
    def _tool_config(self, extra_text, spoken=False):
        _g, t = _load_genai()
        import tool_registry  # loaded on first use (it needs tools.py only)

        declarations = []
        for tool in tool_registry.TOOLS:
            fields = {"name": tool["name"], "description": tool["description"]}
            if tool["parameters"]["properties"]:
                fields["parameters_json_schema"] = tool["parameters"]
            declarations.append(t.FunctionDeclaration(**fields))
        return self._chat_config(
            extra_text, instructions=tool_registry.router_instructions(SYSTEM_PROMPT, spoken),
            tools=[t.Tool(function_declarations=declarations)],
            # The library must never run anything by itself: SAMMI checks and runs every call.
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),
        )

    def route(self, text: str, spoken: bool = False) -> RouteReply:
        """ONE request: SAMMI's instructions + the tool list + the permitted context + `text`. Runs nothing.
        spoken=True: the text is a local speech transcript (Gemini is told it may be misheard)."""
        plan, window, note, extra = self._window(text)
        _g, t = _load_genai()
        question = t.Content(role="user", parts=[t.Part(text=text)])

        def attempt():
            return self.client.models.generate_content(
                model=self.model, contents=window + [question], config=self._tool_config(extra, spoken))

        response = self._call(attempt)
        self._note_request(plan, window, note)
        try:
            content = response.candidates[0].content
            parts = list(content.parts or [])
        except (AttributeError, IndexError, TypeError):
            content, parts = None, []
        calls, words = [], []
        for p in parts:
            call = getattr(p, "function_call", None)
            if call is not None:
                args = getattr(call, "args", None)
                calls.append((call.name, dict(args) if isinstance(args, dict) else args))
            elif getattr(p, "text", None) and not getattr(p, "thought", False):
                words.append(p.text)
        if calls:
            # Gemini's own words are dropped on purpose: only SAMMI knows what really happened. The exchange is not
            # added to the history (the result of an action stays on the laptop).
            return RouteReply("", calls)
        answer = "".join(words).strip()
        if not answer:
            raise BrainError(MSG_ROUTE_EMPTY)
        self._remember([question, content])
        return RouteReply(answer, [])

    # ---- 2026-11-26: a fresh answer from the internet (Google Search grounding), asked by the web_answer tool ------
    WEB_RULES = (
        "\n\nAnswer with Google Search results. Your answer is SPOKEN aloud: at most 3 short sentences, no lists, no "
        "links, no markdown. Always name SPECIFIC things (game, movie, song, team, person) with the key number or "
        "fact; never give vague advice like 'check Netflix'. If it is a recommendation, give one or two named picks "
        "and one short reason each, matching what you know about Umer if anything is given. Say it plainly if you "
        "could not find it.")

    def web_answer(self, question: str, search=None):
        """ONE separate Gemini request for `question` only (+ the profile / notes Umer allowed in /privacy; no
        conversation history). Fresh facts come from web_lookup (news RSS headlines given as data); with
        SAMMI_WEB_SEARCH=google in .env, Gemini's own Google Search is used instead (needs a paid Gemini plan).
        Returns (answer_text, [(title, url), ...]). Runs nothing."""
        plan = self._plan(question)
        _g, t = _load_genai()
        instructions = SYSTEM_PROMPT.split("Honesty:")[0].strip() + self.WEB_RULES
        if os.getenv("SAMMI_WEB_SEARCH", "").strip().lower() == "google":
            config = self._chat_config(plan.extra_text, instructions=instructions,
                                       tools=[t.Tool(google_search=t.GoogleSearch())])
            found = []
        else:
            import web_lookup  # loaded on first use
            found = (search or web_lookup.search)(question)
            if not found:
                raise BrainError("I could not get web results for that (no internet, or the search did not answer).")
            config = self._chat_config(plan.extra_text + web_lookup.as_prompt(found), instructions=instructions.replace(
                "Answer with Google Search results.",
                "Answer from the news headlines below and what you know; trust the headlines for anything recent."))

        def attempt():
            return self.client.models.generate_content(model=self.model, contents=question, config=config)

        response = self._call(attempt)
        answer = " ".join(str(getattr(response, "text", "") or "").split())
        answer = re.sub(r"[*_#`]+", "", answer).strip()
        if not answer:
            raise BrainError(MSG_ROUTE_EMPTY)
        sources = [(title, url) for title, url, _detail in found]
        try:
            for chunk in response.candidates[0].grounding_metadata.grounding_chunks or []:
                web = getattr(chunk, "web", None)
                if web is not None and getattr(web, "uri", None):
                    sources.append((str(getattr(web, "title", "") or "")[:80], str(web.uri)[:300]))
        except (AttributeError, IndexError, TypeError):
            pass
        self.last_request = {"profile_included": plan.profile_included, "note_numbers": list(plan.note_numbers),
                             "history_items_sent": 0, "older_left_out": False,
                             "history_turns_setting": plan.history_turns}
        return answer[:900], sources

    # ---- Dexter plan (2026-11-27): one separate writing request (emails, messages, rewrites, the morning brief) ------
    def compose(self, instructions: str, text: str, json_mode: bool = False) -> str:
        """ONE separate request: `instructions` + `text` only. No conversation history, no tools, no profile or notes
        (only what the caller put into `text`). Returns the model's text. Same retry policy as every request; runs
        nothing and is not added to the history."""
        _g, t = _load_genai()
        more = {"response_mime_type": "application/json"} if json_mode else {}
        config = self._chat_config("", instructions=instructions, **more)

        def attempt():
            return self.client.models.generate_content(model=self.model, contents=text, config=config)

        response = self._call(attempt)
        answer = str(getattr(response, "text", "") or "").strip()
        if not answer:
            raise BrainError(MSG_ROUTE_EMPTY)
        self.last_request = {"profile_included": False, "note_numbers": [], "history_items_sent": 0,
                             "older_left_out": False, "history_turns_setting": 0}
        return answer[:6000]

    def speech_text(self, text: str):
        """Urdu-voice mode only (SAMMI_SPEECH=ur): convert the answer to Urdu script.
        Does not go into the chat history. If anything goes wrong it returns None (no retry)."""
        try:
            response = self.client.models.generate_content(
                model=self.model, contents=SPEECH_PROMPT + text
            )
            out = (response.text or "").strip()
            return out or None
        except Exception:
            return None

    def transcribe(self, wav_bytes: bytes):
        """DISABLED (final security remediation 2026-11-15, D-11): microphone audio is never sent to Gemini.
        /mic is transcribed locally by Vosk (mic.listen). This method stays only so old callers fail CLOSED with a
        clear message: it never creates a client, never loads google-genai and never sends anything."""
        raise BrainError(TRANSCRIBE_DISABLED)
