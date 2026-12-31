"""Small, deterministic sparse logistic model. Persist numbers and terms, never executable objects."""
from collections import Counter
import math
import re

MIN_CLASS = 4
WINDOW = 300
TOKEN = re.compile(r"(?<!\w)(?:\.net|[^\W\d_][\w]{0,28}(?:\+\+|#|\.js)?)(?!\w)")
ALIASES = {"react.js": "react", "reactjs": "react", "golang": "go", "k8s": "kubernetes", "postgres": "postgresql",
           "js": "javascript", "sr": "senior", "jr": "junior", "middle": "mid"}
NOISE = set("the and for with you your our are from will have experience more join learn living "
            "almost recent flexibility this that or an to in on as of at we is a do na i z w".split())
GROUPS = {
    "level": "junior mid senior intern internship lead principal staff",
    "language": "english spanish german polish french italian ukrainian russian",
    "contract": "b2b permanent freelance uop contract parttime fulltime",
    "company": "startup enterprise consultancy agency nonprofit",
    "tech": "python java sql react javascript typescript golang go c# c++ aws docker rust django "
            "fastapi git kafka kubernetes pytorch postgresql azure redis php ruby node.js .net",
}


def tokens(text):
    text = re.sub(r"\b(back|front|full|part)[ -](end|stack|time)\b", r"\1\2", text.casefold())
    return [ALIASES.get(t, t) for t in TOKEN.findall(text) if len(t) > 1 and t not in NOISE]


def features(job):
    """Missing fields contribute nothing. Never retain raw CV or listing text."""
    title = tokens((job.get("title") or "")[:200])
    text = (job.get("description") or "")[:6000]
    words = tokens(text)
    result = {"role:" + t: 3 for t in title}
    for t, count in Counter(words).most_common(36):
        result["text:" + t] = min(count, 4)
    present = set(title + words)
    for group, terms in GROUPS.items():
        for term in terms.split():
            if term in present:
                result[group + ":" + term] = 3
    for field in ("location", "work_mode", "contract", "company_type", "language", "seniority"):
        value = job.get(field)
        if isinstance(value, str) and value.strip().casefold() not in ("unknown", "see posting"):
            for term in tokens(value[:100]):
                result[field + ":" + term] = 3
    # Compare only amounts in the same currency and period.
    pay = re.search(r"\b(\d{2,6})\s*(pln|usd|eur|gbp)\s*/\s*(hour|month|year|h|mo|yr)\b",
                    str(job.get("salary") or text)[:6000], re.I)
    if pay:
        amount, currency, period = pay.groups()
        result[f"pay:{currency.lower()}/{period.lower()}~{2**int(math.log2(max(1,int(amount))))}"] = 2
    return result


def vector(counts, idf):
    raw = {k: (1 + math.log(v)) * idf[k] * (.35 if k.startswith("text:") else 1)
           for k, v in counts.items() if k in idf}
    norm = math.sqrt(sum(x*x for x in raw.values())) or 1
    return {k: v/norm for k, v in raw.items()}


def probability(weights, x):
    score = sum(weights.get(k, 0) * v for k, v in x.items())
    return 1 / (1 + math.exp(-score))


def fit(samples):
    """Newest first. Class balancing plus a gradual recency discount."""
    rows = [(x, y) for x, y in samples if y != "unsure" and x][:WINDOW]
    counts = Counter(y for _, y in rows)
    if min(counts["want"], counts["skip"]) < MIN_CLASS:
        return None
    df = Counter(k for x, _ in rows for k in x)
    idf = {k: 1 + math.log((len(rows)+1)/(n+1)) for k, n in df.most_common(1600)
           if 2 <= n < len(rows)}
    examples = [(vector(x, idf), int(y == "want"), .5 ** (i/150) / counts[y])
                for i, (x, y) in enumerate(rows)]
    if not idf or len({y for x, y, _ in examples if x}) < 2:
        return None
    weights = {}
    for _ in range(24):
        gradient = Counter()
        for x, target, weight in examples:
            error = (target - probability(weights, x)) * weight
            for k, v in x.items():
                gradient[k] += error * v
        weights = {k: .94 * weights.get(k, 0) + gradient[k] for k in idf}
    return {"idf": idf, "weights": weights, "samples": len(rows)}


def predict(model, counts, base, weight):
    x = vector(counts, model["idf"]) if model else {}
    weights = model["weights"] if model else {}
    factors = sorted(((k, v * weights[k]) for k, v in x.items()
                      if abs(v * weights[k]) >= .001), key=lambda t: -abs(t[1]))[:4]
    personal = round(100 * probability(weights, x), 1) if factors else None
    final = base if personal is None else round((1-weight)*base + weight*personal, 1)
    return dict(base=base, personal=personal, final=final,
                factors=[{"term": k, "positive": v > 0} for k, v in factors])
