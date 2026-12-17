"""Discover candidate websites and role mailboxes. Never send messages."""
import ipaddress
import re
import socket
import ssl
import time
from http.client import HTTPSConnection, HTTPException
from urllib.parse import quote, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

BOARDS = ("justjoin.it", "linkedin.com", "nofluffjobs.com", "traffit.com", "ashbyhq.com",
          "workable.com", "github.com", "upwork.com", "erecruiter.pl", "recruitify.ai",
          "peopleforce.io", "google.com", "facebook.com", "instagram.com", "youtube.com")
MAILBOX = re.compile(r"(?<![\w.+-])(?:careers?|hr|recruitment|recruiting|jobs|talent|hiring|rekrutacja|praca|kontakt|contact|info|hello|grow)@([a-z0-9.-]+\.[a-z]{2,})\b", re.I)


def site(value):
    if not isinstance(value, str) or len(value) > 500:
        raise ValueError("Invalid site")
    p = urlsplit(value.strip())
    host = (p.hostname or "").encode("idna").decode().lower()
    if (p.scheme != "https" or p.username is not None or p.port not in (443, None)
            or not re.fullmatch(r"(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}", host)
            or any(host == d or host.endswith("." + d) for d in BOARDS)):
        raise ValueError("Укажи HTTPS-сайт работодателя")
    return "https://" + host


def candidates(description, job_url=""):
    for domain, _ in signals(description, job_url):
        yield domain


def signals(description, job_url=""):
    # A branded careers hostname is a lead only. Never fetch during import.
    try:
        job_host = urlsplit(site(job_url)).hostname
        if job_host.startswith(("jobs.", "careers.", "kariera.")):
            yield site("https://" + job_host.split(".", 1)[1]), "careers"
    except ValueError:
        pass
    for email in MAILBOX.finditer(description or ""):
        try:
            yield site("https://" + email[1]), "mailbox"
        except ValueError:
            continue
    for match in re.finditer(r'https://[^\s<>"\']+', description or ""):
        try:
            yield site(match.group().rstrip(".,);]")), "link"
        except ValueError:
            continue


def fetch(url, deadline):
    host = urlsplit(site(url)).hostname
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses:
        raise ValueError("No public address")
    for entry in addresses:
        ip = ipaddress.ip_address(entry[4][0])
        if not ip.is_global or ip.is_multicast or getattr(ip, "ipv4_mapped", None):
            raise ValueError("Public websites only")
    # Pin the validated address but verify the certificate against the original hostname.
    context = ssl.create_default_context()
    conn = HTTPSConnection(host, timeout=4, context=context)
    try:
        with socket.create_connection((addresses[0][4][0], 443), timeout=4) as raw:
            with context.wrap_socket(raw, server_hostname=host) as tls:
                conn.sock = tls
                conn.request("GET", urlsplit(url).path or "/", headers={"User-Agent": "JobStudio/1.0"})
                with conn.getresponse() as response:
                    if response.status in (301, 302, 303, 307, 308):
                        return None, urljoin(url, response.getheader("Location", ""))
                    if response.status != 200 or response.headers.get_content_type() != "text/html":
                        raise ValueError("Expected a public HTML page")
                    body = bytearray()
                    while len(body) <= 800000 and time.monotonic() < deadline:
                        part = response.read1(32768)
                        if not part:
                            return bytes(body), None
                        body.extend(part)
                    raise ValueError("Page too large or slow")
    finally:
        conn.close()


def public_page(value):
    """Keep the supplied HTTPS path but strip tracking parameters and fragments."""
    root = site(value)
    path = urlsplit(value.strip()).path or "/"
    if "\\" in path or path.startswith("//") or not path.isprintable():
        raise ValueError("Invalid public page")
    return root + quote(path, safe="/%:@-._~!$&'()*+,;=")


def scan(root, postings=()):
    start = public_page(root)
    root = site(root)
    domain = urlsplit(root).hostname.removeprefix("www.")
    queue, visited, contacts = [start], set(), {}
    # Known employer vacancy pages outrank generic navigation and footer links.
    for value in postings:
        try:
            candidate = public_page(value)
        except (ValueError, UnicodeError):
            continue
        if (urlsplit(candidate).hostname.removeprefix("www.") == domain
                and candidate not in queue and urlsplit(candidate).path != "/"):
            queue.append(candidate)
            if len(queue) >= 3:
                break
    if root + "/" not in queue:
        queue.append(root + "/")
    deadline = time.monotonic() + 16
    while queue and len(visited) < 5 and time.monotonic() < deadline:
        url = queue.pop(0)
        if url in visited:
            continue
        try:
            if urlsplit(site(url)).hostname.removeprefix("www.") != domain:
                continue
            visited.add(url)
            html, redirect = fetch(url, deadline)
            if redirect:
                if urlsplit(site(redirect)).hostname.removeprefix("www.") != domain:
                    raise ValueError("External redirect requires review")
                queue.insert(0, public_page(redirect))
                continue
            soup = BeautifulSoup(html, "html.parser")
            mail = []
            for link in soup.select("a[href]")[:500]:
                href = link["href"]
                if href.lower().startswith("mailto:"):
                    mail.append(unquote(href[7:].split("?")[0]))
                elif re.search("career|jobs|contact|kontakt|kariera|praca|rekrutac|join[-_/]?us|openings|vacanc", href, re.I):
                    try:
                        child = public_page(urljoin(url, href))
                    except ValueError:
                        continue
                    if child not in visited and child not in queue:
                        queue.append(child)
            for match in MAILBOX.finditer(" ".join([soup.get_text(" ", strip=True), *mail])):
                if match[1].lower() == domain:
                    contacts.setdefault(match[0].lower(), url)
        except (OSError, HTTPException, ValueError):
            if len(visited) == 1:
                raise ValueError("Не удалось прочитать сайт компании") from None
    return [{"email": k, "source": v} for k, v in list(contacts.items())[:12]]
