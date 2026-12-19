"""Local CSV imports. Never fetch a URL or replace verified contacts."""
import csv
import hashlib
import io
import json
import time

from .. import company_sites

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS csv_batches(
    id INTEGER PRIMARY KEY AUTOINCREMENT,owner INTEGER, digest TEXT,created REAL,UNIQUE(owner,digest))""",
    """CREATE TABLE IF NOT EXISTS csv_links(
    batch INTEGER,company INTEGER,website TEXT,PRIMARY KEY(batch,company))""",
    "CREATE INDEX IF NOT EXISTS csv_by_company ON csv_links(company)",
    "CREATE TABLE IF NOT EXISTS import_sources(batch INTEGER PRIMARY KEY, source TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS csv_created(company INTEGER PRIMARY KEY)",
)


def parse(text):
    from ..outreach import normalize
    if not isinstance(text,str) or len(text.encode()) > 65536 or "\0" in text:
        raise ValueError("Нужен CSV в UTF-8 до 64 КиБ")
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    rows = {}
    try:
        if next(reader,None) != ["name","website"]:
            raise ValueError("Первая строка должна быть name,website")
        for i, row in enumerate(reader,1):
            if i > 500 or len(row)!=2:
                raise ValueError("До 500 строк по два поля")
            name, url = (v.strip() for v in row)
            if not name or len(name)>140 or not name.isprintable() or name[0] in "=+-@" or "@" in name or "://" in name:
                raise ValueError(f"Проверь название в строке {i+1}")
            key = normalize(name)
            page = company_sites.public_page(url) if url else ""
            if key in rows and rows[key]["website"] != page:
                raise ValueError(f"Разные сайты для одного названия в строке {i+1}")
            rows.setdefault(key,dict(name=name,website=page))
    except csv.Error:
        raise ValueError("Некорректный CSV") from None
    if not rows:
        raise ValueError("Файл пуст")
    return rows


def undo(db, owner, batch):
    if type(batch) is not int or not db.execute("SELECT 1 FROM csv_batches WHERE id=? AND owner=?", (batch,owner)).fetchone():
        raise ValueError("Импорт не найден")
    ids = [r[0] for r in db.execute("SELECT company FROM csv_links WHERE batch=?", (batch,))]
    db.execute("DELETE FROM csv_links WHERE batch=?", (batch,))
    db.execute("DELETE FROM import_sources WHERE batch=?", (batch,))
    db.execute("DELETE FROM csv_batches WHERE id=?", (batch,))
    removed = 0
    for cid in ids:
        # Keep shared cards that acquired history, links or verified contacts.
        removed += db.execute("""DELETE FROM outreach_companies WHERE id=:id AND checked IS NULL
            AND id IN (SELECT company FROM csv_created)
            AND NOT EXISTS(SELECT 1 FROM csv_links WHERE company=:id)
            AND NOT EXISTS(SELECT 1 FROM outreach_sources WHERE company=:id)
            AND NOT EXISTS(SELECT 1 FROM career_events WHERE company=:id)
            AND NOT EXISTS(SELECT 1 FROM outreach_events WHERE company=:id)
            AND NOT EXISTS(SELECT 1 FROM outreach_drafts WHERE company=:id)
            AND NOT EXISTS(SELECT 1 FROM mail_queue WHERE company=:id)
            AND NOT EXISTS(SELECT 1 FROM identity_history WHERE company=:id OR other=:id)""", {"id":cid}).rowcount
    db.execute("DELETE FROM csv_created WHERE company NOT IN (SELECT id FROM outreach_companies)")
    return dict(removed=removed)


def prepare(text, source):
    rows = parse(text)
    content = json.dumps(sorted((k, v["website"]) for k, v in rows.items())).encode()
    # Preserve the digest of batches imported before C22.
    digest = hashlib.sha256(content if source == "csv" else source.encode() + b":" + content).hexdigest()
    return rows, digest


def handle(db,owner,body, *, source="csv"):
    op = body.get("operation")
    if op == "history":
        return dict(items=[dict(r) for r in db.execute("""SELECT b.id,b.created,count(*) AS size,
            coalesce(s.source,'csv') AS source
            FROM csv_batches b JOIN csv_links l ON l.batch=b.id LEFT JOIN import_sources s ON s.batch=b.id WHERE b.owner=? GROUP BY b.id ORDER BY b.id DESC""",(owner,))])
    if op == "undo" and body.get("confirmed") is True:
        db.execute("BEGIN IMMEDIATE")
        return undo(db,owner,body.get("batch"))
    rows, digest = prepare(body.get("csv"), source)
    if op == "preview":
        return dict(digest=digest,items=list(rows.values()))
    if op!="commit" or body.get("confirmed") is not True or body.get("digest")!=digest:
        raise ValueError("Повтори предпросмотр CSV")
    db.execute("BEGIN IMMEDIATE")
    previous = db.execute("SELECT id FROM csv_batches WHERE owner=? AND digest=?", (owner,digest)).fetchone()
    if previous:
        return dict(batch=previous[0],added=0)
    batch = db.execute("INSERT INTO csv_batches(owner,digest,created) VALUES(?,?,?)",(owner,digest,time.time())).lastrowid
    db.execute("INSERT INTO import_sources VALUES(?,?)", (batch,source))
    added = 0
    for key,item in rows.items():
        new = db.execute("INSERT OR IGNORE INTO outreach_companies(name,identity) VALUES(?,?)",(item["name"],key))
        cid = db.execute("SELECT id FROM outreach_companies WHERE identity=?", (key,)).fetchone()[0]
        if new.rowcount:
            db.execute("INSERT INTO csv_created VALUES(?)",(cid,))
            added += 1
        db.execute("INSERT INTO csv_links VALUES(?,?,?)",(batch,cid,item["website"]))
    return dict(batch=batch,added=added)
