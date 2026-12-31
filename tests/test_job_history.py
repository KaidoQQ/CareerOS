import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, workspace_api


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(tmp)))
        self.job = dict(title="Python", company="Fixture", url="https://example.org/jobs/1",
                        source="Fixture", location="", description="Backend",
                        salary={"currency": "PLN", "value": {"minValue": 6000, "maxValue": 8000, "unitText": "MONTH"}})
        core.put(self.job)
        with core.connect() as db:
            self.key = core.job_at_url(db, self.job["url"])["id"]
        self.cfg = dict(core.DEFAULT, profile="Fixture")
        self.ai = self.enterContext(patch.object(core, "complete_prompt", return_value="Generated"))

    def read(self):
        return workspace_api.vacancy(self.key)["job"]

    def test_salary_observations(self):
        core.put(self.job)
        from job_studio.career_intelligence import overview
        core.put(dict(self.job, salary=None))
        self.assertTrue(self.read()["salary_archived"])
        self.assertEqual(overview(1,salaries="all")["salaries"]["disclosed"],0)
        core.put(dict(self.job, salary="6000 - 8000 PLN MONTH"))
        first = self.read()
        self.assertFalse(first["salary_archived"])
        self.assertEqual(overview(1,salaries="all")["salaries"]["disclosed"],1)
        self.assertEqual(len(first["salary_history"]), 1)
        core.put(dict(self.job, salary="9000 PLN MONTH"))
        core.put(self.job)
        self.assertEqual([r["amount"] for r in self.read()["salary_history"]],
                         ["6000–8000 PLN MONTH", "9000 PLN MONTH", "6000–8000 PLN MONTH"])
        self.assertGreater(self.read()["revision"], first["revision"])

    def test_invalidate_only_generated_copy(self):
        for _ in range(2):
            core.generate(self.read(), self.cfg)
        self.assertEqual(self.ai.call_count, 1)
        workspace_api.save_letter(self.key, "Edited", "reviewed", self.read()["revision"])
        core.generate(self.read(), self.cfg)
        self.assertEqual(self.ai.call_count, 1)
        core.put(dict(self.job, salary="7000 PLN"))
        core.generate(self.read(), self.cfg)
        core.put(dict(self.job, salary="7000 PLN", description="Updated"))
        core.generate(self.read(), self.cfg)
        core.generate(self.read(), dict(self.cfg, profile="Other"))
        with patch.object(core, "model_name", return_value="new"):
            core.generate(self.read(), dict(self.cfg, profile="Other"))
        self.assertEqual(self.ai.call_count, 5)
        self.assertEqual(self.read()["draft"], "Edited")

    def test_no_cache_on_error_or_concurrent_change(self):
        self.ai.side_effect = RuntimeError("offline")
        with self.assertRaises(RuntimeError):
            core.generate(self.read(), self.cfg)
        def change(*_):
            core.put(dict(self.job, salary="9500 PLN"))
            return "Old result"
        self.ai.side_effect = change
        core.generate(self.read(), self.cfg)
        with core.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM letter_cache").fetchone()[0], 0)
