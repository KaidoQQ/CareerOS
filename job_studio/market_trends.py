"""First-observation cohorts. Only normalized technologies, never CV or letter content."""
from collections import Counter
from itertools import combinations
import json

from . import skill_gap
from .read_api import table_exists


def install(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if table_exists(db, "market_first"):
            return
        db.execute("""CREATE TABLE market_first(
            id TEXT PRIMARY KEY, first_seen TEXT, last_seen TEXT, published TEXT,
            title TEXT, location TEXT, work_mode TEXT, source TEXT,
            skills TEXT, reconstructed INTEGER NOT NULL)""")
        db.create_function("initial_skills", 2, lambda title, body: json.dumps(tags(title, body)))
        try:
            db.execute("""INSERT INTO market_first
                SELECT id,created,created,published_at,title,location,work_mode,source,
                       initial_skills(title,substr(description,1,6000)),1 FROM jobs""")
        finally:
            db.create_function("initial_skills", 2, None)
        db.execute("CREATE INDEX market_period ON market_first(julianday(first_seen),id)")
        db.execute("""CREATE TRIGGER market_insert AFTER INSERT ON jobs BEGIN
            INSERT INTO market_first VALUES(NEW.id,NEW.created,NEW.created,NEW.published_at,
                NEW.title,NEW.location,NEW.work_mode,NEW.source,NULL,0); END""")
        db.execute("""CREATE TRIGGER market_delete AFTER DELETE ON jobs BEGIN
            DELETE FROM market_first WHERE id=OLD.id; END""")


def tags(title, body):
    return sorted(skill_gap.technologies(title or "") | skill_gap.technologies((body or "")[:6000]))


def observe(db, row):
    # Also handle inserts by older clients that only fired the metadata trigger.
    key = row["id"]
    found = db.execute("SELECT skills IS NULL FROM market_first WHERE id=?", (key,)).fetchone()
    if found and found[0]:
        db.execute("UPDATE market_first SET skills=? WHERE id=?",
                   (json.dumps(tags(row["title"], row["description"])), key))
    db.execute("UPDATE market_first SET last_seen=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?", (key,))


def cohort(db, where, params, start, end, cap):
    imported = ""
    if table_exists(db, "external_gmail_applications"):
        imported = "AND NOT EXISTS (SELECT 1 FROM external_gmail_applications a WHERE a.job_id=m.id)"
    rows = db.execute(f"""SELECT m.*, date(first_seen) day,
            CASE WHEN skills IS NULL THEN (SELECT substr(description,1,6000) FROM jobs j WHERE j.id=m.id) END body
        FROM market_first m WHERE julianday(first_seen)>:start AND julianday(first_seen)<=:end
        AND job_rank(work_mode,location) IS NOT NULL {imported} {where}
        ORDER BY julianday(first_seen) DESC,id DESC LIMIT :cap""",
        dict(params, start=start, end=end, cap=cap+1)).fetchall()
    counts, pairs, sources, daily = Counter(), Counter(), Counter(), Counter()
    rebuilt = 0
    for row in rows[:cap]:
        skills = json.loads(row["skills"]) if row["skills"] else tags(row["title"], row["body"])
        counts.update(skills)
        pairs.update(combinations(skills, 2))
        sources[row["source"] or "—"] += 1
        daily[row["day"]] += 1
        rebuilt += row["reconstructed"]
    dates = db.execute("SELECT datetime(?),datetime(?)", (start,end)).fetchone()
    return dict(start=dates[0], end=dates[1], count=min(cap,len(rows)), truncated=len(rows)>cap,
                reconstructed=rebuilt, sources=sources, daily=sorted(daily.items())), counts, pairs


def compare(db, cfg, now, filters, args, cap):
    # Retain expired and applied jobs. Applying active-list constraints would bias older cohorts.
    if any(w.strip() for w in cfg["keywords"].split(",")):
        filters += " AND title_match(title)"
    days = cfg["days"]
    recent, new, pairs = cohort(db, filters, args, now-days, now, cap)
    prior, old, before = cohort(db, filters, args, now-2*days, now-days, cap)
    n, p = recent["count"], prior["count"]

    def movement(key, current, previous):
        diff = round(100*(current/n - previous/p), 1) if n and p else None
        return dict(key=key, current=current, previous=previous, delta=diff)

    changes = [movement(k, new[k], old[k]) for k in sorted(new.keys() | old.keys())]
    changes.sort(key=lambda x: (-abs(x["delta"] or 0), -x["current"]))
    combos = [movement(k, pairs[k], before[k]) for k in sorted(pairs, key=lambda k: (-pairs[k], k))[:10]]
    return dict(current=recent, previous=prior, changes=changes, pairs=combos,
                sourcesChanged=set(recent["sources"]) != set(prior["sources"]))
