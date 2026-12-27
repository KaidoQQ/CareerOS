"""Explicit Gmail interview reply. No body reads, background writes or retries."""
import base64
import re
import secrets
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import parseaddr

import httpx

from . import backup, core, interview_slots, mail_accounts, outreach, replies, reply_review

SCHEMA = """CREATE TABLE IF NOT EXISTS interview_confirmations(
    owner INTEGER, account TEXT, mid TEXT, thread TEXT, reference TEXT, receipt TEXT,
    start TEXT, end TEXT, PRIMARY KEY(owner,account,mid))"""
MAIL = "https://gmail.googleapis.com/gmail/v1/users/me/"
REFERENCE = re.compile(r"<[^<>\s]+@[^<>\s]+>")


def choices(db, owner):
    return [dict(row) for row in db.execute("""
        SELECT m.queue_id id,m.message_id mid,c.name,m.checked,h.start,h.end,h.receipt,
               h.reference IS NOT NULL attempted
        FROM mail_replies m JOIN mail_queue q ON q.id=m.queue_id
        JOIN outreach_companies c ON c.id=q.company
        JOIN gmail_accounts a ON q.owner=a.owner AND q.sender=a.address
        JOIN gmail_metadata_access g ON g.vault=a.vault
        JOIN gmail_receipts r ON r.queue_id=q.id
        LEFT JOIN interview_confirmations h ON h.owner=q.owner AND h.account=a.subject AND h.mid=m.message_id
        WHERE q.owner=? AND q.state='sent' AND m.kind='reply'
        ORDER BY (h.reference IS NOT NULL AND h.receipt IS NULL) DESC,
                 m.checked DESC,m.message_id LIMIT 100""", (owner,))]


def target(token, mid, sender):
    with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=10) as client:
        msg = reply_review.metadata(client, mid)
    if not msg or not reply_review.ID.fullmatch(msg.get("threadId") or "") or replies.classify(msg, sender) != "reply":
        raise ValueError("Invalid invitation")
    headers = {}
    for header in msg["payload"]["headers"]:
        key = header["name"].lower()
        if key in ("from", "subject", "message-id"):
            if key in headers or re.search(r"[\r\n\x00]", header["value"]):
                raise ValueError("Invalid headers")
            headers[key] = header["value"]
    recipient = parseaddr(headers.get("from", ""))[1].lower()
    if (not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", recipient, re.ASCII) or
            not headers.get("subject", "").strip() or not REFERENCE.fullmatch(headers.get("message-id", ""))):
        raise ValueError("Invalid headers")
    return dict(sender=sender, recipient=recipient, subject=headers["subject"],
                parent=headers["message-id"], thread=msg["threadId"])


def verify(db, token, saved):
    if not saved:
        raise ValueError("No previous attempt")
    response = httpx.get(MAIL + "threads/" + saved["thread"],
                         headers={"Authorization": "Bearer " + token}, timeout=12,
                         params={"format": "metadata", "metadataHeaders": ["Message-ID"],
                                 "fields": "id,messages(id,labelIds,payload(headers))"})
    thread = response.raise_for_status().json()
    if thread.get("id") != saved["thread"]:
        raise ValueError("Wrong thread")
    for item in thread.get("messages", []):
        mid = item.get("id")
        if "SENT" not in item.get("labelIds", []) or not reply_review.ID.fullmatch(mid or ""):
            continue
        if (saved["receipt"] == mid or (not saved["receipt"] and
                replies.headers_of(item).get("message-id") == saved["reference"])):
            db.execute("UPDATE interview_confirmations SET receipt=? WHERE reference=?", (mid, saved["reference"]))
            return dict(receipt=mid)
    return dict(receipt=None)


def send(db, token, key, destination, value):
    body = value.get("body")
    if (value.get("confirmed") is not True or not isinstance(body, str) or not 1 <= len(body.strip()) <= 8000
            or value.get("target") != destination or (core.DATA / backup.HOLD).exists()):
        raise ValueError("Review reply first")
    checked = interview_slots.prepare(key[0], value)
    if not checked["free"] or any(checked[k] != value.get(k) for k in ("calendar", "start", "end")):
        raise ValueError("Check availability again")
    msg = EmailMessage(policy=SMTP)
    msg["From"], msg["To"], msg["Subject"] = destination["sender"], destination["recipient"], destination["subject"]
    msg["References"] = msg["In-Reply-To"] = destination["parent"]
    ref = f"<{secrets.token_hex(20)}@careeros.invalid>"
    msg["Message-ID"] = ref
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT 1 FROM mail_suppression WHERE lower(recipient)=?", (destination["recipient"],)).fetchone():
        raise ValueError("Suppressed")
    if not db.execute("""INSERT OR IGNORE INTO interview_confirmations
        VALUES(?,?,?,?,?,NULL,?,?)""", (*key, destination["thread"], ref, checked["start"], checked["end"])).rowcount:
        raise ValueError("Already attempted")
    db.commit()
    # Persist the attempt before crossing the send boundary, even on a process crash.
    response = httpx.post(MAIL + "messages/send", headers={"Authorization": "Bearer " + token},
                          json={"raw": raw, "threadId": destination["thread"]}, timeout=20, follow_redirects=False)
    if response.status_code in (400, 401, 403, 404, 429):
        db.execute("DELETE FROM interview_confirmations WHERE reference=?", (ref,))
        db.commit()
        raise ValueError("Gmail rejected")
    result = response.json() if response.status_code == 200 else {}
    mid = result.get("id")
    if result.get("threadId") != destination["thread"] or not reply_review.ID.fullmatch(mid or ""):
        return dict(receipt=None)
    db.execute("UPDATE interview_confirmations SET receipt=? WHERE reference=?", (mid, ref))
    return dict(receipt=mid)


def handle(action, value):
    owner = value.get("owner")
    if type(owner) is not int or not 0 < owner < 2**63:
        raise ValueError("Invalid profile")
    if action == "extract":
        return interview_slots.extract(value)
    if action == "prepare":
        return interview_slots.prepare(owner, value)
    with mail_accounts.LOCK, core.connect() as db:
        outreach.install(db, owner)
        db.execute(SCHEMA)
        if action == "list":
            return dict(items=choices(db, owner))
        mid, queue = value.get("mid"), value.get("id")
        if action not in ("target", "send", "verify") or type(queue) is not int or not any(
                x["mid"] == mid and x["id"] == queue for x in choices(db, owner)):
            raise ValueError("Select a linked reply")
        account = replies.receipt(owner, queue)
        key = owner, account["subject"], mid
        saved = db.execute("SELECT * FROM interview_confirmations WHERE owner=? AND account=? AND mid=?", key).fetchone()
        if saved and action != "verify":
            raise ValueError("Already attempted")
        token = mail_accounts.access(account)
        if action == "verify":
            return verify(db, token, saved)
        destination = target(token, mid, account["address"])
        if action == "target":
            return destination
        return send(db, token, key, destination, value)
