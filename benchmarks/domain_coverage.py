"""C4.2 measures the brand hint on supplied synthetic candidates, not live search recall."""
from unittest.mock import patch
from job_studio import domain_search


def measure():
    groups = {
        "short": [("AX","ax"), ("IT","it"), ("QQ","qq")],
        "aliases": [("Bright Systems","bsys"), ("Ocean Software","osw"), ("Blue Labs","bluelabs")],
        "suffix": [("Nimbus Sp. z o.o.","nimbus"), ("Example Ltd","example"), ("Orbital Inc.","orbital")],
        "plain": [("North Star","north-star"), ("Silver","silver"), ("Acme","acme")],
    }
    result={}
    for group,cases in groups.items():
        matches=false=0
        for name,label in cases:
            positive=f"https://{label}.example"
            hosts=[positive, f"https://{label}.unrelated.example",f"https://{label}jobs.example",
                   "https://unrelated.example"]
            with patch.object(domain_search,"_brave",return_value=hosts):
                rows=domain_search.search({"name":name})
            assert len(rows)==4
            matches+=int(rows[0]["match"])
            false+=sum(r["match"] for r in rows[1:])
        result[group]=dict(positive=len(cases),matched=matches,negative=3*len(cases),false_positive=false)
    return result


def extended():
    """Each ambiguous group has evidence for 75 cases and 25 blind controls."""
    totals = {}
    for i in range(100):
        short = chr(97 + i // 26) + chr(97 + i % 26)
        for group, name, label in [
            ("short", short.upper(), short),
            ("aliases", f"Ocean Systems {i}", f"osw{i}"),
            ("suffix", f"Nimbus{i} Sp. z o.o.", f"nimbus{i}"),
            ("plain", f"Silver{i}", f"silver{i}"),
        ]:
            host = label + ".example"
            urls = ["https://" + h for h in (host, host+".fake.example", label+"jobs.example", "other.example")]
            with patch.object(domain_search, "_brave", return_value=urls):
                for mode in ("blind", "assisted"):
                    hints = {}
                    if mode == "assisted" and i < 75:
                        if group == "short":
                            hints["hosts"] = {host}
                        if group == "aliases":
                            hints["aliases"] = {label}
                    rows = domain_search.search({"name": name}, **hints)
                    assert len(rows) == 4
                    counts = totals.setdefault(mode, dict(short=0, aliases=0, suffix=0, plain=0, false_positive=0))
                    counts[group] += int(rows[0]["match"])
                    counts["false_positive"] += sum(r["match"] for r in rows[1:])
    return totals


if __name__=="__main__":
    print(extended())
    print(measure())
