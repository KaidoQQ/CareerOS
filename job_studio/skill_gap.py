"""Local, explainable comparison. Never infer absence of experience from a missing term."""
from collections import Counter
import re

from .adaptive_scoring.model import GROUPS, tokens

TECH = set(GROUPS["tech"].split()) - {"golang"}
REQUIRED = re.compile(r"\b(requirements?|required|must[ -]have|mandatory|essential|minimum qualifications|wymagania|wymagane|обязательно|требования)\b", re.I)
OPTIONAL = re.compile(r"\b(nice[ -]to[ -]have|preferred|optional|bonus|a plus|mile widziane|желательно|будет плюсом)\b", re.I)
OTHER = re.compile(r"^(benefits|about|responsibilities|we offer|our offer|perks|obowiązki|oferujemy|условия|обязанности)\b", re.I)
NEGATIVE = re.compile(r"\b(no|not|without|lack|never|learning|learn|studying|want|beginning|нет|не|без|изучаю|изучить|хочу|brak|bez|nie)\b", re.I)
GO = re.compile(r"\b(?:golang|go (?:developer|engineer|language|programmer))\b", re.I)


def technologies(text):
    words = set(tokens(text)) & TECH
    if "go" in words and not (GO.search(text) or re.search(r"(?:^|[,/:])\s*Go\s*(?:$|[,/])", text)):
        words.remove("go")
    return words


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
        for part in re.split(r";|(?<=[.!?])\s+|,\s*(?=preferred|optional|nice.to.have|bonus|must.have)", line, flags=re.I):
            skills = technologies(part)
            marker = 1 if OPTIONAL.search(part) else 2 if REQUIRED.search(part) else None
            if marker and (not skills or ":" in part):
                section = marker
            weight = marker or section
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
    for line in re.split(r"[;\n]|(?<=[.!?])\s+", text):
        target = uncertain if NEGATIVE.search(re.sub(r"machine learning|deep learning", "", line, flags=re.I)) else positive
        target.update(technologies(line))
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
                          examples=[dict(id=j["id"], title=j["title"][:100], kind=w, sole=sole)
                                    for w, sole, j in evidence[:3]]))
    items.sort(key=lambda i: (i["confirmed"], -i["gain"], -i["weight"], -i["count"], i["skill"]))
    total = sum(i["weight"] for i in items)
    matched = sum(i["weight"] for i in items if i["confirmed"])
    return dict(items=items, eligible=eligible, covered=covered, unreadable=unreadable,
                coverage=round(100*matched/total, 1) if total else None)
