"""Sent cohorts, including later observed outcomes. No inbox or provider calls."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


# Gmail also adds a directory event. Its reply is already attached to one
# specific queue item and must not spread to other letters after a merge.
MANUAL_REPLY = """e.state='replied' AND e.note NOT GLOB 'Gmail · #[0-9]*'"""
COMPANY_EVENTS = """e.owner=q.owner AND e.company IN (
    SELECT coalesce(a.target,q.company) UNION ALL
    SELECT alias FROM company_alias WHERE target=coalesce(a.target,q.company)
) AND e.created>=q.attempted"""


def period(body):
    try:
        zone = ZoneInfo(body.get("timezone", "Europe/Warsaw"))
        start, end = (date.fromisoformat(body[k]) for k in ("start", "end"))
        if not 0 <= (end-start).days < 366:
            raise ValueError
        def midnight(day):
            return datetime.combine(day, time.min, zone).timestamp()
        return zone, (midnight(start), midnight(end + timedelta(days=1)))
    except (ValueError, KeyError, TypeError, OverflowError, OSError, ZoneInfoNotFoundError):
        raise ValueError("Проверь часовой пояс и даты. Максимум 366 дней.") from None


def report(db, owner, body):
    zone, bounds = period(body)
    totals = dict.fromkeys(("sent","unknown","reply","auto","bounce","interview","offer","rejected"), 0)
    days = {}
    for row in db.execute(f"""SELECT q.id,q.state,q.attempted,
        (SELECT group_concat(DISTINCT kind) FROM mail_replies WHERE queue_id=q.id) replies,
        (SELECT group_concat(DISTINCT state) FROM outreach_events e
          WHERE {COMPANY_EVENTS}
          AND (e.state IN ('interview','offer','rejected') OR ({MANUAL_REPLY}))) stages
        FROM mail_queue q LEFT JOIN company_alias a ON a.alias=q.company WHERE q.owner=? AND q.attempted>=? AND q.attempted<?
        AND q.state IN ('sent','unknown')""", (owner,*bounds)):
        totals[row["state"]] += 1
        if row["state"] != "sent":
            continue
        day = datetime.fromtimestamp(row["attempted"],zone).date().isoformat()
        bucket = days.setdefault(day, dict(sent=0,reply=0))
        bucket["sent"] += 1
        flags = set((row["replies"] or "").split(",")) | set((row["stages"] or "").split(","))
        if "replied" in flags:
            flags.add("reply")
        for key in ("reply","auto","bounce","interview","offer","rejected"):
            totals[key] += int(key in flags)
        bucket["reply"] += int("reply" in flags)
    rates = {k:round(100*v/totals["sent"],2) if totals["sent"] else None
             for k,v in totals.items() if k not in ("sent","unknown")}
    result = dict(totals=totals, rates=rates, days=dict(sorted(days.items())), timezone=zone.key)
    if owner == 1 and body.get("include_pauses") is True:
        from .application_metrics import pauses
        result["pauses"] = pauses(db, bounds)
    return result
