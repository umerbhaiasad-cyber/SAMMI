"""
gmail_send.py -- send ONE email from Umer's own Gmail with Google's official Gmail API (2026-11-26, Umer's choice:
"Tareeqa 2", OAuth sign-in instead of an App Password).

What it can do: send a message (permission scope gmail.send ONLY). It cannot read, list, search or delete mail: that
would need another scope, and setup() refuses a sign-in that granted anything else.

Pieces:
  * gmail_client_secret.json (next to the code, covered by .gitignore): the "Desktop app" OAuth client Umer creates
    himself in Google Cloud Console (see GMAIL_SETUP_GUIDE.md). It is checked before use: it must be an "installed"
    client whose sign-in and token addresses are Google's own, so a changed file cannot send the login elsewhere.
  * Windows Credential Manager, entry "SAMMI/Gmail": the REFRESH TOKEN only (no password, no access token). Nothing is
    written to a file, a log or the chat. The short-lived access token lives in memory only. Only the real app
    (LIVE_ENTRY_POINTS) touches it; tests always get _OffVault, so they can never send a real email.
  * setup(): opens Google's own sign-in page in the browser (a local loopback address receives the answer, PKCE).
  * send(): one HTTPS request to gmail.googleapis.com. sammi_core calls it ONLY inside the permission gate's run()
    for "send_email:gmail" (SENSITIVE: a fresh click / typed yes every time, durable write-ahead log entry).

Privacy: every message returned by this module is a fixed text without the address, subject or body (they may be
spoken, and speech goes to an online voice service). The Google libraries are imported only when needed, so SAMMI's
startup loads nothing extra.
"""

import base64
import json
import sys
from pathlib import Path

SCOPE = "https://www.googleapis.com/auth/gmail.send"
SCOPES = (SCOPE,)
CLIENT_FILE = Path(__file__).resolve().parent / "gmail_client_secret.json"
CRED_TARGET = "SAMMI/Gmail"
TOKEN_URI = "https://oauth2.googleapis.com/token"
ALLOWED_AUTH_URIS = frozenset({"https://accounts.google.com/o/oauth2/auth", "https://accounts.google.com/o/oauth2/v2/auth"})
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SETUP_TIMEOUT_SECONDS = 300  # the browser sign-in must finish within 5 minutes
CONNECT_TIMEOUT, READ_TIMEOUT = 10, 30
MAX_REFRESH_TOKEN = 2000  # Credential Manager keeps at most 2,560 bytes per entry

SENT = "sent"
FAILED = "failed"
UNKNOWN = "unknown"  # the request may have reached Google but no answer came back: it is NOT retried

MSG_NO_CLIENT_FILE = ("The Gmail setup file is missing. Put gmail_client_secret.json in SAMMI's folder first "
                      "(see GMAIL_SETUP_GUIDE.md), then type /gmail setup again.")
MSG_BAD_CLIENT_FILE = ("The Gmail setup file is not a Google 'Desktop app' client, so I did not use it. Download it "
                       "again from Google Cloud Console (see GMAIL_SETUP_GUIDE.md).")
MSG_NO_LIBRARY = "The Google sign-in package is not installed, so Gmail cannot be connected."
MSG_LIVE_OFF = "Gmail can be connected only in the SAMMI app itself (python sammi_gui.py or python main.py)."
MSG_SETUP_STARTED = ("A Google sign-in page is opening in your browser. Choose your Gmail account and press Allow. "
                     "If Google says the app is not verified, press Advanced, then Continue. You have 5 minutes.")
MSG_CONNECTED = "Gmail is connected. SAMMI may now send an email after you click Send on its preview."
MSG_SETUP_FAILED = "The Google sign-in did not finish, so Gmail is not connected."
MSG_WRONG_SCOPE = ("Google gave a different permission than 'send email only', so I did not keep it. Gmail is not "
                   "connected. Please try /gmail setup again.")
