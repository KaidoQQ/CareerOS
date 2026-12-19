"""Unified career timeline, opportunity stages and cohort conversion."""
from collections import Counter
import re
import time

from . import career_sources as sources, outreach_metrics


def advance(current, target, manual):
    if target is None:
        return current
    if manual or current is None:
        return target
    # Incoming messages and retries can add facts without changing a hiring decision.
    if current in ("offer", "rejected") or sources.STAGES.index(target) <= sources.STAGES.index(current):
        return current
    return target


def project(db, owner):
    aliases = dict(db.execute("SELECT alias,target FROM company_alias"))
    directory = dict(db.execute("SELECT job_id,company FROM directory_sources"))
    names = dict(db.execute("SELECT id,name FROM outreach_companies"))
    # A linked draft can predate directory discovery. Use its company only
    # when all direct evidence agrees, with directory overrides taking priority.
    for job, company in db.execute("""SELECT job_id,min(company) FROM career_events
            WHERE owner=? AND job_id IS NOT NULL AND company IS NOT NULL
            GROUP BY job_id HAVING min(company)=max(company)""", (owner,)):
        directory.setdefault(job, aliases.get(company, company))
    titles = {r[0]: r[1:] for r in db.execute("SELECT id,title,company,source FROM jobs")}
    groups = {}
    events = []
    changes = []
    for row in db.execute("""SELECT * FROM career_events WHERE owner=?
            ORDER BY coalesce(occurred,recorded),source!='catalog',id""", (owner,)):
        e = dict(row)
        job, raw = e["job_id"], e["company"]
        company = directory.get(job, aliases.get(raw, raw))
        key = "job:" + job if job else f"company:{company}"
        title, employer, portal = titles.get(job, (None, None, None))
        item = groups.setdefault(key, dict(opportunity=key, job_id=job, company_id=company,
            company_name=names.get(company, employer), title=title, job_source=portal, stage=None, revision=0,
            first_at=None, last_at=None, reached={}, channels=set()))
        old = item["stage"]
        target = e["target"]
        explicit = e["source"] == "manual" or (
            e["source"] == "directory" and target in ("interview", "offer", "rejected"))
        stage = advance(old, target, explicit)
        if (old, stage) != (e["previous"], e["stage"]):
            changes.append((old, stage, e["id"], owner))
        e.update(previous=old, stage=stage, opportunity=key, company_id=company, job_source=portal)
        e["original_company_id"] = e.pop("company")
        item["stage"] = stage
        item["revision"] = max(item["revision"], e["id"])
        item["channels"].add(e["channel"])
        if target:
            item["reached"].setdefault(target, e["occurred"])
            if item["first_at"] is None:
                item["first_at"] = e["occurred"]
        item["last_at"] = e["occurred"] or item["last_at"]
        events.append(e)
    if changes:
        db.executemany("UPDATE career_events SET previous=?,stage=? WHERE id=? AND owner=?", changes)
    for item in groups.values():
        item["channels"] = sorted(item["channels"])
    return groups, events


