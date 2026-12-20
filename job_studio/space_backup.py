"""Cold snapshots of trusted account volumes. Restore only to a new volume."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import re
import secrets
import shutil
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from filelock import FileLock

from .sealed_backup import seal, unpack


def inventory(folder):
    entries = {}
    if folder.is_symlink() or not (folder / "accounts.sqlite3").is_file():
        raise ValueError("Missing or invalid account registry")
    for path in folder.rglob("*"):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError("Unsupported file in snapshot")
        if path.is_file():
            entries[path.relative_to(folder).as_posix()] = path
    return entries


def checksums(folder):
    results = {}
    for key, path in inventory(folder).items():
        if path.suffix == ".sqlite3":
            with closing(sqlite3.connect(path.resolve().as_uri() + "?immutable=1", uri=True)) as db:
                if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Database integrity check failed")
                if key == "accounts.sqlite3":
                    db.execute("SELECT space,version FROM accounts LIMIT 1")
        with path.open("rb") as stream:
            results[key] = hashlib.file_digest(stream, "sha256").hexdigest()
    return results


def create(root, backups):
    if not root.is_dir():
        raise ValueError("Missing source volume")
    backups.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + secrets.token_hex(4)
    with FileLock(root.parent / ".maintenance.lock", timeout=0), FileLock(root / "accounts.lock", timeout=0):
        with TemporaryDirectory(dir=root.parent) as tmp:
            stage = backups / name
            folder = Path(tmp) / "data"
            for key, path in inventory(root).items():
                if key.endswith((".lock", ".sqlite3-wal", ".sqlite3-shm", ".sqlite3-journal")):
                    continue
                if path.name not in {"accounts.sqlite3", "jobs.sqlite3", "settings.json", "applicant.json"} and not (
                    "resumes" in path.parts and path.suffix in (".pdf", ".docx")
                    or "application_proofs" in path.parts and path.suffix == ".png"
                ):
                    continue
                target = folder / key
                target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                if path.suffix == ".sqlite3":
                    with closing(sqlite3.connect(path)) as src, closing(sqlite3.connect(target)) as dst:
                        src.backup(dst)
                else:
                    shutil.copyfile(path, target)
            manifest = dict(version=1, files=checksums(folder))
            (folder.parent / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            seal(folder.parent, stage, b"accounts")
    return name


def _source(backups, name):
    if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}", name):
        raise ValueError("Invalid snapshot ID")
    return backups / name


def verify(backups, name, *, scratch=None):
    with unpack(_source(backups, name), b"accounts", scratch) as stage:
        _verify(stage)


def _verify(stage):
    manifest = stage / "manifest.json"
    if stage.is_symlink() or manifest.is_symlink():
        raise ValueError("Invalid snapshot")
    folder = stage / "data"
    if json.loads(manifest.read_text("utf-8")) != dict(version=1, files=checksums(folder)):
        raise ValueError("Snapshot does not match manifest")
    return folder


def restore(root, backups, name):
    with FileLock(root.parent / ".maintenance.lock", timeout=0):
        if root.exists() or root.is_symlink():
            raise FileExistsError("Use a fresh volume without an accounts directory")
        with unpack(_source(backups, name), b"accounts", root.parent) as stage, TemporaryDirectory(dir=root.parent) as tmp:
            folder = _verify(stage)
            target = Path(tmp) / "data"
            shutil.copytree(folder, target)
            if checksums(target) != checksums(folder):
                raise ValueError("Restored data failed verification")
            target.rename(root)
