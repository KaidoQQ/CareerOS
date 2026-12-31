"""Offline chronological evaluation of one profile. Never fit on holdout vocabulary."""
import math

from .model import fit, predict


def evaluate(rows, *, k=5, weight=.35):
    """Rows require stable listing identity, recorded time, frozen features and base score."""
    if len({r["owner"] for r in rows}) != 1 or type(k) is not int or k < 1:
        raise ValueError("Provide a single profile and positive k")
    latest = {r["identity"]: r for r in sorted(rows, key=lambda x: x["recorded"])}
    labeled = sorted((r for r in latest.values() if r["choice"] in ("want", "skip")),
                     key=lambda r: r["recorded"])
    if len(labeled) <= k:
        return None
    cutoff = labeled[len(labeled)*4//5]["recorded"]
    train = [(r["features"], r["choice"]) for r in reversed(labeled) if r["recorded"] < cutoff]
    model = fit(train)
    test = [r for r in labeled if r["recorded"] >= cutoff]
    relevant = {r["identity"] for r in test if r["choice"] == "want"}
    if not model or not relevant or len(test) <= k:
        return None

    def metrics(ranked):
        hits = [index for index, row in enumerate(ranked[:k]) if row["identity"] in relevant]
        gain = sum(1/math.log2(i+2) for i in hits)
        ideal = sum(1/math.log2(i+2) for i in range(min(k,len(relevant))))
        return dict(precision=len(hits)/k, recall=len(hits)/len(relevant), ndcg=gain/ideal,
                    missed=len(relevant)-len(hits))

    base = sorted(test, key=lambda r: -r["base"])
    ranked = sorted(test, key=lambda r: -predict(model, r["features"], r["base"], weight)["final"])
    return dict(train=model["samples"], test=len(test), k=k, base=metrics(base), adaptive=metrics(ranked))
