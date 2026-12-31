"""Token-protected read models for the local Studio UI and single-vacancy clients."""

import hashlib

from . import core, filter_review, list_pages
from .applicant_profile import applicant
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


def page(owner, scope="matches", query="", status="", days="", offset=0, limit=20, cursor=""):
    if scope not in ("all", "matches") or offset < 0 or not 1 <= limit <= 50:
        raise ValueError("Invalid scope, offset or limit (1..50)")
    if days not in ("", "1", "7"):
        raise ValueError("Invalid freshness filter")
    with core.connect() as db:
        filter_review._schema(db)
        db.execute("BEGIN")
        cfg = filter_review._profile(db, owner)
        result = list_pages.page(db, cfg, owner, scope, query, status, days, offset, limit, cursor)
        stats = dict(db.execute("""SELECT
            (SELECT count(*) FROM jobs) AS total,
            (SELECT count(*) FROM jobs WHERE status='draft' AND length(draft)>0) AS draft,
            (SELECT count(*) FROM jobs WHERE status='reviewed') AS reviewed""").fetchone())
    return {**result, "stats": stats}


def vacancy(job_id):
    from . import attempts
    with core.connect() as db:
        db.execute("BEGIN")
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise MissingVacancy("Vacancy not found")
        previous = db.execute("SELECT * FROM applications WHERE job_id=?", (job_id,)).fetchone() if table_exists(db, "applications") else None
        attempt = attempts.current_for_job(db, job_id)
        history = [dict(r) for r in db.execute("""SELECT amount,observed_at FROM salary_history
            WHERE job_id=? ORDER BY id DESC LIMIT 20""", (job_id,))]
        archived = bool(history and db.execute("SELECT 1 FROM salary_unlisted WHERE job_id=?", (job_id,)).fetchone())
        return {"job": {**dict(row), "salary_history": history, "salary_archived": archived}, "applications": [dict(previous)] if previous else [], "attempt": attempt}


class MissingVacancy(ValueError):
    pass


UNCHANGED = object()


def save_letter(job_id, draft, status, revision):
    if type(revision) is not int or revision < 0:
        raise ValueError("Read the vacancy first and supply its revision")
    if (draft is not UNCHANGED and not isinstance(draft, str)) or status not in ("new", "draft", "reviewed", "applied", "archived"):
        raise ValueError("Invalid letter or status")
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status,revision,draft FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise MissingVacancy("Vacancy not found")
        if draft is UNCHANGED:
            draft = row["draft"]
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
