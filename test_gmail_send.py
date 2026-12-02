"""
test_gmail_send.py -- gmail_send.py (2026-11-26): Gmail OAuth sign-in (send only) and sending ONE email.
Run: python test_gmail_send.py                (offline; used by the regression chain)
     python test_gmail_send.py --live-vault   (also a Credential Manager round trip on a separate, unique test entry)
Safe: no network (Google's token and send calls are fakes), no browser, and the real "SAMMI/Gmail" credential is never
read or written.
"""

import base64
import email
import json
import sys
import tempfile
import uuid
from email import policy
from pathlib import Path

import requests

import gmail_send as g

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


class FakeVault:
    def __init__(self, value=None, can_write=True):
        self.value, self.can_write, self.writes = value, can_write, []

    def get(self):
        return self.value

    def set(self, text):
        self.writes.append(text)
        if not self.can_write:
            return False
        self.value = text
        return True

    def delete(self):
        self.value = None
        return True


GOOD_CLIENT = {"installed": {"client_id": "123-abc.apps.googleusercontent.com", "client_secret": "GOCSPX-test",
                             "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                             "token_uri": "https://oauth2.googleapis.com/token",
                             "redirect_uris": ["http://localhost"]}}
TMP = Path(tempfile.mkdtemp(prefix="sammi_gmail_test_"))


def client_file(data, name="client.json"):
    path = TMP / name
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


CLIENT = client_file(GOOD_CLIENT)

print("\n== A. tests can never use the real Gmail")
check("a test program is not the real SAMMI (live_allowed False)", g.live_allowed() is False)
check("...so the default vault is the OFF vault: nothing is read or written", isinstance(g.default_vault(), g._OffVault)
      and g.default_vault().get() is None and g.default_vault().set("x") is False)
check("...is_connected() is False and send() refuses without touching the network",
      g.is_connected() is False and g.send("a@b.co", "s", "b", client_path=CLIENT,
                                           refresh=lambda *a: 1 / 0, post=lambda *a: 1 / 0) == (g.FAILED, g.MSG_NOT_CONNECTED))
check("...setup() without a vault refuses (no browser is opened)",
      g.setup(client_path=CLIENT, run_flow=lambda c: 1 / 0) == (False, g.MSG_LIVE_OFF))
check("only the real programs are live entry points",
      g.LIVE_ENTRY_POINTS == {"main.py", "sammi_gui.py", "sammi_runtime.py", "gmail_send.py"})

print("\n== B. the client file is checked before use")
client, problem = g.read_client(CLIENT)
check("a Google 'Desktop app' client is accepted", problem is None and client["client_id"].endswith(".apps.googleusercontent.com"))
check("a missing file -> fixed message", g.read_client(TMP / "nope.json") == (None, g.MSG_NO_CLIENT_FILE))
for label, data in (
        ("broken JSON", "{not json"),
        ("a 'web' client (not Desktop)", {"web": GOOD_CLIENT["installed"]}),
        ("a token address that is not Google's (the login would go elsewhere)",
         {"installed": dict(GOOD_CLIENT["installed"], token_uri="https://evil.example/token")}),
        ("a sign-in address that is not Google's", {"installed": dict(GOOD_CLIENT["installed"], auth_uri="http://accounts.google.com.evil/auth")}),
        ("a client id that is not a Google one", {"installed": dict(GOOD_CLIENT["installed"], client_id="abc")}),
        ("no client secret", {"installed": dict(GOOD_CLIENT["installed"], client_secret="")}),
        ("a huge file", "x" * 30000)):
    check(f"refused: {label}", g.read_client(client_file(data, "bad.json")) == (None, g.MSG_BAD_CLIENT_FILE))
check("a byte-order mark (Notepad) is fine", g.read_client(client_file("﻿" + json.dumps(GOOD_CLIENT), "bom.json"))[1] is None)

print("\n== C. setup (browser sign-in replaced by a fake)")


class Creds:
    def __init__(self, scopes, refresh_token="1//refresh-token-abc"):
        self.granted_scopes, self.refresh_token = scopes, refresh_token


vault = FakeVault()
shown = []
ok, msg = g.setup(vault=vault, client_path=CLIENT, run_flow=lambda c: Creds([g.SCOPE]), out=shown.append)
check("send-only permission -> connected; only the refresh token is stored", ok and msg == g.MSG_CONNECTED
      and vault.value == "1//refresh-token-abc" and vault.writes == ["1//refresh-token-abc"], (ok, msg, vault.writes))
check("...Umer is told what to do in the browser first", shown == [g.MSG_SETUP_STARTED])
vault = FakeVault()
ok, msg = g.setup(vault=vault, client_path=CLIENT,
                  run_flow=lambda c: Creds([g.SCOPE, "https://www.googleapis.com/auth/gmail.readonly"]))
