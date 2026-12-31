"""Deterministic practice plans, independent of application and CV state."""
from math import ceil

from . import core, filter_review, skill_gap
from .read_api import table_exists

# Starter project budgets, not estimates of mastery.
HOURS = {"git": 3, "sql": 6, "docker": 6, "postgresql": 8, "redis": 5,
         "kafka": 8, "kubernetes": 12, "aws": 10, "azure": 10, "pytorch": 12}
GOALS = ("coverage", "demand", "short")


def completed(db, owner):
    if not table_exists(db, "roadmap_practice"):
        return []
    return [r[0] for r in db.execute(
        "SELECT skill FROM roadmap_practice WHERE owner=? ORDER BY skill", (owner,))]


def mark(body):
    owner, skill, done = (body.get(k) for k in ("owner", "skill", "done"))
    if (type(owner) is not int or not 1 <= owner < 2**63 or type(done) is not bool
            or not isinstance(skill, str) or skill not in skill_gap.TECH):
        raise ValueError("Invalid practice update")
    with core.connect() as db:
        filter_review._schema(db)
        db.execute("BEGIN IMMEDIATE")
        filter_review._profile(db, owner)
        db.execute("""CREATE TABLE IF NOT EXISTS roadmap_practice(
            owner INTEGER NOT NULL, skill TEXT NOT NULL, PRIMARY KEY(owner,skill))""")
        if done:
            db.execute("INSERT OR IGNORE INTO roadmap_practice VALUES(?,?)", (owner, skill))
        else:
            db.execute("DELETE FROM roadmap_practice WHERE owner=? AND skill=?", (owner, skill))
        return {"completed": completed(db, owner)}


def plan(sample, gap, options, done):
    if not isinstance(options, dict) or set(options) - {"goal", "hours", "first"}:
        raise ValueError("Invalid roadmap options")
    goal, hours, first = (options.get("goal", "coverage"), options.get("hours", 5),
                          options.get("first", ""))
    if (goal not in GOALS or type(hours) is not int or not 1 <= hours <= 40
            or not isinstance(first, str) or (first and first not in skill_gap.TECH)):
        raise ValueError("Invalid roadmap settings")
    targets = {i["skill"]: i for i in gap["items"] if i["weight"] and not i["confirmed"]}
    remaining = set(targets)
    needs = [(job, {s for s, w in signals.items() if w == 2 and s in targets})
             for job, signals in sample]
    steps, elapsed = [], 0
    while remaining and len(steps) < 5:
        def priority(s):
            gain = sum(missing == {s} for _, missing in needs)
            weight = targets[s]["weight"]
            score = {"coverage": gain, "demand": weight, "short": -HOURS.get(s, 8)}[goal]
            return (s != first, -score, -weight, -gain, s)

        skill = min(remaining, key=priority)
        remaining.remove(skill)
        item = targets[skill]
        gained = []
        for job, missing in needs:
            if missing == {skill}:
                gained.append(dict(id=job["id"], title=(job["title"] or "")[:100]))
            missing.discard(skill)
        duration = HOURS.get(skill, 8)
        start = elapsed // hours + 1
        elapsed += duration
        steps.append(dict(skill=skill, hours=duration, start=start, end=ceil(elapsed/hours),
                          gain=len(gained), required=item["required"], optional=item["optional"],
                          cv=item["cv"], examples=(gained or item["examples"])[:3]))
    return dict(steps=steps, choices=sorted(targets), completed=done, hours=elapsed,
                weeks=ceil(elapsed/hours), before=gap["covered"], eligible=gap["eligible"],
                after=gap["covered"]+sum(s["gain"] for s in steps), unreadable=gap["unreadable"])
