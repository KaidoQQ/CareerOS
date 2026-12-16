"""Job board discovery and detail readers. Persistence belongs to the caller."""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from . import linkedin, workplace
from .vacancy_identity import canonical, normalize_date


def validate_url(url):
    host = (urlsplit(url).hostname or "").lower()
    if linkedin.is_linkedin(url):
        if linkedin.job_url(url):
            return
        raise ValueError("Нужна ссылка LinkedIn на конкретную вакансию")
    allowed = (
        "justjoin.it",
        "nofluffjobs.com",
        "peopleforce.io",
        "ashbyhq.com",
        "workable.com",
        "traffit.com",
        "careers.n-ix.com",
        "upwork.com",
        "erecruiter.pl",
        "recruitify.ai",
    )
    if urlsplit(url).scheme != "https" or not any(
        host == d or host.endswith("." + d) for d in allowed
    ):
        raise ValueError("Use an HTTPS job-board or supported employer careers URL.")


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links, self.text, self.ld = [], [], []
        self.href, self.label, self.script, self.hidden = "", [], None, 0
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self.hidden += 1
        if not self.hidden and tag in ("br", "p", "div", "h1", "h2", "h3", "h4", "li"):
            self.text.append("\n- " if tag == "li" else "\n")
        if tag == "script" and a.get("type") == "application/ld+json":
            self.script = []
        if tag == "a":
            self.href, self.label = a.get("href", ""), []

    def description_text(self):
        text = " ".join(self.text)
        # Some ATS editors wrap a paragraph inside every list item.
        return workplace.compact(re.sub(r"(?m)^[ \t]*-[ \t]*\n\s*(?=\S)", "- ", text))

    def handle_data(self, value):
        if self.script is not None:
            self.script.append(value)
        if not self.hidden:
            self.text.append(value)
            if self.href:
                self.label.append(value)

    def handle_endtag(self, tag):
        if not self.hidden and tag in ("p", "div", "h1", "h2", "h3", "h4", "li"):
            self.text.append("\n")
        if tag == "script" and self.script is not None:
            try:
                self.ld.append(json.loads("".join(self.script)))
            except ValueError:
                pass
            self.script = None
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        if tag == "a":
            self.links.append((self.href, " ".join(self.label).strip()))
            self.href, self.label = "", []


