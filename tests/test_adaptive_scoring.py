import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from job_studio import account_worker, core, filter_review, mcp_server, outreach, release_notes
from job_studio.adaptive_scoring import change, features, fit, predict
from website.build import changelog


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        self.enterContext(patch.object(core, "read_settings", return_value={}))
        self.enterContext(patch.object(core, "complete_prompt", side_effect=AssertionError))
        filter_review.save_profile(1, {"name": "Second"}, create=True)
        with core.connect() as db:
            db.executemany("""INSERT INTO jobs(id,title,description,created,status,work_mode)
                VALUES(?,?,?,datetime('now','-1 minute'),'new','remote')""", [
                (str(i), ("Python" if i%2 else "React") + " Developer",
                 "Requirements: " + ("FastAPI SQL" if i%2 else "TypeScript CSS"))
                for i in range(12)])
        self.enterContext(patch("job_studio.prescore.score_batch",
                                side_effect=lambda jobs, _: [{"score": 4} for j in jobs]))

    def rank(self, owner=1):
        return outreach.handle("career-recommendations", dict(owner=owner, limit=20, adaptive=True))

    def enable(self, enabled=True, weight=.35):
        change(dict(owner=1, action="settings", enabled=enabled, weight=weight))

    def label(self, i, choice):
        change(dict(owner=1, action="label", id=str(i), choice=choice))

    def train(self):
        self.enable()
        for i in range(8):
            self.label(i, "want" if i%2 else "skip")
        return self.rank()

    def test_isolation_eligibility_cold_start_and_weights(self):
        self.assertFalse(self.rank()["adaptive"]["enabled"])
        self.enable()
        self.label(0, "unsure")
        self.assertIsNone(self.rank()["items"][0]["personal"])
        with core.connect() as db:
            db.execute("UPDATE jobs SET expires_at=datetime('now','-1 minute') WHERE id='10'")
            db.execute("UPDATE jobs SET status='sent' WHERE id='11'")
        ranked = self.train()
        self.assertEqual(len(ranked["items"]), 10)
        self.assertEqual(ranked["adaptive"]["stats"], {"skip":4,"want":4})
        self.assertEqual(ranked["adaptive"]["version"], 1)
        self.assertEqual(self.rank()["adaptive"]["version"], 1)
        self.assertEqual(self.rank(2)["adaptive"]["stats"], {})
        self.assertTrue(all(j["personal"] is None for j in self.rank(2)["items"]))
        top = ranked["items"][0]
        self.assertIn("Python", top["title"])
        self.assertTrue(top["factors"])
        self.assertEqual(top["final"], round(80*.65+top["personal"]*.35, 1))
        self.assertNotIn("description", top)
        self.enable(weight=0)
        self.assertTrue(all(j["final"] == 80 for j in self.rank()["items"]))
        self.enable(False)
        self.assertTrue(all(j["personal"] is None for j in self.rank()["items"]))

    def test_rollback_reset_and_insufficient_diversity(self):
        original = self.train()
        self.label(9, "skip")
        self.assertEqual(self.rank()["adaptive"]["version"], 2)
        change(dict(owner=1, action="rollback"))
        self.assertEqual(self.rank()["adaptive"]["version"], original["adaptive"]["version"])
        change(dict(owner=1, action="train"))
        self.assertEqual(self.rank()["adaptive"]["version"], 3)
        change(dict(owner=1, action="reset"))
        self.assertEqual(self.rank()["adaptive"]["stats"], {})
        self.assertIsNone(fit([({"common":1}, label) for label in ["want","skip"]*4]))

    def test_review_opt_in_import_and_reset(self):
        with core.connect() as db:
            for i in range(3):
                db.execute("""INSERT INTO review_cards(owner,batch,job_id,job,score,deferred,reason)
                    VALUES(1,1,?,?,4,0,'')""", (str(i), json.dumps(dict(id=str(i), title="Python", url="https://example.org", description="", location="Remote"))))
        filter_review.label("0","want")
        self.enable()
        filter_review.label("1","skip")
        filter_review.label("1","skip")
        self.assertEqual(self.rank()["adaptive"]["stats"], {"skip":1})
        for _ in range(2):
            change(dict(owner=1, action="import"))
        self.assertEqual(self.rank()["adaptive"]["stats"], {"skip":1,"want":1})
        change(dict(owner=1, action="reset"))
        self.enable()
        self.assertEqual(self.rank()["adaptive"]["stats"], {})

    def test_access_and_mcp(self):
        self.assertFalse(account_worker.allowed("viewer","POST","/api/review/adaptive",{}))
        self.assertTrue(account_worker.allowed("editor","POST","/api/review/adaptive",{}))
        for value in (True, -1, 2, "0.5", float("nan")):
            with self.assertRaises(ValueError):
                self.enable(weight=value)
        with patch.object(mcp_server, "request", side_effect=lambda _,body,**kw:
                          outreach.handle("career-recommendations",body)):
            result = mcp_server.recommend_vacancies(2, layout="rows", adaptive=True)
            self.assertIn("final", result["columns"])
            self.assertNotIn("description", result["columns"])

    def test_temporal_holdout_excludes_duplicate_and_cross_profile(self):
        from job_studio.adaptive_scoring.evaluation import evaluate
        rows = [dict(owner=1, identity=i, recorded=i, base=80, choice="want" if i%2 else "skip",
                     features=features({"title":"Python" if i%2 else "React"})) for i in range(50)]
        report = evaluate([dict(rows[-1], recorded=-1, choice="skip"), *rows])
        self.assertEqual(report["train"], 40)
        self.assertEqual(report["test"], 10)
        self.assertGreater(report["adaptive"]["ndcg"], report["base"]["ndcg"])
        self.assertEqual(report["adaptive"]["missed"], 0)
        with self.assertRaises(ValueError):
            evaluate([*rows, dict(rows[0], owner=2)])

    def test_concurrent_reset_cannot_resurrect_model(self):
        self.enable()
        self.label(1, "want")
        def reset(samples):
            change(dict(owner=1, action="reset"))
            return None
        with patch("job_studio.adaptive_scoring.fit", side_effect=reset):
            with self.assertRaisesRegex(ValueError, "Preferences changed"):
                self.rank()
        self.assertFalse(self.rank()["adaptive"]["enabled"])

    def test_unseen_vocabulary_and_semantic_aliases(self):
        self.assertEqual(features({}), {})
        self.assertEqual(features({"title":"K8s"}),features({"title":"Kubernetes"}))
        self.assertIn("pay:usd/hour~32",features({"salary":"40 USD/hour"}))
        model = fit([({"python":1},"want"),({"java":1},"skip")]*4)
        self.assertEqual(predict(model, {"rust":1}, 70,.5)["final"],70)


class ReleaseLogTests(unittest.TestCase):
    def test_pending_until_advertised(self):
        def page(number):
            raw = json.dumps({"version":number}).encode()
            return changelog({"manifest":base64.b64encode(raw).decode()})
        self.assertIn("Coming up", page("0.1.0-beta.3"))
        self.assertNotIn("Coming up", page(release_notes.NEXT_BETA))
        notes = release_notes.notes_for(release_notes.NEXT_BETA)
        self.assertIn("Fixed:",notes["en"])
        self.assertIn("Исправлено:",notes["ru"])
        self.assertTrue(all(len(v)<=900 for v in notes.values()))