MSG_STORE_FAILED = "I could not save the Gmail sign-in in Windows Credential Manager, so Gmail is not connected."
MSG_STATUS_ON = "Gmail is connected (send only). Type /gmail disconnect to remove it."
MSG_STATUS_OFF = "Gmail is not connected. Type /gmail setup to connect it."
MSG_DISCONNECTED = "Gmail is disconnected. The sign-in was removed from this laptop."
MSG_NOT_CONNECTED_ANYWAY = "Gmail was not connected."
MSG_DISCONNECT_FAILED = "I could not remove the Gmail sign-in from Windows Credential Manager."
MSG_NOT_CONNECTED = "Gmail is not connected yet, so I cannot send. Type /gmail setup once to connect it."
MSG_LOGIN_EXPIRED = "The Gmail sign-in has expired or was removed. Type /gmail setup to connect again. Nothing was sent."
MSG_SENT = "The email was sent from your Gmail."
MSG_SEND_FAILED = "Gmail did not accept the email, so it was not sent."
MSG_OFFLINE = "I could not reach Gmail (no internet?), so the email was not sent."
MSG_UNKNOWN = ("Gmail did not answer in time, so I do not know if the email was sent. Check your Gmail Sent folder "
               "before trying again.")


# ---- Windows Credential Manager (ctypes, no extra package) --------------------------------------------------------
class WindowsVault:
    """Generic credential "SAMMI/Gmail" for the current Windows user. get() -> text or None; set()/delete() -> bool."""

    CRED_TYPE_GENERIC = 1
    CRED_PERSIST_LOCAL_MACHINE = 2
    ERROR_NOT_FOUND = 1168

    def __init__(self, target=CRED_TARGET):
        self.target = target
        self._api = None

    def _load(self):
        if self._api is None:
            import ctypes
            from ctypes import wintypes

            class CREDENTIAL(ctypes.Structure):
                _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                            ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                            ("CredentialBlobSize", wintypes.DWORD),
                            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
                            ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                            ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]

            advapi = ctypes.WinDLL("advapi32", use_last_error=True)
            advapi.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wintypes.DWORD]
            advapi.CredWriteW.restype = wintypes.BOOL
            advapi.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                         ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
            advapi.CredReadW.restype = wintypes.BOOL
            advapi.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
            advapi.CredDeleteW.restype = wintypes.BOOL
            advapi.CredFree.argtypes = [ctypes.c_void_p]
            advapi.CredFree.restype = None
            self._api = (ctypes, CREDENTIAL, advapi)
        return self._api

    def get(self):
        try:
            ctypes, CREDENTIAL, advapi = self._load()
            pointer = ctypes.POINTER(CREDENTIAL)()
            if not advapi.CredReadW(self.target, self.CRED_TYPE_GENERIC, 0, ctypes.byref(pointer)):
                return None
            try:
                cred = pointer.contents
                blob = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
            finally:
                advapi.CredFree(pointer)
            return blob.decode("utf-8")
        except Exception:  # noqa: BLE001  unreadable = not connected (fail closed)
            return None

    def set(self, text):
        try:
            ctypes, CREDENTIAL, advapi = self._load()
            data = text.encode("utf-8")
            buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
            cred = CREDENTIAL()
            cred.Type = self.CRED_TYPE_GENERIC
            cred.TargetName = self.target
            cred.CredentialBlobSize = len(data)
            cred.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
            cred.Persist = self.CRED_PERSIST_LOCAL_MACHINE
            cred.UserName = "SAMMI"
            return bool(advapi.CredWriteW(ctypes.byref(cred), 0))
        except Exception:  # noqa: BLE001
            return False

    def delete(self):
        """True when the entry is gone afterwards (also when it never existed)."""
        try:
            ctypes, _CREDENTIAL, advapi = self._load()
            if advapi.CredDeleteW(self.target, self.CRED_TYPE_GENERIC, 0):
                return True
            return ctypes.get_last_error() == self.ERROR_NOT_FOUND
        except Exception:  # noqa: BLE001
            return False


class _OffVault:
    """Used when SAMMI was not started as the real app (tests, tools): never reads or writes Windows' credentials, so
    no test can ever use Umer's real Gmail sign-in or send a real email."""

    def get(self):
        return None

    def set(self, _text):
        return False

    def delete(self):
        return False


# Only these programs are "the real SAMMI". A test (python test_x.py) that runs main.main() in-process is NOT one of them.
LIVE_ENTRY_POINTS = frozenset({"main.py", "sammi_gui.py", "sammi_runtime.py", "gmail_send.py"})
_default_vault = None


def live_allowed():
    entry = str(getattr(sys, "argv", [""])[0] if getattr(sys, "argv", None) else "")
    return Path(entry).name.lower() in LIVE_ENTRY_POINTS