def fetch(url):
    validate_url(url)
    request = Request(
        url,
        headers={
            "User-Agent": "JobStudio/1.0 (personal job research)",
            "Accept": "text/html",
        },
    )

    class SafeRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            validate_url(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    with build_opener(SafeRedirect()).open(request, timeout=25) as response:
        validate_url(response.url)
        return Document(response.read(3_000_000).decode("utf-8", errors="replace"))


def postings(value):
    if isinstance(value, list):
        for item in value:
            yield from postings(item)
    elif isinstance(value, dict):
        kind = value.get("@type", "")
        if kind == "JobPosting" or isinstance(kind, list) and "JobPosting" in kind:
            yield value
        else:
            for item in value.values():
                if isinstance(item, (dict, list)):
                    yield from postings(item)


def detail(url, title, source, on_progress=None, *, stop=None):
    if linkedin.is_linkedin(url):
        return linkedin.detail(url)
    if urlsplit(url).hostname in ("upwork.com", "www.upwork.com"):
        from .browser.timeout import read_upwork

        description = read_upwork(url, on_progress=on_progress, stop=stop)
        return dict(
            title=title,
            company="",
            url=canonical(url),
            source=source,
            description=description,
            location="See posting",
        )
    doc = fetch(url)
    post = next(postings(doc.ld), {})
    organization = post.get("hiringOrganization") or {}
    desc = (
        Document(post["description"]).description_text()
        if post.get("description")
        else doc.description_text()
    )
    place = workplace.extract(url, post.get("title") or title, desc, post.get("jobLocation"),
                              page=doc.description_text(), structured_mode=post.get("jobLocationType"))
    if (urlsplit(url).hostname or "") == "careers.n-ix.com" and not organization:
        organization = "N-iX"
    return dict(
        salary=post.get("baseSalary"),
        title=post.get("title") or title,
        company=organization.get("name", "")
        if isinstance(organization, dict)
        else str(organization),
        url=canonical(url),
        source=source,
        description=place["description"][:24000],
        location=place["location"],
        work_mode=place["work_mode"],
        external_id=post["identifier"].get("value") if isinstance(post.get("identifier"), dict) else post.get("identifier"),
        published_at=normalize_date(post.get("datePosted")),
        expires_at=normalize_date(post.get("validThrough")),
    )


def job_link(url):
    p = urlsplit(url)
    path = p.path
    if "justjoin.it" in p.netloc:
        return "/job-offer/" in path
    if "nofluffjobs.com" in p.netloc:
        return "/job/" in path
    if "peopleforce.io" in p.netloc:
        return "/careers/v/" in path and "/a/" not in path
    if "workable.com" in p.netloc:
        return "/j/" in path and not path.endswith("/apply")
    if "ashbyhq.com" in p.netloc:
        return bool(re.search(r"/[0-9a-f-]{36}/?$", path))
    if "traffit.com" in p.netloc:
        return "/public/" in path
    return "/jobs/" in path and path.rstrip("/") != "/jobs"


def public_feed(source, *, stop=None):
    """Use documented public feeds for JavaScript-only ATS boards."""
    if linkedin.is_linkedin(source["url"]):
        return linkedin.search(source["url"])
    parts = urlsplit(source["url"])
    board = parts.path.strip("/").split("/")[0]
    if parts.hostname in ("www.upwork.com", "upwork.com"):
        from .browser.timeout import read_upwork

        return read_upwork(stop=stop)
    if parts.hostname == "jobs.ashbyhq.com":
        endpoint = "https://api.ashbyhq.com/posting-api/job-board/" + quote(
            board, safe=""
        ) + "?includeCompensation=true"
    elif parts.hostname == "apply.workable.com":
        endpoint = (
            "https://www.workable.com/api/accounts/"
            + quote(board, safe="")
            + "?details=true"
        )
    else:
        return None
    request = Request(
        endpoint, headers={"User-Agent": "JobStudio/1.0", "Accept": "application/json"}
    )
    with urlopen(request, timeout=25) as response:
        data = json.load(response)
    jobs = []
    for item in data.get("jobs", []):
        if item.get("isListed") is False:
            continue
        url = item.get("jobUrl") or item.get("url")
        if not url:
            continue
        validate_url(url)
        description = item.get("descriptionPlain") or Document(
            item.get("description", "")
        ).description_text()
        location = item.get("location", "")
        jobs.append(
            dict(
                title=item["title"],
                company=board,
                salary=(item["compensation"].get("compensationTierSummary")
                        if isinstance(item.get("compensation"), dict) else item.get("salary")),
                external_id=item.get("shortcode") or item.get("id"),
                url=canonical(url),
                source=source["name"],
                description=description[:24000],
                location=workplace.city_label(location),
                work_mode=workplace.extract(url, item["title"], description, location, structured_mode=(
                    item.get("workplaceType") or item.get("workplace_type")
                    or ("remote" if item.get("isRemote") is True else "")
                ))["work_mode"],
                published_at=normalize_date(
                    item.get("publishedAt") or item.get("published_on")
                ),
                expires_at=normalize_date(item.get("validThrough")),
            )
        )
    return sorted(jobs, key=lambda j: j.get("published_at", ""), reverse=True)


def newest_source_url(url):
    parts = urlsplit(url)
    if parts.hostname == "justjoin.it" and "/job-offers/" in parts.path:
        params = dict(parse_qsl(parts.query))
        params["sortBy"] = "published"
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment)
        )
    return url
