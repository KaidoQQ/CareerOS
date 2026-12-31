"""SQLite lifecycle, migrations, deduplication and transactional vacancy writes."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import operations, job_history, linkedin, workplace
from .vacancy_identity import canonical, normalize_date


@contextmanager
def connect(data_dir):
    data_dir.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(data_dir / "jobs.sqlite3", timeout=20)
    db.row_factory = sqlite3.Row
    try:
        from . import backup
        markers = {row[0] for row in db.execute("""SELECT name FROM sqlite_master
            WHERE name IN ('jobs','vacancy_urls','studio_revisions','letter_cache',
                           'jobs_profile_date','clear_operations','market_first','salary_unlisted')""")}
        if "jobs" in markers and len(markers) < 8:
            backup.snapshot(data_dir, "migration")
        if "vacancy_urls" not in markers:
            initialize_jobs(db)
        if "studio_revisions" not in markers:
            initialize_revisions(db)
        if "letter_cache" not in markers:
            job_history.install(db)
        if "jobs_profile_date" not in markers:
            install_search(db)
        if "clear_operations" not in markers:
            operations.install(db)
        if "market_first" not in markers:
            from . import market_trends
            market_trends.install(db)
        if "salary_unlisted" not in markers:
            job_history.install_availability(db)
        with db:
            yield db
    finally:
        db.close()


def initialize_jobs(db):
    """Upgrade existing databases atomically while retaining job and application IDs."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='vacancy_urls'").fetchone():
            return
        db.execute("""CREATE TABLE jobs_upgrade (
            id TEXT PRIMARY KEY, title TEXT, company TEXT, url TEXT,
            source TEXT, description TEXT, location TEXT, created TEXT,
            draft TEXT DEFAULT '', status TEXT DEFAULT 'new', error TEXT DEFAULT '',
            published_at TEXT DEFAULT '', expires_at TEXT DEFAULT '', work_mode TEXT DEFAULT '',
            external_key TEXT UNIQUE)""")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='jobs'").fetchone():
            columns = ", ".join(r[1] for r in db.execute("PRAGMA table_info(jobs)"))
            db.execute(f"INSERT INTO jobs_upgrade ({columns}) SELECT {columns} FROM jobs")
            db.execute("DROP TABLE jobs")
        db.execute("ALTER TABLE jobs_upgrade RENAME TO jobs")
        db.execute("CREATE TABLE vacancy_urls (url TEXT PRIMARY KEY, job_id TEXT NOT NULL)")
        db.execute("INSERT INTO vacancy_urls SELECT url,id FROM jobs WHERE url IS NOT NULL")


