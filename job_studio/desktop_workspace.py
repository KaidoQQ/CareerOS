"""Offline desktop workspace provisioning. The live web tree is never moved."""
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from uuid import uuid4

from filelock import FileLock

from . import backup, core, outreach, vacancy_store
from .applicant_profile import APPLICANT


def location():
    base = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
    data = base / "CareerOS" / "workspace"
    if data.resolve() != data or data.is_symlink() or data.parent.is_symlink():
        raise ValueError("Unexpected desktop directory")
    return data


def check_version(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] > outreach.SCHEMA_VERSION:
            raise ValueError("This database requires a newer CareerOS")
        if not {"id", "title", "url"} <= {r[1] for r in db.execute("PRAGMA table_info(jobs)")}:
            raise ValueError("Not a CareerOS jobs database")


def _counts(db):
    result = {}
    for table in ("jobs", "market_first", "review_profiles", "roadmap_practice", "review_cards", "adaptive_profile", "adaptive_feedback", "outreach_events",
                  "mail_queue", "gmail_receipts", "applications", "application_events",
                  "application_attempts", "career_events", "mail_replies", "outreach_drafts", "salary_history"):
        fields = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if fields:
            group = [k for k in ("owner", "status", "state") if k in fields]
            cols = ",".join(group)
            sql = f"SELECT {cols + ',' if cols else ''} count(*) FROM {table}"
            if cols:
                sql += f" GROUP BY {cols} ORDER BY {cols}"
            result[table] = [tuple(row) for row in db.execute(sql)]
    return result


def _copy(source, stage):
    dbpath = source / backup.DB
    if not dbpath.is_file() or dbpath.is_symlink() or (source / "accounts.sqlite3").exists():
        raise ValueError("Select a trusted single-user CareerOS workspace")
    check_version(dbpath)
    required = sum(p.stat().st_size for p in source.glob("jobs.sqlite3*")) * 8 + 32 * 1024**2
    if shutil.disk_usage(stage).free < required:
        raise OSError("Not enough space for migration and verification")
    with closing(sqlite3.connect(dbpath.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(stage / backup.DB)) as dst:
            src.backup(dst)
            counts = _counts(dst)
    for name, fields in (("applicant.json", APPLICANT), ("settings.json", core.DEFAULT)):
        path = source / name
        if path.is_file():
            if path.is_symlink():
                raise ValueError("Linked configuration files cannot be imported")
            raw = json.loads(path.read_text("utf-8-sig"))
            if not isinstance(raw, dict):
                raise ValueError("Invalid configuration")
            core.write_config(stage / name, {k: v for k, v in raw.items() if k in fields})
    backup.inspect(stage / backup.DB)
    backup.snapshot(stage, "migration")
    return counts


def _cv_references(stage, db):
    paths = []
    applicant = stage / "applicant.json"
    if applicant.exists():
        paths.append(json.loads(applicant.read_text("utf8")).get("cv_path"))
    for row in db.execute("SELECT config FROM review_profiles"):
        paths.append(json.loads(row[0]).get("cv_path"))
    return sum(1 for path in set(paths) if path and
               (not Path(path).is_absolute() or not Path(path).is_file() or not os.access(path, os.R_OK)))


def _prepare(stage, counts):
    with vacancy_store.connect(stage) as db:
        outreach.install(db, 1)
        if counts is not None:
            current = _counts(db)
            if any(current.get(k) != v for k, v in counts.items()):
                raise ValueError("Profile or history counts changed during migration")
            # A copied workspace must not inherit credentials, scheduled actions or send approvals.
            db.execute("DELETE FROM gmail_accounts")
            db.execute("DELETE FROM gmail_metadata_access")
            db.execute("DELETE FROM mail_monitor")
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='collection_schedule'").fetchone():
                db.execute("UPDATE collection_schedule SET due=NULL")
            db.execute("UPDATE mail_queue SET state='review' WHERE state='queued'")
            db.execute("UPDATE mail_queue SET state='unknown',result='Interrupted before import' WHERE state='sending'")
            (stage / backup.HOLD).write_text("Desktop import", "ascii")
        missing = _cv_references(stage, db)
    backup.inspect(stage / backup.DB)
    core.write_config(stage / "desktop.json", {"format": 1, "imported": counts is not None,
                                               "missing_cv": missing})
    return missing


def provision(target, source=None):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(target.parent / "provision.lock", timeout=0):
        if target.exists() or target.is_symlink():
            raise FileExistsError("Desktop workspace already exists")
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".import-") as tmp:
            stage = Path(tmp) / "data"
            stage.mkdir(mode=0o700)
            counts = None
            if source is not None:
                source = Path(source).resolve(strict=True)
                if (source / "job_studio_data" / backup.DB).is_file():
                    source = (source / "job_studio_data").resolve()
                if not (source / backup.DB).is_file() or source == target or source in target.parents:
                    raise ValueError("Choose a separate legacy workspace")
                if any((p / "accounts.sqlite3").exists() for p in (source, *source.parents)):
                    raise ValueError("Account workspaces must stay isolated")
                with FileLock(source / "server.lock", timeout=0):
                    counts = _copy(source, stage)
            missing = _prepare(stage, counts)
            stage.rename(target)
            return missing


