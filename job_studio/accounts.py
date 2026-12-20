"""Local account registry. Only the operator CLI can grant workspace access."""
from contextlib import closing
from dataclasses import dataclass
import argparse
import getpass
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time

LIFETIME = 8 * 3600
ROLES = ("editor", "viewer")


@dataclass(frozen=True)
class Principal:
    name: str
    space: str
    role: str
    version: int


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1,
                          maxmem=256 * 1024**2, dklen=32)


class Accounts:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.root / "accounts.sqlite3"
        self.lock = threading.Lock()
        self.sessions = {}
        self.failures = {}
        self.verifiers = threading.BoundedSemaphore(2)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS accounts(
                name TEXT PRIMARY KEY, salt BLOB NOT NULL, digest BLOB NOT NULL,
                space TEXT NOT NULL, role TEXT NOT NULL, version INTEGER DEFAULT 1,
                enabled INTEGER NOT NULL DEFAULT 1)""")

    def check(self):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.execute("SELECT version FROM accounts LIMIT 1").fetchone()

    def change(self, command, name, password=None, *, share=None, role="editor"):
        if not re.fullmatch("[a-z0-9][a-z0-9_-]{1,39}", name) or role not in ROLES:
            raise ValueError("Invalid account or role")
        if command in ("add", "password"):
            if not password or not 12 <= len(password) <= 256:
                raise ValueError("Use 12 to 256 characters")
            salt = secrets.token_bytes(16)
            digest = derive(password, salt)
        with closing(sqlite3.connect(self.path)) as db, db:
            if command == "add":
                space = secrets.token_hex(16)
                if share:
                    row = db.execute("SELECT space FROM accounts WHERE name=? AND enabled=1", (share,)).fetchone()
                    if not row:
                        raise ValueError("Unknown workspace member")
                    space = row[0]
                db.execute("INSERT INTO accounts(name,salt,digest,space,role) VALUES(?,?,?,?,?)",
                           (name, salt, digest, space, role))
                return
            if command == "password":
                update, args = "salt=?, digest=?", (salt, digest)
            elif command in ("disable", "enable"):
                update, args = "enabled=?", (int(command == "enable"),)
            elif command == "revoke":
                update, args = "enabled=enabled", ()
            else:
                raise ValueError("Unknown command")
            if not db.execute(f"UPDATE accounts SET {update},version=version+1 WHERE name=?",
                              (*args, name)).rowcount:
                raise ValueError("Unknown account")

    def login(self, name, password):
        if not isinstance(name, str) or not isinstance(password, str) or len(name)>40 or len(password)>256:
            return None
        name = name.lower()
        now = time.monotonic()
        with self.lock:
            self.failures = {k:v for k,v in self.failures.items() if v[1] > now}
            count, until = self.failures.get(name, (0, now + 60))
            if count >= 5 or sum(v[0] for v in self.failures.values()) >= 40:
                raise BlockingIOError
            if not self.verifiers.acquire(False):
                raise BlockingIOError
            self.failures[name] = count + 1, until
        try:
            with closing(sqlite3.connect(self.path)) as db:
                row = db.execute("SELECT salt,digest,space,role,version,enabled FROM accounts WHERE name=?",
                                 (name,)).fetchone()
            expected = row[1] if row else bytes(32)
            actual = derive(password, row[0] if row else bytes(16))
            if not hmac.compare_digest(actual, expected) or not row or not row[5]:
                return None
            principal = Principal(name, *row[2:5])
            token = secrets.token_urlsafe(32)
            with self.lock:
                self.failures.pop(name, None)
                self.sessions = {k:v for k,v in self.sessions.items() if v[1] > now}
                self.sessions[token] = principal, now + LIFETIME
            return token
        finally:
            self.verifiers.release()

    def resolve(self, token):
        with self.lock:
            entry = self.sessions.get(token)
        if not entry:
            return None
        principal, deadline = entry
        if time.monotonic() < deadline:
            with closing(sqlite3.connect(self.path)) as db:
                row = db.execute("SELECT version FROM accounts WHERE name=? AND enabled=1",
                                 (principal.name,)).fetchone()
            if row == (principal.version,):
                return principal
        self.logout(token)

    def logout(self, token):
        with self.lock:
            self.sessions.pop(token, None)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home()/".careeros-accounts")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=0)
    for command in ("add", "password", "disable", "enable", "revoke"):
        sub = commands.add_parser(command)
        sub.add_argument("name")
        if command == "add":
            sub.add_argument("--share", metavar="EXISTING_MEMBER")
            sub.add_argument("--role", choices=ROLES, default="editor")
    args = parser.parse_args(argv)
    if os.name == "posix":
        os.umask(0o077)
    accounts = Accounts(args.root)
    if args.command == "serve":
        from .account_server import serve
        return serve(accounts, args.port)
    password = None
    if args.command in ("add", "password"):
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            parser.error("Passwords differ")
    try:
        accounts.change(args.command, args.name, password, share=getattr(args,"share",None),
                        role=getattr(args,"role","editor"))
    except (ValueError, sqlite3.IntegrityError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
