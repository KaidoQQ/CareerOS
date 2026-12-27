"""Reconcile one explicitly selected Gmail message with a primary-profile vacancy."""
from email.utils import getaddresses
from hashlib import sha256
import re
import time

import httpx

from . import attempts, core, mail_accounts, outreach, reply_review


def account(db):
    row = db.execute("""SELECT a.* FROM gmail_accounts a
        JOIN gmail_metadata_access m ON m.vault=a.vault WHERE a.owner=1""").fetchone()
    if not row:
        raise ValueError("Connect Gmail with metadata access for the primary profile")
    return row


def verify(row, mid, recipient):
    with mail_accounts.LOCK:
        token = mail_accounts.access(row)
    try:
        with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=8) as client:
            msg = reply_review.fetch(client, "/" + mid, format="metadata",
                                     metadataHeaders=("From", "To"),
                                     fields="id,labelIds,payload(headers)")
    except httpx.HTTPError:
        raise ValueError("Gmail unavailable. No changes made.") from None
    labels = set((msg or {}).get("labelIds", []))
    if not msg or msg.get("id") != mid or "SENT" not in labels or labels & {"DRAFT", "TRASH", "SPAM"}:
        raise ValueError("Message not found in Gmail Sent")
    headers = msg.get("payload", {}).get("headers", [])

    def addresses(name):
        values = [item["value"] for item in headers if item["name"].lower() == name]
        return [addr.lower() for _, addr in getaddresses(values)]

    if addresses("from") != [row["address"].lower()] or addresses("to") != [recipient]:
        raise ValueError("Gmail sender or recipient mismatch")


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
    verify(row, mid, recipient.lower())
    receipt = sha256((row["subject"] + ":" + mid).encode()).hexdigest()
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if account(db)["vault"] != row["vault"]:
            raise ValueError("Gmail account changed")
        attempts.ensure_schema(db)
        db.execute("""CREATE TABLE IF NOT EXISTS external_gmail_applications(
            receipt TEXT PRIMARY KEY, job_id TEXT UNIQUE NOT NULL, attempt_id TEXT NOT NULL)""")
        prior = db.execute("SELECT job_id FROM external_gmail_applications WHERE receipt=?", (receipt,)).fetchone()
        if prior:
            if prior["job_id"] != job_id:
                raise ValueError("Message already linked to another vacancy")
            return {"ok": True, "linked": False}
        job = db.execute("SELECT status,url FROM jobs WHERE id=?", (job_id,)).fetchone()
        current = attempts.current_for_job(db, job_id)
        legacy = db.execute("SELECT state FROM applications WHERE job_id=?", (job_id,)).fetchone()
        if (not job or job["status"] == "applied"
                or any(item and item["state"] not in ("failed", "cancelled") for item in (current, legacy))):
            raise ValueError("Vacancy unavailable, active, sent or awaiting verification")
        now = time.time()
        note = "Gmail Sent verified · delivery unconfirmed"
        aid = attempts._insert(db, job_id, 1, "external-gmail", "submitted", note,
                               job["url"], now, stage="gmail_sent", effect=True)
        db.execute("INSERT INTO external_gmail_applications VALUES(?,?,?)", (receipt, job_id, aid))
        attempts._project(db, job_id, "submitted", note, job["url"], now)
        attempts._event(db, job_id, "submitted", note, job["url"], now)
    attempts._notify()
    return {"ok": True, "linked": True}
