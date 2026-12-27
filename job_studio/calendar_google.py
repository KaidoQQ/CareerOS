"""Independent desktop OAuth and Calendar API. No background sync."""
import base64
import hashlib
import secrets
import threading
import time
from urllib.parse import urlencode

import httpx
import keyring

from . import core, mail_accounts

VAULT = "CareerOS.Calendar"
SCOPES = {"https://www.googleapis.com/auth/calendar." + s for s in ("freebusy", "app.created")}
LOCK = threading.RLock()
pending = {}
BASE = "https://www.googleapis.com/calendar/v3"


class Rejected(ValueError):
    """A definitive validation or permission failure, not a lost receipt."""


def begin(owner, port):
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    redirect = f"http://127.0.0.1:{port}/oauth/calendar"
    options = dict(client_id=mail_accounts.client()["client_id"], response_type="code", state=state,
                   redirect_uri=redirect, scope="openid email " + " ".join(sorted(SCOPES)),
                   access_type="offline", prompt="consent select_account",
                   code_challenge_method="S256", code_challenge=challenge)
    clear(owner)
    pending[state] = owner, verifier, redirect, time.monotonic() + 600
    return {"url": "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(options)}


def clear(owner):
    for state, entry in list(pending.items()):
        if entry[0] == owner or entry[3] <= time.monotonic():
            del pending[state]


def finish(params):
    with LOCK:
        entry = pending.pop(params.get("state", [""])[0], None)
        if not entry or entry[3] <= time.monotonic() or not params.get("code"):
            raise ValueError("Invalid Calendar callback")
        owner, verifier, redirect, _ = entry
        data = mail_accounts.exchange(grant_type="authorization_code", code=params["code"][0],
                                      redirect_uri=redirect, code_verifier=verifier)
        if not data.get("refresh_token") or not SCOPES.issubset(data.get("scope", "").split()):
            raise ValueError("Incomplete consent")
        sub, address = mail_accounts.identity(data["access_token"])
        vault = secrets.token_hex(24)
        with core.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT INTO calendar_accounts(owner,subject,address,vault) VALUES(?,?,?,?)""",
                       (owner, sub, address, vault))
            keyring.set_password(VAULT, vault, data["refresh_token"])


def disconnect(db, owner, row, revoke):
    clear(owner)
    if not row:
        return
    secret = keyring.get_password(VAULT, row["vault"])
    if revoke:
        if not secret or httpx.post("https://oauth2.googleapis.com/revoke",
                                    data={"token": secret}, timeout=10).status_code != 200:
            raise ValueError("Revocation not confirmed")
    if secret:
        keyring.delete_password(VAULT, row["vault"])
    db.execute("DELETE FROM calendar_accounts WHERE owner=?", (owner,))


def access(row):
    secret = keyring.get_password(VAULT, row["vault"])
    if not secret:
        raise ValueError("Reconnect Calendar")
    try:
        token = mail_accounts.exchange(grant_type="refresh_token", refresh_token=secret)["access_token"]
        if mail_accounts.identity(token) != (row["subject"], row["address"]):
            raise ValueError("Identity changed")
    except (httpx.HTTPError, ValueError, KeyError):
        raise ValueError("Reconnect Calendar") from None
    return token


def api(token, method, path, body=None):
    response = httpx.request(method, BASE + path, headers={"Authorization": "Bearer " + token},
                             json=body, timeout=12, follow_redirects=False)
    if method == "GET" and response.status_code == 410:
        return {"status": "cancelled"}
    if response.status_code in (400, 401, 403):
        raise Rejected("Calendar request rejected")
    if response.status_code not in (200, 201, 204):
        raise ValueError("Calendar request failed")
    return {} if response.status_code == 204 else response.json()
