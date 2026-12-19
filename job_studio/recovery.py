"""Loopback browser login and one-shot transfer to an already authorized tab."""
import hmac
import json
import re
import secrets
import threading
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def signing_key(folder, write_config):
    # The server lock covers first creation. Never silently replace a broken key.
    path = folder / "recovery-key.json"
    try:
        private = bytes.fromhex(json.loads(path.read_text("utf-8"))["private"])
    except FileNotFoundError:
        private = secrets.token_bytes(32)
        write_config(path, {"private": private.hex()}, private=True)
    return Ed25519PrivateKey.from_private_bytes(private)


def launch_url(url, token):
    # Domain separate from the health endpoint's 64-hex challenge.
    stamp = f"{int(time.time())}.{secrets.token_hex(16)}"
    signature = hmac.digest(token.encode(), f"launch:{url}:{stamp}".encode(), "sha256")
    return f"{url}/launch#{stamp}.{signature.hex()}"


def bind(factory, handler, folder):
    try:
        port = json.loads((folder / "last-port.json").read_text("utf-8"))["port"]
        if type(port) is int and 1024 <= port <= 65535:
            return factory(("127.0.0.1", port), handler)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return factory(("127.0.0.1", 0), handler)


class Recovery:
    def __init__(self, port):
        self.origin = f"http://127.0.0.1:{port}"
        self.port = port
        self.lock = threading.Lock()
        self.signer = Ed25519PrivateKey.generate()
        self.sessions = set()
        self.used = {}
        self.pending = {}

    def authorized(self, value, token):
        if not value or not value.isascii():
            return False
        with self.lock:
            return secrets.compare_digest(value, token) or value in self.sessions

    def login(self, ticket, token):
        if not isinstance(ticket, str) or not re.fullmatch(r"[0-9]{10}\.[a-f0-9]{32}\.[a-f0-9]{64}", ticket):
            return
        stamp, signature = ticket.rsplit(".", 1)
        issued = int(stamp.split(".")[0])
        expected = hmac.digest(token.encode(), f"launch:{self.origin}:{stamp}".encode(), "sha256")
        if not secrets.compare_digest(signature, expected.hex()):
            return
        with self.lock:
            now = time.time()
            self.used = {k: v for k, v in self.used.items() if v > now}
            if not issued <= now < issued + 60 or stamp in self.used:
                return
            self.used[stamp] = issued + 60
            session = secrets.token_urlsafe(32)
            self.sessions.add(session)
            return {"session": session}

    def transfer(self, action, body, session, origin):
        with self.lock:
            now = time.monotonic()
            self.pending = {k: v for k, v in self.pending.items() if v[0] > now}
            if action == "issue":
                if len(self.pending) >= 16:
                    raise ValueError("Too many pending transfers")
                key = secrets.token_bytes(32)
                ident = secrets.token_hex(16)
                self.pending[ident] = (now + 120, session, key, None)
                message = f"C1.{self.port}.{ident}.{key.hex()}"
                signature = self.signer.sign(message.encode()).hex()
                return {"id": ident, "code": f"{message}.{signature}", "ttl": 120}
            ident = body.get("id")
            if not isinstance(ident, str) or ident not in self.pending:
                return
            deadline, owner, key, state = self.pending[ident]
            if action == "take" and session == owner:
                if state is None:
                    return {"status": "waiting"}
                del self.pending[ident]
                return {"status": "ready", "state": state}
            if action != "deposit" or state is not None:
                return
            try:
                raw = bytes.fromhex(body["box"])
                aad = f"C1.{self.port}.{ident}.{origin}".encode()
                plain = AESGCM(key).decrypt(raw[:12], raw[12:], aad)
                data = json.loads(plain.decode("utf-8"))
                if (not isinstance(data, dict) or set(data) != {"owner", "tab", "filters", "drafts"}
                        or type(data["owner"]) is not int or data["owner"] < 1
                        or not isinstance(data["tab"], str)
                        or not all(isinstance(data[k], dict) for k in ("filters", "drafts"))):
                    return
                json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
            except (InvalidTag, ValueError, TypeError, KeyError, RecursionError):
                return
            self.pending[ident] = (deadline, owner, None, data)
            return {"accepted": True}
