"""Reconcile one explicitly selected Gmail message with a primary-profile vacancy."""
from email.utils import getaddresses
from hashlib import sha256
import json
import re
import time

import httpx

from . import attempts, core, mail_accounts, outreach, reply_review, vacancy_store


def account(db):
    row = db.execute("""SELECT a.* FROM gmail_accounts a
        JOIN gmail_metadata_access m ON m.vault=a.vault WHERE a.owner=1""").fetchone()
    if not row:
        raise ValueError("Connect Gmail with metadata access for the primary profile")
    return row


def read_sent(client, row, mid, recipient=None):
    if not isinstance(mid, str) or not re.fullmatch("[a-fA-F0-9]{10,32}", mid):
        raise ValueError("Invalid Gmail message ID")
    msg = reply_review.fetch(client, "/" + mid, format="metadata",
                             metadataHeaders=("From", "To", "Subject"),
                             fields="id,threadId,internalDate,labelIds,payload(headers)")
    labels = set((msg or {}).get("labelIds", []))
    if not msg or msg.get("id") != mid or "SENT" not in labels or labels & {"DRAFT", "TRASH", "SPAM"}:
        return None
    headers = msg.get("payload", {}).get("headers", [])

    def addresses(name):
        values = [item["value"] for item in headers if item["name"].lower() == name]
        return [addr.lower() for _, addr in getaddresses(values)]

    to = addresses("to")
    if (addresses("from") != [row["address"].lower()] or len(to) != 1
            or not re.fullmatch(r"[^@\s,<>]+@[^@\s,<>]+", to[0])
            or (recipient and to != [recipient.lower()])):
        return None
    thread = msg.get("threadId")
    sent = int(msg.get("internalDate") or 0) / 1000
    if not thread or not reply_review.ID.fullmatch(thread) or not 0 < sent <= time.time()+300:
        raise ValueError("Missing or invalid Gmail timestamp or thread")
    subject = next((h["value"] for h in headers if h["name"].lower() == "subject"), "")
    return dict(mid=mid, thread=thread, sent=sent, subject=subject[:500], recipient=to[0])


def link(body):
    if type(body.get("owner")) is not int or body["owner"] != 1 or body.get("confirmed") is not True:
        raise ValueError("Confirm the exact vacancy and sent message for the primary profile")
    mid, recipient, job_id = (body.get(k) for k in ("message_id", "recipient", "job_id"))
    if not all(isinstance(v, str) and v for v in (mid, recipient, job_id)):
        raise ValueError("Missing Gmail receipt or vacancy")
    if not re.fullmatch("[a-fA-F0-9]{10,32}", mid) or not re.fullmatch(r"[^@\s,<>]+@[^@\s,<>]+", recipient):
        raise ValueError("Invalid Gmail message ID or recipient")
    with core.connect() as db:
        outreach.install(db, 1)
        row = account(db)
        if not db.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone():
            raise ValueError("Vacancy not found")
    mid = mid.lower()
    with mail_accounts.LOCK:
        token = mail_accounts.access(row)
    try:
        with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=8) as client:
            record = read_sent(client, row, mid, recipient)
    except httpx.HTTPError:
        raise ValueError("Gmail unavailable. No changes made.") from None
    if not record:
        raise ValueError("Check Gmail Sent, sender and recipient")
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        result = register(db, row, record, job_id=job_id)
    attempts._notify()
    return dict(ok=True, linked=bool(result))


