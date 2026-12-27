"""Durable submission boundaries. Keep the five-column legacy projection rollback-safe."""

import threading
import time
from uuid import uuid4

from . import core, telemetry

EVENTS_COMMITTED = threading.Condition()
EVENT_WINDOW = 150
EVENT_VERSION = 0
WORKER_ID = uuid4().hex
TERMINAL = frozenset({"submitted", "uncertain", "failed", "cancelled"})
MAY_SEND = frozenset({"needs_input", "submitting", "awaiting_confirmation", "uncertain", "submitted"})


def _exists(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS applications (
        job_id TEXT PRIMARY KEY, state TEXT NOT NULL, message TEXT, url TEXT, updated REAL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS application_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, state TEXT,
        message TEXT, url TEXT, created REAL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS application_attempts (
        attempt_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, owner INTEGER NOT NULL, worker_id TEXT NOT NULL,
        current INTEGER NOT NULL DEFAULT 1, state TEXT NOT NULL, stage TEXT NOT NULL,
        effect_possible INTEGER NOT NULL DEFAULT 0, interrupted INTEGER NOT NULL DEFAULT 0,
        stage_message TEXT NOT NULL, message TEXT NOT NULL, url TEXT NOT NULL, updated REAL NOT NULL)""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS application_attempt_current
                  ON application_attempts(job_id) WHERE current=1""")
    db.execute("""CREATE INDEX IF NOT EXISTS application_attempt_recovery
                  ON application_attempts(updated,attempt_id)
                  WHERE current=1 AND (state='uncertain' OR (state='failed' AND interrupted=1))""")
    # Keep a version bump in the same commit as the projection. No row payload enters the revision table.
    if _exists(db, "studio_revisions"):
        for op in ("INSERT", "UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS studio_app_{op.lower()} AFTER {op} ON applications
                BEGIN UPDATE studio_revisions SET jobs=jobs+1 WHERE id=1; END""")


def _current(db, job_id):
    return db.execute("SELECT * FROM application_attempts WHERE job_id=? AND current=1", (job_id,)).fetchone()


def _project(db, job_id, state, message, url, now):
    db.execute("""INSERT INTO applications(job_id,state,message,url,updated) VALUES(?,?,?,?,?)
                  ON CONFLICT(job_id) DO UPDATE SET state=excluded.state,message=excluded.message,
                  url=excluded.url,updated=excluded.updated""", (job_id, state, message, url, now))
    if state == "submitted":
        db.execute("UPDATE jobs SET status='applied',error='' WHERE id=?", (job_id,))


def _event(db, job_id, state, message, url, now):
    db.execute("INSERT INTO application_events(job_id,state,message,url,created) VALUES(?,?,?,?,?)",
               (job_id, state, message, url, now))


def _notify():
    global EVENT_VERSION
    with EVENTS_COMMITTED:
        EVENT_VERSION += 1
        EVENTS_COMMITTED.notify_all()


def _insert(db, job_id, owner, worker, state, message, url, now, *, stage=None, effect=False, interrupted=False):
    attempt_id = uuid4().hex
    db.execute("UPDATE application_attempts SET current=0 WHERE job_id=? AND current=1", (job_id,))
    db.execute("""INSERT INTO application_attempts(attempt_id,job_id,owner,worker_id,state,stage,
                  stage_message,message,url,updated,effect_possible,interrupted) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
               (attempt_id, job_id, owner, worker, state, stage or state, message, message, url, now,
                int(effect), int(interrupted)))
    return attempt_id


def _import_legacy(db, row):
    # Older binaries may have run AFTER migration. A changed projection is a new, unowned witness.
    old = row["state"]
    message, url = row["message"] or "", row["url"] or ""
    if old == "submitted":
        state = "submitted"
    elif old == "failed" and message == "Manually verified by user: not_sent":
        state = "failed"
    else:
        state = "uncertain"
    now = time.time()
    aid = _insert(db, row["job_id"], 1, "legacy", state, message, url, now, stage=old,
                  effect=state != "failed", interrupted=state == "uncertain")
    if state == "uncertain":
        message = "Legacy attempt has no durable submission boundary. Verify with the employer before retrying."
        db.execute("UPDATE application_attempts SET message=? WHERE attempt_id=?", (message, aid))
        _event(db, row["job_id"], state, message, url, now)
    _project(db, row["job_id"], state, message, url, now)


def create_attempt(job_id, owner=1, *, operation=None):
    from .backup import HOLD
    if (core.DATA / HOLD).exists():
        raise ValueError("После восстановления сверьте отправленные отклики и снимите блокировку.")
    if type(owner) is not int or owner != 1:
        raise ValueError("Submission is supported only for the primary applicant")
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        ensure_schema(db)
        job = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if job is None:
            raise ValueError("Vacancy not found")
        previous = _current(db, job_id)
        projection = db.execute("SELECT * FROM applications WHERE job_id=?", (job_id,)).fetchone()
        if projection and (not previous or projection["updated"] != previous["updated"] or projection["state"] != previous["state"]):
            # Reject an unmigrated legacy row even if a caller skipped service startup.
            if projection["state"] != "failed" or projection["message"] != "Manually verified by user: not_sent":
                raise ValueError("Legacy attempt needs startup reconciliation. No repeat submission.")
            _import_legacy(db, projection)
            previous = _current(db, job_id)
        if job["status"] == "applied" or (previous and previous["state"] not in ("failed", "cancelled")):
            raise ValueError("An application is active, already sent, or needs manual verification. No repeat submission.")
        if not (job["draft"] or "").strip():
            raise ValueError("Generate or write a letter first")
        now = time.time()
        aid = _insert(db, job_id, owner, WORKER_ID, "starting", "Opening application", job["url"] or "", now)
        if operation is not None:
            claimed = db.execute("""UPDATE submission_queue SET attempt_id=?
                WHERE operation=? AND job_id=? AND attempt_id IS NULL AND error IS NULL""",
                (aid, operation, job_id))
            if claimed.rowcount != 1:
                raise ValueError("Position already processed")
        _project(db, job_id, "starting", "Opening application", job["url"] or "", now)
    telemetry.attempt_stage(job_id, aid, "starting")
    return {**dict(job), "attempt_id": aid, "owner": owner}


def _transition(db, row, state, message, url, *, keep_stage=False, interrupted=False):
    now = time.time()
    url = url or row["url"]
    stage = row["stage"] if keep_stage else state
    evidence = row["stage_message"] if keep_stage else message
    effect = bool(row["effect_possible"]) or state in MAY_SEND
    db.execute("""UPDATE application_attempts SET state=?, stage=?, stage_message=?, message=?, url=?, updated=?,
                  effect_possible=?,interrupted=? WHERE attempt_id=?""", (
        state, stage, evidence, message, url, now, int(effect), int(interrupted), row["attempt_id"]))
    _project(db, row["job_id"], state, message, url, now)
    _event(db, row["job_id"], state, message, url, now)


def record(job_id, state, message, url="", *, attempt_id=None):
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = _current(db, job_id)
        if not row or (attempt_id is not None and row["attempt_id"] != attempt_id):
            raise ValueError("Application attempt has changed")
        if row["state"] in TERMINAL:
            if row["state"] == state:
                return
            raise ValueError("This application attempt is already closed")
        if row["effect_possible"] and state in ("failed", "cancelled"):
            state = "uncertain"
        _transition(db, row, state, message, url, keep_stage=state == "uncertain")
    _notify()
    telemetry.attempt_stage(job_id, row["attempt_id"], state)


def _interrupt(db, row, reason):
    state = "uncertain" if row["effect_possible"] else "failed"
    action = "Verify with the employer before retrying." if state == "uncertain" else "You can explicitly start a new attempt."
    _transition(db, row, state, f"{reason} Last stage: {row['stage']}. {action}", row["url"],
                keep_stage=True, interrupted=True)
    return state


def interrupt_attempt(job_id, attempt_id, reason, *, cancelled=False):
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = _current(db, job_id)
        if not row or row["attempt_id"] != attempt_id:
            return None
        if row["state"] in TERMINAL:
            return row["state"]
        if cancelled and not row["effect_possible"]:
            state = "cancelled"
            _transition(db, row, state, reason, row["url"], keep_stage=True)
        else:
            state = _interrupt(db, row, reason)
    _notify()
    telemetry.attempt_stage(job_id, attempt_id, state)
    return state


def prune_events(days=30):
    """Trim only old detail rows outside the reconnect window, never outcomes."""
    if type(days) is not int or days < 1:
        raise ValueError("Retention must be at least one day")
    with core.connect() as db:
        if not _exists(db, "application_events"):
            return 0
        return db.execute("""DELETE FROM application_events WHERE created < ? AND id <
            (SELECT min(id) FROM (SELECT id FROM application_events ORDER BY id DESC LIMIT ?))""",
            (time.time() - days * 86400, EVENT_WINDOW)).rowcount


def recover_interrupted_submissions():
    """Only under the exclusive startup lock. Reconcile all attempts before serving requests."""
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        ensure_schema(db)
        older = db.execute("""SELECT a.* FROM applications a LEFT JOIN application_attempts t
              ON a.job_id=t.job_id AND t.current=1 WHERE t.attempt_id IS NULL
              OR a.updated IS NOT t.updated OR a.state IS NOT t.state""").fetchall()
        for row in older:
            _import_legacy(db, row)
        pending = db.execute("""SELECT * FROM application_attempts WHERE current=1
              AND state NOT IN ('submitted','uncertain','failed','cancelled')""").fetchall()
        for row in pending:
            _interrupt(db, row, "Service restarted before completion.")
    if older or pending:
        _notify()


def describe(row):
    state = row["state"]
    action = {"uncertain": "verify_submission", "failed": "retry_application", "cancelled": "retry_application",
              "submitted": "none"}.get(state, "wait")
    return dict(job_id=row["job_id"], attempt_id=row["attempt_id"], owner=row["owner"], state=state,
                stage=row["stage"], evidence=row["stage_message"], effect_possible=bool(row["effect_possible"]),
                message=row["message"], url=row["url"], updated=row["updated"], next_action=action)


def current_for_job(db, job_id):
    if not _exists(db, "application_attempts"):
        return None
    row = _current(db, job_id)
    return describe(row) if row else None


def recovery_page(db, offset=0, limit=10):
    if offset < 0 or not 1 <= limit <= 50:
        raise ValueError("Use offset >= 0 and limit 1..50")
    where = " WHERE current=1 AND (state='uncertain' OR (state='failed' AND interrupted=1))"
    if not _exists(db, "application_attempts"):
        return {"total": 0, "items": [], "next_offset": None}
    total = db.execute("SELECT count(*) FROM application_attempts" + where).fetchone()[0]
    rows = db.execute("SELECT * FROM application_attempts" + where + " ORDER BY updated,attempt_id LIMIT ? OFFSET ?", (limit, offset))
    items = [describe(row) for row in rows]
    return {"total": total, "items": items, "next_offset": offset + limit if offset + limit < total else None}


def resolve(job_id, attempt_id, result):
    if not attempt_id or result not in ("submitted", "not_sent"):
        raise ValueError("Select an attempt and confirm submitted or not_sent after checking the employer site")
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = _current(db, job_id)
        if not row or row["attempt_id"] != attempt_id:
            raise ValueError("Application attempt has changed. Refresh its status.")
        message = "Manually verified by user: " + result
        if row["state"] == ("submitted" if result == "submitted" else "failed") and row["message"] == message:
            return describe(row)
        if row["state"] != "uncertain":
            raise ValueError("Only an uncertain application can be reconciled")
        _transition(db, row, "submitted" if result == "submitted" else "failed",
                    message, row["url"], keep_stage=True)
        resolved = describe(_current(db, job_id))
    _notify()
    return resolved
