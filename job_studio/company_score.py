"""Deterministic, local evidence from linked postings. No model or network."""
import hashlib
import re
from collections import Counter
from urllib.parse import urlsplit

from . import company_sites, workplace

IGNORED = set("a an and the or of with for in on to as at i my is are from developer engineer software experience years junior senior internship intern work role".split())
INTERN = re.compile(r"\b(intern(ship)?|trainee|staż\w*|praktyk\w*)\b", re.I)


def terms(text):
    return {t for t in re.findall(r"[\w]+(?:\.[\w]+)*[+#]*", text.casefold())
            if len(t) >= 2 and not t.isnumeric() and t not in IGNORED}


def jobs(db, cid=None):
    sql = """SELECT s.company AS cid,j.id,j.url,j.title,j.location,j.work_mode,
        substr(j.description,1,16000) AS description,
        coalesce(julianday(j.expires_at)<=julianday('now'),0) AS expired
        FROM directory_sources s JOIN jobs j ON s.job_id=j.id"""
    if cid is not None:
        sql += " WHERE s.company=?"
    for row in db.execute(sql, () if cid is None else (cid,)):
        yield {k: v if v is not None else "" for k, v in dict(row).items()}


def domains(db, company):
    brand = re.sub(r"[\W_]", "", company["name"].casefold())
    results = {}
    for job in jobs(db, company["id"]):
        for url, kind in company_sites.signals(job["description"], job["url"]):
            host = urlsplit(url).hostname.removeprefix("www.")
            part = host.split(".")[0].encode("ascii")
            try:
                label = part.decode("idna").replace("-", "").casefold()
            except UnicodeError:
                continue
            match = len(label) >= 3 and brand.startswith(label)
            points = {"careers": 55, "mailbox": 40, "link": 15}[kind] + 30 * match - 35 * job["expired"]
            item = results.setdefault(host, dict(url=url, evidence=[], points=points, brand=match))
            item["points"] = max(points, item["points"])
            proof = dict(job_id=job["id"], kind=kind, expired=bool(job["expired"]))
            if proof not in item["evidence"] and len(item["evidence"]) < 8:
                item["evidence"].append(proof)
    other_hosts = {urlsplit(r[0]).hostname.removeprefix("www.") for r in db.execute(
        "SELECT DISTINCT candidate FROM directory_sources WHERE company!=? AND candidate IS NOT NULL",
        (company["id"],))}
    for host, item in results.items():
        others = int(host in other_hosts)
        item["shared"] = others > 0
        item["points"] = max(0, item["points"] + len(item["evidence"]) - 25 * item["shared"])
    return sorted(results.values(), key=lambda i: (-i["points"], i["url"]))[:8]


def rank(db, cfg, internships=False, cid=None):
    skills = terms(cfg["profile"])
    roles = terms(cfg["prescore_roles"] or cfg["keywords"])
    prefer = internships or bool(INTERN.search(cfg["prescore_roles"]))
    counts, result = Counter(), {}
    for job in jobs(db, cid):
        key = job["cid"]
        if job["expired"]:
            continue
        counts[key] += 1
        title = terms(job["title"])
        shared = sorted(skills & (title | terms(job["description"])))
        target = sorted(roles & title)
        reasons, missing = [], []
        score = 0
        if target:
            score += 30
            reasons.append("Роль +30 · " + ", ".join(target[:4]))
        else:
            missing.append("Нет совпадения с целевой ролью")
        if shared:
            value = min(30, 10 * len(shared))
            score += value
            reasons.append(f"Профиль +{value} · " + ", ".join(shared[:4]))
        else:
            missing.append("Нет общих терминов с профилем")
        intern = bool(INTERN.search(job["title"]))
        if intern or (not prefer and re.search(r"\b(junior|graduate|entry level)\b", job["title"], re.I)):
            score += 20
            reasons.append("Стажировка +20" if intern else "Стартовая позиция +20")
        elif prefer:
            missing.append("Стажировка не указана")
        priority = workplace.priority(job, cfg)
        allowed = priority is not None
        if allowed and priority != 3:
            score += 15
            reasons.append("Формат +15 · " + job["work_mode"])
        elif not allowed:
            score = 0
            reasons.clear()
            missing.append("Не подходит формат или город")
        else:
            missing.append("Формат не указан")
        item = dict(score=score, job_id=job["id"], title=job["title"], reasons=reasons,
                    source_version=hashlib.sha256(job["description"].encode()).hexdigest()[:16],
                    missing=missing, matches=shared[:6], allowed=allowed)
        if key not in result or (score, allowed, job["id"]) > (
            result[key]["score"], result[key]["allowed"], result[key]["job_id"]
        ):
            result[key] = item
    for key, item in result.items():
        if counts[key] >= 2 and item["allowed"]:
            item["score"] += 5
            item["reasons"].append("Несколько объявлений +5")
    return result


def empty():
    return dict(score=0, reasons=[], missing=["Нет подходящих объявлений с действующим сроком"], allowed=False)