def register(db, row, record, *, job_id=None, vacancy=None, attachment=None):
    """Caller owns the write transaction. Never insert into the sendable queue states."""
    mid = record["mid"]
    receipt = sha256((row["subject"] + ":" + mid).encode()).hexdigest()
    if account(db)["vault"] != row["vault"]:
        raise ValueError("Gmail account changed")
    attempts.ensure_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS external_gmail_applications(
        receipt TEXT PRIMARY KEY, job_id TEXT UNIQUE NOT NULL, attempt_id TEXT NOT NULL)""")
    prior = db.execute("SELECT * FROM external_gmail_applications WHERE receipt=?", (receipt,)).fetchone()
    if prior and job_id and prior["job_id"] != job_id:
        raise ValueError("Message already linked to another vacancy")
    if db.execute("""SELECT 1 FROM gmail_receipts r JOIN mail_queue q ON q.id=r.queue_id
            WHERE q.sender=? AND r.message_id=?""", (row["address"], mid)).fetchone():
        if not prior and job_id:
            raise ValueError("Message already tracked by Outreach")
        return None
    sent = record["sent"]
    if prior:
        job_id = prior["job_id"]
    if not job_id:
        if not vacancy or vacancy_store.job_at_url(db, vacancy["url"]):
            raise ValueError("Select the exact existing vacancy")
        job_id, created = vacancy_store._upsert(db, vacancy)
        if not created:
            raise ValueError("Vacancy already exists")
        from datetime import datetime, timezone
        db.execute("UPDATE jobs SET created=? WHERE id=?",
                   (datetime.fromtimestamp(sent, timezone.utc).isoformat(), job_id))
    job = db.execute("SELECT status,url,company FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not job or not outreach.normalize(job["company"] or ""):
        raise ValueError("Missing vacancy or company")
    note = "Gmail Sent verified · delivery unconfirmed"
    if not prior:
        current = attempts.current_for_job(db, job_id)
        legacy = db.execute("SELECT state FROM applications WHERE job_id=?", (job_id,)).fetchone()
        if (not job or job["status"] == "applied"
                or any(item and item["state"] not in ("failed", "cancelled") for item in (current, legacy))):
            raise ValueError("Vacancy unavailable, active, sent or awaiting verification")
        aid = attempts._insert(db, job_id, 1, "gmail-import", "submitted", note,
                               job["url"], sent, stage="gmail_sent", effect=True)
        db.execute("INSERT INTO external_gmail_applications VALUES(?,?,?)", (receipt, job_id, aid))
        attempts._project(db, job_id, "submitted", note, job["url"], sent)
        attempts._event(db, job_id, "submitted", note, job["url"], sent)
    else:
        db.execute("UPDATE application_attempts SET worker_id='gmail-import',updated=? WHERE attempt_id=?",
                   (sent, prior["attempt_id"]))
        attempts._project(db, job_id, "submitted", note, job["url"], sent)
    identity = outreach.normalize(job["company"])
    db.execute("INSERT OR IGNORE INTO outreach_companies(name,identity) VALUES(?,?)", (job["company"], identity))
    db.execute("""INSERT INTO outreach_sources(job_id,company,applied)
        SELECT ?,id,1 FROM outreach_companies WHERE identity=?
        ON CONFLICT(job_id) DO UPDATE SET applied=1""", (job_id, identity))
    cid = db.execute("SELECT company FROM outreach_sources WHERE job_id=?", (job_id,)).fetchone()[0]
    if db.execute("""SELECT 1 FROM mail_queue WHERE owner=1 AND state NOT IN ('cancelled','blocked')
            AND (company=? OR recipient=? COLLATE NOCASE)""", (cid, record["recipient"])).fetchone():
        raise ValueError("Existing contact requires manual review")
    revision = db.execute("""INSERT INTO outreach_drafts(owner,company,version,mode,body,evidence,created)
        VALUES(1,?,'gmail-import','gmail-import','',?,?)""", (cid, json.dumps({"job_id":job_id}), sent)).lastrowid
    key = db.execute("""INSERT INTO mail_queue(owner,company,revision,sender,recipient,subject,state,created,attempted,result)
        VALUES(1,?,?,?,?,?,'sent',?,?,?)""", (cid, revision, row["address"], record["recipient"],
                                               record["subject"], sent, sent, mid)).lastrowid
    db.execute("INSERT INTO gmail_receipts VALUES(?,?,?,?)", (key, mid, record["thread"], sent))
    if attachment:
        db.execute("INSERT INTO mail_cv(queue_id,filename,size) VALUES(?,?,?)", (key, *attachment))
    db.execute("""INSERT INTO outreach_events(owner,company,state,note,created)
                VALUES(1,?,'contacted',?,?)""", (cid, "Gmail · " + record["recipient"], sent))
    return key
