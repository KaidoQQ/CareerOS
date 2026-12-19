"""Explicit review -> atomic authorization -> serialized, at-most-once Gmail send."""
import base64
import json
import logging
import threading
import time
from email.message import EmailMessage
from email.policy import SMTP

import httpx

from . import backup, company_sites, core, mail_accounts, mail_cv, outreach_drafts, replies

WORKER = threading.Lock()
SCHEMA = (
    mail_accounts.SCHEMA, mail_cv.SCHEMA, *replies.SCHEMA,
    """CREATE TABLE IF NOT EXISTS gmail_receipts(
        queue_id INTEGER PRIMARY KEY, message_id TEXT NOT NULL, thread_id TEXT, received REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS mail_queue(
        id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER, company INTEGER, revision INTEGER,
        sender TEXT, recipient TEXT, subject TEXT, state TEXT, created REAL, attempted REAL,
        result TEXT DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS mail_owner_page ON mail_queue(owner,id DESC)",
    "CREATE TABLE IF NOT EXISTS approved_cv(queue_id INTEGER PRIMARY KEY,digest TEXT NOT NULL)",
    """CREATE TRIGGER IF NOT EXISTS mail_cv_cleanup AFTER UPDATE OF state ON mail_queue
        WHEN NEW.state IN ('sent','unknown','cancelled','blocked')
        BEGIN UPDATE mail_cv SET content=NULL WHERE queue_id=NEW.id; END""",
    """CREATE UNIQUE INDEX IF NOT EXISTS mail_once_company ON mail_queue(owner,company)
        WHERE state NOT IN ('cancelled','blocked')""",
    """CREATE UNIQUE INDEX IF NOT EXISTS mail_once_recipient ON mail_queue(owner,recipient)
        WHERE state NOT IN ('cancelled','blocked')""",
    """CREATE TABLE IF NOT EXISTS mail_suppression(recipient TEXT PRIMARY KEY)""",
)


def recover():
    with core.connect() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='mail_queue'").fetchone():
            db.execute("UPDATE mail_queue SET state='unknown',result='Restart during send' WHERE state='sending'")
            db.execute("UPDATE mail_queue SET state='review' WHERE state='queued'")


def account(db, owner):
    return db.execute("SELECT * FROM gmail_accounts WHERE owner=?", (owner,)).fetchone()


def eligible(db, owner, cid, email, revision, sender):
    if (core.DATA / backup.HOLD).exists():
        raise ValueError("После восстановления проверь историю отправок.")
    if db.execute("SELECT 1 FROM company_alias WHERE alias=?", (cid,)).fetchone():
        raise ValueError("Компания объединена")
    if db.execute("""SELECT 1 FROM company_alias a JOIN mail_queue q ON q.company=a.alias
        WHERE a.target=? AND q.owner=? AND q.state NOT IN ('cancelled','blocked')""",
        (cid, owner)).fetchone():
        raise ValueError("Уже есть письмо связанной компании")
    user = account(db, owner)
    if not user or user["address"] != sender:
        raise ValueError("Проверь подключённый Gmail")
    company = db.execute("SELECT * FROM outreach_companies WHERE id=?", (cid,)).fetchone()
    if (not company or not isinstance(email, str) or not company_sites.MAILBOX.fullmatch(email)
            or email not in [c["email"] for c in json.loads(company["contacts"])]):
        raise ValueError("Выбери актуальный адрес из карточки компании")
    if db.execute("SELECT 1 FROM mail_suppression WHERE recipient=?", (email,)).fetchone():
        raise ValueError("Адрес исключён из рассылки")
    if owner == 1 and db.execute("""SELECT 1 FROM directory_sources s LEFT JOIN jobs j ON s.job_id=j.id
            WHERE s.company=? AND (s.applied=1 OR j.status='applied')""", (cid,)).fetchone():
        raise ValueError("Уже есть отклик на вакансию этой компании")
    if db.execute("""SELECT 1 FROM directory_events WHERE owner=? AND company=?
        AND (state IN ('contacted','replied','interview','offer','rejected') OR (state='skip' AND id=(
        SELECT max(id) FROM directory_events WHERE owner=? AND company=?)))""",
        (owner, cid, owner, cid)).fetchone():
        raise ValueError("Проверь историю контактов и пропусков")
    row = db.execute("""SELECT * FROM outreach_drafts WHERE owner=? AND company=?
        ORDER BY revision DESC LIMIT 1""", (owner, cid)).fetchone()
    if not row or row["revision"] != revision or row["version"] != outreach_drafts.inputs(
            db, owner, company, json.loads(row["evidence"])["internships"])[1]:
        raise ValueError("Черновик изменился или устарел")
    return user, row["body"]


def stage(db, owner, value):
    cid, revision = value["id"], value["revision"]
    email, subject = value["recipient"], value["subject"]
    if (type(cid) is not int or type(revision) is not int or not isinstance(subject, str)
            or not subject.strip() or len(subject) > 160 or not subject.isprintable()):
        raise ValueError("Проверь компанию, версию и тему")
    db.execute("BEGIN IMMEDIATE")
    eligible(db, owner, cid, email, revision, value["sender"])
    if db.execute("""SELECT 1 FROM mail_queue WHERE owner=? AND (company=? OR recipient=?)
            AND state NOT IN ('cancelled','blocked')""", (owner, cid, email)).fetchone():
        raise ValueError("Письмо этому работодателю или получателю уже есть в очереди или истории")
    key = db.execute("""INSERT INTO mail_queue(owner,company,revision,sender,recipient,subject,state,created)
        VALUES(?,?,?,?,?,?,'review',?)""", (owner,cid,revision,value["sender"],email,subject.strip(),time.time())).lastrowid
    mail_cv.stage(db, key, value.get("cv"))
    return key


def approve(db, owner, value):
    ids = value["ids"]
    attachments = value.get("attachments", {})
    if not isinstance(attachments, dict) or any(not isinstance(v, str) for v in attachments.values()):
        raise ValueError("Invalid attachment confirmation")
    if (value.get("confirmed") is not True or not isinstance(ids, list) or not ids
            or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError("Выбери и подтверди разные письма")
    db.execute("BEGIN IMMEDIATE")
    for key in ids:
        row = db.execute("SELECT * FROM mail_queue WHERE id=? AND owner=? AND state='review'",
                         (key, owner)).fetchone()
        if not row or row["sender"] != value["sender"]:
            raise ValueError("Обнови очередь и проверь получателей")
        eligible(db, owner, row["company"], row["recipient"], row["revision"], row["sender"])
        cv = mail_cv.read(db, key, attachments.get(str(key), ""))
        if cv:
            db.execute("INSERT OR REPLACE INTO approved_cv VALUES(?,?)", (key, cv["digest"]))
        db.execute("UPDATE mail_queue SET state='queued' WHERE id=?", (key,))


def message(row, body, cv=None):
    msg = EmailMessage(policy=SMTP)
    msg["From"], msg["To"], msg["Subject"] = row["sender"], row["recipient"], row["subject"]
    msg.set_content(body)
    if cv:
        msg.add_attachment(cv["content"], maintype="application", subtype="pdf", filename=cv["filename"])
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


def deliver_one():
    with mail_accounts.LOCK:
        with core.connect() as db:
            row = db.execute("SELECT * FROM mail_queue WHERE state='queued' ORDER BY id LIMIT 1").fetchone()
            if not row:
                return False
            user = account(db, row["owner"])
        key = row["id"]
        try:
            token = mail_accounts.access(user)
            with core.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if not db.execute("SELECT 1 FROM mail_queue WHERE id=? AND state='queued'", (key,)).fetchone():
                    return True
                _, body = eligible(db, row["owner"], row["company"], row["recipient"], row["revision"], row["sender"])
                approved = db.execute("SELECT digest FROM approved_cv WHERE queue_id=?", (key,)).fetchone()
                raw = message(row, body, mail_cv.read(db, key, approved[0] if approved else ""))
                db.execute("UPDATE mail_queue SET state='sending',attempted=? WHERE id=?", (time.time(), key))
        except Exception:
            with core.connect() as db:
                db.execute("""UPDATE mail_queue SET state='blocked',result='Check account, suppression, CV and draft'
                    WHERE id=? AND state='queued'""", (key,))
            return True

        # No retry or redirect after this boundary, even if the response is lost.
        state, result = "unknown", "Verify in Gmail Sent"
        try:
            response = httpx.post("https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                                  headers={"Authorization": "Bearer " + token}, json={"raw": raw}, timeout=20)
            if response.status_code == 200:
                payload = response.json()
                receipt = payload.get("id")
                if isinstance(receipt, str) and receipt:
                    state, result = "sent", receipt
            elif response.status_code in (400, 401, 403, 404, 429):
                state, result = "blocked", f"Gmail HTTP {response.status_code}"
        except Exception:
            pass
        with core.connect() as db:
            db.execute("UPDATE mail_queue SET state=?,result=? WHERE id=?", (state, result, key))
            if state == "sent":
                db.execute("INSERT INTO gmail_receipts VALUES(?,?,?,?)",
                           (key, result, payload.get("threadId"), time.time()))
                db.execute("""INSERT INTO outreach_events(owner,company,state,note,created)
                    VALUES(?,?,'contacted',?,?)""", (row["owner"],row["company"],"Gmail · " + row["recipient"],time.time()))
    return True


def drain():
    with WORKER:
        try:
            while deliver_one():
                time.sleep(2)
        except Exception:
            logging.exception("Mail queue paused")
            recover()


def status(db, owner, *, active_only=False):
    user = account(db, owner)
    rows = db.execute("""SELECT q.id,q.recipient,q.sender,q.subject,q.state,q.result,q.attempted,c.name,cv.filename,cv.digest,cv.size,
        r.thread_id IS NOT NULL AS has_thread,
        (SELECT group_concat(DISTINCT kind) FROM mail_replies WHERE queue_id=q.id) AS outcomes,
        CASE WHEN q.state='review' THEN d.body END AS body
        FROM mail_queue q LEFT JOIN gmail_receipts r ON r.queue_id=q.id LEFT JOIN mail_cv cv ON cv.queue_id=q.id
        JOIN outreach_drafts d ON q.revision=d.revision AND q.owner=d.owner AND q.company=d.company
        JOIN outreach_companies c ON q.company=c.id WHERE q.owner=?
        AND (q.state IN ('review','queued','sending','unknown') OR q.id IN (
            SELECT id FROM mail_queue WHERE owner=? AND state NOT IN ('review','queued','sending','unknown')
            ORDER BY id DESC LIMIT ?))
        ORDER BY q.state IN ('review','queued','sending','unknown') DESC,q.id DESC""", (owner,owner,0 if active_only else 50))
    metadata = bool(user and db.execute("SELECT 1 FROM gmail_metadata_access WHERE vault=?",
                                        (user["vault"],)).fetchone())
    items = [dict(r) for r in rows]
    for item in items:
        if item["attempted"] is None:
            del item["attempted"]
    result = dict(address=user["address"] if user else "", items=items)
    if metadata:
        result["metadata"] = True
    return result


def handle(action, value, port):
    from .outreach import install
    owner = value.get("owner")
    with core.connect() as db:
        install(db, owner)
        if action == "monitor":
            from . import mail_monitor
            return mail_monitor.handle(db, owner, value)
        if action == "enable-replies":
            user = account(db, owner)
            if not user or value.get("confirmed") is not True:
                raise ValueError("Подтверди подключение метаданных для текущего Gmail")
            return mail_accounts.begin(owner, port, metadata=True, upgrade=user)
        if action == "connect":
            if account(db, owner):
                raise ValueError("Сначала отключи Gmail")
            return mail_accounts.begin(owner, port, value.get("metadata") is True)
        if action == "reply-review":
            from . import reply_review
            return reply_review.handle(owner, value)
        if action == "replies":
            return replies.check(owner, value["id"])
        if action == "preview":
            if not db.execute("SELECT 1 FROM mail_queue WHERE id=? AND owner=? AND state='review'",
                              (value["id"], owner)).fetchone():
                raise ValueError("Нет доступа к вложению")
            cv = mail_cv.read(db, value["id"], value["digest"])
            if not cv:
                raise ValueError("Нет вложения")
            return {"data": base64.b64encode(cv["content"]).decode()}
        if action == "status":
            result = status(db, owner, active_only="history" in value)
            if "history" in value:
                from .mail_history import page
                result["history"] = page(db, owner, value["history"])
            return result
        if action in ("disconnect", "revoke"):
            mail_accounts.disconnect(owner, action == "revoke")
        elif action == "stage":
            stage(db, owner, value)
        elif action == "approve":
            approve(db, owner, value)
        elif action == "cancel":
            if not db.execute("UPDATE mail_queue SET state='cancelled' WHERE id=? AND owner=? AND state IN ('review','queued')",
                              (value["id"], owner)).rowcount:
                raise ValueError("Отмена недоступна")
        elif action == "suppress":
            email = value["recipient"]
            if not isinstance(email, str) or not company_sites.MAILBOX.fullmatch(email):
                raise ValueError("Invalid address")
            db.execute("INSERT OR IGNORE INTO mail_suppression VALUES(?)", (email.lower(),))
            db.execute("""UPDATE mail_queue SET state='blocked',result='Suppressed'
                WHERE recipient=? AND state IN ('review','queued')""", (email.lower(),))
        else:
            raise ValueError("Unknown mail action")
    if action == "approve":
        threading.Thread(target=drain, daemon=True).start()
    return {"ok": True}
