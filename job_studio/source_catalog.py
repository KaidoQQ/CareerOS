"""Resolve factory job boards at collection time without rewriting saved links."""
from .workplace import folded

ALL = "https://justjoin.it/job-offers/all-locations"
NF = "https://nofluffjobs.com/"
CATEGORIES = {"python", "java", "javascript", "php", "ruby", "data", "devops",
              "testing", "security", "go", "scala", "mobile", "analytics", "support"}
CITIES = {"warsaw": "warszawa", "krakow": "krakow", "gdansk": "gdansk",
          "poznan": "poznan", "wroclaw": "wroclaw", "lodz": "lodz"}


def resolve(sources, keywords, profile=None):
    """Only expand factory entries. Other boards keep the existing local title/profile filters."""
    profile = profile or {}
    terms = [word.strip().casefold() for word in keywords.split(",") if word.strip()]
    categories = list(dict.fromkeys(t for t in terms if t in CATEGORIES))
    places = []
    for mode in ("office", "hybrid"):
        if profile.get(mode, True):
            cities = [folded(city.strip()) for city in profile.get(mode+"_cities", "").split(",")]
            places.extend(CITIES.get(city, "all-locations") for city in cities)
    if profile.get("remote", True):
        places.append("remote")
    places = list(dict.fromkeys(places))
    place = places[0] if len(places) == 1 and not profile.get("unknown", True) else "all-locations"
    base = ALL.rsplit("/", 1)[0] + "/" + place
    urls = [base+"/"+category for category in categories[:3]]
    if not urls or len(categories) > 3 or any(t not in categories for t in terms):
        urls.append(base)
    seen = set()
    blocked = {s["url"] for s in sources if isinstance(s, dict) and isinstance(s.get("url"), str)
            and not s.get("enabled", True)}
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("url"), str) or not source.get("url") or not source.get("name"):
            yield source
            continue
        if not source.get("enabled", True):
            continue
        targets = urls if (source["name"], source["url"]) == ("Just Join IT", ALL) else [source["url"]]
        for url in targets:
            # Disabled entries veto generated expansions, never an explicit enabled URL.
            if url not in seen and (url == source["url"] or url not in blocked):
                seen.add(url)
                yield dict(source, url=url)