def default_vault():
    global _default_vault
    if _default_vault is None:
        _default_vault = WindowsVault() if live_allowed() else _OffVault()
    return _default_vault


# ---- the client file -------------------------------------------------------------------------------------------
def read_client(path=None):
    """(client_dict, None) for a valid Google "installed" (Desktop app) client, else (None, message)."""
    path = Path(path) if path is not None else CLIENT_FILE
    try:
        if not path.is_file():
            return None, MSG_NO_CLIENT_FILE
        if path.stat().st_size > 20000:
            return None, MSG_BAD_CLIENT_FILE
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None, MSG_BAD_CLIENT_FILE
    client = data.get("installed") if isinstance(data, dict) else None
    if not isinstance(client, dict):
        return None, MSG_BAD_CLIENT_FILE
    client_id, secret = client.get("client_id"), client.get("client_secret")
    if not (isinstance(client_id, str) and client_id.endswith(".apps.googleusercontent.com") and len(client_id) < 200):
        return None, MSG_BAD_CLIENT_FILE
    if not (isinstance(secret, str) and 0 < len(secret) < 200):
        return None, MSG_BAD_CLIENT_FILE
    if client.get("token_uri") != TOKEN_URI or client.get("auth_uri") not in ALLOWED_AUTH_URIS:
        return None, MSG_BAD_CLIENT_FILE  # a changed file must never send the sign-in to another server
    return {"client_id": client_id, "client_secret": secret, "token_uri": TOKEN_URI,
            "auth_uri": client["auth_uri"]}, None


# ---- status / setup / disconnect ---------------------------------------------------------------------------------
def _stored_token(vault):
    text = vault.get()
    if not isinstance(text, str) or not text or len(text) > MAX_REFRESH_TOKEN or any(c.isspace() for c in text):
        return None
    return text


def is_connected(vault=None):
    return _stored_token(vault or default_vault()) is not None


def _run_browser_flow(client):
    """Google's own installed-app flow: browser sign-in, loopback redirect on a free local port, PKCE."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    config = {"installed": {"client_id": client["client_id"], "client_secret": client["client_secret"],
                            "auth_uri": client["auth_uri"], "token_uri": client["token_uri"],
                            "redirect_uris": ["http://localhost"]}}
    flow = InstalledAppFlow.from_client_config(config, list(SCOPES))
    return flow.run_local_server(
        host="localhost", bind_addr="127.0.0.1", port=0, open_browser=True,
        authorization_prompt_message="", timeout_seconds=SETUP_TIMEOUT_SECONDS,
        success_message="SAMMI: Gmail is connected (send only). You can close this tab.")


def setup(vault=None, client_path=None, run_flow=None, out=None):
    """Connect Gmail. Returns (ok, message). Typed only (sammi_core refuses it by voice)."""
    if vault is None and not live_allowed():
        return False, MSG_LIVE_OFF  # a test never opens a browser or touches Windows' credentials
    vault = vault or default_vault()
    client, problem = read_client(client_path)
    if problem:
        return False, problem
    if run_flow is None:
        try:
            import google_auth_oauthlib.flow  # noqa: F401
        except ImportError:
            return False, MSG_NO_LIBRARY
        run_flow = _run_browser_flow
    if out is not None:
        out(MSG_SETUP_STARTED)
    try:
        creds = run_flow(client)
    except Exception:  # noqa: BLE001  closed tab, timeout, refused access: nothing is kept
        return False, MSG_SETUP_FAILED
    granted = set(getattr(creds, "granted_scopes", None) or getattr(creds, "scopes", None) or ())
    if granted != {SCOPE}:
        return False, MSG_WRONG_SCOPE
    token = getattr(creds, "refresh_token", None)
    if not isinstance(token, str) or not token or len(token) > MAX_REFRESH_TOKEN or any(c.isspace() for c in token):
        return False, MSG_SETUP_FAILED
    if not vault.set(token):
        return False, MSG_STORE_FAILED
    return True, MSG_CONNECTED


def status_message(vault=None):
    return MSG_STATUS_ON if is_connected(vault) else MSG_STATUS_OFF


def disconnect(vault=None, revoke=None):
    """Remove the stored sign-in (and ask Google to cancel it, best effort). Returns (changed, message)."""
    vault = vault or default_vault()
    token = _stored_token(vault)
    if token is None and vault.get() is None:
        return False, MSG_NOT_CONNECTED_ANYWAY
    if not vault.delete():
        return False, MSG_DISCONNECT_FAILED
    _forget_access()
    if token is not None:
        try:
            (revoke or _revoke)(token)
        except Exception:  # noqa: BLE001  the local sign-in is gone either way
            pass
    return True, MSG_DISCONNECTED


def _revoke(token):
    import requests

    requests.post(REVOKE_URL, data={"token": token}, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))


# ---- sending ----------------------------------------------------------------------------------------------------
def build_raw(to, subject, body):
    """The message as Gmail's base64url "raw" text. One plain-text part, UTF-8."""
    from email.message import EmailMessage
    from email.policy import SMTP

    message = EmailMessage(policy=SMTP)
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body or "", charset="utf-8")
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")


