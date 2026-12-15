"""Display evidence supplied by job boards and rank it against review preferences."""

import json
import re
import unicodedata
from urllib.parse import urlsplit


def compact(text):
    return "\n".join(" ".join(line.split()) for line in (text or "").splitlines() if line.strip())


def city_label(location):
    if not location or location == "See posting":
        return ""
    if isinstance(location, str):
        if location[:1] not in ("[", "{"):
            return location
        try:
            location = json.loads(location)
        except ValueError:
            return ""
    if isinstance(location, list):
        return " / ".join(dict.fromkeys(filter(None, (city_label(x) for x in location))))
    if isinstance(location, dict):
        addr = location.get("address") or location
        if isinstance(addr, str):
            return addr
        if isinstance(addr, list):
            return city_label(addr)
        if not isinstance(addr, dict):
            return ""
        country = addr.get("addressCountry") or addr.get("country") or ""
        if isinstance(country, dict):
            country = country.get("name", "")
        return ", ".join(part for part in (addr.get("addressLocality") or addr.get("city"), country)
                         if isinstance(part, str) and part)
    return ""


def extract(url, title, description, location, *, page="", structured_mode=""):
    host = urlsplit(url).hostname or ""
    text = compact(description)
    city = city_label(location)
    mode = ""
    if city.casefold() in ("remote", "zdalnie"):
        city, mode = "", "remote"
    if host == "careers.n-ix.com":
        lines = text.splitlines()
        if "Work type:" in lines:
            idx = lines.index("Work type:")
            if idx >= 2 and idx + 1 < len(lines):
                city = city or lines[idx - 1]
                mode = {"office/remote": "office_remote", "remote": "remote", "office": "office",
                        "hybrid": "hybrid"}.get(lines[idx + 1].lower(), "")
                text = "\n".join(lines[idx - 2:]).split("\nEasy apply\n")[0].rstrip("\n× ")
    elif host.endswith(".peopleforce.io"):
        lines = text.splitlines()
        if title in lines:
            text = "\n".join(lines[lines.index(title) + 1:])
        text = re.split(r"\nApply now(?:\n|$)", text, flags=re.I)[0]
    labels = {"remote": "remote", "telecommute": "remote", "hybrid": "hybrid", "on-site": "office",
              "onsite": "office", "office": "office", "hybrydowo": "hybrid", "stacjonarnie": "office",
              "zdalnie": "remote", "100% współpraca zdalna": "remote", "100% stacjonarnie": "office",
              "praca stacjonarna": "office", "praca hybrydowa": "hybrid", "on site": "office"}
    badge = ""
    if page and host == "justjoin.it":
        header, marker, _ = page.partition("\nJob description\n")
        if marker:
            badge = header.splitlines()[-1].strip().lower()
    elif page and host.endswith("nofluffjobs.com"):
        header = page.split("\nObowiązkowe\n")[0].split("\nOferta ważna do:")[0]
        if title in header.splitlines():
            for line in header.splitlines()[header.splitlines().index(title):][:32]:
                value = re.sub(r"\s*\+\d+$", "", line.removeprefix("- ").strip().lower())
                if value in labels:
                    badge = value
                    break
    mode = mode or labels.get(badge) or labels.get(str(structured_mode).lower(), "")
    # Conflicting or negated prose is not a dependable badge.
    ambiguous = re.search(r"\b(?:not|no|nie)\b.{0,30}\b(?:remote|hybrid|zdaln\w*|hybryd\w*)\b|\b(?:remote|hybrid)\b.{0,16}\bnot\b", text, re.I)
    if not mode and not ambiguous:
        if re.search(r"\b(hybrid work(?:ing)?|praca hybrydowa|model hybrydowy)\b", text, re.I):
            mode = "hybrid"
        elif re.search(r"\b(100% remote|fully remote|100% zdalnie|w pełni zdaln\w*)\b", text, re.I):
            mode = "remote"
        elif re.search(r"\b(fully on[- ]site|100% (?:on[- ]site|stacjonarnie)|praca stacjonarna)\b", text, re.I):
            mode = "office"
    # An explicit workplace line can include additional offices absent from JSON-LD.
    for line in text.splitlines():
        if re.match(r"^(?:- )?(?:Location:|Hybrid work\b)", line, re.I):
            for name in re.findall(r"\b(?:Kraków|Krakow|Warsaw|Warszawa)\b", line, re.I):
                if folded(name) not in folded(city):
                    city = " / ".join(filter(None, (city, name)))
    return {"description": text, "location": city, "work_mode": mode}


def folded(text):
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return plain.replace("ł", "l").replace("warszawa", "warsaw").replace("cracow", "krakow")


def priority(job, cfg):
    """None excludes a confirmed mismatch. Smaller ranks are shown first."""
    where = folded(job["location"])
    mode = job["work_mode"]
    def city_allowed(key):
        cities = [folded(c.strip()) for c in cfg[key].split(",") if c.strip()]
        return not cities or any(re.search(r"(?<!\w)" + re.escape(c) + r"(?!\w)", where) for c in cities)

    if mode in ("office", "office_remote") and cfg["office"] and where and city_allowed("office_cities"):
        return 0
    if mode == "hybrid" and cfg["hybrid"] and where and city_allowed("hybrid_cities"):
        return 0 if cfg["office_cities"].strip() and city_allowed("office_cities") else 2
    if mode in ("remote", "office_remote") and cfg["remote"]:
        return 1
    if not mode or (not where and mode in ("office", "hybrid") and cfg[mode]):
        return 3 if cfg["unknown"] else None
    return None
