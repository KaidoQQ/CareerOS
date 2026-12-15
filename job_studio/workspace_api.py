"""Token-protected read models for the local Studio UI and single-vacancy clients."""

import hashlib
from datetime import datetime, timedelta, timezone

from . import core, filter_review
from .applications import applicant
from .read_api import table_exists


class Conflict(ValueError):
    """The client must reload the selected vacancy before another write."""


def bootstrap(owner):
    cfg = filter_review.profile(owner)
    with core.connect() as db:
        profiles = [dict(r) for r in db.execute("SELECT id,name FROM review_profiles ORDER BY id")]
    return {"settings": core.settings(), "applicant": applicant(),
            "search": {"owner": owner, "config": cfg, "profiles": profiles}}


def revisions(owner):
    # Polling only needs the profile generation, never a CV, letter or list of matches.
    with core.connect() as db:
        filter_review._schema(db)
        db.execute("BEGIN")
        jobs = db.execute("SELECT jobs FROM studio_revisions WHERE id=1").fetchone()[0]
        profiles = db.execute("""SELECT id,name,CASE WHEN id=? THEN config END
                                 FROM review_profiles ORDER BY id""", (owner,)).fetchall()
    if not any(row["id"] == owner for row in profiles):
        raise filter_review.MissingProfile()
    digest = hashlib.sha256()
    for row in profiles:
        digest.update(repr(tuple(row)).encode())
    for name in ("applicant.json", "settings.json"):
        try:
            stat = (core.DATA / name).stat()
            digest.update(f"{name}/{stat.st_mtime_ns}/{stat.st_size}".encode())
        except FileNotFoundError:
            pass
    return {"revision": jobs, "profile_revision": digest.hexdigest()[:24]}


def page(owner, scope="matches", query="", status="", days="", offset=0, limit=20):
    if scope not in ("all", "matches") or offset < 0 or not 1 <= limit <= 50:
        raise ValueError("Invalid scope, offset or limit (1..50)")
    if days not in ("", "1", "7"):
        raise ValueError("Invalid freshness filter")
    with core.connect() as db:
        filter_review._schema(db)
        db.execute("BEGIN")
        cfg = filter_review._profile(db, owner)
        matches = filter_review.matching_jobs(db, cfg)
        stats = dict(db.execute("""SELECT count(*) AS total,
            count(CASE WHEN status='draft' AND length(draft)>0 THEN 1 END) AS draft,
            count(CASE WHEN status='reviewed' THEN 1 END) AS reviewed FROM jobs""").fetchone())
        # Preserve the match rank from the search profile; archive ordering is independent.
        if scope == "matches":
            now = datetime.now(timezone.utc)
            def visible(job):
                if days:
                    date = core.normalize_date(job["published_at"])
                    if not date or not (now - timedelta(days=int(days)) <
                                        datetime.fromisoformat(date) <= now):
                        return False
                return ((not status or job["status"] == status) and
                        query.casefold() in " ".join(job[k] or "" for k in ("title", "company", "source")).casefold())
            filtered = [job for job in matches if visible(job)]
            total = len(filtered)
            jobs = filtered[offset:offset+limit]
        else:
            db.create_function("casefold", 1, str.casefold, deterministic=True)
            filters, params = [], []
            if query:
                filters.append("instr(casefold(coalesce(title,'')||' '||coalesce(company,'')||' '||coalesce(source,'')),?)>0")
                params.append(query.casefold())
            if status:
                filters.append("status=?")
                params.append(status)
            if days:
                filters.append("julianday(published_at)>julianday('now',?) AND julianday(published_at)<=julianday('now')")
                params.append(f"-{days} days")
            where = " WHERE " + " AND ".join(filters) if filters else ""
            total = db.execute("SELECT count(*) FROM jobs"+where, params).fetchone()[0] if filters else stats["total"]
            jobs = [dict(r) for r in db.execute(
                "SELECT id,title,company,location,work_mode,source,status,published_at,created FROM jobs"
                + where + " ORDER BY " + core.NEWEST_ORDER + ", id LIMIT ? OFFSET ?", [*params, limit, offset])]
    return {"jobs": jobs, "stats": stats, "matched_total": len(matches), "total": total,
            "next_offset": offset + limit if offset + limit < total else None}


def vacancy(job_id):
    from . import attempts
    with core.connect() as db:
        db.execute("BEGIN")
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise ValueError("Vacancy not found")
        previous = db.execute("SELECT * FROM applications WHERE job_id=?", (job_id,)).fetchone() if table_exists(db, "applications") else None
        attempt = attempts.current_for_job(db, job_id)
        history = [dict(r) for r in db.execute("""SELECT amount,observed_at FROM salary_history
            WHERE job_id=? ORDER BY id DESC LIMIT 20""", (job_id,))]
        return {"job": {**dict(row), "salary_history": history}, "applications": [dict(previous)] if previous else [], "attempt": attempt}


def save_letter(job_id, draft, status, revision):
    if type(revision) is not int or revision < 0:
        raise ValueError("Read the vacancy first and supply its revision")
    if not isinstance(draft, str) or status not in ("new", "draft", "reviewed", "applied", "archived"):
        raise ValueError("Invalid letter or status")
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status,revision FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise ValueError("Vacancy not found")
        if row["revision"] != revision:
            raise Conflict("Letter revision changed. Reload this vacancy before saving.")
        previous = db.execute("SELECT state FROM applications WHERE job_id=?", (job_id,)).fetchone() if table_exists(db, "applications") else None
        if row["status"] == "applied" or (previous and previous["state"] not in ("failed", "cancelled")):
            raise Conflict("Application active, already sent, or awaiting verification")
        db.execute("UPDATE jobs SET draft=?,status=? WHERE id=?", (draft, status, job_id))
        return {"ok": True, "revision": db.execute("SELECT revision FROM jobs WHERE id=?", (job_id,)).fetchone()[0]}


def queue_jobs(ids):
    if not isinstance(ids, list) or not 1 <= len(ids) <= 400 or not all(isinstance(i, str) for i in ids):
        raise ValueError("Supply 1..400 vacancy IDs")
    with core.connect() as db:
        return {"jobs": [dict(r) for r in db.execute(
            "SELECT id,title,published_at FROM jobs WHERE status NOT IN ('applied','archived') AND id IN ("
            + ",".join("?" for _ in ids) + ") ORDER BY published_at DESC,id", ids)]}