_access = {"token": None, "for": None}  # the short-lived access token, in memory only


def _forget_access():
    _access["token"], _access["for"] = None, None


def _fresh_access_token(client, refresh_token):
    """Exchange the refresh token for an access token at Google. Raises LookupError when the sign-in is invalid."""
    import requests

    response = requests.post(TOKEN_URI, data={
        "grant_type": "refresh_token", "refresh_token": refresh_token,
        "client_id": client["client_id"], "client_secret": client["client_secret"],
    }, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
    if response.status_code in (400, 401):
        raise LookupError("sign-in no longer valid")
    response.raise_for_status()
    token = response.json().get("access_token")
    if not isinstance(token, str) or not token:
        raise LookupError("no access token")
    return token


def _post_message(access_token, raw):
    import requests

    return requests.post(SEND_URL, json={"raw": raw}, headers={"Authorization": f"Bearer {access_token}"},
                         timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))


def send(to, subject, body, vault=None, client_path=None, refresh=None, post=None):
    """Send ONE email. Returns (outcome, message): outcome SENT, FAILED or UNKNOWN. Never retries a send that may have
    reached Google. Only sammi_core's permission-gated run() may call this."""
    vault = vault or default_vault()
    refresh_token = _stored_token(vault)
    if refresh_token is None:
        return FAILED, MSG_NOT_CONNECTED
    client, problem = read_client(client_path)
    if problem:
        return FAILED, problem
    refresh = refresh or _fresh_access_token
    post = post or _post_message
    try:
        import requests
        exceptions = requests.exceptions
    except ImportError:
        return FAILED, MSG_NO_LIBRARY
    try:
        raw = build_raw(to, subject, body)  # a line break in a header (header injection) is refused here
    except Exception:  # noqa: BLE001
        return FAILED, MSG_SEND_FAILED
    for attempt in (1, 2):
        token = _access["token"] if _access["for"] == refresh_token else None
        if token is None:
            try:
                token = refresh(client, refresh_token)
            except LookupError:
                _forget_access()
                return FAILED, MSG_LOGIN_EXPIRED
            except exceptions.RequestException:
                return FAILED, MSG_OFFLINE  # nothing was sent: this request only asks for a token
            except Exception:  # noqa: BLE001
                return FAILED, MSG_SEND_FAILED
            _access["token"], _access["for"] = token, refresh_token
        try:
            response = post(token, raw)
        except exceptions.ConnectTimeout:
            return FAILED, MSG_OFFLINE  # the connection never opened: the email cannot have arrived
        except Exception:  # noqa: BLE001  read timeout, dropped connection...: the request may have left, never retry
            return UNKNOWN, MSG_UNKNOWN
        status = getattr(response, "status_code", 0)
        if 200 <= status < 300:
            return SENT, MSG_SENT
        if status == 401 and attempt == 1:
            _forget_access()  # the access token expired: Google refused it, so nothing was sent; get a new one once
            continue
        if status == 401:
            return FAILED, MSG_LOGIN_EXPIRED
        return FAILED, MSG_SEND_FAILED
    return FAILED, MSG_SEND_FAILED


def _main(argv):
    """python gmail_send.py status | setup | disconnect   (the same as SAMMI's typed /gmail commands)."""
    command = argv[1].lower() if len(argv) > 1 else "status"
    if command == "setup":
        _ok, message = setup(out=print)
    elif command == "disconnect":
        _changed, message = disconnect()
    else:
        message = status_message()
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
