"""Explicit, company-only web searches. Results are unverified leads."""
import base64
from urllib.parse import parse_qs

from bs4 import BeautifulSoup
import re
from urllib.parse import urlsplit

import httpx

from . import company_sites, core


def brand_key(name):
    name = re.sub(r"\s+(?:sp\.?\s*z\s*o\.?\s*o|ltd|inc|llc|gmbh|limited)\.?$", "", name, flags=re.I)
    return re.sub(r"[\W_]", "", name.casefold())


def brand_match(brand, host):
    # A subdomain can say anything. Use conservative hints for common compound suffixes.
    labels = host.split(".")
    suffix = ".".join(labels[-2:])
    index = -3 if suffix in {"com.pl","co.uk","com.au","co.jp"} else -2
    return len(brand) >= 3 and len(labels) >= -index and labels[index].replace("-", "") == brand


def _bing(name):
    response = httpx.get("https://www.bing.com/search",
                         params={"q": f'"{name}" official careers'}, timeout=12)
    if response.status_code != 200:
        raise ValueError(f"Bing HTTP {response.status_code}. Попробуй ручной поиск.")
    page = BeautifulSoup(response.content, "html.parser")
    links = page.select("li.b_algo h2 a[href]", limit=10)
    if not links:
        raise ValueError("Bing не вернул доступных ссылок. Попробуй ручной поиск.")
    for link in links:
        url = link["href"]
        try:
            parsed = urlsplit(url)
            if parsed.hostname in ("www.bing.com", "bing.com"):
                token = parse_qs(parsed.query).get("u", [""])[0]
                if parsed.path != "/ck/a" or not token.startswith("a1"):
                    continue
                url = base64.urlsafe_b64decode(token[2:] + "===").decode()
            brand = brand_key(name)
            title = link.get_text(" ", strip=True)
            evidence = title + " " + (urlsplit(url).hostname or "")
            if len(brand) < 3 or brand in re.sub(r"[\W_]", "", evidence.casefold()):
                yield url
        except ValueError:
            continue


def search(company, provider="brave"):
    name = " ".join(company["name"].split())
    if not name or len(name) > 140 or re.search(r"@|://", name):
        raise ValueError("Проверь название компании перед поиском.")
    if provider not in ("bing", "brave"):
        raise ValueError("Unknown search provider")
    urls = _bing(name) if provider == "bing" else _brave(name)
    results = {}
    for url in urls:
        try:
            root = company_sites.site(url)
            host = urlsplit(root).hostname
            path = urlsplit(url).path
            if "\\" in url or any(c.isspace() for c in url):
                continue
            results.setdefault(host.removeprefix("www."), (root, root + path))
        except ValueError:
            continue
    brand = brand_key(name)
    return [dict(website=root, source=source,
                 match=brand_match(brand, host))
            for host, (root, source) in results.items()]


def _brave(name):
    key = core.get_key("BRAVE_SEARCH_API_KEY")
    if not key:
        raise ValueError("Укажи BRAVE_SEARCH_API_KEY в .env")
    response = httpx.get("https://api.search.brave.com/res/v1/web/search",
                         headers={"X-Subscription-Token": key, "Accept": "application/json"},
                         params={"q": name + " official careers", "count": 10}, timeout=12)
    if response.status_code != 200:
        raise ValueError(f"Brave Search HTTP {response.status_code}")
    for item in response.json().get("web", {}).get("results", [])[:10]:
        yield item.get("url", "")
