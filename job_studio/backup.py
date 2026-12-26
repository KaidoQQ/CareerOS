"""Verified local snapshots. Restore only trusted snapshots into a new workspace."""
import argparse
import hashlib
import json
import logging
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from filelock import FileLock

from .sealed_backup import PAYLOAD, export_key, seal, unpack

DB = "jobs.sqlite3"
FILES = (DB, "applicant.json", "settings.json")
HOLD = "review-before-submit"
DAY = 86400


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Database integrity check failed")
        schema = db.execute("SELECT type,name,sql FROM sqlite_master ORDER BY type,name").fetchall()
        counts = {}
        for kind, name, _ in schema:
            if kind == "table":
                quoted = name.replace('"', '""')
                counts[name] = db.execute(f'SELECT count(*) FROM "{quoted}"').fetchone()[0]
        if "vacancy_urls" in counts and db.execute(
            "SELECT 1 FROM vacancy_urls u LEFT JOIN jobs j ON u.job_id=j.id WHERE j.id IS NULL LIMIT 1"
        ).fetchone():
            raise ValueError("Broken vacancy aliases")
        return {"schema": hashlib.sha256(json.dumps(schema).encode()).hexdigest(),
                "version": db.execute("PRAGMA user_version").fetchone()[0], "rows": counts}


def verify(folder):
    with unpack(folder, b"desktop") as source:
        return _verify(source)


def convert(folder):
    """Copy only verified legacy entries. Keep the original untouched."""
    if folder.is_symlink() or (folder / PAYLOAD).exists():
        raise ValueError("Expected a legacy snapshot")
    manifest = _verify(folder)
    target = folder.parent / ("snapshot-manual-" + str(time.time_ns()) + "-" + uuid4().hex)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir(mode=0o700)
        for name in (*manifest["files"], "manifest.json"):
            shutil.copyfile(folder / name, stage / name)
        _verify(stage)
        seal(stage, target, b"desktop")
    return target


def _verify(folder):
    manifest = json.loads((folder / "manifest.json").read_text("utf8"))
    files = manifest["files"]
    if manifest["format"] != 1 or DB not in files or set(files) - set(FILES):
        raise ValueError("Unsupported snapshot")
    for name, checksum in files.items():
        path = folder / name
        if path.is_symlink() or digest(path) != checksum:
            raise ValueError("Snapshot checksum mismatch")
    if inspect(folder / DB) != manifest["database"]:
        raise ValueError("Snapshot database mismatch")
    return manifest


def inventory(data):
    """External dependencies are listed but never bundled with a snapshot."""
    files = []
    for pattern in ("resumes/**/*.docx", "application_proofs/*.png"):
        for path in data.glob(pattern):
            if path.is_file() and not path.is_symlink():
                files.append(dict(name=str(path.relative_to(data)), size=path.stat().st_size))
    return files


def status(data):
    root = data / "backups"
    latest = max((p for p in root.glob("snapshot-*/*") if p.name in (PAYLOAD, "manifest.json")), key=lambda f: f.stat().st_mtime, default=None)
    age = None if latest is None else time.time() - latest.stat().st_mtime
    return dict(latest=str(latest.parent) if latest else None, age_seconds=age,
                overdue=age is None or age >= DAY, free_bytes=shutil.disk_usage(data).free,
                submission_hold=(data / HOLD).exists())


