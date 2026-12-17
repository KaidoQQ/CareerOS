"""Short SQLite claims for generation only. Never replay a submission."""
import hashlib
import json
import os
import time
from uuid import uuid4


def digest(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ai_operations(
        key TEXT PRIMARY KEY, job_id TEXT, kind TEXT, stage TEXT, token TEXT,
        lease_until REAL, updated REAL, result TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS ai_pending ON ai_operations(updated DESC) WHERE stage!='done'")
    db.execute("CREATE INDEX IF NOT EXISTS ai_job ON ai_operations(job_id)")
    db.execute("""CREATE TABLE IF NOT EXISTS draft_retry(
        job_id TEXT PRIMARY KEY, next_attempt_at REAL NOT NULL)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_operations AFTER DELETE ON jobs BEGIN
        DELETE FROM ai_operations WHERE job_id=OLD.id;
        DELETE FROM draft_retry WHERE job_id=OLD.id;
    END""")


def run(connect, kind, job_id, key, produce, *, lookup=None, publish=None):
    """Claim, compute outside the transaction, then publish only if still owner."""
    if os.getenv("JOB_STUDIO_AI_CACHE") == "0":
        return produce()
    token = uuid4().hex
    deadline = time.monotonic() + 100
    while True:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            row = db.execute("SELECT * FROM ai_operations WHERE key=?", (key,)).fetchone()
            if lookup:
                cached = lookup(db)
                if cached is not None:
                    return cached
            elif row and row["stage"] == "done" and row["result"]:
                return json.loads(row["result"])
            if not row or row["lease_until"] <= now:
                db.execute("INSERT OR REPLACE INTO ai_operations VALUES(?,?,?,'generating',?,?,?,NULL)",
                           (key, job_id, kind, token, now + 95, now))
                break
        if time.monotonic() >= deadline:
            raise TimeoutError("Generation in progress")
        time.sleep(.15)
    try:
        result = produce()
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            saved = db.execute("""UPDATE ai_operations SET stage='done',updated=?,lease_until=0,result=?
                WHERE key=? AND token=?""",
                (time.time(), None if publish else json.dumps(result), key, token))
            if not saved.rowcount:
                raise RuntimeError("Generation superseded")
            if publish:
                publish(db, result)
        return result
    except Exception:
        with connect() as db:
            db.execute("""UPDATE ai_operations SET stage='failed',updated=?,lease_until=0
                          WHERE key=? AND token=?""", (time.time(), key, token))
        raise
