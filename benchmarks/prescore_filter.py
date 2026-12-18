"""Compare the production bulk draft path on a labelled synthetic corpus, offline."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from job_studio import core

CASES = Path(__file__).with_name("prescore_cases.json")
PROFILE = {
    "prescore_roles": "Python Developer, Backend Developer, Machine Learning Engineer",
    "profile": "Junior developer. Built APIs with Python, FastAPI, SQL and PostgreSQL. "
               "ML projects use Pandas and Scikit-learn. Cannot relocate.",
    "prescore_annual_pln": "72000",
}


def trial(cases, enabled, limit=None, policy="continue"):
    with tempfile.TemporaryDirectory() as tmp, patch.object(core, "DATA", Path(tmp)):
        cfg = {**core.DEFAULT, **PROFILE, "sources": [], "prescore_filter": enabled,
               "prescore_failure": policy, "limit": len(cases) if limit is None else limit}
        for case in cases:
            core.put(dict(title=case["title"], company=case["id"], url="https://justjoin.it/" + case["id"],
                          location="", source="Synthetic", description=case["description"]))
        runner = core.Runner()
        with patch.object(core, "complete_prompt", return_value="Fixture letter") as ai, \
                patch.object(runner.stop, "wait"):
            runner.draft_new(cfg)
        with core.connect() as db:
            rows = db.execute("SELECT company, status, draft FROM jobs").fetchall()
        drafted = {row["company"] for row in rows if row["status"] == "draft" and row["draft"]}
        deferred = {row["company"] for row in rows if row["status"] == "new" and not row["draft"]}
        assert len(drafted | deferred) == len(cases)
        return drafted, ai.call_count


def compare():
    cases = json.loads(CASES.read_text("utf8"))
    baseline, base_calls = trial(cases, False)
    filtered, filtered_calls = trial(cases, True)
    wanted = {case["id"] for case in cases if case["wants_letter"]}
    skipped = baseline - filtered
    return {
        "cases": len(cases), "wanted": len(wanted),
        "baseline_drafts": len(baseline), "filtered_drafts": len(filtered),
        "baseline_fixture_provider_calls": base_calls, "filtered_fixture_provider_calls": filtered_calls,
        "wanted_deferred": sorted(wanted & skipped), "unwanted_deferred": sorted(skipped - wanted),
        "unwanted_drafted": sorted(filtered - wanted),
    }


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
