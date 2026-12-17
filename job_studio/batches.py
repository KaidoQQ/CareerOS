"""One foreground batch per Studio server. Never replay a claimed position."""
import hashlib
import json
import logging
import threading
from collections import Counter
from urllib.parse import urlsplit

from . import attempts, backup, core


def install(db):
    attempts.ensure_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS submission_queue(
        operation TEXT NOT NULL, position INTEGER NOT NULL, job_id TEXT NOT NULL,
        attempt_id TEXT UNIQUE, error TEXT, PRIMARY KEY(operation,position),
        UNIQUE(operation,job_id))""")
    db.execute("""CREATE INDEX IF NOT EXISTS submission_pending ON submission_queue(operation,position)
        WHERE attempt_id IS NULL AND error IS NULL""")


def reserve(ids):
    if (not isinstance(ids, list) or not ids
            or any(not isinstance(i, str) or not i.strip() or len(i) > 256 for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Select at least one vacancy and use only distinct IDs")
    key = hashlib.sha256(json.dumps(sorted(ids)).encode()).hexdigest()
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        install(db)
        if db.execute("SELECT 1 FROM submission_queue WHERE operation=?", (key,)).fetchone():
            return key, False
        for pos, job in enumerate(ids, 1):
            if not db.execute("SELECT 1 FROM jobs WHERE id=?", (job,)).fetchone():
                raise ValueError("Unknown vacancy at position " + str(pos))
            db.execute("INSERT INTO submission_queue(operation,position,job_id) VALUES(?,?,?)",
                       (key, pos, job))
    return key, True


def report(key, details=False):
    if not isinstance(key, str):
        raise ValueError("Invalid operation")
    with core.connect() as db:
        install(db)
        rows = db.execute("""SELECT q.position,q.job_id,q.attempt_id,q.error,a.state,a.message
            FROM submission_queue q LEFT JOIN application_attempts a USING(attempt_id)
            WHERE operation=? ORDER BY q.position""", (key,)).fetchall()
    if not rows:
        raise ValueError("Unknown operation")
    items = []
    for row in rows:
        state = row["state"] or ("blocked" if row["error"] is not None else
                                 "uncertain" if row["attempt_id"] else "pending")
        item = dict(position=row["position"], id=row["job_id"], state=state)
        if details:
            item.update(attempt_id=row["attempt_id"], message=row["error"] or row["message"])
        items.append(item)
    return dict(operation=key, counts=dict(Counter(i["state"] for i in items)), items=items)


class Queue:
    def __init__(self, runner):
        self.runner = runner
        self.active = None
        self.closed = False
        self.generation = 0

    def request(self, action, value):
        with self.runner.lifecycle:
            key = value.get("operation")
            if action in ("start", "resume") and (core.DATA / backup.HOLD).exists():
                raise ValueError("Reconcile restored submissions before starting a batch")
            if action == "start":
                key, fresh = reserve(value["ids"])
                if not fresh:
                    action = "status"
            if action == "pause":
                if self.active == key:
                    self.active = None
            elif action in ("start", "resume"):
                result = report(key)
                if self.active is None and not self.closed and result["counts"].get("pending"):
                    self.active = key
                    self.generation += 1
                    threading.Thread(target=self.run, args=(key, self.generation), daemon=True).start()
            elif action != "status":
                raise ValueError("Unknown batch action")
            result = report(key, value.get("details") is True)
            result["running"] = self.active == key
            result["resume_required"] = not result["running"] and bool(result["counts"].get("pending"))
            return result

    def run(self, key, generation):
        runner = self.runner
        try:
            while True:
                with runner.lifecycle:
                    if self.closed or self.active != key or self.generation != generation:
                        return
                    if not runner.lock.locked():
                        with core.connect() as db:
                            row = db.execute("""SELECT job_id FROM submission_queue WHERE operation=?
                                AND attempt_id IS NULL AND error IS NULL ORDER BY position LIMIT 1""", (key,)).fetchone()
                        if row is None:
                            return
                        job = row["job_id"]
                        try:
                            runner.start(job, operation=key)
                        except ValueError as exc:
                            with core.connect() as db:
                                db.execute("""UPDATE submission_queue SET error=?
                                    WHERE operation=? AND job_id=? AND attempt_id IS NULL""",
                                           (str(exc), key, job))
                            continue
                # The worker releases its lock only after browser teardown.
                with runner.lock:
                    if runner.cancel.is_set():
                        return
        except Exception:
            logging.exception("Batch paused after worker error")
        finally:
            with runner.lifecycle:
                if self.active == key and self.generation == generation:
                    self.active = None


def platforms():
    from .site_bots import bot_for
    counts = Counter()
    with core.connect() as db:
        install(db)
        for row in db.execute("SELECT url FROM application_events WHERE state='needs_input'"):
            try:
                url = row["url"] or ""
                name = bot_for(url).name
                if name == "Generic ATS":
                    name = urlsplit(url).hostname or "unknown"
                counts[name] += 1
            except ValueError:
                counts["unknown"] += 1
    return {"stops": sum(counts.values()), "platforms": dict(counts.most_common(20))}