def snapshot(data, reason="manual"):
    root = data / "backups"
    if reason not in ("manual", "daily", "migration"):
        raise ValueError("Invalid snapshot type")
    root.mkdir(mode=0o700, exist_ok=True)
    with FileLock(str(root / ".lock"), timeout=30):
        if reason == "daily":
            age = status(data)["age_seconds"]
            if age is not None and 0 <= age < DAY - 3600:
                return
        with tempfile.TemporaryDirectory(dir=data) as tmp:
            stage = Path(tmp) / "snapshot"
            stage.mkdir(mode=0o700)
            with closing(sqlite3.connect((data / DB).resolve().as_uri() + "?mode=ro", uri=True)) as src:
                size = src.execute("PRAGMA page_size").fetchone()[0] * src.execute("PRAGMA page_count").fetchone()[0]
                if shutil.disk_usage(root).free < size * 5 + 16 * 1024**2:
                    raise OSError("Insufficient space for verified backup")
                before = {}
                for name in FILES[1:]:
                    path = data / name
                    if path.is_file():
                        before[name] = digest(path)
                        shutil.copyfile(path, stage / name)
                deadline = time.monotonic() + 90

                def progress(*_):
                    if time.monotonic() > deadline:
                        raise TimeoutError("Snapshot timed out")

                with closing(sqlite3.connect(stage / DB)) as dest:
                    src.backup(dest, pages=256, progress=progress)
            files = {f.name: digest(f) for f in stage.iterdir() if f.name in FILES}
            if before != {n: digest(data / n) for n in FILES[1:] if (data / n).is_file()} or any(
                files[n] != v for n, v in before.items()
            ):
                raise ValueError("Settings changed during backup. Retry.")
            manifest = dict(format=1, created=time.time(), reason=reason, external=inventory(data),
                            files=files, database=inspect(stage / DB))
            (stage / "manifest.json").write_text(json.dumps(manifest), "utf8")
            verify(stage)
            target = root / ("snapshot-" + reason + "-" + str(time.time_ns()) + "-" + uuid4().hex)
            seal(stage, target, b"desktop")
        if reason == "daily":
            daily = sorted(p for p in root.glob("snapshot-daily-*")
                           if re.fullmatch(r"snapshot-daily-[0-9]+-[a-f0-9]{32}", p.name)
                           and p.is_dir() and not p.is_symlink() and p.resolve().parent == root.resolve())
            for old in daily[:-7]:
                payload = old / PAYLOAD
                if set(old.iterdir()) == {payload} and payload.is_file() and not payload.is_symlink():
                    if verify(old).get("reason") == "daily":
                        payload.unlink()
                        old.rmdir()
        return target


def restore(folder, target, *, recovery_key=None):
    with unpack(folder, b"desktop", recovery_key=recovery_key) as source:
        return _restore(source, target)


def _restore(folder, target):
    manifest = _verify(folder)
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "restored"
        stage.mkdir(mode=0o700)
        for name, checksum in manifest["files"].items():
            shutil.copyfile(folder / name, stage / name)
            if digest(stage / name) != checksum:
                raise ValueError("Restored file mismatch")
        if inspect(stage / DB) != manifest["database"]:
            raise ValueError("Restored DB mismatch")
        (stage / HOLD).write_text(str(manifest["created"]), "ascii")
        stage.rename(target)
    return manifest["created"]


def schedule(data):
    def maintain():
        while True:
            try:
                if snapshot(data, "daily"):
                    from . import attempts
                    attempts.prune_events()
            except Exception:
                logging.exception("Automatic backup failed")
            time.sleep(3600)

    threading.Thread(target=maintain, daemon=True, name="studio-backup").start()


if __name__ == "__main__":
    from .core import DATA
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("create", "status", "confirm-reconciled"):
        commands.add_parser(action)
    restore_cmd = commands.add_parser("restore")
    commands.add_parser("encrypt-legacy").add_argument("folder", type=Path)
    commands.add_parser("export-key").add_argument("target", type=Path)
    restore_cmd.add_argument("folder", type=Path)
    restore_cmd.add_argument("target", type=Path)
    args = parser.parse_args()
    if args.action == "encrypt-legacy":
        print(convert(args.folder))
    elif args.action == "export-key":
        export_key(args.target)
    elif args.action == "restore":
        restore(args.folder, args.target)
        print("Restored. Submissions blocked pending reconciliation.")
    elif args.action == "create":
        print(snapshot(DATA))
    elif args.action == "status":
        print(json.dumps(status(DATA)))
    else:
        (DATA / HOLD).unlink()
        print("Submission hold released")
