"""Incremental, opt-in import of explicitly identifiable application mail."""
import re
import time
from urllib.parse import urlsplit

import httpx

from . import applicant_profile, attempts, core, mail_accounts, sent_mail

BASE = "https://gmail.googleapis.com/gmail/v1/users/me/"



def _read(client, resource, **params):
    response = client.get(BASE + resource, params=params)
    if resource == "history" and response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def _changes(client, cursor, since):
    """Keep the original cursor until the whole batch commits, including retries."""
    ids = set()
    if cursor:
        page = ""
        while True:
            params = dict(startHistoryId=cursor, labelId="SENT", historyTypes="messageAdded",
                          fields="nextPageToken,historyId,history(messagesAdded(message(id)))")
            if page:
                params["pageToken"] = page
            result = _read(client, "history", **params)
            if result is None:
                break
            for item in result.get("history", []):
                ids.update(m["message"]["id"] for m in item.get("messagesAdded", []))
            page = result.get("nextPageToken")
            if not page:
                return result["historyId"], ids
    # First run or expired history cursor. Snapshot before listing to avoid gaps.
    cursor = _read(client, "profile", fields="historyId")["historyId"]
    params = dict(labelIds="SENT", maxResults=25, fields="nextPageToken,messages/id")
    while True:
        result = _read(client, "messages", **params)
        prior = False
        for item in result.get("messages", []):
            mid = item["id"]
            res = client.get(BASE + "messages/" + mid, params={"format":"metadata","metadataHeaders":"Date","fields":"internalDate"})
            if res.status_code == 404:
                continue
            res.raise_for_status()
            if int(res.json()["internalDate"]) / 1000 < since:
                prior = True
                break
            ids.add(mid)
        if prior or not result.get("nextPageToken"):
            return cursor, ids
        params["pageToken"] = result["nextPageToken"]


def _match(db, msg, name):
    """No fuzzy matching or company-only matches. Ambiguity needs human review."""
    address = msg["recipient"]
    local, domain = address.rsplit("@", 1)
    tag = re.fullmatch(r"\[CareerOS\] ([^|\r\n]{1,120}) \| ([^|\r\n]{1,180})", msg["subject"])
    if tag:
        company, title = (part.strip() for part in tag.groups())
    else:
        if not name or local not in {"jobs", "careers", "career", "hiring", "hr", "talent", "rekrutacja"}:
            return None
        match = re.fullmatch(r"Application: (.{1,180}) — " + re.escape(name), msg["subject"], re.I)
        if not match:
            return None
        company, title = domain, match[1].strip()
    if not company or not title:
        return None
    candidates = []
    for job in db.execute("SELECT id,company,url FROM jobs WHERE title=? COLLATE NOCASE", (title,)):
        host = urlsplit(job["url"] or "").hostname or ""
        if (job["company"] or "").casefold() == company.casefold() or (
                not tag and (host == domain or host.endswith("." + domain))):
            candidates.append(job["id"])
    if candidates:
        return {"job_id": candidates[0]} if len(candidates) == 1 else {}
    return {"vacancy": dict(title=title, company=company, location="", description="", source="Gmail",
                            url="https://mail.google.com/mail/u/0/?view=pt&search=all&th=" + msg["thread"])}


def run(stop, vault):
    with core.connect() as db:
        cfg = db.execute("SELECT * FROM gmail_sent_sync WHERE owner=1 AND vault=?", (vault,)).fetchone()
        if not cfg:
            return
        row = sent_mail.account(db)
        if row["vault"] != vault:
            return
    with mail_accounts.LOCK:
        token = mail_accounts.access(row)
    with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=8) as client:
        cursor, ids = _changes(client, cfg["cursor"], cfg["checked"] or cfg["since"])
        items = []
        for mid in ids:
            if stop.is_set():
                return
            msg = sent_mail.read_sent(client, row, mid)
            if msg and msg["sent"] >= cfg["since"] and msg["mid"] == msg["thread"]:
                items.append(msg)
    profile = applicant_profile.applicant()
    name = (profile["first_name"] + " " + profile["last_name"]).strip()
    added = skipped = 0
    with core.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if stop.is_set() or not db.execute("""SELECT 1 FROM gmail_sent_sync s JOIN mail_monitor m
            ON s.owner=m.owner AND s.vault=m.vault WHERE s.owner=1 AND s.vault=? AND s.since=?
            AND s.cursor=? AND m.minutes>0""", (vault, cfg["since"], cfg["cursor"])).fetchone():
            return
        for msg in sorted(items, key=lambda x: x["sent"]):
            match = _match(db, msg, name)
            if match is None:
                continue
            if db.execute("SELECT 1 FROM gmail_receipts WHERE message_id=?", (msg["mid"],)).fetchone():
                continue
            if not match or db.execute("""SELECT 1 FROM mail_queue q JOIN outreach_companies c ON q.company=c.id
                    WHERE q.owner=1 AND q.state NOT IN ('cancelled','blocked') AND
                    (q.recipient=? COLLATE NOCASE OR c.name=? COLLATE NOCASE)""",
                    (msg["recipient"], match.get("vacancy", {}).get("company", ""))).fetchone():
                skipped += 1
                continue
            db.execute("SAVEPOINT single_import")
            try:
                if sent_mail.register(db, row, msg, **match):
                    added += 1
            except ValueError:
                db.execute("ROLLBACK TO single_import")
                skipped += 1
            finally:
                db.execute("RELEASE single_import")
        db.execute("""UPDATE gmail_sent_sync SET cursor=?, imported=imported+?,skipped=skipped+?,
            checked=?,failed=0 WHERE owner=1""", (cursor, added, skipped, time.time()))
    if added:
        attempts._notify()
