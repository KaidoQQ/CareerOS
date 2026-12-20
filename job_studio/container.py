"""Entrypoint for the account-only Docker image."""
import json
import os
from pathlib import Path
import signal
import sqlite3
import sys
from http.client import HTTPConnection

from filelock import FileLock, Timeout
from . import accounts, account_server, space_backup

ROOT = Path("/data/accounts")
BACKUPS = Path("/backups")


def main():
    os.umask(0o077)
    port = int(os.environ.get("CAREEROS_PORT", "8080"))
    if not 1024 <= port <= 65535:
        raise SystemExit("Use a port between 1024 and 65535")
    command, *args = sys.argv[1:] or ["serve"]
    if command == "health":
        conn = HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            conn.request("GET", "/healthz")
            response = conn.getresponse()
            if response.status != 200 or json.loads(response.read()) != {"ok": True}:
                raise SystemExit(1)
        finally:
            conn.close()
    elif command == "serve" and not args:
        if not Path("/.dockerenv").exists():
            raise SystemExit("Use the desktop accounts command outside Docker")
        def stop(*_):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, stop)
        with FileLock(ROOT.parent / ".maintenance.lock", timeout=0):
            registry = accounts.Accounts(ROOT)
        account_server.serve(registry, port, container=True)
    elif command == "accounts" and args and args[0] in {"add","password","revoke","enable","disable"}:
        with FileLock(ROOT.parent / ".maintenance.lock", timeout=0):
            accounts.main(["--root", str(ROOT), *args])
    elif command == "list" and not args:
        for folder in sorted(BACKUPS.iterdir()):
            if (folder / "manifest.json").is_file() or (folder / "snapshot.enc").is_file():
                print(folder.name)
    elif command == "backup" and not args:
        print(space_backup.create(ROOT, BACKUPS))
    elif command == "verify" and len(args) == 1:
        space_backup.verify(BACKUPS, args[0], scratch=ROOT.parent)
        print("Snapshot OK")
    elif command == "restore" and len(args) == 1:
        space_backup.restore(ROOT, BACKUPS, args[0])
        print("Restored into empty volume")
    else:
        raise SystemExit("Use serve, health, accounts COMMAND, list, backup, verify ID or restore ID")


if __name__ == "__main__":
    try:
        main()
    except (Timeout, ValueError, OSError, sqlite3.Error) as exc:
        raise SystemExit(f"Operation refused: {exc}") from None