def initialize_revisions(db):
    """Cover every writer, including collectors and older clients, in its own transaction."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='studio_revisions'").fetchone():
            return
        db.execute("ALTER TABLE jobs ADD COLUMN revision INTEGER NOT NULL DEFAULT 0")
        db.execute("CREATE TABLE studio_revisions(id INTEGER PRIMARY KEY, jobs INTEGER NOT NULL)")
        db.execute("INSERT INTO studio_revisions VALUES(1,0)")
        for event in ("INSERT", "DELETE"):
            db.execute(f"""CREATE TRIGGER jobs_revision_{event} AFTER {event} ON jobs BEGIN
                UPDATE studio_revisions SET jobs=jobs+1 WHERE id=1; END""")
        fields = ("draft", "status", "error", "title", "company", "url", "source", "description",
                  "location", "published_at", "created", "expires_at", "work_mode", "external_key")
        changed = " OR ".join(f"NEW.{field} IS NOT OLD.{field}" for field in fields)
        db.execute(f"""CREATE TRIGGER jobs_revision_update AFTER UPDATE OF {','.join(fields)} ON jobs
            WHEN {changed} BEGIN
            UPDATE studio_revisions SET jobs=jobs+1 WHERE id=1;
            UPDATE jobs SET revision=OLD.revision+1 WHERE id=NEW.id; END""")


def job_at_url(db, url):
    return db.execute("""SELECT jobs.* FROM vacancy_urls JOIN jobs ON jobs.id=vacancy_urls.job_id
                         WHERE vacancy_urls.url=?""", (canonical(url),)).fetchone()


# SQLite normalizes ISO offsets and both timestamp separators to UTC in julianday.
# Empty and legacy NULL expiry mean the source supplied no deadline.
OPEN_DEADLINE = "(COALESCE(expires_at,'')='' OR julianday(expires_at)>julianday('now'))"


NEWEST_ORDER = (
    "CASE WHEN published_at='' THEN 1 ELSE 0 END, published_at DESC, created DESC"
)


PROFILE_DATE = "julianday(COALESCE(NULLIF(published_at,''),created))"


def install_search(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='jobs_profile_date'").fetchone():
            return
        # Preserve unparseable legacy values. Normalize structured city data once.
        rows = db.execute("SELECT id,location FROM jobs WHERE substr(location,1,1) IN ('[','{')").fetchall()
        for row in rows:
            city = workplace.city_label(row["location"])
            if city:
                db.execute("UPDATE jobs SET location=? WHERE id=?", (city, row["id"]))
        db.execute(f"CREATE INDEX IF NOT EXISTS jobs_newest ON jobs({NEWEST_ORDER}, id)")
        db.execute(f"CREATE INDEX IF NOT EXISTS jobs_status_newest ON jobs(status, {NEWEST_ORDER}, id)")
        db.execute("CREATE INDEX IF NOT EXISTS jobs_published ON jobs(julianday(published_at))")
        db.execute(f"CREATE INDEX jobs_profile_date ON jobs({PROFILE_DATE} DESC, id, status, expires_at, work_mode, location, title)")


def put_many(connect, jobs, stop=None):
    """Return (id, inserted) in input order. Never hold a write lock during network I/O."""
    results = []
    with connect() as db:
        for index in range(0, len(jobs), 25):
            if stop and stop.is_set():
                break
            with db:
                db.execute("BEGIN IMMEDIATE")
                for job in jobs[index:index+25]:
                    results.append(_upsert(db, job))
    return results


def _upsert(db, job):
    """Prefer a publisher-scoped requisition ID, then an exact canonical URL.
    Title, employer and location alone never identify a vacancy.
    """
    job = {**job, "location": workplace.city_label(job.get("location"))}
    identity = canonical(job["url"])
    external_id = job.get("external_id")
    parts = urlsplit(identity)
    scope = parts.path.strip("/").split("/")[0] if parts.hostname in ("jobs.ashbyhq.com", "apply.workable.com") else job["company"].strip().casefold()
    external = None
    if isinstance(external_id, (str, int)) and str(external_id).strip():
        external = json.dumps([parts.hostname, scope, str(external_id).strip()], ensure_ascii=False)
    existing = db.execute("SELECT * FROM jobs WHERE external_key=?", (external,)).fetchone()
    if existing is None:
        by_url = job_at_url(db, identity)
        if by_url and (not external or by_url["external_key"] in (None, external)):
            existing = by_url
    key = existing["id"] if existing else hashlib.sha256((external or identity).encode()).hexdigest()[:24]
    db.execute("INSERT INTO vacancy_urls VALUES (?,?) ON CONFLICT(url) DO UPDATE SET job_id=excluded.job_id",
               (identity, key))
    from . import market_trends
    if existing:
        market_trends.observe(db, existing)
        if job["source"] == linkedin.SOURCE and linkedin.job_url(identity):
            for column in ("company", "location", "work_mode", "description"):
                if not existing[column] and job.get(column):
                    db.execute(f"UPDATE jobs SET {column}=? WHERE id=?", (job[column], key))
        db.execute("UPDATE jobs SET external_key=COALESCE(external_key,?),url=? WHERE id=?", (external, identity, key))
        for column in ("published_at", "expires_at"):
            value = normalize_date(job.get(column))
            if value:
                db.execute(
                    f"UPDATE jobs SET {column}=? WHERE id=?",
                    (value, existing["id"]),
                )
        if job["source"] == existing["source"] and job["source"] != linkedin.SOURCE:
            for column in ("title", "description"):
                value = job.get(column)
                if value and value.strip() and value != existing[column]:
                    db.execute(f"UPDATE jobs SET {column}=? WHERE id=?", (value, key))
        job_history.observe(db, key, job)
        return key, False
    cur = db.execute(
        "INSERT INTO jobs (id,title,company,url,source,description,location,created,published_at,expires_at,work_mode,external_key) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            key,
            job["title"],
            job["company"],
            identity,
            job["source"],
            job["description"],
            job["location"],
            datetime.now(timezone.utc).isoformat(),
            normalize_date(job.get("published_at")),
            normalize_date(job.get("expires_at")),
            job.get("work_mode", ""),
            external,
        ),
    )
    job_history.observe(db, key, job)
    market_trends.observe(db, {"id": key, "title": job["title"], "description": job["description"]})
    return key, cur.rowcount > 0


DRAFT_ELIGIBLE = f"""status='new' AND draft='' AND {OPEN_DEADLINE}
    AND NOT EXISTS (SELECT 1 FROM draft_retry r WHERE r.job_id=jobs.id
                    AND r.next_attempt_at>CAST(strftime('%s','now') AS INTEGER))"""


def _eligible(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='applications'").fetchone():
        return DRAFT_ELIGIBLE + " AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.job_id=jobs.id)"
    return DRAFT_ELIGIBLE


def draft_ids(db, limit):
    rows = db.execute(
        f"SELECT id FROM jobs WHERE {_eligible(db)} ORDER BY {NEWEST_ORDER}, id LIMIT ?",
        (limit,),
    )
    return [row[0] for row in rows]


def draft_candidate(db, job_id):
    return db.execute(
        f"SELECT * FROM jobs WHERE id=? AND {_eligible(db)}", (job_id,)
    ).fetchone()


def save_generated_draft(db, job_id, draft, revision=None):
    # Recheck after the model call so a manual draft or closed job wins the race.
    saved = db.execute(
        f"""UPDATE jobs SET draft=?,status='draft',error='' WHERE id=? AND {_eligible(db)}
            AND (? IS NULL OR revision=?)""", (draft, job_id, revision, revision))
    if saved.rowcount:
        db.execute("DELETE FROM draft_retry WHERE job_id=?", (job_id,))
    return saved.rowcount


def save_draft_error(db, job_id, message):
    changed = db.execute(
        f"UPDATE jobs SET error=? WHERE id=? AND {_eligible(db)}", (message, job_id))
    if changed.rowcount:
        db.execute("INSERT OR REPLACE INTO draft_retry VALUES (?,CAST(strftime('%s','now') AS INTEGER)+120)", (job_id,))


def needs_details(db, url):
    existing = job_at_url(db, url)
    if not existing:
        return True
    return db.execute(
        """SELECT 1 FROM job_salary WHERE job_id=?
           AND checked_at <= datetime('now','-1 day')""", (existing["id"],)
    ).fetchone() is not None
