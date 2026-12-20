"""Opt-in local replay. Only aggregated counts leave memory, never profile/card content."""
import argparse
import json
import sqlite3
from contextlib import closing

from job_studio import core, filter_review, prescore


def replay(owner, after_batch=0):
    if type(after_batch) is not int or after_batch < 0:
        raise ValueError("Use a nonnegative batch number")
    with closing(sqlite3.connect((core.DATA / "jobs.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        cfg = filter_review._profile(db, owner)
        rows = db.execute("""SELECT job,choice FROM review_cards WHERE owner=? AND batch>?
            AND choice IN ('want','skip') ORDER BY position""", (owner, after_batch)).fetchall()
    if not rows:
        raise ValueError("No labelled cards")
    inputs, notes = prescore.scoring_inputs(cfg, enable_gate=True, cv_path=cfg["cv_path"], owner=owner)
    if notes:
        raise ValueError("Profile incomplete")
    jobs = [json.loads(row["job"]) for row in rows]
    summary = {"cards": len(rows)}
    for key, legacy in [("previous", True), ("current", False)]:
        results = []
        for i in range(0, len(jobs), 20):
            results.extend(prescore.score_batch(jobs[i:i+20], dict(inputs, legacyHeadings=legacy)))
        counts = dict(wanted_deferred=0, unwanted_drafted=0, wanted_drafted=0, unwanted_deferred=0)
        for job, result, row in zip(jobs, results, rows, strict=True):
            deferred = prescore.scored_deferral(job, result, inputs, legacy=legacy)
            counts[("wanted" if row["choice"]=="want" else "unwanted") +
                   ("_deferred" if deferred else "_drafted")] += 1
        counts["unknown_requirements"] = sum(bool(s["signals"]["requirements"]["unknown"]) for s in results)
        counts["drafts"] = counts["wanted_drafted"] + counts["unwanted_drafted"]
        summary[key] = counts
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--owner",type=int,required=True)
    parser.add_argument("--after-batch", type=int, default=0, help="Exclude earlier review batches through this ID")
    args = parser.parse_args()
    print(json.dumps(replay(args.owner, args.after_batch)))
