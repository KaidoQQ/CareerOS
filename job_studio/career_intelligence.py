"""Descriptive statistics over a bounded sample of eligible saved listings."""
from collections import Counter

from . import core, filter_review, list_pages, market_trends, prescore, skill_gap, workplace
from .adaptive_scoring.model import GROUPS, tokens

LIMIT = 500
LEVEL = set(GROUPS["level"].split())


def level_of(title):
    level = next((w for w in tokens(title or "") if w in LEVEL), "unknown")
    return "intern" if level == "internship" else level


def overview(owner, filters=None, *, gaps=False, trends=False, salaries=None, roadmap=None, pay_pages=None):
    if salaries not in (None, "all", "level", "company"):
        raise ValueError("Invalid salary grouping")
    if salaries is not None:
        from .salary_intelligence import analyze, identities, offsets
        pages = offsets(pay_pages)
    if filters is None:
        filters = {}
    if not isinstance(filters, dict) or set(filters) - {"title", "location", "source", "level", "days"}:
        raise ValueError("Invalid market filters")
    if type(owner) is not int or not 1 <= owner < 2**63:
        raise ValueError("Invalid profile")
    with core.connect() as db:
        filter_review._schema(db)
        cfg = filter_review._profile(db, owner)
        days = filters.get("days", cfg["days"])
        if type(days) is not int or not 1 <= days <= 90:
            raise ValueError("Invalid period")
        cfg["days"] = min(days, cfg["days"])
        now = db.execute("SELECT julianday('now')").fetchone()[0]
        where, params = list_pages.profile_where(db, cfg, now)
        db.create_function("market_level", 1, level_of, deterministic=True)
        db.create_function("market_fold", 1, lambda s: workplace.folded(s or ""), deterministic=True)
        conditions = ""
        for key in ("title", "location", "source", "level"):
            value = filters.get(key, "")
            if not isinstance(value, str) or len(value) > 100:
                raise ValueError("Invalid market filter")
            if value.strip():
                conditions += (" AND market_level(title)=:level" if key == "level"
                          else f" AND instr(market_fold({key}), :{key})>0")
                params[key] = workplace.folded(value.strip())
        extra = {}
        where += conditions
        db.execute("BEGIN")
        if trends:
            extra["trends"] = market_trends.compare(db, cfg, now, conditions, params, LIMIT)
        pay = ", (SELECT amount FROM job_salary WHERE job_id=jobs.id AND job_id NOT IN (SELECT job_id FROM salary_unlisted)) AS amount" if salaries else ""
        rows = db.execute(f"""SELECT id,title,company,source,location,work_mode,substr(description,1,6000) AS body{pay}
            FROM jobs WHERE {where} AND {list_pages.RANK} IS NOT NULL
            ORDER BY {core.PROFILE_DATE} DESC,id LIMIT :n""", dict(params, n=LIMIT+1)).fetchall()

        if roadmap is not None:
            from . import career_roadmap
            done = career_roadmap.completed(db, owner)
        if salaries is not None:
            links = identities(db, rows[:LIMIT])

    sample = []
    companies = set()
    groups = {name: Counter() for name in ("skills", "modes", "locations", "levels")}
    for row in rows[:LIMIT]:
        company = " ".join((row["company"] or "").casefold().split())
        if company and company not in {"unknown", "n/a", "—"}:
            companies.add(company)
        signals = skill_gap.requirements(row["title"] or "", row["body"] or "")
        sample.append((row, signals))
        groups["skills"].update(sorted(signals))
        groups["modes"][row["work_mode"] or "unknown"] += 1
        city = workplace.city_label(row["location"] or "")
        if city:
            groups["locations"][city] += 1
        groups["levels"][level_of(row["title"])] += 1

    if salaries is not None:
        extra["salaries"] = analyze(links, rows[:LIMIT], salaries, level_of,
                                    {row["id"]: skills for row, skills in sample}, pages)

    if gaps or roadmap is not None:
        cv, unreadable = "", False
        if cfg["cv_path"] and sample:
            try:
                cv = prescore.read_pdf_text(cfg["cv_path"], owner)[:16000]
                unreadable = not cv.strip()
            except Exception:
                unreadable = True
        gap = skill_gap.analyze(sample, cfg["profile"][:16000], cv, unreadable)
        if gaps:
            extra["gap"] = gap
        if roadmap is not None:
            extra["roadmap"] = career_roadmap.plan(sample, gap, roadmap, done)
    return dict(count=min(len(rows), LIMIT), truncated=len(rows)>LIMIT, companies=len(companies),
                days=cfg["days"], **extra, **{key: group.most_common(10) for key, group in groups.items()})