check("a sign-in that also grants READING mail is refused and NOT stored", not ok and msg == g.MSG_WRONG_SCOPE and vault.writes == [])
ok, msg = g.setup(vault=FakeVault(), client_path=CLIENT, run_flow=lambda c: (_ for _ in ()).throw(TimeoutError()))
check("closed tab / timeout / refused -> not connected", (ok, msg) == (False, g.MSG_SETUP_FAILED))
ok, msg = g.setup(vault=FakeVault(), client_path=CLIENT, run_flow=lambda c: Creds([g.SCOPE], refresh_token=None))
check("no refresh token -> not connected", (ok, msg) == (False, g.MSG_SETUP_FAILED))
ok, msg = g.setup(vault=FakeVault(can_write=False), client_path=CLIENT, run_flow=lambda c: Creds([g.SCOPE]))
check("Credential Manager write fails -> not connected", (ok, msg) == (False, g.MSG_STORE_FAILED))
ok, msg = g.setup(vault=FakeVault(), client_path=TMP / "nope.json", run_flow=lambda c: 1 / 0)
check("no client file -> fixed message, the flow never starts", (ok, msg) == (False, g.MSG_NO_CLIENT_FILE))
seen_client = []
g.setup(vault=FakeVault(), client_path=CLIENT, run_flow=lambda c: seen_client.append(c) or Creds([g.SCOPE]))
check("...the flow receives Google's own token address only", seen_client and seen_client[0]["token_uri"] == g.TOKEN_URI)

print("\n== D. status and disconnect")
check("status: connected / not connected", g.status_message(FakeVault("tok")) == g.MSG_STATUS_ON
      and g.status_message(FakeVault()) == g.MSG_STATUS_OFF)
check("a stored value with spaces or too long is treated as not connected",
      not g.is_connected(FakeVault("a b")) and not g.is_connected(FakeVault("x" * 3000)))
revoked = []
v = FakeVault("tok-1")
check("disconnect removes the sign-in and asks Google to cancel it", g.disconnect(v, revoke=revoked.append)
      == (True, g.MSG_DISCONNECTED) and v.value is None and revoked == ["tok-1"])
check("disconnect when nothing is stored -> says so", g.disconnect(FakeVault(), revoke=revoked.append)
      == (False, g.MSG_NOT_CONNECTED_ANYWAY) and revoked == ["tok-1"])
check("a failed revoke (offline) still disconnects locally",
      g.disconnect(FakeVault("t"), revoke=lambda t: (_ for _ in ()).throw(OSError()))[0] is True)

print("\n== E. sending (Google replaced by fakes)")


class Resp:
    def __init__(self, status):
        self.status_code = status


def sender(*statuses, refresh_tokens=("access-1", "access-2"), refresh_error=None):
    log = {"refresh": 0, "post": [], "tokens": []}
    tokens = list(refresh_tokens)

    def refresh(client, rt):
        log["refresh"] += 1
        if refresh_error is not None:
            raise refresh_error
        return tokens.pop(0)

    seq = list(statuses)

    def post(token, raw):
        log["post"].append(raw)
        log["tokens"].append(token)
        item = seq.pop(0)
        if isinstance(item, BaseException):
            raise item
        return Resp(item)
    return refresh, post, log


def send(*statuses, **kw):
    g._forget_access()
    refresh, post, log = sender(*statuses, **{k: v for k, v in kw.items() if k in ("refresh_tokens", "refresh_error")})
    result = g.send("ali@example.com", "Leave request", "Ünïcode body, 3 days.", vault=kw.get("vault", FakeVault("rt-1")),
                    client_path=CLIENT, refresh=refresh, post=post)
    return result, log


result, log = send(200)
check("200 -> SENT, ONE request", result == (g.SENT, g.MSG_SENT) and len(log["post"]) == 1, (result, log))
parsed = email.message_from_bytes(base64.urlsafe_b64decode(log["post"][0]), policy=policy.default)
check("...the message has exactly the address, subject and body (UTF-8)",
      parsed["To"] == "ali@example.com" and parsed["Subject"] == "Leave request"
      and parsed.get_content().strip() == "Ünïcode body, 3 days." and parsed["Bcc"] is None and parsed["Cc"] is None)
result, log = send(401, 200)
check("an expired access token (401) -> a new token, ONE retry, SENT", result[0] == g.SENT and log["refresh"] == 2
      and log["tokens"] == ["access-1", "access-2"])
