"""Bounded profile and archive queries with a stable insertion horizon."""
import base64
import hashlib
import json
from functools import lru_cache

from . import core, workplace
from .read_api import table_exists


class StaleCursor(ValueError):
    pass


def profile_where(db, cfg, now, owner=None):
    words = tuple(w.strip().casefold() for w in cfg["keywords"].split(",") if w.strip())

    @lru_cache(maxsize=1024)
    def priority(mode, location):
        return workplace.priority({"location": workplace.city_label(location), "work_mode": mode}, cfg)

    db.create_function("job_rank", 2, priority, deterministic=True)
    # Unary + keeps the broad eligibility test from preferring the status index
    # over the date range. An explicit single-status filter can still use it.
    filters = ["+status IN ('new','draft','reviewed')",
               f"{core.PROFILE_DATE} BETWEEN :now - :age AND :now",
               "(COALESCE(expires_at,'')='' OR julianday(expires_at)>:now)"]
    params = dict(age=cfg["days"], now=now)
    if owner is not None:
        filters += ["status != 'reviewed'", """NOT EXISTS
            (SELECT 1 FROM review_cards r WHERE r.owner=:owner AND r.job_id=jobs.id)"""]
        params["owner"] = owner
    if table_exists(db, "applications"):
        filters.append("NOT EXISTS (SELECT 1 FROM applications a WHERE a.job_id=jobs.id)")
    if words:
        def title_match(title):
            folded = (title or "").casefold()
            return any(w in folded for w in words)
        db.create_function("title_match", 1, title_match, deterministic=True)
        filters.append("title_match(title)")
    return " AND ".join(filters), params


FIELDS = "id,title,company,url,location,work_mode,published_at,created,status,source"
RANK = "job_rank(work_mode,location)"


def matches(db, cfg, owner=None, limit=-1, status=""):
    now = db.execute("SELECT julianday('now')").fetchone()[0]
    where, params = profile_where(db, cfg, now, owner)
    if status:
        where += " AND status=:status"
    rows = db.execute(f"""SELECT {FIELDS} FROM jobs WHERE {where} AND {RANK} IS NOT NULL
        ORDER BY {RANK}, {core.PROFILE_DATE} DESC, id LIMIT :limit""",
        dict(params, limit=limit, status=status))
    return [dict(row, location=workplace.city_label(row["location"])) for row in rows]


def _encode(values):
    return base64.urlsafe_b64encode(json.dumps(values, separators=(",", ":")).encode()).decode()


def _decode(cursor, version):
    try:
        if not isinstance(cursor, str) or len(cursor) > 2048:
            raise ValueError
        tag, horizon, now, position, anchor = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
        if (type(horizon) is not int or not 0 <= horizon < 2**63 or type(now) is not float
                or not 0 < now < 6000000 or type(position) is not int or not 0 <= position < 2**63
                or (anchor is not None and not (isinstance(anchor, list) and len(anchor) == 3
                    and type(anchor[0]) is int and 0 <= anchor[0] <= 3
                    and type(anchor[1]) is float and isinstance(anchor[2], str)))):
            raise ValueError
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid page cursor") from None
    if tag != version:
        raise StaleCursor("Profile or filters changed. Reload the first page.")
    return horizon, now, position, anchor


def page(db, cfg, owner, scope, query, status, days, offset, limit, cursor):
    version = hashlib.sha256(json.dumps([owner, cfg, scope, query, status, days],
                                        sort_keys=True).encode()).hexdigest()[:24]
    if cursor:
        horizon, now, offset, anchor = _decode(cursor, version)
    else:
        horizon, now = db.execute("SELECT coalesce(max(rowid),0),julianday('now') FROM jobs").fetchone()
        anchor = None
    start_cursor = _encode([version, horizon, now, offset, anchor])
    profile, args = profile_where(db, cfg, now)
    args.update(horizon=horizon, status=status, days=int(days or 0), query=query.casefold())
    db.create_function("casefold", 1, str.casefold, deterministic=True)
    extra = []
    if status:
        extra.append("status=:status")
    if days:
        extra.append("julianday(published_at)>:now-:days AND julianday(published_at)<=:now")
    if query:
        extra.append("instr(casefold(coalesce(title,'')||' '||coalesce(company,'')||' '||coalesce(source,'')),:query)>0")
    fence = "rowid<=:horizon"
    eligible = f"{fence} AND {profile} AND {RANK} IS NOT NULL"
    matched = db.execute("SELECT count(*) FROM jobs WHERE " + eligible, args).fetchone()[0]
    ranked = scope == "matches"
    where = " AND ".join([fence, *extra] + ([profile, RANK + " IS NOT NULL"] if ranked else []))
    total = matched if ranked and not extra else db.execute(
        "SELECT count(*) FROM jobs WHERE " + where, args).fetchone()[0]
    order = core.NEWEST_ORDER + ", id"
    fields = FIELDS if ranked else FIELDS.replace(",url,", ",")
    skip = offset
    if ranked:
        order = "priority, stamp DESC, id"
        if anchor:
            args.update(zip(("rank", "date", "key"), anchor))
            where += f" AND ({RANK}, -{core.PROFILE_DATE}, id) > (:rank, -:date, :key)"
            skip = 0
    if ranked:
        # Sort only covering-index columns. Fetch company, URL etc. for the bounded result.
        sql = f"""WITH chosen AS (
            SELECT rowid AS rid, id, {RANK} AS priority, {core.PROFILE_DATE} AS stamp
            FROM jobs WHERE {where} ORDER BY {order} LIMIT :size OFFSET :skip)
            SELECT {', '.join('jobs.' + col for col in FIELDS.split(','))}, priority, stamp
            FROM chosen JOIN jobs ON jobs.rowid=chosen.rid
            ORDER BY priority, stamp DESC, chosen.id"""
    else:
        sql = f"SELECT {fields} FROM jobs WHERE {where} ORDER BY {order} LIMIT :size OFFSET :skip"
    rows = db.execute(sql, dict(args, size=limit+1, skip=skip)).fetchall()
    jobs = []
    for row in rows[:limit]:
        job = dict(row)
        if ranked:
            anchor = [job.pop("priority"), job.pop("stamp"), job["id"]]
            job["location"] = workplace.city_label(job["location"])
        jobs.append(job)
    next_offset = offset + limit if len(rows) > limit else None
    token = _encode([version, horizon, now, next_offset, anchor]) if next_offset else None
    return dict(jobs=jobs, total=total, matched_total=matched, next_offset=next_offset,
                next_cursor=token, page_cursor=start_cursor)
