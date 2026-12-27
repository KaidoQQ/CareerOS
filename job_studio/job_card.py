"""Read-only, profile-scoped job timeline. Titles are never identifiers."""
from . import core, filter_review
from .read_api import table_exists


def card(owner, job_id):
    if type(owner) is not int or owner < 1 or not isinstance(job_id, str) or not job_id:
        raise ValueError("Invalid job or profile")
    filter_review.profile(owner)
    with core.connect() as db:
        db.execute("BEGIN")
        job = db.execute("SELECT id,revision,status FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not job:
            raise ValueError("Vacancy not found")
        result = dict(id=job_id, owner=owner, cv=None, attempts=[], mail=[])
        if owner == 1:
            result.update(status=job["status"], revision=job["revision"])
        if table_exists(db, "resumes"):
            cv = db.execute("""SELECT job_id,revision FROM resumes
                WHERE owner=? AND job_id IN ('',?) ORDER BY job_id<>'' DESC LIMIT 1""",
                (owner, job_id)).fetchone()
            if cv:
                result["cv"] = dict(source="tailored" if cv[0] else "base", revision=cv[1])
        has_attempts = table_exists(db, "application_attempts")
        if has_attempts:
            result["attempts"] = [dict(row) for row in db.execute("""
                SELECT attempt_id,state,stage,updated,effect_possible FROM application_attempts
                WHERE owner=? AND job_id=? ORDER BY updated DESC,attempt_id DESC LIMIT 20""",
                (owner, job_id))]
        if (owner == 1 and not result["attempts"] and table_exists(db, "applications")
                and not (has_attempts and db.execute(
                    "SELECT 1 FROM application_attempts WHERE job_id=?", (job_id,)).fetchone())):
            legacy = db.execute("SELECT state,updated FROM applications WHERE job_id=?", (job_id,)).fetchone()
            if legacy:
                result["attempts"].append(dict(legacy))
        if all(table_exists(db, name) for name in ("mail_queue", "outreach_drafts", "gmail_receipts")):
            result["mail"] = _mail(db, owner, job_id)
        return result


def _mail(db, owner, job_id):
    # A company can have multiple roles. Only the exact saved draft revision
    # supplies a link. Do not infer it from the company's current best match.
    rows = db.execute("""
        SELECT q.id,q.state,q.subject,q.revision,coalesce(q.attempted,q.created) AS created,
               g.message_id,g.thread_id,g.received
        FROM mail_queue q JOIN outreach_drafts d
          ON d.revision=q.revision AND d.owner=q.owner AND d.company=q.company
        LEFT JOIN gmail_receipts g ON g.queue_id=q.id
        WHERE q.owner=? AND CASE WHEN json_valid(d.evidence)
            THEN json_extract(d.evidence,'$.job_id') END=?
        ORDER BY q.id DESC LIMIT 20""", (owner, job_id))
    items = {row["id"]: dict(row, replies=[]) for row in rows}
    if not items:
        return []
    ids = ",".join("?" for _ in items)
    if table_exists(db, "mail_replies"):
        for key, kind, count, last in db.execute(f"""SELECT queue_id,kind,count(*),max(checked)
                FROM mail_replies WHERE queue_id IN ({ids}) GROUP BY queue_id,kind
                ORDER BY max(checked) DESC""", tuple(items)):
            items[key]["replies"].append(dict(kind=kind, count=count, checked=last))
    if table_exists(db, "gmail_reply_topics") and table_exists(db, "mail_replies"):
        for key, topic, count in db.execute(f"""SELECT m.queue_id,coalesce(t.correction,t.predicted),count(*)
                FROM mail_replies m JOIN gmail_reply_topics t USING(queue_id,message_id)
                WHERE m.queue_id IN ({ids}) AND m.kind NOT IN ('bounce','ignored')
                GROUP BY 1,2 ORDER BY 1,2""", tuple(items)):
            items[key].setdefault("topics", {})[topic] = count
    if table_exists(db, "mail_cv"):
        for key, filename, digest in db.execute(
                f"SELECT queue_id,filename,digest FROM mail_cv WHERE queue_id IN ({ids})", tuple(items)):
            items[key]["attachment"] = dict(filename=filename, digest=digest)
    return list(items.values())
