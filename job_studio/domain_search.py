"""Explicit, company-only Brave web searches. Results are unverified leads."""
import re
import time
from urllib.parse import urlsplit

import httpx

from . import company_sites, core

SCHEMA = """CREATE TABLE IF NOT EXISTS external_domains(
    company INTEGER, website TEXT, source TEXT, searched REAL, PRIMARY KEY(company, website))"""


REVIEW = """CREATE TABLE IF NOT EXISTS domain_reviews(
    company INTEGER, website TEXT, accepted INTEGER, PRIMARY KEY(company, website))"""
RUNS = "CREATE TABLE IF NOT EXISTS domain_queries(company INTEGER PRIMARY KEY, searched REAL)"


def review(db, cid, body):
    website, decision = body.get("website"), body.get("accepted")
    if type(decision) is not bool or not isinstance(website, str):
        raise ValueError("Invalid decision")
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM external_domains WHERE company=? AND website=?", (cid, website)).fetchone():
        raise ValueError("Unknown candidate")
    db.execute("INSERT OR REPLACE INTO domain_reviews VALUES(?,?,?)", (cid, website, decision))
    return metrics(db)


def metrics(db):
    return dict(db.execute("""SELECT
        (SELECT count(*) FROM domain_queries) searched,
        (SELECT count(DISTINCT company) FROM external_domains) found,
        (SELECT count(DISTINCT company) FROM domain_reviews WHERE accepted=1) verified,
        count(*) reviewed, count(*) FILTER(WHERE accepted=0) rejected FROM domain_reviews""").fetchone())


def search(company):
    name = " ".join(company["name"].split())
    if not name or len(name) > 140 or re.search(r"@|://", name):
        raise ValueError("Проверь название компании перед поиском.")
    key = core.get_key("BRAVE_SEARCH_API_KEY")
    if not key:
        raise ValueError("Укажи BRAVE_SEARCH_API_KEY в .env")
    response = httpx.get("https://api.search.brave.com/res/v1/web/search",
                         headers={"X-Subscription-Token": key, "Accept": "application/json"},
                         params={"q": name + " official careers", "count": 10}, timeout=12)
    if response.status_code != 200:
        raise ValueError(f"Brave Search HTTP {response.status_code}")
    results = {}
    for item in response.json().get("web", {}).get("results", [])[:10]:
        try:
            url = item.get("url", "")
            root = company_sites.site(url)
            host = urlsplit(root).hostname
            path = urlsplit(url).path
            if "\\" in url or any(c.isspace() for c in url):
                continue
            results.setdefault(host.removeprefix("www."), (root, root + path))
        except ValueError:
            continue
    with core.connect() as db:
        db.execute("INSERT OR REPLACE INTO domain_queries VALUES(?,?)", (company["id"], time.time()))
        db.execute("DELETE FROM external_domains WHERE company=?", (company["id"],))
        db.executemany("INSERT INTO external_domains VALUES(?,?,?,?)",
                       [(company["id"], root, source, time.time()) for root, source in results.values()])
        return read(db, company["id"])


def read(db, cid):
    return [dict(r) for r in db.execute("""SELECT website,source,searched,accepted FROM external_domains e
        LEFT JOIN domain_reviews USING(company,website) WHERE company=? ORDER BY e.rowid""", (cid,))]
