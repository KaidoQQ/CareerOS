"""Extract explicit wall-clock ranges locally. Never infer a missing day or zone."""
import re
from datetime import datetime, timedelta, timezone

from . import calendar_service as calendar

_DATE = re.compile(r"(?<!\d)(?:\d{4}-\d\d-\d\d|\d\d\.\d\d\.\d{4})(?!\d)")
_CLOCK = r"([0-2]?\d:[0-5]\d)(?:\s*([ap]m\b))?"
_RANGE = re.compile(r"(?<![\d:])" + _CLOCK + r"\s*(?:[-–—]|\bto\b|\bдо\b|\bdo\b)\s*" +
                    _CLOCK + r"(?![\d:])", re.I)
_ZONE = re.compile(r"\b(?:[A-Za-z_]+(?:/[A-Za-z_+-]+)+|UTC|GMT)\b")
_OFFSET = re.compile(r"(?:UTC|GMT)\s*[+-]|\+\d\d?:?\d\d\b|(?<!\d)-\d\d:?\d\d\b|"
                     r"\b(?:[ECMP][SD]T|CEST|CET|BST|IST|ET|PT)\b", re.I)


def clock(value, suffix):
    return datetime.strptime(value + suffix.upper(), "%I:%M%p" if suffix else "%H:%M")


def interval(day, match, zone, fold):
    left, a, right, b = match.groups("")
    # A missing AM/PM marker on only one side can invert a noon crossing.
    if bool(a) != bool(b):
        raise ValueError("Incomplete time")
    start, end = clock(left, a), clock(right, b)
    if end <= start:
        end += timedelta(days=1)
    def wall(t):
        return dict(local=(day + (t - datetime(1900, 1, 1))).isoformat(timespec="minutes"),
                    minutes=5, zone=zone, fold=fold)
    form = wall(start)
    first, last = (calendar.slot(wall(t))["start"] for t in (start, end))
    form["minutes"] = int((datetime.fromisoformat(last) - datetime.fromisoformat(first)).total_seconds() / 60)
    return dict(form, **calendar.slot(form))


def extract(value):
    text = value.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 8000:
        raise ValueError("Invalid invitation")
    found, skipped = {}, 0
    for line in text.splitlines():
        dates = _DATE.findall(line)
        ranges = list(_RANGE.finditer(line))
        if not ranges:
            continue
        zones = set(_ZONE.findall(line))
        zone = next(iter(zones), value.get("zone"))
        if (len(dates) != 1 or len(zones) > 1 or not zone or _OFFSET.search(line)
                or any(line.index(dates[0]) > match.start() for match in ranges)):
            skipped += len(ranges)
            continue
        for match in ranges:
            if len(found) >= 10:
                skipped += 1
                continue
            try:
                day = datetime.strptime(dates[0], "%d.%m.%Y" if "." in dates[0] else "%Y-%m-%d")
                item = interval(day, match, zone, value.get("fold", ""))
                found[item["start"], item["end"]] = item
            except (ValueError, OverflowError):
                skipped += 1
    return dict(items=list(found.values()), skipped=skipped)


def prepare(owner, value):
    form = {k: value.get(k) for k in ("zone", "local", "minutes", "fold")}
    slot = calendar.slot(form)
    if datetime.fromisoformat(slot["start"]) <= datetime.now(timezone.utc):
        raise ValueError("Past interval")
    status = calendar.handle("status", {"owner": owner}, None)
    if not status.get("address"):
        raise ValueError("Connect Calendar first")
    checked = calendar.handle("check", dict(form, owner=owner, expectedAccount=status["address"]), None)
    start, end = [datetime.fromisoformat(slot[k]) for k in ("localStart", "localEnd")]
    when = f'{start:%Y-%m-%d %H:%M %z} to {end:%Y-%m-%d %H:%M %z} ({form["zone"]})'
    draft = ("Hello,\n\nThank you for the invitation. I can confirm my availability for the interview "
             "from " + when + ".\n\nI look forward to speaking with you.")
    return dict(checked, draft=draft, calendar=status["address"])
