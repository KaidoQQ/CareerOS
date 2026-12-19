"""Shared company directory with separate activity per local review profile."""
import json
import time
import unicodedata

from . import mail_monitor, career_sources, company_sources, outreach_metrics, company_identity, delivery, domain_search, company_score, company_sites, core, filter_review, outreach_drafts

STATES = ("new", "saved", "contacted", "replied", "interview", "offer", "rejected", "skip")
COMPANIES = """CREATE TABLE IF NOT EXISTS outreach_companies(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, identity TEXT NOT NULL UNIQUE,
        website TEXT NOT NULL DEFAULT '', contacts TEXT NOT NULL DEFAULT '[]', checked REAL)"""
SCHEMA = (
    *mail_monitor.SCHEMA, *career_sources.SCHEMA, *company_sources.SCHEMA, *company_identity.SCHEMA, *delivery.SCHEMA, outreach_drafts.SCHEMA,
    "CREATE INDEX IF NOT EXISTS outreach_versions ON outreach_drafts(owner,company,revision DESC)",
    COMPANIES,
    """CREATE INDEX IF NOT EXISTS mail_sent_period ON mail_queue(owner,attempted)
        WHERE state IN ('sent','unknown')""",
    """CREATE TABLE IF NOT EXISTS outreach_sources(
        job_id TEXT PRIMARY KEY, company INTEGER NOT NULL, candidate TEXT, applied INTEGER NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS outreach_source_company ON outreach_sources(company)",
    """CREATE TABLE IF NOT EXISTS outreach_events(
        id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, company INTEGER NOT NULL,
        state TEXT NOT NULL, note TEXT NOT NULL, created REAL NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS outreach_activity ON outreach_events(owner,company,id DESC)",
)


def normalize(name):
    return " ".join(unicodedata.normalize("NFC", name).split()).casefold()


def install(db, owner):
    filter_review._schema(db)
    if type(owner) is not int or not 1 <= owner < 2**63 or not db.execute(
        "SELECT 1 FROM review_profiles WHERE id=?", (owner,)
    ).fetchone():
        raise ValueError("Unknown profile")
    if _current(db):
        return
    # Acquire the lock before entering the commit/rollback context so a
    # failed BEGIN cannot roll back a caller's existing transaction.
    db.execute("BEGIN IMMEDIATE")
    with db:
        # A concurrent opener may have completed the migration while we waited.
        if not _current(db):
            _migrate(db)


# The first user_version migration covers Outreach. All other store components
# keep their own markers. Bump this for changes to existing object definitions.
SCHEMA_VERSION = 1
# Every statement in SCHEMA declares one named object with IF NOT EXISTS.
_OBJECTS = tuple(sql.split("IF NOT EXISTS ", 1)[1].split("(", 1)[0].split()[0] for sql in SCHEMA)
_CHECK = f"""SELECT count(*), max(name='outreach_companies' AND instr(upper(sql),'AUTOINCREMENT')>0)
             FROM sqlite_master WHERE name IN ({','.join('?' for _ in _OBJECTS)})"""


def _current(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        raise ValueError("Database is newer than this version of CareerOS")
    if version < SCHEMA_VERSION:
        return False
    # A restored or partially rebuilt DB can retain the version number.
    count, durable_ids = db.execute(_CHECK, _OBJECTS).fetchone()
    return count == len(_OBJECTS) and bool(durable_ids)


def _migrate(db):
    # Older databases recycled the highest company ID after CSV undo.
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='outreach_companies'").fetchone()
    if row and "AUTOINCREMENT" not in row[0].upper():
        db.execute("ALTER TABLE outreach_companies RENAME TO outreach_companies_legacy")
        db.execute(COMPANIES)
        db.execute("""INSERT INTO outreach_companies(id,name,identity,website,contacts,checked)
            SELECT id,name,identity,website,contacts,checked FROM outreach_companies_legacy""")
        db.execute("DROP TABLE outreach_companies_legacy")
    for statement in SCHEMA:
        db.execute(statement)
    db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")


def discover(db):
    db.execute("BEGIN IMMEDIATE")
    before = db.execute("SELECT COUNT(*) FROM outreach_companies").fetchone()[0]
    linked = 0
    for row in db.execute("SELECT id,company,description,status,url FROM jobs WHERE company IS NOT NULL"):
        key = normalize(row["company"])
        if key in ("", "-", "unknown", "unknown company", "confidential", "n/a", "see posting"):
            continue
        db.execute("INSERT OR IGNORE INTO outreach_companies(name,identity) VALUES(?,?)",
                   (" ".join(row["company"].split()), key))
        cid = db.execute("SELECT id FROM outreach_companies WHERE identity=?", (key,)).fetchone()[0]
        candidate = next(company_sites.candidates(row["description"], row["url"]), None)
        db.execute("""INSERT INTO outreach_sources VALUES(?,?,?,?)
            ON CONFLICT(job_id) DO UPDATE SET company=coalesce(
                (SELECT original FROM company_split WHERE job_id=excluded.job_id),excluded.company),
            candidate=excluded.candidate,
            applied=max(applied,excluded.applied)""", (row["id"], cid, candidate, row["status"] == "applied"))
        linked += 1
    total = db.execute("SELECT COUNT(*) FROM outreach_companies").fetchone()[0]
    return dict(total=total-db.execute("SELECT count(*) FROM company_alias").fetchone()[0], added=total-before, linked=linked)


def listing(db, owner, body, *, compact=False):
    offset, limit = body.get("offset", 0), body.get("limit", 20)
    query, state = body.get("query", ""), body.get("state", "")
    if (type(offset) is not int or not 0 <= offset <= 10000000 or type(limit) is not int
            or not 1 <= limit <= 50 or not isinstance(query, str) or len(query) > 160
            or state not in ("", *STATES)):
        raise ValueError("Invalid directory filter")
    # SQLite can scan an unindexed GROUP BY result once per company. Materialize
    # once per connection with a primary key shared by the count and page queries.
    db.execute("CREATE TEMP TABLE IF NOT EXISTS activity(company INTEGER PRIMARY KEY, latest INTEGER, contacted INTEGER)")
    db.execute("DELETE FROM temp.activity")
    db.execute("""INSERT INTO temp.activity SELECT company,max(id),max(state IN ('contacted','replied','interview','offer','rejected'))
        FROM directory_events WHERE owner=? GROUP BY company""", (owner,))
    sql = """ FROM outreach_companies c LEFT JOIN temp.activity ON activity.company=c.id
        LEFT JOIN outreach_events e ON e.id=activity.latest
        WHERE NOT EXISTS(SELECT 1 FROM company_alias WHERE alias=c.id)
        AND (instr(c.identity,?) OR EXISTS(SELECT 1 FROM company_alias a
        JOIN outreach_companies x ON x.id=a.alias WHERE a.target=c.id AND instr(x.identity,?))) AND (?='' OR coalesce(e.state,'new')=?)"""
    args = (normalize(query), normalize(query), state, state)
    total = db.execute("SELECT count(*)" + sql, args).fetchone()[0]
    ranked = body.get("ranked", False)
    scores = company_score.rank(db, filter_review._profile(db, owner), body.get("internships", False)) if ranked else {}
    if ranked:
        db.execute("CREATE TEMP TABLE IF NOT EXISTS rating(id INTEGER PRIMARY KEY, score INTEGER)")
        db.execute("DELETE FROM temp.rating")
        db.executemany("INSERT INTO rating VALUES(?,?)", ((k, v["score"]) for k,v in scores.items()))
    order = "coalesce((SELECT score FROM rating WHERE id=c.id),0) DESC," if ranked else ""
    fields = ("c.id,substr(c.name,1,120) name,json_array_length(c.contacts) contacts"
              if compact else "c.id,c.name,c.website,c.checked,c.contacts")
    rows = db.execute("SELECT " + fields + """,
        coalesce(e.state,'new') AS state,coalesce(e.id,0) AS revision,
        coalesce(activity.contacted,0) AS contacted""" + sql +
        " ORDER BY " + order + " c.identity LIMIT ? OFFSET ?", (*args, limit, offset))
    items = [dict(r) for r in rows]
    if not compact:
        for item in items:
            item["contacts"] = len(json.loads(item["contacts"]))
    if items:
        ids = [item["id"] for item in items]
        slots = ",".join("?" for _ in ids)
        counts = {cid: (jobs, applied) for cid, jobs, applied in db.execute(
            f"""SELECT company,count(*),sum(applied) FROM directory_sources
                WHERE company IN ({slots}) GROUP BY company""", ids)}
        for item in items:
            jobs, applied = counts.get(item["id"], (0, 0))
            item.update(jobs=jobs, applied=applied if owner == 1 else 0)
    if ranked:
        for item in items:
            rating = scores.get(item["id"], company_score.empty())
            item["rating"] = ({k: rating[k] for k in ("score", "allowed", "job_id") if k in rating}
                              if compact else rating)
    if compact:
        end = offset + len(items)
        return dict(total=total, items=items, next_offset=end if end < total else None)
    return dict(total=total, items=items, profiles=[dict(r) for r in db.execute(
        "SELECT id,name FROM review_profiles ORDER BY id")])


def detail(db, owner, company, internships=False):
    cid = company["id"]
    events = [dict(r) for r in db.execute("""SELECT id,state,note,created FROM directory_events
        WHERE owner=? AND company=? ORDER BY id DESC LIMIT 50""", (owner, cid))]
    domains = company_score.domains(db, company)
    sites = [item["url"] for item in domains]
    context, version = outreach_drafts.inputs(db, owner, company, internships)
    draft = outreach_drafts.latest(db, owner, cid, version)
    jobs = [dict(r) for r in db.execute("""SELECT j.id,j.title,j.source FROM directory_sources s
        JOIN jobs j ON s.job_id=j.id WHERE s.company=? ORDER BY j.created DESC LIMIT 10""", (cid,))]
    splits = [dict(r) for r in db.execute("""SELECT p.job_id,c.name,c.id FROM company_split p
        JOIN outreach_companies c ON p.target=c.id WHERE p.original=?""", (cid,))]
    imported = [r[0] for r in db.execute("""SELECT DISTINCT l.website FROM csv_links l
        LEFT JOIN company_alias a ON a.alias=l.company WHERE coalesce(a.target,l.company)=? AND l.website!=''""",(cid,))]
    return dict(id=cid, imported=imported, aliases=company_identity.aliases(db, cid), splits=splits, name=company["name"], website=company["website"], checked=company["checked"],
                contacts=json.loads(company["contacts"]), candidates=sites, events=events, jobs=jobs,
                external=[], domains=domains, rating=context["score"], draft=draft)


def handle(action, body, *, compact=False):
    owner, cid = body.get("owner"), body.get("id")
    internships = body.get("internships", False)
    if type(internships) is not bool or type(body.get("ranked", False)) is not bool:
        raise ValueError("Invalid ranking options")
    if action == "import":
        from .company_sources import imports
        with core.connect() as db:
            install(db, owner)
            if body.get("operation") != "preview":
                return imports.apply(db, owner, body)
        return imports.preview(owner, body)
    with core.connect() as db:
        install(db, owner)
        if action in ("career-history", "career-opportunities", "career-funnel", "career-stage"):
            from . import career
            return career.handle(db, owner, action, body)
        if action == "metrics":
            return outreach_metrics.report(db, owner, body)
        if action == "csv":
            return company_sources.handle(db, owner, body)
        if action == "discover":
            return discover(db)
        if action == "list":
            return listing(db, owner, body, compact=compact)
        if type(cid) is not int or not 0 < cid < 2**63:
            raise ValueError("Invalid company")
        if action == "record":
            db.execute("BEGIN IMMEDIATE")
        company = db.execute("SELECT * FROM outreach_companies WHERE id=?", (cid,)).fetchone()
        if not company:
            raise ValueError("Unknown company")
        if action == "identity":
            return company_identity.change(db, owner, cid, body)
        if db.execute("SELECT 1 FROM company_alias WHERE alias=?", (cid,)).fetchone():
            raise ValueError("Компания объединена. Обнови каталог.")
        if action == "sources":
            offset = body.get("offset", 0)
            if type(offset) is not int or not 0 <= offset <= 10000000:
                raise ValueError("Invalid offset")
            return {"items": [dict(row) for row in db.execute("""SELECT j.id,j.title,j.source
                FROM outreach_sources s JOIN jobs j ON s.job_id=j.id
                WHERE s.company=? AND NOT EXISTS(SELECT 1 FROM company_split WHERE job_id=s.job_id)
                ORDER BY j.created DESC,j.id LIMIT 11 OFFSET ?""", (cid, offset))]}
        if action == "detail":
            return detail(db, owner, company, internships)
        if action == "record":
            state, note = body.get("state"), body.get("note", "")
            if state not in STATES or not isinstance(note, str) or len(note) > 2000:
                raise ValueError("Invalid status or note")
            last = db.execute("SELECT max(id) FROM directory_events WHERE owner=? AND company=?",
                              (owner, cid)).fetchone()[0] or 0
            if type(body.get("revision")) is not int or body["revision"] != last:
                raise ValueError("История изменилась. Открой компанию заново.")
            if state == "contacted" and db.execute(
                "SELECT 1 FROM directory_events WHERE owner=? AND company=? AND state IN ('contacted','replied','interview','offer','rejected')",
                (owner, cid)
            ).fetchone():
                raise ValueError("Контакт уже зарегистрирован в этом профиле")
            event = db.execute("INSERT INTO outreach_events(owner,company,state,note,created) VALUES(?,?,?,?,?)",
                               (owner, cid, state, note.strip(), time.time()))
            if compact:
                return dict(id=cid, state=state, revision=event.lastrowid)
            return detail(db, owner, company, internships)
        if action == "scan":
            start = company_sites.public_page(body.get("website"))
            root = company_sites.site(start)
            postings = [r[0] for r in db.execute("""SELECT j.url FROM directory_sources s
                JOIN jobs j ON s.job_id=j.id WHERE s.company=? ORDER BY j.created DESC LIMIT 20""", (cid,))]
        elif action == "search-domains":
            aliases, hosts = domain_search.local_evidence(db, company)
        elif action not in ("draft", "analysis"):
            raise ValueError("Unknown directory action")
    if action == "search-domains":
        return {"external": domain_search.search(company, body.get("provider", "brave"), aliases=aliases, hosts=hosts)}
    if action == "draft":
        return outreach_drafts.prepare(owner, company, body)
    if action == "analysis":
        return outreach_drafts.analyze(owner, company, internships)
    contacts = company_sites.scan(start, postings)
    with core.connect() as db:
        if not db.execute("""UPDATE outreach_companies SET website=?,contacts=?,checked=?
            WHERE id=? AND checked IS ? AND identity=?
            AND NOT EXISTS(SELECT 1 FROM company_alias WHERE alias=?)""",
            (root, json.dumps(contacts), time.time(), cid, company["checked"], company["identity"], cid)).rowcount:
            raise ValueError("Company changed. Reload before scanning.")
        return dict(website=root, contacts=contacts)
