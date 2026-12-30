"""Local desktop setup. Return booleans only, never provider credentials."""
from contextlib import closing
import os
import re
import threading

import keyring

from . import core, credentials

AI = {"gemini": "GEMINI_API", "infercom": "INFERCOM_API_KEY"}
GOOGLE = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
_lock = threading.Lock()


def clean(value):
    if not isinstance(value, str) or not re.fullmatch(r"[!-~]{1,1024}", value.strip()):
        raise ValueError("invalid")
    return value.strip()


def status(owner):
    with closing(core.connect()) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gmail_accounts'").fetchone()
        linked = bool(exists and db.execute("SELECT 1 FROM gmail_accounts WHERE owner=?", (owner,)).fetchone())
    return {
        "keys": {p: bool(credentials.get_key(k)) for p, k in AI.items()},
        "external": [p for p, k in AI.items() if os.environ.get(k)],
        "google": all(credentials.get_key(k) for k in GOOGLE),
        "linked": linked,
    }


def setup(value):
    if not isinstance(value, dict) or type(value.get("owner")) is not int or value["owner"] < 1:
        raise ValueError("invalid")
    if os.getenv("JOB_STUDIO_ACCOUNT_WORKER") == "1" or os.getenv("JOB_STUDIO_DESKTOP") != "1":
        raise ValueError("local")
    with _lock:
        action = value.get("action")
        if action == "status":
            return status(value["owner"])
        vault = credentials.vault()
        if action == "ai":
            name = AI[value["provider"]]
            if os.environ.get(name):
                raise ValueError("external")
            if credentials.get_key(name) and value.get("replace") is not True:
                raise ValueError("exists")
            keyring.set_password(vault, name, clean(value["key"]))
        elif action == "google":
            client = clean(value["clientId"])
            secret = clean(value["secret"])
            if not re.fullmatch(r"[a-zA-Z0-9_-]+\.apps\.googleusercontent\.com", client):
                raise ValueError("invalid")
            # Tokens are tied to the original OAuth client. Never rotate it here.
            if any(os.environ.get(k) for k in GOOGLE):
                raise ValueError("external")
            previous = [credentials.get_key(k) for k in GOOGLE]
            if all(previous) or (previous[0] and previous[0] != client):
                raise ValueError("exists")
            changed = []
            try:
                for name, old, new in zip(GOOGLE, previous, (client, secret)):
                    if old != new:
                        keyring.set_password(vault, name, new)
                        changed.append((name, old))
            except Exception:
                for name, old in reversed(changed):
                    if old:
                        keyring.set_password(vault, name, old)
                    else:
                        keyring.delete_password(vault, name)
                raise
        else:
            raise ValueError("invalid")
        return {"ok": True}