result, log = send(401, 401)
check("401 twice -> sign-in expired, nothing more is tried", result == (g.FAILED, g.MSG_LOGIN_EXPIRED) and len(log["post"]) == 2)
result, log = send(500)
check("Gmail refuses (500) -> FAILED, never retried", result == (g.FAILED, g.MSG_SEND_FAILED) and len(log["post"]) == 1)
result, log = send(403)
check("403 -> FAILED, never retried", result == (g.FAILED, g.MSG_SEND_FAILED) and len(log["post"]) == 1)
result, log = send(requests.exceptions.ConnectTimeout())
check("the connection never opened -> FAILED (offline): it cannot have arrived", result == (g.FAILED, g.MSG_OFFLINE))
result, log = send(requests.exceptions.ReadTimeout())
check("no answer after sending -> UNKNOWN, never retried", result == (g.UNKNOWN, g.MSG_UNKNOWN) and len(log["post"]) == 1)
result, log = send(requests.exceptions.ConnectionError("reset"))
check("a dropped connection -> UNKNOWN (it may have arrived), never retried", result[0] == g.UNKNOWN and len(log["post"]) == 1)
result, log = send(200, refresh_error=LookupError())
check("Google says the sign-in is no longer valid -> 'connect again', nothing sent",
      result == (g.FAILED, g.MSG_LOGIN_EXPIRED) and log["post"] == [])
result, log = send(200, refresh_error=requests.exceptions.ConnectionError())
check("offline while getting a token -> FAILED (offline), nothing sent", result == (g.FAILED, g.MSG_OFFLINE) and log["post"] == [])
result, log = send(200, vault=FakeVault())
check("not connected -> refused before any network call", result == (g.FAILED, g.MSG_NOT_CONNECTED) and log["refresh"] == 0)
g._forget_access()
refresh, post, log = sender(200, 200)
v = FakeVault("rt-1")
g.send("a@b.co", "s", "b", vault=v, client_path=CLIENT, refresh=refresh, post=post)
g.send("a@b.co", "s", "b", vault=v, client_path=CLIENT, refresh=refresh, post=post)
check("the access token is reused in memory (one token request for two emails)", log["refresh"] == 1 and len(log["post"]) == 2)
g._forget_access()
refresh, post, log = sender(200)
check("a header line break (header injection) is refused, nothing sent",
      g.send("a@b.co", "Hi\r\nBcc: x@evil.example", "b", vault=FakeVault("rt"), client_path=CLIENT, refresh=refresh,
             post=post) == (g.FAILED, g.MSG_SEND_FAILED) and log["post"] == [])
messages = [v for k, v in vars(g).items() if k.startswith("MSG_")]
check("no fixed message contains an address, subject or body placeholder",
      all("{" not in m and "@" not in m for m in messages), [m for m in messages if "{" in m or "@" in m])

print("\n== F. the module itself")
src = Path(g.__file__).read_text(encoding="utf-8")
check("exactly ONE permission: send only (no read, modify, full-mail or contacts scope)",
      g.SCOPES == ("https://www.googleapis.com/auth/gmail.send",)
      and not any(s in src for s in ("gmail.readonly", "gmail.modify", "mail.google.com/", "gmail.compose", "contacts")))
check("network addresses are Google's own, all HTTPS",
      g.SEND_URL.startswith("https://gmail.googleapis.com/") and g.TOKEN_URI.startswith("https://oauth2.googleapis.com/")
      and g.REVOKE_URL.startswith("https://oauth2.googleapis.com/"))
check("no password / SMTP code, nothing written to files", not any(s in src for s in ("smtplib", "write_text(", "open(")))
check("the Google libraries are imported only when needed (startup stays light)",
      all(line.startswith((" ", "\t")) for line in src.splitlines()
          if "import requests" in line or ("google_auth_oauthlib" in line and "import" in line)))

print("\n== G. Windows Credential Manager round trip (separate test entry, deleted again)")
# Opt-in like the other live checks: the regression runner blocks Windows API calls from tests on purpose.
if "--live-vault" not in sys.argv:
    print("  Credential Manager round trip not run (safe default). Use --live-vault to run it.")
elif sys.platform == "win32":
    test_vault = g.WindowsVault(target=f"SAMMI-TEST/{uuid.uuid4().hex}")
    try:
        check("write -> read back the same text", test_vault.set("1//test-token") and test_vault.get() == "1//test-token")
        check("delete -> gone; deleting again is still fine", test_vault.delete() and test_vault.get() is None and test_vault.delete())
    finally:
        test_vault.delete()
    check("the real entry name is SAMMI/Gmail and the test never used it", g.CRED_TARGET == "SAMMI/Gmail"
          and test_vault.target != g.CRED_TARGET)
else:
    check("(not Windows: round trip skipped)", True)

print(f"\n{passed} passed, {failed} failed")
print(f"All {passed} Gmail sending tests passed." if failed == 0 else "SOME TESTS FAILED")
sys.exit(1 if failed else 0)
