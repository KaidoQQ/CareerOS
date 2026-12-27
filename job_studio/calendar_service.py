"""Profile-scoped personal interview holds. All writes require explicit confirmation."""
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import calendar_google as google, core, filter_review


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS calendar_accounts(
        owner INTEGER PRIMARY KEY, subject TEXT UNIQUE, address TEXT, vault TEXT UNIQUE)""")
    db.execute("""CREATE TABLE IF NOT EXISTS calendar_books(
        owner INTEGER, subject TEXT, calendar_id TEXT, PRIMARY KEY(owner,subject))""")
    db.execute("""CREATE TABLE IF NOT EXISTS calendar_holds(
        id TEXT PRIMARY KEY, owner INTEGER, subject TEXT, start TEXT, end TEXT, state TEXT,
        UNIQUE(owner,subject,start,end))""")
    db.commit()


def slot(value):
    try:
        zone = ZoneInfo(value["zone"])
        local = datetime.strptime(value["local"], "%Y-%m-%dT%H:%M")
        minutes = value["minutes"]
        if type(minutes) is not int or not 5 <= minutes <= 480:
            raise ValueError
        choices = {local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
        valid = sorted(t for t in choices if t.astimezone(zone).replace(tzinfo=None) == local)
    except (ValueError, KeyError, TypeError, ZoneInfoNotFoundError, OverflowError):
        raise ValueError("Invalid calendar interval") from None
    if not valid:
        raise ValueError("Nonexistent local time")
    if len(valid) > 1 and value.get("fold") not in ("first", "second"):
        raise ValueError("Ambiguous local time")
    start = valid[-1] if value.get("fold") == "second" else valid[0]
    end = start + timedelta(minutes=minutes)
    return dict(start=start.isoformat(), end=end.isoformat(),
                localStart=start.astimezone(zone).isoformat(), localEnd=end.astimezone(zone).isoformat())


def available(token, book, interval):
    ids = ["primary", book] if book else ["primary"]
    response = google.api(token, "POST", "/freeBusy", dict(
        timeMin=interval["start"], timeMax=interval["end"], items=[{"id": i} for i in ids]))
    calendars = response.get("calendars", {})
    for cid in ids:
        result = calendars.get(cid, {})
        if result.get("errors") or not isinstance(result.get("busy"), list):
            raise ValueError("Availability unavailable")
        if result["busy"]:
            return False
    return True


def handle(action, value, port):
    owner = value.get("owner")
    if type(owner) is not int or not 0 < owner < 2**63:
        raise ValueError("Invalid profile")
    filter_review.profile(owner)
    if action not in ("status", "check", "verify") and value.get("confirmed") is not True:
        raise ValueError("Confirmation required")
    with google.LOCK, core.connect() as db:
        install(db)
        row = db.execute("SELECT * FROM calendar_accounts WHERE owner=?", (owner,)).fetchone()
        if action == "connect" and not row:
            return google.begin(owner, port)
        if not row and action == "status":
            return {"address": None}
        if action in ("disconnect", "revoke"):
            google.disconnect(db, owner, row, action == "revoke")
            return {"address": None}
        if not row:
            raise ValueError("Connect Calendar first")
        if "expectedAccount" in value and value["expectedAccount"] != row["address"]:
            raise ValueError("Calendar account changed")
        pair = owner, row["subject"]
        record = db.execute("SELECT calendar_id FROM calendar_books WHERE owner=? AND subject=?", pair).fetchone()
        book = record[0] if record else None
        if action == "status":
            holds = db.execute("""SELECT id,start,end,state FROM calendar_holds
                WHERE owner=? AND subject=? AND state!='cancelled' ORDER BY start""", pair)
            return dict(address=row["address"], holds=[dict(r) for r in holds],
                        setupUnknown=bool(record and not book))
        if action not in ("check", "create", "cancel", "verify"):
            raise ValueError("Invalid calendar action")
        if record and not book:
            raise ValueError("Check Calendar setup manually")
        token = google.access(row)
        if action in ("check", "create"):
            interval = slot(value)
            if action == "create" and value.get("expected") != interval["start"]:
                raise ValueError("Check interval again")
            free = available(token, book, interval)
            if action == "check":
                return dict(interval, free=free)
            if not free:
                raise ValueError("Calendar conflict")
            return create(db, pair, token, book, interval)
        item = db.execute("""SELECT * FROM calendar_holds WHERE owner=? AND subject=? AND id=?""",
                          (*pair, value.get("id"))).fetchone()
        if not item or not book or item["state"] == "cancelled":
            raise ValueError("Unknown meeting")
        path = "/calendars/" + quote(book, safe="") + "/events/" + item["id"]
        if action == "verify":
            event = google.api(token, "GET", path)
            if event.get("status") == "cancelled":
                state = "cancelled"
            elif event.get("id") == item["id"] and event.get("status") == "confirmed":
                state = "confirmed"
            else:
                raise ValueError("Check meeting manually")
        else:
            if item["state"] != "confirmed":
                raise ValueError("Check meeting manually")
            db.execute("UPDATE calendar_holds SET state='unknown' WHERE id=?", (item["id"],))
            db.commit()
            try:
                google.api(token, "DELETE", path + "?sendUpdates=none")
            except google.Rejected:
                db.execute("UPDATE calendar_holds SET state='confirmed' WHERE id=?", (item["id"],))
                db.commit()
                raise
            state = "cancelled"
        db.execute("UPDATE calendar_holds SET state=? WHERE id=?", (state, item["id"]))
        return dict(state=state)


def create(db, pair, token, book, interval):
    if not book:
        # Commit before the call. A lost response must never create a second calendar.
        db.execute("INSERT INTO calendar_books VALUES(?,?,NULL)", pair)
        db.commit()
        try:
            book = google.api(token, "POST", "/calendars", {"summary": "CareerOS · Interviews"}).get("id")
        except google.Rejected:
            db.execute("DELETE FROM calendar_books WHERE owner=? AND subject=?", pair)
            db.commit()
            raise
        if not book:
            raise ValueError("Check Calendar setup manually")
        db.execute("UPDATE calendar_books SET calendar_id=? WHERE owner=? AND subject=?", (book, *pair))
        db.commit()
    times = interval["start"], interval["end"]
    existing = db.execute("""SELECT state FROM calendar_holds
        WHERE owner=? AND subject=? AND start=? AND end=?""", (*pair, *times)).fetchone()
    if existing and existing[0] != "cancelled":
        raise ValueError("Check meeting manually")
    key = secrets.token_hex(16)
    db.execute("""INSERT OR REPLACE INTO calendar_holds VALUES(?,?,?,?,?,'unknown')""", (key, *pair, *times))
    db.commit()
    try:
        event = google.api(token, "POST", "/calendars/" + quote(book, safe="") + "/events?sendUpdates=none",
                           dict(id=key, summary="Interview", start=dict(dateTime=times[0]),
                                end=dict(dateTime=times[1]), visibility="private"))
    except google.Rejected:
        db.execute("DELETE FROM calendar_holds WHERE id=?", (key,))
        db.commit()
        raise
    if event.get("id") != key or event.get("status") != "confirmed":
        raise ValueError("Check meeting manually")
    db.execute("UPDATE calendar_holds SET state='confirmed' WHERE id=?", (key,))
    return dict(id=key, state="confirmed")
