"""Translate durable CareerOS records to versioned, profile-local facts."""
from collections import defaultdict
import hashlib
import json
import re
from datetime import datetime, timezone

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS career_events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL,
        job_id TEXT, company INTEGER, queue_id INTEGER, channel TEXT NOT NULL,
        kind TEXT NOT NULL, source TEXT NOT NULL, source_key TEXT NOT NULL,
        occurred REAL, recorded REAL NOT NULL, target TEXT, previous TEXT, stage TEXT,
        version INTEGER NOT NULL DEFAULT 1,
        CHECK(job_id IS NOT NULL OR company IS NOT NULL), UNIQUE(owner,source,source_key))""",
    "CREATE INDEX IF NOT EXISTS career_time ON career_events(owner,occurred DESC,id DESC)",
    "CREATE INDEX IF NOT EXISTS career_job ON career_events(owner,job_id,occurred,id)",
    "CREATE INDEX IF NOT EXISTS career_company ON career_events(owner,company,occurred,id)",
)
COLUMNS = "owner,job_id,company,queue_id,channel,kind,source,source_key,occurred,recorded,target"
INSERT = f"INSERT INTO career_events({COLUMNS}) VALUES(?,?,?,?,?,?,?,?,?,?,?)"
STAGES = ("found", "saved", "applied", "replied", "interview", "offer", "rejected")
DIRECTORY = dict(new="found", saved="saved", contacted="applied", replied="replied",
                 interview="interview", offer="offer", rejected="rejected")


def timestamp(value):
    try:
        date = datetime.fromisoformat(value)
        return (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).timestamp()
    except (ValueError, TypeError, OSError, OverflowError):
        return None


def evidence_job(value):
    try:
        job = json.loads(value).get("job_id")
    except (ValueError, TypeError, AttributeError):
        return None
    return job if isinstance(job, str) and job else None


def sync(db, owner, now):
    """Import missing facts under the caller's lock. Never read mail bodies."""
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    seen = {(s, k) for s, k in db.execute(
        "SELECT source,source_key FROM career_events WHERE owner=?", (owner,))}
    pending = []

    def add(source, key, channel, kind, when, target=None, *, job=None, company=None, queue=None):
        key = str(key)
        if (source, key) in seen or not (job or company):
            return
        seen.add((source, key))
        pending.append((owner, job, company, queue, channel, kind, source, key, when, now, target))

    companies = dict(db.execute("SELECT job_id,company FROM outreach_sources"))
    canonical = dict(db.execute("SELECT alias,target FROM company_alias"))
    job_company = dict(db.execute("SELECT job_id,company FROM directory_sources"))
    jobs = {r["id"]: r for r in db.execute("SELECT id,created,status FROM jobs")}
    # The catalog is shared. Only the primary applicant owns legacy website actions.
    related = {r[0] for r in db.execute("SELECT job_id FROM review_cards WHERE owner=?", (owner,))}
    submitted = set()
    contacts = defaultdict(dict)

    def contact(company, job, when):
        if company and when is not None:
            root = job_company.get(job, canonical.get(company, company))
            contacts[root][job] = min(when, contacts[root].get(job, when))

    for job, company, when in db.execute("""SELECT job_id,company,occurred FROM career_events
            WHERE owner=? AND source='manual' AND target='applied'""", (owner,)):
        contact(company, job, when)
    if "application_attempts" in tables:
        for attempt, job, state, updated, worker in db.execute("""SELECT attempt_id,job_id,state,updated,worker_id
                FROM application_attempts WHERE owner=? AND state IN ('submitted','uncertain','failed','cancelled')""",
                                                     (owner,)):
            related.add(job)
            if worker == "gmail-import":
                submitted.add(job)
                continue  # The dated mail receipt below is the single source for the board.
            if state == "submitted":
                submitted.add(job)
                contact(companies.get(job), job, updated)
            if worker == "legacy" and state == "submitted":
                # Startup reconciliation assigns its own time and attempt ID to
                # an old projection. Do not treat either as a new submission.
                add("legacy", job, "site", state, None, "applied", job=job, company=companies.get(job))
                continue
            add("attempt", f"{attempt}:{state}", "site", state, updated,
                "applied" if state == "submitted" else None, job=job, company=companies.get(job))
    if owner == 1 and "applications" in tables:
        for job, state, updated in db.execute("SELECT job_id,state,updated FROM applications"):
            if state == "submitted" and job not in submitted:
                submitted.add(job)
                contact(companies.get(job), job, updated)
                add("legacy", job, "site", state, updated, "applied", job=job, company=companies.get(job))

    links = {}
    sent = set()
    for q in db.execute("""SELECT q.id,q.company,q.state,q.attempted,q.created,d.evidence
            FROM mail_queue q LEFT JOIN outreach_drafts d ON d.revision=q.revision
            AND d.owner=q.owner AND d.company=q.company WHERE q.owner=?""", (owner,)):
        key, company, state = q["id"], q["company"], q["state"]
        job = evidence_job(q["evidence"])
        if job and state in ("sent", "unknown", "cancelled", "blocked"):
            related.add(job)
        link = dict(job=job, company=company, queue=key)
        if state == "sent":
            links[key] = link
            sent.add(company)
            contact(company, job, q["attempted"])
        if state in ("sent", "unknown", "cancelled", "blocked"):
            add("mail", f"{key}:{state}", "email", state, q["attempted"] or q["created"],
                "applied" if state == "sent" else None, **link)

    for key, mid, kind, checked in db.execute("""SELECT m.queue_id,m.message_id,m.kind,m.checked
            FROM mail_replies m JOIN mail_queue q ON m.queue_id=q.id WHERE q.owner=?""", (owner,)):
        if key not in links or kind == "ignored":
            continue
        digest = hashlib.sha256(str(mid).encode()).hexdigest()
        # Wait for a decision on uncertain messages before importing the outcome.
        code = f"{key}:{digest}"
        if ("gmail", code) in seen:
            continue
        if kind == "uncertain":
            continue
        add("gmail", code, "email", kind, checked, "replied" if kind == "reply" else None, **links[key])

    for cid, company, state, note, created in db.execute("""SELECT id,company,state,note,created
            FROM outreach_events WHERE owner=? ORDER BY created,id""", (owner,)):
        # Delivery and Gmail write projections into the directory. Their canonical
        # records above have stronger linkage and must count only once.
        if state == "contacted" and company in sent and note.startswith("Gmail · "):
            continue
        match = re.fullmatch(r"Gmail · #([0-9]{1,19})", note)
        if state == "replied" and match and int(match[1]) in links:
            continue
        # Attribute company-level outcomes only when a single prior contact
        # can explain them. Never fan an offer out to every job at a company.
        job = None
        if state in ("replied", "interview", "offer", "rejected"):
            root = canonical.get(company, company)
            eligible = [j for j, when in contacts[root].items() if when <= created]
            if len(eligible) == 1:
                job = eligible[0]
        if state == "contacted":
            contact(company, None, created)
        add("directory", cid, "manual", state, created, DIRECTORY.get(state), job=job, company=company)

    related.update(r[0] for r in db.execute("""SELECT job_id FROM career_events
        WHERE owner=? AND job_id IS NOT NULL""", (owner,)))
    for job, data in jobs.items():
        if owner != 1 and job not in related:
            continue
        link = dict(job=job, company=companies.get(job))
        add("catalog", job, "catalog", "found", timestamp(data["created"]), "found", **link)
        if owner == 1 and data["status"] == "applied" and job not in submitted:
            # There is no timestamp for an old manual status. Never use import time as send time.
            add("job_status", job, "manual", "applied", None, "applied", **link)
    db.executemany(INSERT, pending)
