"""Small, profile-scoped reads for agents. No delivery or OAuth endpoints here."""
import base64
import hashlib
from pathlib import Path

from . import core, delivery, mail_cv, outreach, replies
from .applicant_profile import applicant

ACTIONS = {"review": "review_in_studio", "queued": "wait", "sending": "wait",
           "unknown": "verify_in_gmail", "sent": "none", "blocked": "inspect", "cancelled": "none"}


def page_size(body):
    size = body.get("limit", 20)
    if type(size) is not int or not 1 <= size <= 50:
        raise ValueError("Use limit 1..50")
    return size


def identifier(value, minimum=1):
    if type(value) is not int or not minimum <= value < 2**63:
        raise ValueError("Invalid id or cursor")
    return value


def queue(db, owner, body):
    size = page_size(body)
    cursor = identifier(body.get("before_id", 0), 0)
    state = body.get("state", "")
    if not isinstance(state, str) or (state and state not in ACTIONS):
        raise ValueError("Invalid queue state")
    user = delivery.account(db, owner)
    metadata = bool(user and db.execute("SELECT 1 FROM gmail_metadata_access WHERE vault=?",
                                        (user["vault"],)).fetchone())
    address = user["address"] if user else ""
    rows = db.execute("""SELECT q.id,q.company,substr(c.name,1,120) name,q.state,
            cv.queue_id IS NOT NULL has_cv,r.thread_id IS NOT NULL AND q.sender=? can_check,
            (SELECT group_concat(DISTINCT kind) FROM mail_replies WHERE queue_id=q.id) outcomes
        FROM mail_queue q JOIN outreach_companies c ON q.company=c.id
        LEFT JOIN gmail_receipts r ON q.id=r.queue_id LEFT JOIN mail_cv cv ON q.id=cv.queue_id
        WHERE q.owner=? AND q.id<=? AND (?='' OR q.state=?)
        ORDER BY q.id DESC LIMIT ?""",
        (address, owner, cursor - 1 if cursor else 2**63 - 1, state, state, size+1)).fetchall()
    items = []
    for row in rows[:size]:
        item = dict(row)
        can_check = item.pop("can_check")
        item["next_action"] = ACTIONS.get(item["state"], "inspect")
        if item["state"] == "sent" and can_check:
            item["next_action"] = "check_replies" if metadata else "enable_metadata_in_studio"
        if not item["outcomes"]:
            del item["outcomes"]
        items.append(item)
    return dict(address=address, metadata=metadata, items=items,
                next_before_id=items[-1]["id"] if len(rows) > size else None)


def diagnostics(db, owner, key):
    row = db.execute("""SELECT q.id,q.company,q.revision,q.sender,q.recipient,q.subject,
        q.state,q.result,q.created,q.attempted,r.message_id,r.thread_id,
        cv.filename,cv.size,cv.digest,d.body
        FROM mail_queue q LEFT JOIN gmail_receipts r ON r.queue_id=q.id
        LEFT JOIN mail_cv cv ON cv.queue_id=q.id
        JOIN outreach_drafts d ON d.owner=q.owner AND d.company=q.company AND d.revision=q.revision
        WHERE q.id=? AND q.owner=?""", (key, owner)).fetchone()
    if not row:
        raise ValueError("Unknown queue item")
    return dict(row, outcomes=replies.outcomes(db, key))


def profile_pdf(owner):
    # Only profile 1 owns the application browser's CV. Other profiles upload in Studio.
    if owner != 1:
        raise ValueError("Choose this profile's PDF in Studio")
    path = Path(applicant().get("cv_path") or "")
    try:
        if path.suffix.lower() != ".pdf" or not path.is_file():
            raise ValueError("Choose a PDF in Studio")
        with path.open("rb") as file:
            data = file.read(mail_cv.LIMIT + 1)
    except OSError:
        raise ValueError("Unable to read configured CV") from None
    if len(data) > mail_cv.LIMIT or not data.startswith(b"%PDF-"):
        raise ValueError("Choose a PDF up to 2 MiB")
    return dict(filename=path.name, digest=hashlib.sha256(data).hexdigest(), size=len(data)), data


def handle(action, body):
    owner = body.get("owner")
    if action in ("scan", "analysis", "replies") or (action == "draft" and body.get("mode") == "ai"):
        if body.get("authorized") is not True:
            raise ValueError("Requires explicit user authorization for this external operation")
    if action == "companies":
        return outreach.handle("list", body, compact=True)
    if action in ("analysis", "scan", "draft", "record"):
        return outreach.handle(action, body, compact=True)
    with core.connect() as db:
        outreach.install(db, owner)
        if action == "queue":
            return queue(db, owner, body)
        if action == "diagnostics":
            return diagnostics(db, owner, identifier(body.get("id")))
        if action == "cv":
            return profile_pdf(owner)[0]
        if action == "stage":
            if "cv" in body:
                raise ValueError("Use a configured CV digest")
            if body.get("cv_digest") is not None:
                info, data = profile_pdf(owner)
                if info["digest"] != body["cv_digest"]:
                    raise ValueError("CV changed. Review the current CV first")
                body = dict(body, cv=dict(name=info["filename"], data=base64.b64encode(data).decode()))
            key = delivery.stage(db, owner, body)
            return dict(ok=True, id=key, state="review")
    if action == "replies":
        return replies.check(owner, identifier(body.get("id")), include_outcomes=True)
    raise ValueError("Unknown Outreach operation")
