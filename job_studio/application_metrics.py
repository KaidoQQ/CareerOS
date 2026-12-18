"""Aggregate retained primary-applicant events without returning form data."""
from collections import Counter
import re
from urllib.parse import urlsplit


def reason(message):
    text = (message or "").casefold()
    for prefix, category in (
        ("complete captcha", "captcha"), ("sign in", "login"),
        ("открой отклик в linkedin", "linkedin"), ("форма upwork", "upwork"),
        ("unsupported destination", "unsupported"), ("нужно заполнить", "fields"),
        ("не найдена форма", "form"), ("cannot identify one", "submit"),
        ("this page already", "confirmation"),
    ):
        if text.startswith(prefix):
            return category
    if "cookies" in text or "превышено время открытия" in text:
        return "opening"
    return "other"


def site(url):
    try:
        host = (urlsplit(url or "").hostname or "").removeprefix("www.")
    except ValueError:
        return "unknown"
    return host if re.fullmatch(r"[a-z0-9.-]{1,253}", host) else "unknown"


def pauses(db, bounds):
    counts, reasons, jobs = Counter(), Counter(), set()
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='application_events'").fetchone():
        for job, message, url in db.execute("""SELECT job_id,message,url FROM application_events
                WHERE state='needs_input' AND created>=? AND created<?""", bounds):
            counts[site(url)] += 1
            reasons[reason(message)] += 1
            jobs.add(job)
    return dict(total=sum(counts.values()), jobs=len(jobs), sites=counts.most_common(10),
                reasons=reasons.most_common())
