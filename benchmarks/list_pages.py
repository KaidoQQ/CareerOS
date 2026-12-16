"""Offline list benchmark. Run with python -m benchmarks.list_pages."""
import math
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, workspace_api


def seed(db, size):
    db.executemany("""INSERT INTO jobs(id,title,company,url,location,work_mode,source,
        description,created,published_at,status) VALUES(?,?,?,?,?,?,?, ?,datetime('now','-2 days'),
        datetime('now','-2 days'),?)""", (
        (str(i), "Python " + ("engineer " * (1+i%6)) + str(i), "Łódź" if i%10 else "Example",
         f"https://example.org/{i}", "Kraków", ("remote","hybrid","office","")[i%4],
         "Fixture", "x"*900, "reviewed" if i%10==0 else "new") for i in range(size)))


def main():
    with tempfile.TemporaryDirectory() as tmp, patch.object(core, "DATA", Path(tmp)):
        with core.connect() as db:
            filter_review._schema(db)
            seed(db, 5000)
            for where in ("", "WHERE status='reviewed'", "WHERE julianday(published_at)>julianday('now','-7 days')"):
                print(where, [r[3] for r in db.execute("EXPLAIN QUERY PLAN SELECT id FROM jobs "
                    + where + " ORDER BY " + core.NEWEST_ORDER + ", id LIMIT 20")])
            print("date count", [r[3] for r in db.execute(
                "EXPLAIN QUERY PLAN SELECT count(*) FROM jobs WHERE julianday(published_at)>julianday('now','-7 days')")])
        print("bytes", (core.DATA/"jobs.sqlite3").stat().st_size)
        for opts in ({}, dict(scope="all"), dict(scope="all", status="reviewed"),
                     dict(scope="all", query="ŁÓD"), dict(scope="all", query="Example")):
            times = []
            for _ in range(32):
                start = time.perf_counter()
                result = workspace_api.page(1, **opts)
                times.append(1000*(time.perf_counter()-start))
            print(opts, result["total"], "p95 ms", round(sorted(times[2:])[math.ceil(.95*30)-1], 2))
        jobs = [dict(title="Test", company="Fixture", url=f"https://example.org/new/{i}",
                     location="Kraków", source="Test", description="x"*900) for i in range(100)]
        for label in ("new", "duplicate"):
            start = time.perf_counter()
            if hasattr(core, "put_many"):
                core.put_many(jobs)
            else:
                for job in jobs:
                    core.put(job)
            print(label, "100 writes ms", round(1000*(time.perf_counter()-start), 2))


if __name__ == "__main__":
    main()
