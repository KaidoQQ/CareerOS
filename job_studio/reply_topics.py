"""Local subject-only hints. No body access or automatic pipeline transitions."""
import re
import unicodedata

SCHEMA = """CREATE TABLE IF NOT EXISTS gmail_reply_topics(
    queue_id INTEGER NOT NULL, message_id TEXT NOT NULL, predicted TEXT NOT NULL,
    correction TEXT, revision INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(queue_id,message_id))"""
TOPICS = ("interview", "rejection", "offer", "auto", "unknown")
_RULES = {
    "interview": r"interview (?:invitation|confirmation|request|scheduling)|"
                 r"invitation to (?:an? |the )?(?:technical |job )?interview|"
                 r"schedule (?:your |an? )?interview|zaproszenie na rozmowę|"
                 r"приглашение на (?:интервью|собеседование)",
    "rejection": r"application (?:was |has been )?(?:rejected|unsuccessful|declined)|"
                 r"not moving forward|not selected|odrzucenie (?:aplikacji|kandydatury)|"
                 r"отказ по (?:вакансии|отклику)|ваша кандидатура отклонена",
    "offer": r"(?:job|employment) offer|offer of employment|offer letter|"
             r"oferta zatrudnienia|предложение о работе|оффер",
}
_AUTO = re.compile(r"^(?:automatic reply|auto[ -]?reply|out of office|autoresponder|"
                   r"automatyczna odpowiedź|автоматический ответ|автоответ)\b")
_AMBIGUOUS = re.compile(r"\b(?:not an?|no|fake|withdrawn|rescinded|declined offer|cancelled|"
                        r"canceled|revoked|wycofana|odwołane|отозван|отмена|не)\b|[?]")


def predict(subject, kind):
    if kind in ("bounce", "ignored"):
        return "unknown"
    if len(subject) > 512:
        return "unknown"
    text = " ".join(unicodedata.normalize("NFKC", subject).casefold().split())
    if _AUTO.match(text):
        return "auto"
    if re.match(r"^(?:re|fw|fwd|odp|aw|ответ)\s*:", text) or _AMBIGUOUS.search(text):
        return "unknown"
    matches = [name for name, rule in _RULES.items() if re.search(r"\b(?:" + rule + r")\b", text)]
    if len(matches) == 1:
        return matches[0]
    return "auto" if not matches and kind == "auto" else "unknown"


def remember(db, key, mid, subject, kind):
    db.execute("""INSERT OR IGNORE INTO gmail_reply_topics(queue_id,message_id,predicted)
                  VALUES(?,?,?)""", (key, mid, predict(subject, kind)))


def review(db, key, body):
    if body["operation"] == "correct":
        mid, topic, revision = body.get("mid"), body.get("topic"), body.get("revision")
        if (not isinstance(mid, str) or not mid or topic not in TOPICS or
                type(revision) is not int or not 0 <= revision < 2**63 - 1):
            raise ValueError("Invalid classification")
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT kind FROM mail_replies WHERE queue_id=? AND message_id=?",
                         (key, mid)).fetchone()
        if not row or row[0] in ("ignored", "bounce"):
            raise ValueError("Reply unavailable")
        remember(db, key, mid, "", row[0])
        if not db.execute("""UPDATE gmail_reply_topics SET correction=?,revision=revision+1
                             WHERE queue_id=? AND message_id=? AND revision=?""",
                          (topic, key, mid, revision)).rowcount:
            raise ValueError("Classification changed. Refresh and retry.")
    return dict(items=[dict(r) for r in db.execute("""
        SELECT m.message_id mid,m.kind,coalesce(t.correction,t.predicted,
               CASE WHEN m.kind='auto' THEN 'auto' ELSE 'unknown' END) topic,
               coalesce(t.revision,0) revision
        FROM mail_replies m LEFT JOIN gmail_reply_topics t USING(queue_id,message_id)
        WHERE m.queue_id=? AND m.kind NOT IN ('ignored','bounce')
        ORDER BY m.checked DESC,m.message_id LIMIT 100""", (key,))])
