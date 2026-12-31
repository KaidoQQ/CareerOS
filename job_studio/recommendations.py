"""Local, explainable vacancy suggestions. No model calls or dispatches."""
from collections import Counter
import re
import time

from . import career, career_sources, core, filter_review, list_pages, page_format

WEIGHT = {"replied": 1, "interview": 2, "offer": 3}
STOP = set("""a an for in of the and or with to i ii iii m f k w d x pl poland remote hybrid
    engineer engineering developer development software specialist programmer programista
    programistka intern internship junior mid middle senior lead principal staff position
    praca zdalna polska kraków warszawa warsaw full time part""".split())


def terms(title):
    title = re.sub(r"\b(back|front|full)[ -](end|stack)\b", r"\1\2", (title or "").casefold())
    return {word for word in re.findall(r"[\w]+(?:[+#]+|\.js)?", title[:256])
            if len(word) > 1 and not word.isnumeric() and word not in STOP}


def history(db, owner, now):
    # Reconstruct only job outcomes, using the same rollback rules as CRM.
    stages = {}
    for job, source, target in db.execute("""SELECT job_id,source,target FROM career_events
            WHERE owner=? AND job_id IS NOT NULL AND target IS NOT NULL AND source!='catalog'
              AND occurred<=? AND recorded<=? ORDER BY occurred,id""", (owner, now, now)):
        explicit = source == "manual" or (
            source == "directory" and target in ("interview", "offer", "rejected"))
        stages[job] = career.advance(stages.get(job), target, explicit)
    weights = Counter()
    samples = Counter()
    titles = db.execute("""SELECT id,title FROM jobs WHERE id IN (
        SELECT job_id FROM career_events WHERE owner=? AND target IN ('replied','interview','offer')
        AND occurred<=? AND recorded<=?)""", (owner, now, now))
    for job, title in titles:
        stage = stages.get(job)
        if stage not in WEIGHT:
            continue
        features = terms(title)
        if features:
            samples[stage] += 1
            weights.update({word: WEIGHT[stage] for word in features})
    return weights, samples


def candidates(db, owner, now, cap=501):
    cfg = filter_review._profile(db, owner)
    where, params = list_pages.profile_where(db, cfg, now / 86400 + 2440587.5)
    # Keep wanted review cards eligible. Never suggest ambiguous or contacted jobs.
    rows = db.execute(f"""SELECT id,title,company,location,work_mode,url FROM jobs
        WHERE {where} AND {list_pages.RANK} IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM review_cards r
              WHERE r.owner=:owner AND r.job_id=jobs.id AND r.choice='skip')
          AND NOT EXISTS (SELECT 1 FROM career_events e
              WHERE e.owner=:owner AND e.job_id=jobs.id
                AND (e.target IN ('applied','replied','interview','offer','rejected')
                     OR e.kind IN ('unknown','uncertain')))
        ORDER BY {list_pages.RANK}, {core.PROFILE_DATE} DESC, id LIMIT :cap""",
        dict(params, owner=owner, cap=cap))
    return [dict(row) for row in rows]


def suggest(db, owner, body):
    limit = body.get("limit", 10)
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Use limit 1..50")
    layout = body.get("layout", "objects")
    db.execute("BEGIN IMMEDIATE")
    now = time.time()
    career_sources.sync(db, owner, now)
    db.commit()
    db.execute("BEGIN")
    if body.get("adaptive") is True:
        from .adaptive_scoring import rank
        jobs = candidates(db, owner, now, cap=51)
        db.commit()
        return rank(db, owner, jobs, limit, layout)
    weights, samples = history(db, owner, now)
    jobs = candidates(db, owner, now)
    items = jobs[:500]
    for item in items:
        common = terms(item["title"]) & weights.keys()
        reasons = sorted(common, key=lambda w: (-weights[w], w))[:3]
        item.update(points=sum(weights[w] for w in reasons), reasons=reasons)
    # Stable ties preserve the profile's location and freshness order.
    items.sort(key=lambda item: -item["points"])
    return page_format.encode(dict(owner=owner, evidence=dict(samples), considered=len(items),
                                   truncated=len(jobs) > 500, items=items[:limit]), layout)
