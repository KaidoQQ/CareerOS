"""Shared company directory with separate activity per local review profile."""
import json
import time
import unicodedata

from . import delivery, domain_search, company_score, company_sites, core, filter_review, outreach_drafts

STATES = ("new", "saved", "contacted", "replied", "skip")
SCHEMA = (
    *delivery.SCHEMA, domain_search.SCHEMA, domain_search.REVIEW, domain_search.RUNS, outreach_drafts.SCHEMA,
    "CREATE INDEX IF NOT EXISTS outreach_versions ON outreach_drafts(owner,company,revision DESC)",
    """CREATE TABLE IF NOT EXISTS outreach_companies(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, identity TEXT NOT NULL UNIQUE,
        website TEXT NOT NULL DEFAULT '', contacts TEXT NOT NULL DEFAULT '[]', checked REAL)""",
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
    for statement in SCHEMA:
        db.execute(statement)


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
            ON CONFLICT(job_id) DO UPDATE SET company=excluded.company, candidate=excluded.candidate,
            applied=max(applied,excluded.applied)""", (row["id"], cid, candidate, row["status"] == "applied"))
        linked += 1
    total = db.execute("SELECT COUNT(*) FROM outreach_companies").fetchone()[0]
    return dict(total=total, added=total-before, linked=linked)


def listing(db, owner, body):
    offset, limit = body.get("offset", 0), body.get("limit", 20)
    query, state = body.get("query", ""), body.get("state", "")
    if (type(offset) is not int or not 0 <= offset <= 10000000 or type(limit) is not int
            or not 1 <= limit <= 50 or not isinstance(query, str) or len(query) > 160
            or state not in ("", *STATES)):
        raise ValueError("Invalid directory filter")
    sql = """ FROM outreach_companies c LEFT JOIN outreach_events e ON e.id=(
        SELECT id FROM outreach_events WHERE owner=? AND company=c.id ORDER BY id DESC LIMIT 1)
        WHERE instr(c.identity,?) AND (?='' OR coalesce(e.state,'new')=?)"""
    args = (owner, normalize(query), state, state)
    total = db.execute("SELECT count(*)" + sql, args).fetchone()[0]
    ranked = body.get("ranked", False)
    scores = company_score.rank(db, filter_review._profile(db, owner), body.get("internships", False)) if ranked else {}
    if ranked:
        db.execute("CREATE TEMP TABLE rating(id INTEGER PRIMARY KEY, score INTEGER)")
        db.executemany("INSERT INTO rating VALUES(?,?)", ((k, v["score"]) for k,v in scores.items()))
    order = "coalesce((SELECT score FROM rating WHERE id=c.id),0) DESC," if ranked else ""
    rows = db.execute("""SELECT c.id,c.name,c.website,c.checked,c.contacts,
        coalesce(e.state,'new') AS state,coalesce(e.id,0) AS revision,
        (SELECT count(*) FROM outreach_sources WHERE company=c.id) AS jobs,
        (SELECT count(*) FROM outreach_sources WHERE company=c.id AND applied AND ?=1) AS applied,
        EXISTS(SELECT 1 FROM outreach_events WHERE company=c.id AND owner=?
            AND state IN ('contacted','replied')) AS contacted""" + sql +
        " ORDER BY " + order + " c.identity LIMIT ? OFFSET ?", (owner, owner, *args, limit, offset))
    items = [{**dict(r), "contacts": len(json.loads(r["contacts"]))} for r in rows]
    if ranked:
        for item in items:
            item["rating"] = scores.get(item["id"], company_score.empty())
    return dict(total=total, items=items, profiles=[dict(r) for r in db.execute(
        "SELECT id,name FROM review_profiles ORDER BY id")])


def detail(db, owner, company, internships=False):
    cid = company["id"]
    events = [dict(r) for r in db.execute("""SELECT id,state,note,created FROM outreach_events
        WHERE owner=? AND company=? ORDER BY id DESC LIMIT 50""", (owner, cid))]
    domains = company_score.domains(db, company)
    sites = [item["url"] for item in domains]
    context, version = outreach_drafts.inputs(db, owner, company, internships)
    draft = outreach_drafts.latest(db, owner, cid, version)
    jobs = [dict(r) for r in db.execute("""SELECT j.id,j.title,j.source FROM outreach_sources s
        JOIN jobs j ON s.job_id=j.id WHERE s.company=? ORDER BY j.created DESC LIMIT 10""", (cid,))]
    return dict(id=cid, name=company["name"], website=company["website"], checked=company["checked"],
                contacts=json.loads(company["contacts"]), candidates=sites, events=events, jobs=jobs,
                domain_metrics=domain_search.metrics(db), external=domain_search.read(db, cid), domains=domains, rating=context["score"], draft=draft)


def handle(action, body):
    owner, cid = body.get("owner"), body.get("id")
    internships = body.get("internships", False)
    if type(internships) is not bool or type(body.get("ranked", False)) is not bool:
        raise ValueError("Invalid ranking options")
    with core.connect() as db:
        install(db, owner)
        if action == "discover":
            return discover(db)
        if action == "list":
            return listing(db, owner, body)
        if type(cid) is not int or not 0 < cid < 2**63:
            raise ValueError("Invalid company")
        company = db.execute("SELECT * FROM outreach_companies WHERE id=?", (cid,)).fetchone()
        if not company:
            raise ValueError("Unknown company")
        if action == "review-domain":
            return domain_search.review(db, cid, body)
        if action == "detail":
            return detail(db, owner, company, internships)
        if action == "record":
            state, note = body.get("state"), body.get("note", "")
            if state not in STATES or not isinstance(note, str) or len(note) > 2000:
                raise ValueError("Invalid status or note")
            db.execute("BEGIN IMMEDIATE")
            last = db.execute("SELECT max(id) FROM outreach_events WHERE owner=? AND company=?",
                              (owner, cid)).fetchone()[0] or 0
            if type(body.get("revision")) is not int or body["revision"] != last:
                raise ValueError("История изменилась. Открой компанию заново.")
            if state == "contacted" and db.execute(
                "SELECT 1 FROM outreach_events WHERE owner=? AND company=? AND state IN ('contacted','replied')",
                (owner, cid)
            ).fetchone():
                raise ValueError("Контакт уже зарегистрирован в этом профиле")
            db.execute("INSERT INTO outreach_events(owner,company,state,note,created) VALUES(?,?,?,?,?)",
                       (owner, cid, state, note.strip(), time.time()))
            return detail(db, owner, company, internships)
        if action == "scan":
            root = company_sites.site(body.get("website"))
        elif action not in ("draft", "analysis", "search-domains"):
            raise ValueError("Unknown directory action")
    if action == "search-domains":
        return {"external": domain_search.search(company)}
    if action == "draft":
        return outreach_drafts.prepare(owner, company, body)
    if action == "analysis":
        return outreach_drafts.analyze(owner, company, internships)
    contacts = company_sites.scan(root)
    with core.connect() as db:
        if not db.execute("""UPDATE outreach_companies SET website=?,contacts=?,checked=?
            WHERE id=? AND checked IS ?""", (root, json.dumps(contacts), time.time(), cid, company["checked"])).rowcount:
            raise ValueError("Company changed. Reload before scanning.")
        return dict(website=root, contacts=contacts)