def transition(db, owner, body, groups):
    key, stage = body.get("opportunity"), body.get("stage")
    token, revision = body.get("request_id"), body.get("revision")
    if (not isinstance(key, str) or stage not in sources.STAGES or type(revision) is not int
            or revision < 0 or not isinstance(token, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,100}", token)):
        raise ValueError("Invalid opportunity, stage, revision or request_id")
    item = groups.get(key)
    if not item and revision == 0:
        # Explicitly start tracking an existing shared job or company.
        job = company = None
        if key.startswith("job:") and db.execute("SELECT 1 FROM jobs WHERE id=?", (key[4:],)).fetchone():
            job = key[4:]
            row = db.execute("SELECT company FROM directory_sources WHERE job_id=?", (job,)).fetchone()
            company = row[0] if row else None
        elif re.fullmatch(r"company:[1-9][0-9]{0,17}", key):
            company = int(key[8:])
            if not db.execute("""SELECT 1 FROM outreach_companies WHERE id=?
                    AND id NOT IN (SELECT alias FROM company_alias)""", (company,)).fetchone():
                raise ValueError("Unknown company")
        else:
            raise ValueError("Unknown opportunity")
        item = dict(job_id=job, company_id=company, revision=0, stage=None)
    if not item:
        raise ValueError("Reload the opportunity")
    prior = db.execute("""SELECT id,job_id,company,target FROM career_events WHERE owner=?
        AND source='manual' AND source_key=?""", (owner, token)).fetchone()
    if prior:
        if (prior["job_id"] != item["job_id"] or prior["target"] != stage
                or (not item["job_id"] and prior["company"] != item["company_id"])):
            raise ValueError("request_id already used")
        return dict(event_id=prior["id"], replay=True, item=item)
    if revision != item["revision"]:
        raise ValueError("Stage changed. Reload the opportunity.")
    if stage == item["stage"]:
        raise ValueError("Stage already current")
    now = time.time()
    if item["job_id"]:
        catalog = db.execute("SELECT created FROM jobs WHERE id=?", (item["job_id"],)).fetchone()
        if catalog:
            db.execute(sources.INSERT + " ON CONFLICT(owner,source,source_key) DO NOTHING",
                       (owner, item["job_id"], item["company_id"], None, "catalog", "found",
                        "catalog", item["job_id"], sources.timestamp(catalog[0]), now, "found"))
    event = db.execute(sources.INSERT, (owner, item["job_id"], item["company_id"], None,
        "manual", "stage", "manual", token, now, now, stage))
    return dict(event_id=event.lastrowid, replay=False, item=project(db, owner)[0][key])


def funnel(items, body):
    bounds = None
    if "start" in body or "end" in body:
        _, bounds = outreach_metrics.period(body)
    current, reached = Counter(), Counter()
    cohort = []
    for item in items:
        first = item["first_at"]
        if not item["stage"] or (bounds and (first is None or not bounds[0] <= first < bounds[1])):
            continue
        cohort.append(item)
        current[item["stage"]] += 1
        reached.update(item["reached"].keys())
    conversions = []
    for start, end in (("found","saved"), ("found","applied"), ("saved","applied"),
                       ("applied","replied"), ("applied","interview"), ("replied","interview"),
                       ("interview","offer"), ("applied","offer"), ("applied","rejected")):
        eligible = converted = 0
        for item in cohort:
            a, b = item["reached"].get(start), item["reached"].get(end)
            if a is not None:
                eligible += 1
                converted += int(b is not None and b >= a)
        conversions.append({"from": start, "to": end, "eligible": eligible, "converted": converted,
                            "percent": round(100 * converted / eligible, 2) if eligible else None})
    return dict(total=len(cohort), current={k: current[k] for k in sources.STAGES},
                reached={k: reached[k] for k in sources.STAGES}, conversions=conversions)


def handle(db, owner, action, body):
    limit, offset = body.get("limit", 25), body.get("offset", 0)
    if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or not 0 <= offset < 2**31:
        raise ValueError("Invalid pagination")
    db.execute("BEGIN IMMEDIATE")
    sources.sync(db, owner, time.time())
    groups, events = project(db, owner)
    if action == "career-stage":
        return transition(db, owner, body, groups)
    company = body.get("company_id")
    if company is not None and (type(company) is not int or not 0 < company < 2**63):
        raise ValueError("Invalid company_id")
    key = body.get("opportunity")
    if key is not None and not isinstance(key, str):
        raise ValueError("Invalid opportunity")
    stage = body.get("stage")
    if stage is not None and stage not in sources.STAGES:
        raise ValueError("Invalid stage")
    selected = {k: v for k,v in groups.items() if (company is None or company == v["company_id"])
                and (key is None or k == key) and (stage is None or stage == v["stage"])}
    if action == "career-funnel":
        return funnel(selected.values(), body)
    if action == "career-history":
        rows = [e for e in reversed(events) if e["opportunity"] in selected]
    else:
        rows = sorted(selected.values(), key=lambda i: (i["last_at"] or 0, i["revision"]), reverse=True)
    end = offset + limit
    return dict(total=len(rows), items=rows[offset:end], next_offset=end if end < len(rows) else None)
