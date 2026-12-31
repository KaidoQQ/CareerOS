"""Descriptive statistics over a bounded sample of eligible saved listings."""
from collections import Counter

from . import core, filter_review, list_pages, workplace
from .adaptive_scoring.model import GROUPS, tokens

LIMIT = 500
TECH = set(GROUPS["tech"].split()) - {"golang"}
LEVEL = set(GROUPS["level"].split())


def overview(owner):
    if type(owner) is not int or not 1 <= owner < 2**63:
        raise ValueError("Invalid profile")
    with core.connect() as db:
        filter_review._schema(db)
        cfg = filter_review._profile(db, owner)
        now = db.execute("SELECT julianday('now')").fetchone()[0]
        where, params = list_pages.profile_where(db, cfg, now)
        rows = db.execute(f"""SELECT title,company,location,work_mode,substr(description,1,6000) AS body
            FROM jobs WHERE {where} AND {list_pages.RANK} IS NOT NULL
            ORDER BY {core.PROFILE_DATE} DESC,id LIMIT :n""", dict(params, n=LIMIT+1)).fetchall()

    companies = set()
    groups = {name: Counter() for name in ("skills", "modes", "locations", "levels")}
    for row in rows[:LIMIT]:
        company = " ".join((row["company"] or "").casefold().split())
        if company and company not in {"unknown", "n/a", "—"}:
            companies.add(company)
        title = tokens(row["title"] or "")
        words = set(title + tokens(row["body"] or ""))
        skills = words & TECH
        # Avoid counting ordinary English 'go' as a programming language.
        if "go" in skills and "go" not in title and "golang" not in (row["body"] or "").lower():
            skills.remove("go")
        groups["skills"].update(sorted(skills))
        groups["modes"][row["work_mode"] or "unknown"] += 1
        city = workplace.city_label(row["location"] or "")
        if city:
            groups["locations"][city] += 1
        level = next((w for w in title if w in LEVEL), "unknown")
        groups["levels"]["intern" if level == "internship" else level] += 1

    return dict(count=min(len(rows), LIMIT), truncated=len(rows)>LIMIT, companies=len(companies),
                days=cfg["days"], **{key: group.most_common(10) for key, group in groups.items()})
