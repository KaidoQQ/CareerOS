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


if __name__=="__main__":
    print(measure())
