"""Canonical vacancy URLs and UTC source timestamps shared by importers and storage."""
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from . import linkedin


def canonical(url):
    if linkedin.is_linkedin(url) and (link := linkedin.job_url(url)):
        return link
    p = urlsplit(url)
    # Keep requisition and routing parameters; strip only known referral parameters.
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in ("ref", "referrer", "gh_src", "trackingid")]
    fragment = p.fragment if p.fragment.startswith(("/", "!/")) else ""
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/"), urlencode(sorted(query)), fragment))


def normalize_date(value):
    if not isinstance(value, str) or not value.strip():
        return ""
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except ValueError:
        return ""
