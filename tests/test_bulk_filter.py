import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from benchmarks.prescore_filter import compare, trial
from job_studio import core
from job_studio.parse_plus import ParsePlus
from job_studio.prescore import deferral_reason, scored_deferral


class BulkFilterTests(unittest.TestCase):
    def test_labelled_workload(self):
        report = compare()
        self.assertEqual(report["baseline_drafts"], report["cases"])
        self.assertEqual(report["baseline_fixture_provider_calls"], report["cases"])
        self.assertEqual(report["filtered_drafts"], report["filtered_fixture_provider_calls"])
        self.assertEqual(report["wanted_deferred"], [])
        self.assertEqual(len(report["unwanted_deferred"]), 10)
        self.assertEqual(len(report["unwanted_drafted"]), 0)

    def test_preserve_partial_skills_and_explicit_targets(self):
        inputs = {"profile": {"target_roles": {"primary": ["Backend Engineer"]}}}
        job = dict(title="Developer", description="")
        result = dict(verdict="skip", score=2, signals={
            "requirements": dict(unknown=False, score=3, evidence="partial"),
            "domain": dict(score=4, unknown=False)})
        self.assertIsNone(scored_deferral(job, result, inputs))
        result["signals"]["requirements"]["score"] = 2
        job["description"] = "We accept equivalent project experience."
        self.assertIsNone(scored_deferral(job, result, inputs))
        job["description"] = "Equivalent project experience is not accepted."
        self.assertTrue(scored_deferral(job, result, inputs))
        result["verdict"] = "proceed"
        job["title"] = "Product Designer"
        self.assertTrue(scored_deferral(job, result, inputs))
        inputs["profile"]["target_roles"]["primary"].append("Product Designer")
        self.assertIsNone(scored_deferral(job, result, inputs))

    def test_deferred_job_does_not_consume_quota(self):
        cases = [
            {"id": "older", "title": "Python Developer", "description": "Requirements:\n- Python"},
            {"id": "newer", "title": "Android Developer", "description": "Requirements:\n- Kotlin\n- Jetpack"},
        ]
        self.assertEqual(trial(cases, True, limit=1), ({"older"}, 1))

    def test_unavailable_scorer_and_incomplete_profile_fail_open(self):
        cases = [{"id": str(i), "title": "DevOps Engineer", "description": "Requirements:\n- Terraform"}
                 for i in range(2)]
        with patch("job_studio.prescore.score_job", side_effect=ValueError("node unavailable")) as scorer:
            self.assertEqual(trial(cases, True), ({"0", "1"}, 2))
            scorer.assert_called_once()
        with patch("job_studio.prescore.scoring_inputs", return_value=({}, ["cv_unreadable"])), \
                patch("job_studio.prescore.score_job", side_effect=AssertionError):
            self.assertEqual(trial(cases, True), ({"0", "1"}, 2))

    def test_stop_before_generation(self):
        cases = [dict(id="a", title="Developer", description="Python")]
        with patch("job_studio.prescore.scoring_inputs", return_value=({}, ["missing_experience"])):
            self.assertEqual(trial(cases, True, policy="stop"), (set(), 0))
        with patch("job_studio.prescore.score_job", side_effect=ValueError):
            self.assertEqual(trial(cases, True, policy="stop"), (set(), 0))
        with self.assertRaises(ValueError):
            core.save_settings({"prescore_failure": "maybe"})

    def test_one_decision_per_request(self):
        for approved in (True, False):
            runner = core.Runner()

            def answer(_):
                token = runner.state["filter_request"]
                for key, value in [("expired", True), (token, "false")]:
                    with self.assertRaises(ValueError):
                        runner.decide(key, value)
                runner.decide(token, approved)
                with self.assertRaises(ValueError):
                    runner.decide(token, True)
                return True

            with patch.object(runner.decision, "wait", side_effect=answer):
                self.assertEqual(runner.allow_unfiltered({"prescore_failure": "ask"}), approved)
            self.assertNotIn("filter_request", runner.state)
        with patch("job_studio.core.time.monotonic", side_effect=[0, 301]):
            self.assertFalse(runner.allow_unfiltered({"prescore_failure": "ask"}))
        self.assertNotIn("filter_request", runner.state)

    def test_default_and_training_titles(self):
        self.assertIs(core.DEFAULT["prescore_filter"], False)
        with self.assertRaises(ValueError):
            core.save_settings({"prescore_filter": "false"})
        with patch("job_studio.prescore.score_job", side_effect=AssertionError):
            for title in ["Data Engineering Intern", "Cloud Trainee", "Stażystka IT", "Praktykant IT"]:
                self.assertIsNone(deferral_reason({"title": title}, {}))

    def test_manual_parse_plus_can_draft_a_deferred_job(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(core, "DATA", Path(tmp)):
            url = "https://justjoin.it/job-offer/synthetic"
            core.save_settings({"profile": "Python and SQL", "prescore_roles": "Python Developer",
                                "prescore_filter": True})
            core.put(dict(title="Android Developer", company="Fixture", url=url, location="",
                          source="Fixture", description="Requirements:\n- Kotlin\n- Jetpack"))
            runner = core.Runner()
            with patch.object(core, "complete_prompt", return_value="Manual fixture letter") as provider:
                runner.draft_new(core.settings())
                provider.assert_not_called()
                worker = ParsePlus(Mock())
                worker.lock.acquire()
                worker.run(url, "", False)
                provider.assert_called_once()
                worker.applications.start.assert_not_called()
            with core.connect() as db:
                row = db.execute("SELECT status, draft FROM jobs WHERE url=?", (url,)).fetchone()
                self.assertEqual(tuple(row), ("draft", "Manual fixture letter"))
