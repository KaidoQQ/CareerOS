import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, list_pages, market_trends
from job_studio.career_intelligence import overview


class TrendTests(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(path)))
        self.enterContext(patch.object(core, "read_settings", return_value={}))
        filter_review.save_profile(1, {"name":"React only", "keywords":"react"}, create=True)

    def add(self, key, age, body, title="Developer", source="Board"):
        with core.connect() as db:
            db.execute("""INSERT INTO jobs(id,title,description,created,source,location,work_mode)
                VALUES(?,?,?,datetime('now',?),?,'Kraków','remote')""",
                       (key, title, body, age, source))

    def test_share_not_volume_and_pairs(self):
        self.add("a","-8 days","Postgres SQL Python",source="Old")
        self.add("b","-1 day","SQL SQL Python python PostgreSQL")
        self.add("c","-2 days","SQL",title="React Developer")
        with core.connect() as db:
            db.execute("UPDATE jobs SET status='applied', expires_at='2001-01-01' WHERE id='a'")
        self.assertNotIn("trends", overview(1))
        trend = overview(1, {"days":7}, trends=True)["trends"]
        self.assertEqual((trend["current"]["count"],trend["previous"]["count"]), (2,1))
        self.assertTrue(trend["sourcesChanged"])
        changes = {r["key"]: r["delta"] for r in trend["changes"]}
        self.assertEqual(changes, {"python":-50, "postgresql":-50, "sql":0, "react":50})
        pair = next(r for r in trend["pairs"] if r["key"] == ("postgresql","sql"))
        self.assertEqual((pair["current"],pair["previous"],pair["delta"]), (1,1,-50))

    def test_profile_filters_and_no_baseline(self):
        self.add("a","-1 day","Python")
        self.add("b","-1 day","SQL",title="React Developer")
        t = overview(2, {"location":"krakow", "level":"unknown", "source":"board"}, trends=True)["trends"]
        self.assertEqual(t["current"]["count"],1)
        self.assertEqual(t["previous"]["count"],0)
        self.assertTrue(all(r["delta"] is None for r in t["changes"]))
        self.assertNotIn("python", [r["key"] for r in t["changes"]])
        self.assertEqual(overview(1, {"title":"CEO"}, trends=True)["trends"]["changes"], [])

    def test_duplicate_and_delete(self):
        job = dict(title="Python Developer", description="SQL", company="A", location="Remote",
                   url="https://justjoin.it/job-offer/sample", source="Fixture", work_mode="remote")
        self.assertTrue(core.put(job))
        self.assertFalse(core.put(dict(job, description="Kafka", title="Rust Developer")))
        t = overview(1, trends=True)["trends"]
        self.assertEqual(t["current"]["count"], 1)
        self.assertEqual(sorted(r["key"] for r in t["changes"]), ["python","sql"])
        with core.connect() as db:
            db.execute("DELETE FROM jobs")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM market_first").fetchone()[0],0)

    def test_migration_and_rollback(self):
        self.add("a", "-1 day", "SQL")
        with core.connect() as db:
            db.execute("DROP TRIGGER market_delete")
            db.execute("DROP TRIGGER market_insert")
            db.execute("DROP TABLE market_first")
        with patch("job_studio.backup.snapshot") as backup:
            t = overview(1, trends=True)["trends"]
            backup.assert_called_once_with(core.DATA, "migration")
        self.assertEqual(t["current"]["reconstructed"], 1)
        self.assertEqual(t["changes"][0]["key"],"sql")
        with core.connect() as db:
            db.execute("UPDATE jobs SET description='Python'")
        self.assertEqual(overview(1, trends=True)["trends"]["changes"][0]["key"], "sql")
        with self.assertRaises(RuntimeError):
            with core.connect() as db:
                db.execute("DELETE FROM jobs")
                raise RuntimeError()
        self.assertEqual(overview(1, trends=True)["trends"]["current"]["count"],1)

    def test_exact_utc_boundary_and_cap(self):
        for key in ["a","b","c"]:
            self.add(key, "-1 hour", "Docker")
        with core.connect() as db:
            db.execute("""UPDATE market_first SET first_seen=CASE id
                WHEN 'a' THEN '2026-01-08T01:00:00+01:00'
                ELSE '2026-01-09 00:00:00' END""")
            now = db.execute("SELECT julianday('2026-01-15')").fetchone()[0]
            cfg = dict(filter_review.DEFAULT,days=7)
            list_pages.profile_where(db,cfg,now)
            t = market_trends.compare(db,cfg,now,"",{},1)
        self.assertEqual(t["previous"]["count"],1)
        self.assertTrue(t["current"]["truncated"])
        self.assertEqual(t["current"]["count"],1)
