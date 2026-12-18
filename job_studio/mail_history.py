"""Cursor-based mail history. The approval queue remains independent."""
from .outreach_metrics import COMPANY_EVENTS, MANUAL_REPLY, period

STATES = ("queued", "sending", "sent", "unknown", "blocked", "cancelled")
OUTCOMES = ("reply", "auto", "bounce", "uncertain", "ignored")
PAGE_SIZE = 20


def page(db, owner, body):
    if not isinstance(body, dict):
        raise ValueError("Invalid history filter")
    query, state = body.get("query", ""), body.get("state", "all")
    before = body.get("before", 0)
    if (not isinstance(query, str) or len(query) > 200 or type(before) is not int
            or not 0 <= before < 2**63 or state not in (*STATES, *OUTCOMES, "all", "without")):
        raise ValueError("Invalid history filter")
    clauses = ["q.owner=?", "q.state!='review'"]
    args = [owner]
    if before:
        clauses.append("q.id<?")
        args.append(before)
    needle = query.strip().casefold()
    if needle:
        db.create_function("history_match", 1, lambda value: int(needle in (value or "").casefold()))
        clauses.append("(history_match(c.name) OR history_match(q.recipient) OR history_match(q.sender) OR history_match(q.subject))")
    for field, op, index in (("start", ">=", 0), ("end", "<", 1)):
        if body.get(field):
            _, bounds = period(dict(body, start=body[field], end=body[field]))
            clauses.append("coalesce(q.attempted,q.created)" + op + "?")
            args.append(bounds[index])
    if body.get("start") and body.get("end") and args[-2] >= args[-1]:
        raise ValueError("Проверь порядок дат")
    if state in STATES:
        clauses.append("q.state=?")
        args.append(state)
    elif state in ("reply", "without"):
        clauses.append("q.state='sent' AND has_reply=?")
        args.append(int(state == "reply"))
    elif state in OUTCOMES:
        clauses.append("EXISTS(SELECT 1 FROM mail_replies WHERE queue_id=q.id AND kind=?)")
        args.append(state)
    rows = db.execute(f"""SELECT q.id,q.recipient,q.sender,q.subject,q.state,q.result,q.attempted,q.created,
        c.name,cv.filename,cv.digest,cv.size,r.thread_id IS NOT NULL AS has_thread,
        (SELECT group_concat(DISTINCT kind) FROM mail_replies WHERE queue_id=q.id) AS outcomes,
        (q.state='sent' AND (EXISTS(SELECT 1 FROM mail_replies WHERE queue_id=q.id AND kind='reply')
         OR EXISTS(SELECT 1 FROM outreach_events e WHERE {COMPANY_EVENTS} AND {MANUAL_REPLY}))) AS has_reply
        FROM mail_queue q JOIN outreach_companies c ON c.id=q.company
        LEFT JOIN company_alias a ON a.alias=q.company
        LEFT JOIN gmail_receipts r ON r.queue_id=q.id LEFT JOIN mail_cv cv ON cv.queue_id=q.id
        WHERE {" AND ".join(clauses)} ORDER BY q.id DESC LIMIT ?""", (*args, PAGE_SIZE + 1)).fetchall()
    return dict(items=[dict(r) for r in rows[:PAGE_SIZE]],
                next_before=rows[PAGE_SIZE-1]["id"] if len(rows) > PAGE_SIZE else None)
