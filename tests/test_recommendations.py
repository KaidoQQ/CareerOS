import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import career_sources, core, filter_review, mcp_server, outreach


def recommend(owner=1, **options):
    return outreach.handle("career-recommendations", dict(owner=owner, **options))


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        self.enterContext(patch.object(core, "read_settings", return_value={}))
        filter_review.save_profile(1, {"name": "Second"}, create=True)
        with core.connect() as db:
            outreach.install(db, 1)
            db.executemany("""INSERT INTO jobs(id,title,created,status,work_mode)
                VALUES(?,?,datetime('now','-1 minute'),'new','remote')""", [
                ("a", "React Developer"), ("b", "Back-end Python Developer"),
                ("past", "Python Backend Engineer"), ("other", "React Engineer")])

    def fact(self, job, target, owner=1, seconds=-1, kind="stage"):
        t = time.time() + seconds
        with core.connect() as db:
            db.execute(career_sources.INSERT, (owner, job, 1, None, "manual", kind,
                       "manual", str(time.time_ns()), t, t, target))

    def test_owner_stage_corrections_and_reasons(self):
        self.fact("past", "replied")
        self.fact("past", "offer")
        self.fact("other", "interview", owner=2)
        first = recommend()
        self.assertEqual(first["evidence"], {"offer": 1})
        self.assertEqual(first["items"][0]["id"], "b")
        self.assertEqual(first["items"][0]["points"], 6)
        self.assertEqual(first["items"][0]["reasons"], ["backend", "python"])
        self.assertNotIn("past", [item["id"] for item in first["items"]])
        self.assertEqual(recommend(2)["evidence"], {"interview": 1})
        self.fact("past", "rejected")
        self.assertEqual(recommend()["evidence"], {})

    def test_ambiguous_missing_and_future_are_not_examples(self):
        self.fact(None, "offer")
        self.fact("past", None, kind="uncertain")
        self.fact("other", "interview", seconds=600)
        result = recommend()
        self.assertEqual(result["evidence"], {})
        self.assertEqual([j["id"] for j in result["items"]], ["a", "b"])
        self.assertTrue(all(j["points"] == 0 for j in result["items"]))

    def test_filters_and_compact_mcp(self):
        self.fact("past", "interview")
        with core.connect() as db:
            db.execute("UPDATE jobs SET expires_at=datetime('now','-1 minute') WHERE id='b'")
            db.execute("UPDATE jobs SET work_mode='office', location='Berlin' WHERE id='other'")
        filter_review.save_profile(1, {"name": "Primary", "office": False})
        self.assertEqual([j["id"] for j in recommend()["items"]], ["a"])
        with patch.object(mcp_server, "request", side_effect=lambda path, body:
                          outreach.handle(path.split("/")[-1], body)):
            rows = mcp_server.recommend_vacancies(1, layout="rows")
        self.assertEqual(dict(zip(rows["columns"], rows["rows"][0])), recommend()["items"][0])
        for bad in (0, True, 51):
            with self.assertRaises(ValueError):
                recommend(limit=bad)

    def test_bounded_pool(self):
        with core.connect() as db:
            db.executemany("""INSERT INTO jobs(id,title,created,status,work_mode)
                VALUES(?, 'Python', datetime('now'), 'new', 'remote')""",
                           [(str(i),) for i in range(505)])
        page = recommend(limit=4)
        self.assertTrue(page["truncated"])
        self.assertEqual(page["considered"], 500)
        self.assertEqual(len(page["items"]), 4)
