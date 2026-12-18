"""Small read models shared by the HTTP endpoints used by MCP clients."""

import time
import threading

from datetime import datetime, timedelta, timezone

from . import attempts
from .attempts import EVENTS_COMMITTED, EVENT_WINDOW
from .core import NEWEST_ORDER, connect

VACANCY_FIELDS = "id,title,company,location,source,status,url,published_at,expires_at"


def _limit(value):
    if not 1 <= value <= 50:
        raise ValueError("Use limit 1..50")
    return value


def vacancies(query="", status="", offset=0, limit=20):
    _limit(limit)
    if offset < 0:
        raise ValueError("Use offset >= 0")
    filters = []
    params = []
    if status:
        filters.append("status=?")
        params.append(status)
    if query:
        # instr treats %, _ and backslashes as literal search characters.
        text = " || ' ' || ".join(
            f"coalesce({k},'')" for k in ("title", "company", "location", "source")
        )
        filters.append(f"instr(casefold({text}), ?) > 0")
        params.append(query.casefold())
    where = " WHERE " + " AND ".join(filters) if filters else ""
    with connect() as db:
        db.create_function("casefold", 1, str.casefold, deterministic=True)
        # Keep total and page consistent when a collector inserts vacancies.
        db.execute("BEGIN")
        total = db.execute("SELECT count(*) FROM jobs" + where, params).fetchone()[0]
        rows = db.execute(
            f"SELECT {VACANCY_FIELDS} FROM jobs"
            + where
            + " ORDER BY "
            + NEWEST_ORDER
            + ", id LIMIT ? OFFSET ?",
            [*params, limit, offset],
        )
        return {
            "total": total,
            "next_offset": offset + limit if offset + limit < total else None,
            "jobs": [dict(row) for row in rows],
        }


def _event_page(after_id, limit):
    # Bounds, checkpoint and page describe the same committed window.
    with connect() as db:
        db.execute("BEGIN")
        latest = None
        oldest = 0
        if table_exists(db, "application_events"):
            latest = db.execute(
                "SELECT id,job_id,state FROM application_events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            oldest = (
                db.execute(
                    """
                SELECT min(id) FROM (SELECT id FROM application_events ORDER BY id DESC LIMIT ?)
            """,
                    (EVENT_WINDOW,),
                ).fetchone()[0]
                or 0
            )
        head = latest["id"] if latest else 0
        # after_id is exclusive: oldest - 1 can still read every requested event.
        gap = after_id < oldest - 1 or after_id > head
        cursor = max(0, oldest - 1) if gap else after_id
        rows = []
        if head > cursor:
            rows = [
                dict(row)
                for row in db.execute(
                    """
                SELECT id, job_id, state, message, url, created FROM application_events
                WHERE id > ? ORDER BY id LIMIT ?
            """,
                    (cursor, limit),
                )
            ]
    result = {
        "events": rows,
        "next_cursor": rows[-1]["id"] if rows else cursor,
        "gap": gap,
    }
    if gap:
        result["recovery"] = {
            "reason": "cursor_ahead" if after_id > head else "history_gap",
            "oldest_id": oldest or None,
            "latest_id": head,
            "latest_job_id": latest["job_id"] if latest else None,
            "latest_state": latest["state"] if latest else None,
        }
    return result


class SubscriptionLimit(ValueError):
    pass


_waiters = threading.BoundedSemaphore(32)


def events(after_id=0, limit=20, wait_seconds=0):
    _limit(limit)
    if after_id < 0 or not 0 <= wait_seconds <= 30:
        raise ValueError("Use after_id >= 0 and wait_seconds 0..30")
    if not wait_seconds:
        return _event_page(after_id, limit)
    if not _waiters.acquire(blocking=False):
        raise SubscriptionLimit("Too many waiting subscribers. Resume with the same cursor.")
    try:
        return _wait_page(after_id, limit, wait_seconds)
    finally:
        _waiters.release()


def _wait_page(after_id, limit, wait_seconds):
    deadline = time.monotonic() + wait_seconds
    while True:
        with EVENTS_COMMITTED:
            before = attempts.EVENT_VERSION
        page = _event_page(after_id, limit)
        if page["events"] or page["gap"]:
            return page
        with EVENTS_COMMITTED:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return page
            if attempts.EVENT_VERSION == before:
                EVENTS_COMMITTED.wait(remaining)


def table_exists(db, name):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()


def status(run, application, parse_plus):
    now = datetime.now(timezone.utc)
    with connect() as db:
        total, fresh = db.execute(
            """SELECT count(*), count(CASE WHEN
            julianday(published_at) BETWEEN julianday(?) AND julianday(?)
            AND status NOT IN ('applied','archived') THEN 1 END) FROM jobs""",
            ((now - timedelta(days=1)).isoformat(), now.isoformat()),
        ).fetchone()
        last = None
        if table_exists(db, "applications"):
            columns = "SELECT state,job_id,message,url FROM applications"
            if application.get("job_id"):
                last = db.execute(columns + " WHERE job_id=?", (application["job_id"],)).fetchone()
            else:
                last = db.execute(columns + " ORDER BY updated DESC LIMIT 1").fetchone()
                if last:
                    application = {**application, **{k: last[k] for k in ("job_id", "message", "url")}}
        current = attempts.current_for_job(db, last["job_id"]) if last else None
        recovery = attempts.recovery_page(db)
        generation = [dict(row) for row in db.execute("""
            SELECT job_id,kind,CASE WHEN stage='generating' AND lease_until<=CAST(strftime('%s','now') AS INTEGER)
                   THEN 'interrupted' ELSE stage END AS stage
            FROM ai_operations WHERE stage!='done' ORDER BY updated DESC LIMIT 3""")]
    outcome = last["state"] if last else None
    questions = application.get("questions", []) if application["waiting"] else []
    if application["waiting"]:
        action = "answer_questions" if questions else "manual_action"
    elif application["running"]:
        action = "wait"
    elif outcome in ("uncertain", "submitting", "awaiting_confirmation"):
        action = "verify_submission"
    else:
        action = current["next_action"] if current else "none"
    app = {k: application.get(k) for k in ("running", "waiting", "job_id", "url")}
    if current:
        app.update({k: current[k] for k in ("attempt_id", "owner", "stage", "effect_possible")})
    app.update(
        message=(application.get("message", "") if application["running"] or not last else last["message"] or "")[:240],
        questions=questions,
        outcome=outcome,
        next_action=action,
    )
    return {
        "run": {"running": run["running"], "message": run["message"][:240],
                **({"filter_request": request} if (request := run.get("filter_request")) else {}),
                "partial": run.get("partial", False), "sources": run.get("sources", [])[:20]},
        "application": app,
        "recovery": recovery,
        "generation": generation,
        "parse_plus": {k: parse_plus.get(k) for k in ("running", "message", "job_id")},
        "job_count": total,
        "new_last_24h": fresh,
    }
