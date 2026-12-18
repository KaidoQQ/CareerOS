"""Explicit Gmail metadata checks for a single receipted conversation."""
import re
import time
from email.utils import parseaddr

import httpx

from . import core, mail_accounts

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS gmail_metadata_access(vault TEXT PRIMARY KEY)",
    """CREATE TABLE IF NOT EXISTS mail_replies(
        queue_id INTEGER, message_id TEXT, kind TEXT, checked REAL,
        PRIMARY KEY(queue_id,message_id))""",
)
HEADERS = ("From", "Auto-Submitted", "X-Autoreply", "X-Autorespond", "Content-Type", "Precedence")


def classify(message, sender):
    labels = set(message.get("labelIds", []))
    if labels.intersection({"SENT", "DRAFT", "SPAM", "TRASH"}):
        return None
    headers = {h["name"].lower(): h["value"].strip().lower()
               for h in message.get("payload", {}).get("headers", [])}
    address = parseaddr(headers.get("from", ""))[1]
    if "@" not in address or address == sender.lower():
        return None
    if (address.split("@")[0] in ("mailer-daemon", "postmaster")
            or "delivery-status" in headers.get("content-type", "")):
        return "bounce"
    if (headers.get("auto-submitted", "no") != "no" or "x-autoreply" in headers
            or "x-autorespond" in headers or headers.get("precedence") in ("bulk", "list", "junk")):
        return "auto"
    return "reply"


def outcomes(db, key):
    return dict(db.execute("SELECT kind,count(*) FROM mail_replies WHERE queue_id=? GROUP BY kind", (key,)))


def check(owner, key, *, include_outcomes=False):
    with mail_accounts.LOCK:
        with core.connect() as db:
            row = db.execute("""SELECT a.*,q.company,r.thread_id,r.message_id
                FROM mail_queue q JOIN gmail_receipts r ON q.id=r.queue_id
                JOIN gmail_accounts a ON q.owner=a.owner AND q.sender=a.address
                JOIN gmail_metadata_access m ON m.vault=a.vault
                WHERE q.owner=? AND q.id=? AND q.state='sent'""", (owner, key)).fetchone()
        if not row or not re.fullmatch(r"[a-zA-Z0-9_-]+", row["thread_id"] or ""):
            raise ValueError("Нужны исходный аккаунт, доступ к метаданным и квитанция Gmail")
        token = mail_accounts.access(row)
        response = httpx.get("https://gmail.googleapis.com/gmail/v1/users/me/threads/" + row["thread_id"],
                             headers={"Authorization": "Bearer " + token},
                             params={"format": "metadata", "metadataHeaders": HEADERS,
                                     "fields": "id,messages(id,labelIds,payload(headers))"}, timeout=12)
        if response.status_code != 200:
            raise ValueError(f"Gmail HTTP {response.status_code}. Проверь доступ к метаданным.")
        thread = response.json()
        messages = thread.get("messages", [])
        start = next((i for i, m in enumerate(messages) if m.get("id") == row["message_id"]), None)
        if thread.get("id") != row["thread_id"] or start is None:
            raise ValueError("Цепочка Gmail не соответствует квитанции")
        added = 0
        with core.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            # A thread can belong to an alias. Keep the current hiring decision
            # while still recording every new message in mail_replies.
            latest = db.execute("""SELECT state FROM directory_events WHERE owner=?
                AND company=coalesce((SELECT target FROM company_alias WHERE alias=?),?)
                ORDER BY id DESC LIMIT 1""", (owner, row["company"], row["company"])).fetchone()
            protected = latest and latest[0] in ("interview", "offer", "rejected", "skip")
            for msg in messages[start + 1:]:
                kind = classify(msg, row["address"])
                if not kind or not msg.get("id"):
                    continue
                new = db.execute("INSERT OR IGNORE INTO mail_replies VALUES(?,?,?,?)",
                                 (key, msg["id"], kind, time.time())).rowcount
                added += new
                if new and kind == "reply" and not protected:
                    db.execute("""INSERT INTO outreach_events(owner,company,state,note,created)
                        VALUES(?,?,'replied',?,?)""", (owner, row["company"], f"Gmail · #{key}", time.time()))
            result = {"added": added}
            if include_outcomes:
                result["outcomes"] = outcomes(db, key)
            return result
