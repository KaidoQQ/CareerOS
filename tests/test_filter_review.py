import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review


class FilterReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(core, "DATA", Path(tmp.name)))
        self.enterContext(patch.object(core, "complete_prompt", side_effect=AssertionError))
        core.save_settings({"profile": "Python and SQL", "prescore_roles": "Python Developer"})
        self.now = datetime.now(timezone.utc)

    def add(self, i, age=0, status="new", expired=False):
        stamp = self.now - timedelta(days=age)
        core.put(dict(title=f"Android Developer {i}", company=f"Test {i}", location="remote",
                      source="fixture", url=f"https://justjoin.it/job-offer/{i}",
                      published_at=stamp.isoformat(), expires_at=stamp.isoformat() if expired else "",
                      description="Requirements:\n- Kotlin\n- Jetpack"))
        with core.connect() as db:
            db.execute("UPDATE jobs SET status=? WHERE company=?", (status, f"Test {i}"))

    def test_blind_until_label_then_report_and_idempotent_resume(self):
        self.add(1, age=1)
        self.add(2, age=2)
        first = filter_review.start()
        self.assertEqual(first["total"], 2)
        self.assertNotIn('"score"', json.dumps(first))
        key = first["current"]["id"]
        answered = filter_review.label(key, "want")
        self.assertEqual(answered["potential_savings"], 1)
        self.assertEqual(answered["missed"], 1)
        self.assertEqual(answered["answered"][0]["id"], key)
        self.assertNotIn("score", answered["current"])
        with self.assertRaises(ValueError):
            filter_review.label(key, "skip")
        self.assertEqual(filter_review.label(key, "want"), answered)
        self.assertEqual(filter_review.start(), answered)
        final = filter_review.label(answered["current"]["id"], "unsure")
        self.assertIsNone(final["current"])
        self.assertEqual(final["missed"], 1)
        with core.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs WHERE status='new' AND draft=''").fetchone()[0], 2)

    def test_eligibility_limit_and_failure_before_snapshot(self):
        for i in range(32):
            self.add(i)
        self.add("old", age=18)
        self.add("applied", status="applied")
        self.add("expired", age=1, expired=True)
        with core.connect() as db:
            db.execute("CREATE TABLE applications(job_id TEXT)")
            db.execute("INSERT INTO applications SELECT id FROM jobs WHERE company='Test 0'")
        with patch.object(filter_review.prescore, "score_batch", side_effect=ValueError("unavailable")):
            with self.assertRaises(ValueError):
                filter_review.start()
        self.assertEqual(filter_review.state()["total"], 0)
        with patch.object(filter_review.prescore, "score_batch",
                          wraps=filter_review.prescore.score_batch) as score:
            with ThreadPoolExecutor(max_workers=2) as pool:
                sessions = list(pool.map(lambda _: filter_review.start(), range(2)))
        score.assert_called_once()
        self.assertEqual(sessions[0], sessions[1])
        self.assertEqual(sessions[0]["total"], 30)
        with core.connect() as db:
            companies = {json.loads(r[0])["company"] for r in db.execute("SELECT job FROM review_cards")}
        self.assertFalse(companies & {"Test old", "Test applied", "Test expired", "Test 0"})

    def test_profile_changed_during_scoring_discards_batch(self):
        self.add(1)
        cfg = filter_review.state()["config"]

        def update_during_score(jobs, inputs):
            with ThreadPoolExecutor(max_workers=1) as pool:
                saved = pool.submit(filter_review.save_profile, 1, {**cfg, "size": 3})
                saved.result(timeout=5)
            return [{"score": 4, "verdict": "proceed",
                     "signals": {"requirements": {"unknown": True, "evidence": "unknown"}}}]

        with patch.object(filter_review.prescore, "score_batch", side_effect=update_during_score):
            with self.assertRaisesRegex(ValueError, "изменились"):
                filter_review.start()
        self.assertEqual(filter_review.state()["total"], 0)

    def test_separate_profiles_and_rounds(self):
        self.add(1)
        self.add(2)
        main = filter_review.state()
        main = filter_review.save_profile(1, {**main["config"], "size": 1})
        first = filter_review.start()
        key = first["current"]["id"]
        filter_review.label(key, "want")
        second = filter_review.start(next_after=1)
        self.assertNotEqual(second["current"]["id"], key)
        self.assertEqual(filter_review.start(next_after=1)["batch"], 2)
        self.assertEqual(filter_review.state(batch=1)["answered"][0]["choice"], "want")
        friend = filter_review.save_profile(1, {"name":"Friend"}, create=True)
        self.assertEqual(friend["config"]["profile"], "")
        self.assertEqual(friend["config"]["cv_path"], "")
        self.assertEqual(friend["total"], 0)
        with self.assertRaises(ValueError):
            filter_review.label(key, "skip", friend["owner"])
        filter_review.save_profile(friend["owner"], {**friend["config"], "profile":"Java", "prescore_roles":"Developer"})
        self.assertEqual(filter_review.start(friend["owner"])["total"], 2)

    def test_existing_cohort_migrates_with_labels_and_predictions(self):
        with core.connect() as db:
            db.execute("CREATE TABLE filter_review(position INTEGER,job_id TEXT,job TEXT,score REAL,deferred INTEGER,reason TEXT,choice TEXT)")
            job = dict(id="old", title="Old", company="", location="See posting", url="https://justjoin.it/old",
                       description="title\\n    \\n  description")
            db.execute("INSERT INTO filter_review VALUES(1,'old',?,1.5,1,'original reason','want')",(json.dumps(job),))
        first = filter_review.state()
        self.assertEqual(first["total"], 1)
        self.assertEqual(first["missed"], 1)
        self.assertEqual(first["answered"][0]["reason"], "original reason")
        self.assertEqual(first, filter_review.state())

    def test_empty_and_missing_profile(self):
        with self.assertRaises(ValueError):
            filter_review.start()
        self.add(1)
        core.save_settings({"prescore_roles": ""})
        with self.assertRaises(ValueError):
            filter_review.start()
        self.assertEqual(filter_review.state()["total"], 0)
