"""Conservative salary parsing and independent, unit-preserving pay distributions."""
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
import re

from .read_api import table_exists

CURRENCIES = "USD EUR GBP PLN CAD AUD NZD CHF SEK NOK DKK CZK HUF JPY INR BRL MXN SGD HKD AED UAH RON BGN CNY ZAR ILS TRY KRW".split()
CURRENCY = re.compile(r"(?<![A-Z])(" + "|".join(CURRENCIES) + r")(?![A-Z])")
PERIOD = {
    "hour": r"H|HR|HRS|HOURS?|HOURLY|GODZ",
    "day": r"DAYS?|DAILY|DZIENNIE",
    "week": r"WEEKS?|WEEKLY|WK",
    "month": r"MONTHS?|MO|MONTHLY|MIES|MIESIĘCZNIE",
    "year": r"YEARS?|YR|ANNUAL(?:LY)?|ANNUM|YEARLY|ROCZNIE",
}
BASIS = {"gross": r"GROSS|BRUTTO", "net": r"NET|NETTO"}
CONTRACT = {"B2B": r"B2B", "UoP": r"UOP|UMOWA O PRACĘ", "UZ": r"UZ|UMOWA ZLECENIE",
            "permanent": r"PERMANENT", "contract": r"CONTRACT", "freelance": r"FREELANCE"}


def strip_class(text, classes):
    found = []
    for key, pattern in classes.items():
        text, count = re.subn(r"(?<![A-Z])(?:" + pattern + r")(?![A-Z])", " ", text)
        if count:
            found.append(key)
    return text, found


def parse(raw):
    """Return disclosure state and (currency, period, basis, contract, low, high) or None."""
    text = " ".join((raw or "").upper().split())
    if not text:
        return "missing", None
    text = re.sub(r"\bUSD\s*\$", "USD ", text)
    text = re.sub(r"\+\s*VAT\b", "", text)
    text = re.sub(r"(?<![\d.])(\d{1,3}(?:\.\d{3})+),(\d{1,2})(?!\d)",
                  lambda m: m[1].replace(".", "")+"."+m[2], text)
    for symbol, code in (("US$", "USD"), ("CA$", "CAD"), ("A$", "AUD"),
                         ("€","EUR"), ("£","GBP"), ("ZŁ","PLN")):
        text = text.replace(symbol, " "+code+" ")
    currencies = set(CURRENCY.findall(text))
    text = CURRENCY.sub(" ", text)
    text, periods = strip_class(text, PERIOD)
    text, bases = strip_class(text, BASIS)
    text, contracts = strip_class(text, CONTRACT)
    if not re.search(r"\d", text):
        return "missing", None
    if len(currencies) != 1 or len(periods) != 1 or len(bases)>1 or len(contracts)>1:
        return "unclear", None
    text = re.sub(r"\b(?:SALARY|BASE|PER|PAY|RANGE|TO)\b", lambda m: "-" if m[0]=="TO" else " ", text)
    text = text.strip(" :/()")
    text = re.sub(r"(?<=\d)[ ,](?=\d{3}(?:\D|$))", "", text)
    match = re.fullmatch(r"(\d{1,12}(?:[.,]\d{1,2})?)(K)?(?:\s*[-–—]\s*(\d{1,12}(?:[.,]\d{1,2})?)(K)?)?", text)
    if not match:
        return "unclear", None
    def number(value, suffix):
        return Decimal(value.replace(",", ".")) * (1000 if suffix else 1)
    lo = number(match[1], match[2])
    hi = number(match[3], match[4]) if match[3] else lo
    if not 0 < lo <= hi or (match[3] and match[4] and not match[2] and lo < 1000):
        return "unclear", None
    return "usable", (next(iter(currencies)), periods[0], (bases or ["unknown"])[0],
                      (contracts or ["unknown"])[0], lo, hi)


def summary(key, entries):
    values = sorted((lo+hi)/2 for lo,hi in entries)

    def percentile(q):
        index, fraction = divmod((len(values)-1)*q, 4)
        value = values[index]
        if fraction:
            value += (values[index+1]-value)*fraction/4
        return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    currency, period, basis, contract, segment = key
    return dict(currency=currency, period=period, basis=basis, contract=contract, segment=segment,
                count=len(values), low=float(min(lo for lo,_ in entries)), high=float(max(hi for _,hi in entries)),
                q1=percentile(1), median=percentile(2), q3=percentile(3))


def identities(db, rows):
    links = {}
    if rows and table_exists(db, "outreach_sources") and table_exists(db, "outreach_companies"):
        ids = [row["id"] for row in rows]
        links = {r[0]: (r[1], r[2]) for r in db.execute(f"""SELECT s.job_id,c.id,c.name
            FROM outreach_sources s JOIN outreach_companies c ON c.id=s.company
            WHERE s.job_id IN ({','.join('?' for _ in ids)})""", ids)}
    return links


PAGE_SIZE = 8


def offsets(pages):
    if pages is None:
        return (0, 0)
    if not isinstance(pages, dict) or set(pages) - {"groups", "employers"}:
        raise ValueError("Invalid pay pages")
    values = tuple(pages.get(key, 0) for key in ("groups","employers"))
    if any(type(n) is not int or not 0 <= n < 500 or n % PAGE_SIZE for n in values):
        raise ValueError("Invalid pay offset")
    return values


def page(items, offset):
    start = min(offset, max(0, len(items)-1) // PAGE_SIZE * PAGE_SIZE)
    return items[start:start+PAGE_SIZE], dict(offset=start, total=len(items), size=PAGE_SIZE)


def analyze(links, rows, split, level_of, signals, pages):
    from .outreach import normalize
    buckets, employers, names = defaultdict(list), {}, {}
    sources, counts = Counter(), Counter()
    for row in rows:
        sources[row["source"] or "—"] += 1
        status, pay = parse(row["amount"])
        counts[status] += 1
        cid, name = links.get(row["id"], (None, row["company"]))
        label = " ".join((name or "").split())
        company = normalize(label)
        if company in {"unknown", "n/a", "—", "-"}:
            company = ""
        key = cid or company
        label = names.setdefault(key, label)
        if company:
            entry = employers.setdefault(key, dict(name=label, count=0, disclosed=0, usable=0,
                                                   skills=Counter(), levels=Counter(), examples=[]))
            entry["skills"].update(sorted(signals[row["id"]]))
            entry["levels"][level_of(row["title"])] += 1
            entry["count"] += 1
            entry["disclosed"] += status != "missing"
            entry["usable"] += pay is not None
            if len(entry["examples"]) < 3:
                entry["examples"].append(dict(id=row["id"], title=(row["title"] or "")[:100]))
        if pay:
            if split == "company" and not company:
                continue
            segment = {"all":"", "level":level_of(row["title"]), "company":label}[split]
            buckets[(*pay[:4], segment, key if split=="company" else "")].append(pay[4:])
    companies, company_page = page(
        sorted(employers.values(), key=lambda e: (-e["count"], e["name"])), pages[1])
    for entry in companies:
        entry["skills"] = entry["skills"].most_common(5)
        entry["levels"] = entry["levels"].most_common()
    groups = [summary(k[:5], v) for k,v in buckets.items()]
    groups.sort(key=lambda g: (-g["count"], g["currency"], g["period"], g["segment"]))
    groups, group_page = page(groups, pages[0])
    return dict(split=split, count=len(rows), disclosed=len(rows)-counts["missing"], usable=counts["usable"],
                unclear=counts["unclear"], sources=sources.most_common(), groups=groups,
                employers=companies, pages=dict(groups=group_page, employers=company_page))
