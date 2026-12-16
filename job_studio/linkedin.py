"""Read the public LinkedIn Jobs search and vacancy pages."""
import re
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bs4 import BeautifulSoup

SOURCE = "LinkedIn"
BASE = "https://www.linkedin.com"
DEFAULT_SEARCH = BASE + "/jobs/search/?keywords=Backend&location=Poland&f_E=1%2C2&f_TPR=r604800&sortBy=DD"


def is_linkedin(url):
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return False
    return host == "linkedin.com" or host.endswith(".linkedin.com")


def public_url(url):
    try:
        p = urlsplit(url)
        return (p.scheme == "https" and is_linkedin(url) and p.username is None
                and p.password is None and p.port in (None, 443))
    except ValueError:
        return False


def job_url(url):
    if not public_url(url):
        return ""
    p = urlsplit(url)
    if p.path.rstrip("/") in ("/jobs/search", "/jobs/collections/recommended"):
        ids = parse_qs(p.query).get("currentJobId", [])
        if len(ids) == 1 and re.fullmatch(r"[0-9]+", ids[0]):
            return BASE + "/jobs/view/" + ids[0]
    match = re.fullmatch(r"/(?:comm/)?jobs/view/(?:[^/]+-)?([0-9]+)/?", p.path)
    return BASE + "/jobs/view/" + match[1] if match else ""


def search_url(url):
    if not isinstance(url, str) or not public_url(url) or urlsplit(url).path.rstrip("/") != "/jobs/search":
        raise ValueError("Скопируй HTTPS-ссылку на результаты LinkedIn /jobs/search/")
    params = [(k, v) for k, v in parse_qsl(urlsplit(url).query)
              if k in ("keywords", "location", "geoId", "distance", "originToLandingJobPostings")
              or k.startswith("f_")]
    return BASE + "/jobs/search/?" + urlencode([*params, ("sortBy", "DD")])


def _allowed_page(url):
    return public_url(url) and (urlsplit(url).path.rstrip("/") == "/jobs/search" or bool(job_url(url)))


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed_page(newurl):
            raise ValueError("LinkedIn перенаправил запрос за пределы публичных страниц вакансий. Сбор остановлен.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _page(url):
    request = Request(url, headers={"User-Agent": "JobStudio/1.0", "Accept": "text/html"})
    try:
        with build_opener(PublicRedirect()).open(request, timeout=20) as response:
            html = response.read(4_000_001)
    except HTTPError as exc:
        if exc.code in (401, 403, 429, 999):
            raise ValueError(f"LinkedIn ограничил публичный доступ (HTTP {exc.code}). Попробуй позже.") from exc
        raise ValueError(f"LinkedIn вернул HTTP {exc.code}.") from exc
    except (TimeoutError, URLError) as exc:
        raise ValueError("Не удалось подключиться к LinkedIn Jobs.") from exc
    if len(html) > 4_000_000:
        raise ValueError("Страница LinkedIn превышает лимит загрузки.")
    return BeautifulSoup(html, "html.parser")


def _text(root, selector):
    element = root.select_one(selector)
    return element.get_text(" ", strip=True) if element else ""


def card(url, title, company="", location=""):
    canonical = job_url(url)
    if not canonical:
        raise ValueError("Нужна ссылка LinkedIn на конкретную вакансию /jobs/view/…")
    mode = ""
    badge = re.search(r"\s*\((remote|hybrid|on-site|zdalnie|hybrydowo|stacjonarnie)\)\s*$", location, re.I)
    if badge:
        mode = {"remote":"remote", "hybrid":"hybrid", "on-site":"office", "zdalnie":"remote",
                "hybrydowo":"hybrid", "stacjonarnie":"office"}[badge[1].lower()]
        location = location[:badge.start()].strip()
    return dict(title=title.strip()[:500], company=company.strip()[:300], location=location.strip()[:500],
                url=canonical, description="", work_mode=mode, source=SOURCE)


def search(url):
    page = _page(search_url(url))
    jobs = {}
    for item in page.select(".jobs-search__results-list > li, .base-search-card"):
        link = item.select_one("a.base-card__full-link[href], a[href*='/jobs/view/']")
        url = job_url(urljoin(BASE, link["href"])) if link else ""
        title = _text(item, ".base-search-card__title, h3")
        if not url or not title or url in jobs:
            continue
        job = card(url, title, _text(item, ".base-search-card__subtitle"), _text(item, ".job-search-card__location"))
        posted = item.select_one("time[datetime]")
        job["published_at"] = posted.get("datetime", "") if posted else ""
        jobs[url] = job
    if not jobs and not page.select_one(".jobs-search-no-results, .no-results, .no-results__main"):
        raise ValueError("LinkedIn не показал публичные карточки вакансий. Возможно, требуется вход или изменилась страница.")
    return sorted(jobs.values(), key=lambda job: job["published_at"], reverse=True)


def detail(url):
    url = job_url(url)
    if not url:
        raise ValueError("Нужна ссылка LinkedIn на конкретную вакансию")
    page = _page(url)
    title = _text(page, "h1")
    body = page.select_one(".show-more-less-html__markup, .description__text")
    if page.select_one(".closed-job__flavor"):
        raise ValueError("LinkedIn сообщает, что приём откликов завершён.")
    if not title or not body or not body.get_text(strip=True):
        raise ValueError("LinkedIn не показал публичное описание вакансии.")
    job = card(url, title, _text(page, ".topcard__org-name-link, .topcard__flavor a"),
               _text(page, ".topcard__flavor--bullet"))
    job["description"] = body.get_text("\n", strip=True)[:24000]
    posted = page.select_one(".top-card-layout time[datetime], .topcard time[datetime]")
    job["published_at"] = posted.get("datetime", "") if posted else ""
    return job
