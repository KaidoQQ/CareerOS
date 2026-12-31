"""Local, explainable comparison. Never infer absence of experience from a missing term."""
from collections import Counter
import re

from .adaptive_scoring.model import GROUPS, tokens

TECH = set(GROUPS["tech"].split()) - {"golang"}
REQUIRED = re.compile(r"\b(requirements?|required|must[ -]have|mandatory|essential|minimum qualifications|wymagania|wymagane|обязательно|требования)\b", re.I)
OPTIONAL = re.compile(r"\b(nice[ -]to[ -]have|preferred|optional|bonus|a plus|mile widziane|желательно|будет плюсом)\b", re.I)
OTHER = re.compile(r"^(benefits|about|responsibilities|we offer|our offer|perks|obowiązki|oferujemy|условия|обязанности)\b", re.I)
NEGATIVE = re.compile(r"\b(no|not|without|lack|never|learning|learn|study|studying|planning|plan|want|beginning|aspiring|interested in|next job|would like|hope to|intend to|нет|не|без|изучаю|изучить|хочу|планирую|освоить|учу|planuję|chcę|uczę|brak|bez|nie)\b", re.I)
GO = re.compile(r"\b(?:golang|go (?:developer|engineer|language|programmer))\b", re.I)


def technologies(text):
    words = set(tokens(text)) & TECH
    if "go" in words and not (GO.search(text) or re.search(r"(?:^|[,/:])\s*Go\s*(?:$|[,/])", text)):
        words.remove("go")
    return words


def clauses(line):
    """Split mixed requirements while keeping shared markers on skill lists."""
    for sentence in re.split(r";|(?<=[.!?])\s+|\s+(?:but|но|ale)\s+", line, flags=re.I):
        parts = re.split(r",\s*|\s+(?:and|и|oraz)\s+", sentence, flags=re.I)
        # One trailing marker applies to the whole list, e.g. Python and SQL required.
        markers = [bool(REQUIRED.search(p) or OPTIONAL.search(p)) for p in parts]
        if sum(markers) <= 1:
            yield sentence
            continue
        pending = []
        for part, marked in zip(parts, markers):
            pending.append(part)
            if marked:
                yield ", ".join(pending)
                pending = []
        if pending:
            yield ", ".join(pending)


def requirements(title, body):
    # 0 = mention only, 1 = optional, 2 = required. Count the strongest signal once.
    result = dict.fromkeys(technologies(title), 0)
    section = 0
    for line in body.splitlines():
        line = line.strip().lstrip(" \t•*-#")
        if not line:
            continue
        if OTHER.search(line):
            section = 0
        for part in clauses(line):
            skills = technologies(part)
            marker = 1 if OPTIONAL.search(part) else 2 if REQUIRED.search(part) else None
            if marker and (not skills or ":" in part):
                section = marker
            weight = marker or section
            if REQUIRED.search(part) and OPTIONAL.search(part):
                weight = 0
            if re.search(r"\b(not required|no experience|not necessary|не требуется|не обязательно|niewymagane)\b", part, re.I):
                weight = 0
            if len(skills) > 1 and re.search(r"\b(or|или|lub)\b", part, re.I):
                weight = 0
            for skill in skills:
                result[skill] = max(result.get(skill, 0), weight)
    return result


def confirmed(text):
    # Only use the verified experience field. A PDF mention is a review hint.
    positive, uncertain = set(), set()
    for line in re.split(r"[;\n]|(?<=[.!?])\s+|\b(?:but|however|но|зато|ale)\b", text, flags=re.I):
        # Keep negated lists together, but allow independent statements of experience.
        blocked = False
        for clause in re.split(r",|\s+(?:and|и|oraz)\s+", line, flags=re.I):
            if re.match(r"\s*(?:I (?:use|know|have worked)|работаю|знаю|używam)\b", clause, re.I):
                blocked = False
            if NEGATIVE.search(re.sub(r"machine learning|deep learning", "", clause, flags=re.I)):
                blocked = True
            (uncertain if blocked else positive).update(technologies(clause))
    return positive - uncertain


def analyze(sample, profile, cv="", unreadable=False):
    known = confirmed(profile)
    hints = technologies(cv)
    demand, required, optional, gain = Counter(), Counter(), Counter(), Counter()
    examples = {}
    covered = eligible = 0
    for job, signals in sample:
        must = {s for s, weight in signals.items() if weight == 2}
        missing = must - known
        if must:
            eligible += 1
            if not missing:
                covered += 1
            elif len(missing) == 1:
                gain.update(missing)
        for skill, weight in signals.items():
            demand[skill] += 1
            required[skill] += weight == 2
            optional[skill] += weight == 1
            examples.setdefault(skill, []).append((weight, missing == {skill}, job))

    items = []
    for skill in demand:
        evidence = sorted(examples[skill], key=lambda x: (x[1], x[0]), reverse=True)
        items.append(dict(skill=skill, count=demand[skill], required=required[skill],
                          optional=optional[skill], weight=2*required[skill]+optional[skill],
                          confirmed=skill in known, cv=skill in hints, gain=gain[skill],
                          examples=[dict(id=j["id"], title=(j["title"] or "")[:100], kind=w, sole=sole)
                                    for w, sole, j in evidence[:3]]))
    items.sort(key=lambda i: (i["confirmed"], -i["gain"], -i["weight"], -i["count"], i["skill"]))
    total = sum(i["weight"] for i in items)
    matched = sum(i["weight"] for i in items if i["confirmed"])
    return dict(items=items, eligible=eligible, covered=covered, unreadable=unreadable,
                coverage=round(100*matched/total, 1) if total else None)
