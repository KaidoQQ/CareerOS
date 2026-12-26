"""Offline Windows upgrade checkpoints for already initialized workspaces."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time
from uuid import uuid4

from filelock import FileLock

from . import backup, core, desktop_workspace, update_package


@contextmanager
def inactive(data):
    if not (data / "desktop.json").is_file():
        raise ValueError("Not a desktop workspace")
    with FileLock(data / "server.lock", timeout=0):
        with closing(sqlite3.connect((data / backup.DB).as_uri()+"?mode=ro", uri=True)) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table, field, states in (
                ("mail_queue", "state", ("sending",)),
                ("applications", "state", ("submitting", "awaiting_confirmation")),
            ):
                if table in tables:
                    params = ",".join("?" for _ in states)
                    if db.execute(f"SELECT 1 FROM {table} WHERE {field} IN ({params}) LIMIT 1", states).fetchone():
                        raise ValueError("Review interrupted sends before upgrading")
        yield


def prepare(data, current, target):
    if update_package.version(target) < update_package.version(current):
        raise ValueError("Downgrade requires an explicit recovery")
    if not data.exists():
        return
    with FileLock(data.parent / "provision.lock", timeout=0), inactive(data):
        desktop_workspace.check_version(data / backup.DB)
        size = sum(p.stat().st_size for p in data.glob("jobs.sqlite3*"))
        if shutil.disk_usage(data).free < size * 6 + 128 * 1024**2:
            raise OSError("Insufficient space for checkpoint")
        before = backup.inspect(data / backup.DB)
        folder = backup.snapshot(data, "migration")
        if backup.verify(folder)["database"] != before:
            raise ValueError("Checkpoint verification failed")
        core.write_config(data / "upgrade.json", dict(snapshot=folder.name, previous=current, target=target))


def recover_portable(data, folder, key_file):
    """Restore a trusted encrypted snapshot without replacing the destination vault."""
    started = time.monotonic()
    if data.exists() or data.is_symlink():
        raise FileExistsError("Recovery requires a new workspace")
    if (key_file.is_symlink() or not key_file.is_file() or key_file.stat().st_size > 128
            or key_file.resolve().is_relative_to(folder.resolve())
            or (os.name != "nt" and key_file.stat().st_mode & 0o077)):
        raise ValueError("Use a separate protected recovery key")
    raw = key_file.read_text("ascii").strip()
    if len(raw) != 64 or any(c not in "0123456789abcdefABCDEF" for c in raw):
        raise ValueError("Invalid recovery key")
    data.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=data.parent) as tmp:
        source = Path(tmp) / "transfer"
        created = backup.restore(folder, source, recovery_key=bytes.fromhex(raw))
        missing = desktop_workspace.provision(data, source)
    return dict(snapshot_created=created, restore_seconds=round(time.monotonic()-started, 3),
                missing_cv=missing, hold=True)


def rollback(data, *, signed_package=None, publisher_check=None):
    """Keep the entire newer workspace aside and put the verified copy on hold."""
    with FileLock(data.parent / "provision.lock", timeout=0), tempfile.TemporaryDirectory(dir=data.parent) as tmp:
        with inactive(data):
            checkpoint = json.loads((data / "upgrade.json").read_text("utf8"))
            if signed_package is not None:
                update_package.verify_rollback(*signed_package, checkpoint, publisher_check=publisher_check)
            root = data / "backups"
            folder = root / checkpoint["snapshot"]
            if folder.resolve().parent != root or not folder.name.startswith("snapshot-migration-"):
                raise ValueError("Invalid checkpoint")
            stage = Path(tmp) / "restored"
            backup.restore(folder, stage)
            desktop_workspace.check_version(stage / backup.DB)
            shutil.copyfile(data / "desktop.json", stage / "desktop.json")
        old = data.parent / ("previous-" + uuid4().hex)
        data.rename(old)
        try:
            stage.rename(data)
        except OSError:
            old.rename(data)
            raise
        return old
