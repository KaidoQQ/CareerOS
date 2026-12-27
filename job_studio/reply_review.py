"""User-initiated cross-thread discovery. No message bodies or background polling."""
import re
from email.utils import parseaddr

import httpx

from . import core, mail_accounts, replies, reply_topics

BASE = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
PAGE_SIZE = 15
KINDS = ("reply", "auto", "bounce", "ignored")
ID = re.compile(r"[a-zA-Z0-9_-]{1,128}")


def fetch(client, path, **params):
    response = client.get(BASE + path, params=params)
    if response.status_code == 404 and path:
        return None
    if response.status_code != 200:
        raise ValueError(f"Gmail HTTP {response.status_code}. Проверь доступ к метаданным.")
    return response.json()


def metadata(client, mid):
    if not isinstance(mid, str) or not ID.fullmatch(mid):
        raise ValueError("Некорректный ID Gmail")
    msg = fetch(client, "/" + mid, format="metadata",
                metadataHeaders=(*replies.HEADERS, "References", "In-Reply-To", "Message-ID"),
                fields="id,threadId,internalDate,labelIds,payload(headers)")
    if msg and msg.get("id") != mid:
        raise ValueError("Ответ Gmail не соответствует запросу")
    return msg


def candidate(msg, row, reference):
    if not msg or not msg.get("threadId") or msg["threadId"] == row["thread_id"]:
        return None
    kind = replies.classify(msg, row["address"])
    if not kind or "INBOX" not in msg.get("labelIds", []):
        return None
    when = int(msg.get("internalDate") or 0)
    if not row["attempted"] or when <= row["attempted"] * 1000:
        return None
    headers = replies.headers_of(msg)
    address = parseaddr(headers["from"])[1]
    refs = re.findall(r"<[^<>\s]+>", headers.get("in-reply-to", "") + " " + headers.get("references", ""))
    if reference and reference in refs:
        reason = "reference"
    elif address == row["recipient"].lower():
        reason = "address"
    elif (address.rsplit("@", 1)[-1] == row["recipient"].lower().rsplit("@", 1)[-1]
          and address.rsplit("@", 1)[-1] not in {"gmail.com", "googlemail.com", "yahoo.com",
                                              "outlook.com", "hotmail.com", "icloud.com"}):
        reason = "domain"
    else:
        return None
    return dict(mid=msg["id"], address=address, date=when, reason=reason, kind=kind,
                topic=reply_topics.predict(replies.headers_of(msg).get("subject", ""), kind))


def known_thread(db, row, thread):
    return db.execute("""SELECT 1 FROM gmail_receipts r JOIN mail_queue q ON q.id=r.queue_id
        WHERE q.sender=? AND r.thread_id=?""", (row["address"], thread)).fetchone()


def discover(client, row, body):
    source = metadata(client, row["message_id"])
    if not source or not row["thread_id"] or source.get("threadId") != row["thread_id"]:
        raise ValueError("Исходное письмо не соответствует квитанции")
    reference = replies.headers_of(source).get("message-id")
    if body.get("operation") == "link":
        msg = metadata(client, body.get("mid"))
        item = candidate(msg, row, reference)
        if not item:
            raise ValueError("Письмо больше не подходит. Повтори проверку.")
        with core.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if replies.receipt(row["owner"], body["id"])["vault"] != row["vault"]:
                raise ValueError("Аккаунт Gmail изменился")
            if known_thread(db, row, msg["threadId"]):
                raise ValueError("Это сообщение уже учтено")
            if not replies.record(db, row, body["id"], item["mid"], body["kind"]):
                raise ValueError("Это сообщение уже учтено")
            reply_topics.remember(db, body["id"], item["mid"],
                                  replies.headers_of(msg).get("subject", ""), body["kind"])
        return dict(added=1)

    params = dict(labelIds="INBOX", maxResults=PAGE_SIZE, fields="messages(id,threadId),nextPageToken")
    cursor = body.get("cursor", "")
    if not isinstance(cursor, str) or len(cursor) > 1024:
        raise ValueError("Некорректная страница")
    if cursor:
        params["pageToken"] = cursor
    page = fetch(client, "", **params)
    items = []
    with core.connect() as db:
        for entry in page.get("messages", []):
            if known_thread(db, row, entry.get("threadId")) or replies.linked(db, row, entry["id"]):
                continue
            item = candidate(metadata(client, entry["id"]), row, reference)
            if item:
                items.append(item)
    if replies.receipt(row["owner"], body["id"])["vault"] != row["vault"]:
        raise ValueError("Аккаунт Gmail изменился")
    return dict(items=items, cursor=page.get("nextPageToken", ""))


def handle(owner, body):
    operation = body.get("operation")
    if operation not in ("scan", "link", "resolve", "pending", "topics", "correct"):
        raise ValueError("Неизвестная операция")
    if operation not in ("pending", "topics") and body.get("confirmed") is not True:
        raise ValueError("Подтверди проверку или выбор сообщения")
    if operation in ("link", "resolve") and (
            body.get("kind") not in KINDS or not isinstance(body.get("mid"), str)
            or not ID.fullmatch(body["mid"])):
        raise ValueError("Выбери тип сообщения")
    key = body.get("id")
    with mail_accounts.LOCK:
        row = replies.receipt(owner, key)
        if operation in ("topics", "correct"):
            with core.connect() as db:
                return reply_topics.review(db, key, body)
        if operation in ("pending", "resolve"):
            with core.connect() as db:
                if operation == "pending":
                    return dict(items=[dict(r) for r in db.execute("""
                        SELECT m.message_id mid,d.address,d.received date FROM mail_replies m
                        LEFT JOIN gmail_review_details d USING(queue_id,message_id)
                        WHERE m.queue_id=? AND m.kind='uncertain' ORDER BY d.received DESC""", (key,))])
                db.execute("BEGIN IMMEDIATE")
                if not db.execute("""UPDATE mail_replies SET kind=? WHERE queue_id=?
                        AND message_id=? AND kind='uncertain'""", (body["kind"], key, body["mid"])).rowcount:
                    raise ValueError("Сообщение уже обработано или отсутствует")
                db.execute("DELETE FROM gmail_review_details WHERE queue_id=? AND message_id=?",
                           (key, body["mid"]))
                if body["kind"] == "reply":
                    replies.mark_reply(db, row, key)
                return dict(updated=1)
        token = mail_accounts.access(row)
    # Do not keep the send lock during the inbox scan.
    try:
        with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=8) as client:
            return discover(client, row, body)
    except httpx.HTTPError:
        raise ValueError("Не удалось проверить входящие Gmail. Повтори позже.") from None
