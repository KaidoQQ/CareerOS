"""One opt-in local collection slot per profile. No drafts or submissions."""
import logging
import re
import threading
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import backup, core, filter_review

GRACE = 3600
TABLE = """CREATE TABLE IF NOT EXISTS collection_schedule(
    owner INTEGER PRIMARY KEY, at TEXT NOT NULL, zone TEXT NOT NULL, days TEXT NOT NULL,
    due INTEGER, last_slot INTEGER, outcome TEXT, added INTEGER)"""


def next_slot(now, at, zone, days):
    try:
        tz = ZoneInfo(zone)
    except (ValueError, ZoneInfoNotFoundError, TypeError):
        raise ValueError("Use an IANA time zone") from None
    today = datetime.fromtimestamp(now, tz).date()
    hour, minute = map(int, at.split(":"))
    for offset in range(15):
        day = today + timedelta(days=offset)
        if day.isoweekday() not in days:
            continue
        # First occurrence in autumn. Skip nonexistent wall times in spring.
        wall = datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz)
        stamp = int(wall.timestamp())
        if stamp > now and datetime.fromtimestamp(stamp, tz) == wall:
            return stamp
    raise ValueError("No valid local time in the next two weeks")


def handle(body, *, now=None):
    owner = body.get("owner")
    if type(owner) is not int or not 1 <= owner < 2**63:
        raise ValueError("Invalid owner")
    op = body.get("operation", "status")
    if op not in ("status", "set", "disable") or (op != "status" and body.get("confirmed") is not True):
        raise ValueError("Confirm the schedule change")
    now = time.time() if now is None else now
    with core.connect() as db:
        filter_review._schema(db)
        filter_review._profile(db, owner)
        if not installed(db):
            db.execute(TABLE)
        if op == "set":
            at, zone, days = body.get("at"), body.get("zone"), body.get("days")
            if not isinstance(at, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", at):
                raise ValueError("Expected HH:MM")
            if (not isinstance(days, list) or not 1 <= len(days) <= 7
                    or any(type(day) is not int or not 1 <= day <= 7 for day in days)
                    or len(days) != len(set(days)) or not isinstance(zone, str) or len(zone) > 80):
                raise ValueError("Use distinct ISO weekdays (1–7) and an IANA time zone")
            due = next_slot(now, at, zone, days)
            db.execute("""INSERT INTO collection_schedule(owner,at,zone,days,due) VALUES(?,?,?,?,?)
                ON CONFLICT(owner) DO UPDATE SET at=excluded.at,zone=excluded.zone,
                days=excluded.days,due=excluded.due""",
                (owner, at, zone, "".join(map(str, sorted(days))), due))
        elif op == "disable":
            db.execute("UPDATE collection_schedule SET due=NULL WHERE owner=?", (owner,))
        row = db.execute("SELECT * FROM collection_schedule WHERE owner=?", (owner,)).fetchone()
        result = dict(row) if row else dict(owner=owner, due=None)
        if row:
            result["days"] = list(map(int, row["days"]))
        return dict(result, enabled=result["due"] is not None, hold=(core.DATA / backup.HOLD).exists())


def installed(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='collection_schedule'").fetchone()


def finish(owner, slot, outcome, added=0):
    with core.connect() as db:
        db.execute("""UPDATE collection_schedule SET outcome=?,added=?
            WHERE owner=? AND last_slot=?""", (outcome, added, owner, slot))


def tick(runner, *, now=None):
    """Advance one due slot durably before collection. Busy slots stay pending."""
    if (core.DATA / backup.HOLD).exists():
        return False
    now = time.time() if now is None else now
    reserved = False
    try:
        with core.connect() as db:
            if not installed(db):
                return False
            row = db.execute("""SELECT * FROM collection_schedule WHERE due<=?
                ORDER BY due,owner LIMIT 1""", (now,)).fetchone()
            if not row:
                return False
            owner, slot = row["owner"], row["due"]
            due = next_slot(max(slot, now - GRACE), row["at"], row["zone"], list(map(int, row["days"])))
            expired = now - slot >= GRACE
            if not expired:
                profile = filter_review._profile(db, owner)
                reserved = runner.reserve()
                if not reserved:
                    return False
            if not db.execute("""UPDATE collection_schedule SET due=?, last_slot=?, outcome=?, added=NULL
                    WHERE owner=? AND due=?""",
                    (due, slot, "missed" if expired else "running", owner, slot)).rowcount:
                if reserved:
                    runner.release()
                return False
    except Exception:
        if reserved:
            runner.release()
        raise
    if expired:
        return True
    outcome, added = runner.run(False, profile)
    finish(owner, slot, outcome, added)
    return True


def recover():
    """Called once under the server's exclusive workspace lock."""
    with core.connect() as db:
        if installed(db):
            db.execute("UPDATE collection_schedule SET outcome='interrupted' WHERE outcome='running'")


def start(runner):
    stop = threading.Event()

    def loop():
        recovering = True
        while not stop.is_set():
            try:
                if recovering:
                    recover()
                    recovering = False
                if tick(runner):
                    continue
            except Exception:
                logging.exception("Scheduled vacancy collection failed")
            stop.wait(30)

    threading.Thread(target=loop, name="studio-schedule", daemon=True).start()
    return stop
