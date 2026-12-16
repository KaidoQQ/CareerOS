"""Regression tests for the storage, form and local service boundaries."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from job_studio import applicant_profile, core, endpoint, providers, vacancy_store
from job_studio.browser import forms


class ModuleBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(core, "DATA", self.data))

    def test_explicit_store_does_not_write_to_active_workspace(self):
        with vacancy_store.connect(self.data / "other") as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 0)
        self.assertFalse((self.data / "jobs.sqlite3").exists())

    def test_missing_profile_does_not_share_mutable_answers(self):
        applicant_profile.applicant()["answers"]["Fixture"] = "Example"
        self.assertEqual(applicant_profile.applicant()["answers"], {})

    def test_confirmed_name_wins_over_full_name_fallback(self):
        page = Mock(url="https://example.org")
        page.evaluate.return_value = [
            dict(label="Name", index=0, type="text", value="", required=True)
        ]
        scope = page.locator.return_value
        scope.locator.return_value.count.return_value = 0
        person = dict(first_name="Test", last_name="Person", answers={"Name": "Confirmed"})
        self.assertEqual(forms.fill_form(page, person, ""), [])
        scope.locator.return_value.fill.assert_called_once_with("Confirmed")

    def test_endpoint_rejects_bad_tokens_and_non_loopback_locations(self):
        path = self.data / "endpoint.json"
        url = "http://127.0.0.1:2345"
        for value in (None, [], {}, {"url": url, "token": "bad\nheader"},
                      {"url": url, "token": 123}, {"url": url + "/extra", "token": "a"},
                      {"url": "http://127.0.0.1:99999", "token": "a"},
                      {"url": "http://example.org:2345", "token": "a"}):
            with self.subTest(value=value):
                path.write_text(json.dumps(value))
                self.assertEqual(endpoint.read_endpoint(path), {})

    def test_provider_order(self):
        for first, other in [("gemini", "infercom"), ("infercom", "gemini")]:
            self.assertEqual(providers.provider_order(dict(provider=first)), (first,))
            cfg = dict(provider=first, fallback=True)
            self.assertEqual(providers.provider_order(cfg), (first, other))
        with self.assertRaises(ValueError):
            providers.provider_order(dict(provider="missing"))

    def test_title_filter_matches_words_and_substrings_consistently(self):
        matches = core.title_filter("python, machine learning", "senior, lead")
        self.assertTrue(matches("Python developer"))
        self.assertTrue(matches("Machine Learning Engineer"))
        self.assertFalse(matches("Senior Python developer"))
        self.assertFalse(matches("Sales"))
        self.assertTrue(core.title_filter("", "lead")("Leadership program"))

    def test_late_generation_does_not_replace_manual_draft(self):
        core.put(dict(title="Fixture", company="Example", url="https://example.org/job",
                      source="Fixture", description="Example", location=""))
        with core.connect() as db:
            key, = vacancy_store.draft_ids(db, 1)
            db.execute("UPDATE jobs SET draft='Manual' WHERE id=?", (key,))
            vacancy_store.save_generated_draft(db, key, "Generated")
            vacancy_store.save_draft_error(db, key, "Late error")
            row = db.execute("SELECT draft,error FROM jobs WHERE id=?", (key,)).fetchone()
            self.assertEqual(row["draft"], "Manual")
            self.assertFalse(row["error"])
