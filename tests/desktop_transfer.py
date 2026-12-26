"""Transfer a synthetic snapshot between disposable CI hosts."""
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from job_studio import backup, desktop_workspace, upgrade


def fixture_key(path):
    # Public test vector, never used with a user workspace.
    with path.open("x", encoding="ascii") as out:
        out.write(bytes(range(32)).hex())
    path.chmod(0o600)


def create(root):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        key = base / "fixture.key"
        fixture_key(key)
        data = base / "source"
        with patch.dict(os.environ, CAREEROS_BACKUP_KEY_FILE=str(key)):
            desktop_workspace.provision(data)
            with closing(sqlite3.connect(data / backup.DB)) as db, db:
                db.execute("INSERT INTO gmail_accounts VALUES(1,'test@example.org','fixture','fake')")
                db.execute("INSERT INTO gmail_metadata_access VALUES('fake')")
                db.executemany("INSERT INTO mail_queue(owner,company,state) VALUES(1,?,?)",
                               [(1, "sent"), (2, "queued"), (3, "unknown")])
            snapshot = backup.snapshot(data)
            with closing(sqlite3.connect(data / backup.DB)) as db, db:
                db.execute("INSERT INTO mail_queue(owner,company,state) VALUES(1,4,'review')")
            failure = time.time()
            root.mkdir()
            (root / "encrypted").mkdir()
            shutil.copyfile(snapshot / backup.PAYLOAD, root / "encrypted" / backup.PAYLOAD)
            (root / "failure.json").write_text(json.dumps(failure), "ascii")


def restore(root, runtime=None):
    folder = root / "encrypted"
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        key = base / "recovery.key"
        fixture_key(key)
        data = base / "CareerOS/workspace"
        destination = base / "destination.key"
        started = time.monotonic()
        if runtime:
            env = dict(os.environ, LOCALAPPDATA=str(base), CAREEROS_BACKUP_KEY_FILE=str(destination))
            result = subprocess.run([runtime, "--recover", folder, key], env=env, stdout=subprocess.PIPE,
                                    check=True, timeout=90)
            metrics = json.loads(result.stdout)
        else:
            with patch.dict(os.environ, CAREEROS_BACKUP_KEY_FILE=str(destination)):
                metrics = upgrade.recover_portable(data, folder, key)
        assert destination.read_bytes() != key.read_bytes()
        assert (data / backup.HOLD).is_file()
        with closing(sqlite3.connect(data / backup.DB)) as db:
            for table in ("gmail_accounts", "gmail_metadata_access"):
                assert not db.execute(f"SELECT 1 FROM {table}").fetchone()
            assert db.execute("SELECT company,state FROM mail_queue ORDER BY company").fetchall() == [
                (1, "sent"), (2, "review"), (3, "unknown")]
        elapsed = time.monotonic() - started
        failure = json.loads((root / "failure.json").read_text("ascii"))
        print(f"Restore and checks {elapsed:.3f}s, snapshot age at failure "
              f"{failure - metrics['snapshot_created']:.3f}s, 1 post-snapshot row excluded")


if __name__ == "__main__":
    mode, location, *args = sys.argv[1:]
    root = Path(location).resolve()
    if mode == "create":
        create(root)
    elif mode == "restore":
        restore(root, *args)
    else:
        raise ValueError(mode)
