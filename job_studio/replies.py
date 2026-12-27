"""Explicit Gmail metadata checks and review for receipted mail."""
import re
import time
from email.utils import parseaddr

import httpx

from . import core, mail_accounts, reply_topics

SCHEMA = (
    reply_topics.SCHEMA,
    "CREATE TABLE IF NOT EXISTS gmail_metadata_access(vault TEXT PRIMARY KEY)",
    """CREATE TABLE IF NOT EXISTS gmail_review_details(
        queue_id INTEGER, message_id TEXT, address TEXT, received INTEGER,
        PRIMARY KEY(queue_id,message_id))""",
    """CREATE TABLE IF NOT EXISTS mail_replies(
        queue_id INTEGER, message_id TEXT, kind TEXT, checked REAL,
        PRIMARY KEY(queue_id,message_id))""",
    "CREATE INDEX IF NOT EXISTS gmail_reply_message ON mail_replies(message_id,queue_id)",
)
HEADERS = ("From", "Auto-Submitted", "X-Autoreply", "X-Autorespond", "Content-Type",
           "Precedence", "List-Id", "List-Unsubscribe", "X-Auto-Response-Suppress", "Subject")
IGNORED = {"SENT", "DRAFT", "SPAM", "TRASH"}


def headers_of(message):
    return {h["name"].lower(): h["value"].strip().lower()
            for h in message.get("payload", {}).get("headers", [])}


def classify(message, sender):
    if IGNORED.intersection(message.get("labelIds", [])):
        return None
    headers = headers_of(message)
    address = parseaddr(headers.get("from", ""))[1]
    if "@" not in address or address == sender.lower():
        return None
    local = address.split("@")[0]
    content = headers.get("content-type", "")
    if (local in ("mailer-daemon", "postmaster") or "delivery-status" in content
            or "message/feedback-report" in content):
        return "bounce"
    submitted = headers.get("auto-submitted", "no").split(";", 1)[0].strip()
    if (submitted in ("auto-generated", "auto-replied", "auto-notified")
            or any(headers.get(k, "no") not in ("", "no", "false", "0")
                   for k in ("x-autoreply", "x-autorespond"))
            or headers.get("precedence") in ("bulk", "list", "junk")):
        return "auto"
    if (submitted != "no" or any(k in headers for k in
            ("list-id", "list-unsubscribe", "x-auto-response-suppress"))
            or re.fullmatch(r"(?:no[._-]?reply|do[._-]?not[._-]?reply)(?:[+._-].*)?", local)
            or re.match(r"^(?:automatic reply|auto[ -]?reply|out of office|autoresponder|"
                        r"automatyczna odpowiedź|автоматический ответ|автоответ)\b", headers.get("subject", ""))):
        return "uncertain"
    return "reply"


def outcomes(db, key):
    return dict(db.execute("SELECT kind,count(*) FROM mail_replies WHERE queue_id=? GROUP BY kind", (key,)))


def check(owner, key, *, include_outcomes=False):
    with mail_accounts.LOCK:
        row = receipt(owner, key)
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", row["thread_id"] or ""):
            raise ValueError("Нет цепочки Gmail")
        token = mail_accounts.access(row)
        response = httpx.get("https://gmail.googleapis.com/gmail/v1/users/me/threads/" + row["thread_id"],
                             headers={"Authorization": "Bearer " + token},
                             params={"format": "metadata", "metadataHeaders": HEADERS,
                                     "fields": "id,messages(id,internalDate,labelIds,payload(headers))"}, timeout=12)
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
            for msg in messages[start + 1:]:
                kind = classify(msg, row["address"])
                if not kind or not msg.get("id"):
                    continue
                new = record(db, row, key, msg["id"], kind)
                if new or db.execute("SELECT 1 FROM mail_replies WHERE queue_id=? AND message_id=?",
                                     (key, msg["id"])).fetchone():
                    reply_topics.remember(db, key, msg["id"], headers_of(msg).get("subject", ""), kind)
                added += new
                if new and kind == "uncertain":
                    address = parseaddr(headers_of(msg)["from"])[1]
                    db.execute("INSERT INTO gmail_review_details VALUES(?,?,?,?)",
                               (key, msg["id"], address, int(msg.get("internalDate") or 0)))
            result = {"added": added}
            if include_outcomes:
                result["outcomes"] = outcomes(db, key)
            return result


def receipt(owner, key):
    if type(key) is not int or not 0 < key < 2**63:
        raise ValueError("Invalid queue ID")
    with core.connect() as db:
        row = db.execute("""SELECT a.*,q.company,q.recipient,q.attempted,r.thread_id,r.message_id
            FROM mail_queue q JOIN gmail_receipts r ON q.id=r.queue_id
            JOIN gmail_accounts a ON q.owner=a.owner AND q.sender=a.address
            JOIN gmail_metadata_access m ON m.vault=a.vault
            WHERE q.owner=? AND q.id=? AND q.state='sent'""", (owner, key)).fetchone()
    if not row:
        raise ValueError("Нужны исходный аккаунт, доступ к метаданным и квитанция Gmail")
    return row


def linked(db, row, mid):
    return db.execute("""SELECT 1 FROM mail_replies m JOIN mail_queue q ON q.id=m.queue_id
            WHERE q.sender=? AND m.message_id=?""", (row["address"], mid)).fetchone()


def record(db, row, key, mid, kind):
    if linked(db, row, mid):
        return 0
    new = db.execute("INSERT OR IGNORE INTO mail_replies VALUES(?,?,?,?)",
                     (key, mid, kind, time.time())).rowcount
    if new and kind == "reply":
        mark_reply(db, row, key)
    return new


def mark_reply(db, row, key):
    latest = db.execute("""SELECT state FROM directory_events WHERE owner=?
        AND company=coalesce((SELECT target FROM company_alias WHERE alias=?),?)
        ORDER BY id DESC LIMIT 1""", (row["owner"], row["company"], row["company"])).fetchone()
    if not latest or latest[0] not in ("interview", "offer", "rejected", "skip"):
        db.execute("""INSERT INTO outreach_events(owner,company,state,note,created)
            VALUES(?,?,'replied',?,?)""", (row["owner"], row["company"], f"Gmail · #{key}", time.time()))
