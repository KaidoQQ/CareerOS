import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, mcp_server
from job_studio.applications import save_applicant
from job_studio.prescore import score_vacancy


class PrescoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(core, "DATA", Path(tmp.name)))
        self.ai = self.enterContext(patch.object(core, "complete_prompt", side_effect=AssertionError))
        core.save_settings({"prescore_roles": "Python Developer", "profile": "Python and PostgreSQL. Private fixture.",
                            "prescore_annual_pln": "72000"})

    def score(self, description, title="Python Developer"):
        with core.connect() as db:
            ordinal = db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        url = f"https://justjoin.it/job-offer/fixture-{ordinal}"
        self.assertTrue(core.put(dict(title=title, company=f"Example {ordinal}", url=url,
                                      source="Fixture", description=description, location="Undisclosed")))
        with core.connect() as db:
            job_id = db.execute("SELECT id FROM jobs WHERE url=?", (url,)).fetchone()[0]
        result = score_vacancy(job_id)
        self.ai.assert_not_called()
        self.assertNotIn("Private fixture", json.dumps(result))
        self.assertEqual(result["mode"], "advisory")
        with core.connect() as db:
            row = db.execute("SELECT status, draft FROM jobs WHERE id=?", (job_id,)).fetchone()
            self.assertEqual(tuple(row), ("new", ""))
        return result

    def test_polish_and_english_required_and_optional_skills(self):
        for heading, optional in [("Requirements", "Preferred qualifications"),
                                  ("Nasze wymagania", "Mile widziane")]:
            with self.subTest(heading=heading):
                description = core.Document(
                    f"<h3>{heading}</h3><ul><li><p>Python</p></li><li>PostgreSQL</li></ul>"
                    f"<h3>{optional}</h3><ul><li>Kubernetes</li></ul>"
                ).description_text()
                signals = self.score(description)["signals"]
                self.assertEqual(signals["title"]["score"], 5)
                self.assertIn("2 of 2", signals["requirements"]["evidence"])
                self.assertTrue(signals["comp"]["unknown"])

    def test_localized_boundaries_preserve_optional_skills(self):
        for heading in ["Wymagania — Must have", "Oczekiwane kompetencje", "Wymagane doświadczenie"]:
            result = self.score(f"{heading}:\n- Python\nMile widziane – Nice to have\n- Java\nZadania\n- Redis")
            self.assertIn("1 of 1", result["signals"]["requirements"]["evidence"])
        prose = self.score("Oczekiwane kompetencje są zmienne.\n- Java")
        self.assertTrue(prose["signals"]["requirements"]["unknown"])

    def test_sparse_posting_and_missing_profile(self):
        core.save_settings({"profile": "", "prescore_roles": ""})
        result = self.score("Model pracy do uzgodnienia.")
        self.assertTrue(result["signals"]["requirements"]["unknown"])
        self.assertCountEqual(result["notes"], ["missing_experience", "missing_target_roles"])

    def test_unreadable_cv_uses_profile(self):
        save_applicant({"cv_path": str(core.DATA / "missing.pdf")})
        result = self.score("Requirements:\n- Python")
        self.assertIn("cv_unreadable", result["notes"])
        self.assertEqual(result["signals"]["requirements"]["score"], 5)

    def test_only_comparable_annual_salary_is_scored(self):
        annual = self.score("Salary: PLN 120,000 - 150,000 per year")
        self.assertEqual(annual["signals"]["comp"]["score"], 5)
        monthly = self.score("Salary: PLN 8000 monthly")
        self.assertTrue(monthly["signals"]["comp"]["unknown"])

    def test_unmatched_skills_are_reported(self):
        result = self.score("Requirements:\n- Kubernetes\n- Terraform")
        self.assertEqual(result["signals"]["requirements"]["score"], 1)

    def test_missing_job_and_mcp_contract(self):
        with self.assertRaisesRegex(ValueError, "Vacancy not found"):
            score_vacancy("missing")
        with patch.object(mcp_server, "request", return_value={"score": 4}) as request:
            self.assertEqual(mcp_server.prescore_vacancy("id"), {"score": 4})
        request.assert_called_once_with("/api/prescore", {"id": "id", "owner": 1}, timeout=20)
