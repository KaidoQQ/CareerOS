"""Bounded company previews. Treat all input as data and fetch only a fixed feed."""
import csv
import io
import json
import secrets
import threading
import time
from collections import OrderedDict

import httpx

from . import handle, parse, prepare

FEED = "https://www.arbeitnow.com/api/job-board-api"
LOCK = threading.Lock()
PREVIEWS = OrderedDict()
TTL = 600


def feed(page, query, remote):
    if (type(page) is not int or not 1 <= page <= 100 or type(remote) is not bool
            or not isinstance(query, str) or len(query) > 120):
        raise ValueError("Invalid page, query or remote filter")
    try:
        with httpx.stream("GET", FEED, params={"page": page}, timeout=10,
                          follow_redirects=False, trust_env=False) as response:
            response.raise_for_status()
            raw = bytearray()
            for chunk in response.iter_bytes():
                if len(raw) + len(chunk) > 4_000_000:
                    raise ValueError("Feed too large")
                raw.extend(chunk)
        jobs = json.loads(raw)["data"]
        if not isinstance(jobs, list) or len(jobs) > 500:
            raise ValueError
        return [dict(name=j["company_name"]) for j in jobs
                if isinstance(j, dict) and j.get("company_name")
                and (not remote or j.get("remote") is True)
                and query.strip().casefold() in str(j.get("title", "")).casefold()]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, RecursionError):
        raise ValueError("Cannot read Arbeitnow feed") from None


def organizations(source, text):
    if not isinstance(text, str) or len(text.encode()) > 65536:
        raise ValueError("Provide up to 64 KiB of UTF-8 data")
    if source == "csv":
        return list(parse(text).values())
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("Invalid company JSON") from None
    if source == "jsonld" and isinstance(data, dict):
        data = data.get("@graph", [data])
    if not isinstance(data, list) or len(data) > 500:
        raise ValueError("Expected up to 500 records")
    rows = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("Invalid company record")
        if source == "jsonld":
            if item.get("@type") == "JobPosting":
                item = item.get("hiringOrganization")
                if not isinstance(item, dict):
                    raise ValueError("Missing hiring organization")
            elif item.get("@type") not in ("Organization", "Corporation"):
                continue
            rows.append(dict(name=item.get("name"), website=item.get("url") or item.get("sameAs") or ""))
        elif source == "json":
            rows.append(item)
        else:
            raise ValueError("Unknown source")
    return rows


def preview(owner, body):
    source = body.get("source")
    if source == "arbeitnow":
        if body.get("authorized") is not True:
            raise ValueError("Authorize the external feed request first")
        items = feed(body.get("page", 1), body.get("query", ""), body.get("remote", False))
    else:
        items = organizations(source, body.get("text"))
    if not items:
        return dict(total=0, items=[], source=source)
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["name", "website"])
    for item in items:
        name, site = item.get("name"), item.get("website", "")
        if not isinstance(name, str) or not isinstance(site, str):
            raise ValueError("Expected company name and optional website as strings")
        writer.writerow([name, site])
    text = buf.getvalue()
    rows, digest = prepare(text, source)
    result = dict(items=list(rows.values()), digest=digest)
    key = secrets.token_urlsafe(24)
    with LOCK:
        now = time.monotonic()
        while PREVIEWS and next(iter(PREVIEWS.values()))[0] <= now:
            PREVIEWS.popitem(last=False)
        PREVIEWS[key] = (now + TTL, owner, source, text, result)
        while len(PREVIEWS) > 32:
            PREVIEWS.popitem(last=False)
    return page_result(key, source, result, 0)


def page_result(key, source, result, offset):
    if type(offset) is not int or not 0 <= offset < len(result["items"]):
        raise ValueError("Invalid preview offset")
    end = offset + 25
    return dict(preview=key, total=len(result["items"]), source=source,
                items=result["items"][offset:end], next_offset=end if end < len(result["items"]) else None)


def apply(db, owner, body):
    op = body.get("operation")
    if op == "history":
        offset = body.get("offset", 0)
        if type(offset) is not int or not 0 <= offset <= 10_000_000:
            raise ValueError("Invalid history offset")
        rows = [dict(row) for row in db.execute("""SELECT b.id,b.created,
            coalesce(s.source,'csv') AS source,
            (SELECT count(*) FROM csv_links WHERE batch=b.id) AS size
            FROM csv_batches b LEFT JOIN import_sources s ON s.batch=b.id
            WHERE owner=? ORDER BY b.id DESC LIMIT 26 OFFSET ?""", (owner, offset))]
        return dict(items=rows[:25], next_offset=offset+25 if len(rows)>25 else None)
    if op == "undo":
        if body.get("confirmed") is not True:
            raise ValueError("Confirm undo first")
        return handle(db, owner, body)
    key = body.get("preview")
    with LOCK:
        record = PREVIEWS.get(key) if isinstance(key, str) else None
        if not record or record[1] != owner or record[0] <= time.monotonic():
            raise ValueError("Preview missing or expired. Preview again.")
        _, _, source, text, result = record
        if op == "page":
            return page_result(key, source, result, body.get("offset"))
        if op != "commit" or body.get("confirmed") is not True:
            raise ValueError("Confirm the reviewed preview")
        PREVIEWS.pop(key)
    return handle(db, owner, dict(csv=text, digest=result["digest"], confirmed=True,
                                  operation="commit"), source=source)
