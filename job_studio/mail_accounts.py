"""Desktop OAuth. Refresh tokens live in the OS vault, never in SQLite."""
import base64
import hashlib
import os
import secrets
import threading
import time
from urllib.parse import urlencode

import httpx
import keyring

from . import core

SEND = "https://www.googleapis.com/auth/gmail.send"
METADATA = "https://www.googleapis.com/auth/gmail.metadata"
TOKEN = "https://oauth2.googleapis.com/token"
LOCK = threading.RLock()
pending = {}
SCHEMA = """CREATE TABLE IF NOT EXISTS gmail_accounts(
    owner INTEGER PRIMARY KEY, address TEXT UNIQUE COLLATE NOCASE, subject TEXT UNIQUE, vault TEXT UNIQUE)"""


def client():
    from .credentials import get_key
    def credential(name):
        if os.environ.get("JOB_STUDIO_DESKTOP") == "1":
            return get_key(name) or ""
        return os.getenv(name, "")
    values = {k: credential("GOOGLE_" + k.upper()).strip() for k in ("client_id", "client_secret")}
    if not all(values.values()):
        if os.environ.get("JOB_STUDIO_DESKTOP") == "1":
            raise ValueError("Настрой Google OAuth через runtime.exe --credentials")
        raise ValueError("Настрой GOOGLE_CLIENT_ID и GOOGLE_CLIENT_SECRET в .env")
    return values


def begin(owner, port, metadata=False, upgrade=None):
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    redirect = f"http://127.0.0.1:{port}/oauth/google"
    query = dict(client_id=client()["client_id"], response_type="code", state=state,
                 redirect_uri=redirect, scope="openid email " + SEND + (" " + METADATA if metadata else ""), access_type="offline",
                 prompt="consent select_account", code_challenge_method="S256", code_challenge=challenge)
    if upgrade:
        query["login_hint"] = upgrade["address"]
    with LOCK:
        for old, entry in list(pending.items()):
            if entry[0] == owner or entry[3] < time.monotonic():
                del pending[old]
        pending[state] = owner, verifier, redirect, time.monotonic() + 600, metadata, upgrade["vault"] if upgrade else None
    return {"url": "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(query)}


def identity(token):
    response = httpx.get("https://openidconnect.googleapis.com/v1/userinfo",
                         headers={"Authorization": "Bearer " + token}, timeout=10)
    data = response.raise_for_status().json()
    if data.get("email_verified") is not True or not data.get("sub") or not data.get("email"):
        raise ValueError("Unverified Google account")
    return data["sub"], data["email"].lower()


def exchange(**fields):
    response = httpx.post(TOKEN, data={**client(), **fields}, timeout=12)
    if response.status_code != 200:
        raise ValueError("Не удалось получить доступ к Gmail. Подключи аккаунт заново.")
    return response.json()


def finish(params):
    with LOCK:
        request = pending.pop(params.get("state", [""])[0], None)
        if not request or time.monotonic() >= request[3] or not params.get("code"):
            raise ValueError("Invalid OAuth callback")
        owner, verifier, redirect, _, metadata, upgrade = request
        data = exchange(grant_type="authorization_code", code=params["code"][0],
                        code_verifier=verifier, redirect_uri=redirect)
        if not data.get("refresh_token") or SEND not in data.get("scope", "").split():
            raise ValueError("Incomplete consent")
        if metadata and METADATA not in data.get("scope", "").split():
            raise ValueError("Missing metadata consent")
        sub, address = identity(data["access_token"])
        vault = secrets.token_hex(24)
        with core.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if upgrade:
                linked = db.execute("""SELECT 1 FROM gmail_accounts
                    WHERE owner=? AND vault=? AND subject=? AND address=?""",
                    (owner, upgrade, sub, address)).fetchone()
                if not metadata or not linked:
                    raise ValueError("Google account mismatch")
                # Keep the working credential until the callback has verified both scopes and identity.
                db.execute("INSERT OR IGNORE INTO gmail_metadata_access VALUES(?)", (upgrade,))
                keyring.set_password("JobStudio.Gmail", upgrade, data["refresh_token"])
                return
            if db.execute("SELECT 1 FROM gmail_accounts WHERE owner=? OR subject=? OR address=?",
                          (owner, sub, address)).fetchone():
                raise ValueError("Already linked")
            db.execute("INSERT INTO gmail_accounts VALUES(?,?,?,?)", (owner, address, sub, vault))
            if metadata:
                db.execute("INSERT INTO gmail_metadata_access VALUES(?)", (vault,))
            keyring.set_password("JobStudio.Gmail", vault, data["refresh_token"])


def access(account):
    secret = keyring.get_password("JobStudio.Gmail", account["vault"])
    if not secret:
        raise ValueError("Reconnect Gmail")
    data = exchange(grant_type="refresh_token", refresh_token=secret)
    token = data["access_token"]
    if identity(token) != (account["subject"], account["address"]):
        raise ValueError("Google account mismatch")
    return token


def disconnect(owner, revoke):
    with LOCK:
        for state, entry in list(pending.items()):
            if entry[0] == owner:
                del pending[state]
        with core.connect() as db:
            row = db.execute("SELECT vault FROM gmail_accounts WHERE owner=?", (owner,)).fetchone()
            if not row:
                return
            vault = row["vault"]
            secret = keyring.get_password("JobStudio.Gmail", vault)
            if revoke:
                if not secret or httpx.post("https://oauth2.googleapis.com/revoke",
                                            data={"token": secret}, timeout=10).status_code != 200:
                    raise ValueError("Отзыв не подтверждён. Проверь доступ в аккаунте Google.")
            if secret:
                keyring.delete_password("JobStudio.Gmail", vault)
            db.execute("DELETE FROM gmail_metadata_access WHERE vault=?", (vault,))
            db.execute("DELETE FROM gmail_accounts WHERE owner=?", (owner,))