def retire(target):
    """Keep the entire offline tree for manual rollback. Never erase the previous copy."""
    with FileLock(target.parent / "provision.lock", timeout=0):
        if not (target / "desktop.json").is_file():
            raise ValueError("No desktop workspace")
        with FileLock(target / "server.lock", timeout=0):
            check_version(target / backup.DB)
        destination = target.parent / ("previous-" + uuid4().hex)
        target.rename(destination)
        return destination


def reinstate(target, previous):
    with FileLock(target.parent / "provision.lock", timeout=0):
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        previous = Path(previous).resolve(strict=True)
        if (previous.parent != target.parent or not previous.name.startswith("previous-")
                or not (previous / "desktop.json").is_file()):
            raise ValueError("Unknown desktop backup")
        with FileLock(previous / "server.lock", timeout=0):
            check_version(previous / backup.DB)
            backup.inspect(previous / backup.DB)
        previous.rename(target)


def erase_local(confirm):
    """Only explicit interactive uninstall can request deletion of managed workspaces."""
    from contextlib import ExitStack
    import re
    import keyring
    from .credentials import vault

    target = location()
    base = target.parent
    if not base.is_dir() or not confirm(base):
        return False
    with FileLock(base / "provision.lock", timeout=0):
        folders = [p for p in base.iterdir() if p.name == "workspace" or re.fullmatch("previous-[0-9a-f]{32}", p.name)]
        secrets = []
        with ExitStack() as locks:
            for folder in folders:
                if (folder.resolve() != folder or folder.is_symlink() or not (folder / "desktop.json").is_file()
                        or (folder / backup.DB).resolve() != folder / backup.DB):
                    raise ValueError("Unrecognized desktop data")
                locks.enter_context(FileLock(folder / "server.lock", timeout=0))
                check_version(folder / backup.DB)
                with closing(sqlite3.connect((folder / backup.DB).as_uri() + "?mode=ro", uri=True)) as db:
                    secrets.extend(("JobStudio.Gmail", row[0]) for row in db.execute("SELECT vault FROM gmail_accounts")
                                   if re.fullmatch("[0-9a-f]{48}", row[0] or ""))
            secrets.extend((vault(), k) for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "INFERCOM_API_KEY",
                                                 "GEMINI_API", "BRAVE_SEARCH_API_KEY"))
            for service, key in secrets:
                if keyring.get_password(service, key) is not None:
                    keyring.delete_password(service, key)
        for folder in folders:
            shutil.rmtree(folder)
    return True
