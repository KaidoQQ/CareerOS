"""Offline Windows upgrade checkpoints for already initialized workspaces."""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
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


def rollback(data):
    """Keep the entire newer workspace aside and put the verified copy on hold."""
    with FileLock(data.parent / "provision.lock", timeout=0), tempfile.TemporaryDirectory(dir=data.parent) as tmp:
        with inactive(data):
            checkpoint = json.loads((data / "upgrade.json").read_text("utf8"))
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
