"""One immutable PDF per queue item. No caller-supplied filesystem paths."""
import base64
import hashlib
import io
import re

from pypdf import PdfReader

LIMIT = 2 * 1024 * 1024
SCHEMA = """CREATE TABLE IF NOT EXISTS mail_cv(
    queue_id INTEGER PRIMARY KEY, filename TEXT, digest TEXT, size INTEGER, content BLOB)"""


def stage(db, key, cv):
    if cv is None:
        return
    if not isinstance(cv, dict):
        raise ValueError("Invalid attachment")
    name, data = cv.get("name"), cv.get("data")
    if (not isinstance(name, str) or not re.fullmatch(r"[\w ().-]{1,120}\.pdf", name, re.I)
            or not isinstance(data, str) or len(data) > 2800000):
        raise ValueError("Выбери PDF до 2 МиБ с простым именем файла")
    try:
        raw = base64.b64decode(data, validate=True)
        if len(raw) > LIMIT or not raw.startswith(b"%PDF-"):
            raise ValueError
        pdf = PdfReader(io.BytesIO(raw))
        if pdf.is_encrypted or not len(pdf.pages):
            raise ValueError
    except Exception as exc:
        raise ValueError("Нужен читаемый PDF до 2 МиБ без пароля") from exc
    db.execute("INSERT INTO mail_cv VALUES(?,?,?,?,?)",
               (key, name, hashlib.sha256(raw).hexdigest(), len(raw), raw))


def read(db, key, expected=None):
    row = db.execute("SELECT * FROM mail_cv WHERE queue_id=?", (key,)).fetchone()
    if not row:
        if expected:
            raise ValueError("CV отсутствует")
        return None
    raw = row["content"]
    if (not raw or hashlib.sha256(raw).hexdigest() != row["digest"]
            or expected is not None and row["digest"] != expected):
        raise ValueError("Версия CV изменилась. Отмени письмо и подготовь заново.")
    return row
