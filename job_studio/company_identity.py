"""Reversible directory overrides. Imported rows, events and receipts retain provenance."""
import time
import uuid

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS company_alias(alias INTEGER PRIMARY KEY, target INTEGER NOT NULL)",
    "CREATE INDEX IF NOT EXISTS company_alias_target ON company_alias(target)",
    """CREATE TABLE IF NOT EXISTS company_split(
        job_id TEXT PRIMARY KEY, original INTEGER, target INTEGER)""",
    "CREATE INDEX IF NOT EXISTS company_split_target ON company_split(target)",
    """CREATE TABLE IF NOT EXISTS identity_history(
        id INTEGER PRIMARY KEY, owner INTEGER, action TEXT, company INTEGER, other INTEGER,
        job_id TEXT, created REAL)""",
    """CREATE VIEW IF NOT EXISTS directory_events AS
        SELECT e.id,e.owner,coalesce(a.target,e.company) company,e.state,e.note,e.created
        FROM outreach_events e LEFT JOIN company_alias a ON e.company=a.alias""",
    """CREATE VIEW IF NOT EXISTS directory_sources AS
        SELECT s.job_id,coalesce(a.target,p.target,s.company) company,s.candidate,s.applied
        FROM outreach_sources s LEFT JOIN company_split p ON p.job_id=s.job_id
        LEFT JOIN company_alias a ON a.alias=coalesce(p.target,s.company)""",
)


def aliases(db, cid):
    return [dict(r) for r in db.execute("""SELECT c.id,c.name FROM company_alias a
        JOIN outreach_companies c ON c.id=a.alias WHERE a.target=?""", (cid,))]


def change(db, owner, cid, body):
    action = body.get("operation")
    other = body.get("other")
    job = body.get("job")
    db.execute("BEGIN IMMEDIATE")
    if body.get("confirmed") is not True:
        raise ValueError("Подтверди изменение общего каталога")
    if db.execute("SELECT 1 FROM company_alias WHERE alias=?", (cid,)).fetchone():
        raise ValueError("Обнови каталог")
    if action in ("merge", "unmerge"):
        if (type(other) is not int or other == cid or not 0 < other < 2**63 or not db.execute(
                "SELECT 1 FROM outreach_companies WHERE id=? AND name=?", (other, body.get("name"))).fetchone()):
            raise ValueError("Проверь номер и название компании")
        if action == "merge":
            if db.execute("SELECT 1 FROM company_alias WHERE alias=? OR target=?", (other, other)).fetchone():
                raise ValueError("Сначала раздели уже объединённые компании")
            db.execute("INSERT INTO company_alias VALUES(?,?)", (other, cid))
        elif not db.execute("DELETE FROM company_alias WHERE alias=? AND target=?", (other, cid)).rowcount:
            raise ValueError("Объединение уже отменено")
        job = None
    elif action in ("split", "restore"):
        source = db.execute("SELECT company FROM outreach_sources WHERE job_id=?", (job,)).fetchone()
        if not source or source[0] != cid:
            raise ValueError("Сначала отдели псевдоним или обнови каталог")
        pin = db.execute("SELECT target FROM company_split WHERE job_id=?", (job,)).fetchone()
        if action == "split":
            name = body.get("name")
            if pin or not isinstance(name, str) or not name.strip() or len(name) > 140 or not name.isprintable():
                raise ValueError("Проверь название и вакансию")
            other = db.execute("INSERT INTO outreach_companies(name,identity) VALUES(?,?)",
                               (name.strip(), name.strip().casefold() + "#" + uuid.uuid4().hex)).lastrowid
            db.execute("INSERT INTO company_split VALUES(?,?,?)", (job, cid, other))
        else:
            if not pin or db.execute("SELECT 1 FROM company_alias WHERE alias=? OR target=?",
                                     (pin[0], pin[0])).fetchone():
                raise ValueError("Сначала отмени объединение")
            other = pin[0]
            db.execute("DELETE FROM company_split WHERE job_id=?", (job,))
            # Keep any new activity accessible and reversible under the original company.
            db.execute("INSERT INTO company_alias VALUES(?,?)", (other, cid))
    else:
        raise ValueError("Unknown identity action")
    if db.execute("""SELECT 1 FROM mail_queue WHERE company IN (?,?)
            AND state IN ('review','queued','sending')""", (cid, other)).fetchone():
        raise ValueError("Сначала заверши или отмени активные письма этих компаний")
    db.execute("""INSERT INTO identity_history(owner,action,company,other,job_id,created)
        VALUES(?,?,?,?,?,?)""", (owner, action, cid, other, job, time.time()))
    return {"id": cid, "other": other}
