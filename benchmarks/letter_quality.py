"""Only fixed synthetic cases. Never use a user's CV, jobs, or delivery queue."""
import argparse
import json
import re
from .prescore_filter import CASES, PROFILE, trial
from job_studio import core, providers

SAMPLE = ("python-api", "pl-backend", "ml-analytics", "intern", "java", "ios", "seniority", "office")


def evaluate(cases, kept, primary, show=False):
    budget = 10
    attempts = 0
    results = []
    order = [primary, "gemini" if primary == "infercom" else "infercom"]
    for job in cases:
        prompt = core.letter_prompt(job, PROFILE)
        for provider in order.copy():
            if attempts >= budget:
                break
            attempts += 1
            try:
                letter, total = providers.complete_prompt(
                    prompt, {"provider": provider, "fallback": False},
                    get_key=core.get_key, model_name=core.model_name, with_usage=True)
            except RuntimeError as exc:
                print(provider, str(exc), flush=True)
                order.remove(provider)
                continue
            if show:
                print(job["id"], letter, flush=True)
            results.append(dict(id=job["id"], model=core.model_name(provider), tokens=total,
                                kept=job["id"] in kept, words=len(letter.split()),
                                placeholder=bool(re.search(r"\[[^\]]+\]|\{\{", letter)),
                                relocation=bool(re.search(r"relocat|przeprowadz|przeprowadź|relokac", letter, re.I))))
            break
    complete = len(results) == len(cases)
    measured = complete and all(row["tokens"] is not None for row in results)
    return dict(attempt_bound=attempts, results=results, complete=complete,
                measured_total=sum(r["tokens"] for r in results) if measured else None,
                retained_total=sum(r["tokens"] for r in results if r["kept"]) if measured else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", choices=("infercom", "gemini"), required=True)
    parser.add_argument("--show-letters", action="store_true")
    args = parser.parse_args()
    cases = [row for row in json.loads(CASES.read_text("utf8")) if row["id"] in SAMPLE]
    assert tuple(row["id"] for row in cases) == SAMPLE
    kept, _ = trial(cases, True)
    print(json.dumps(evaluate(cases, kept, args.live, args.show_letters)))
