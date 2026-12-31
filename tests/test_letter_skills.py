import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, mcp_server, prescore, resume


class LetterSkillsTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        self.provider = self.enterContext(patch.object(core, "complete_prompt", return_value="Example draft"))
        core.save_settings({"profile": "Built Python APIs.\nLearning Kafka.", "prescore_roles": "Developer"})
        core.put(dict(title="Backend Developer", company="Fixture", source="Test", location="Remote",
                      url="https://example.org/job", description="Requirements:\n- Python\n- Kubernetes\n"
                      "- Kafka\n- PostgreSQL\nPreferred qualifications:\n- Java"))
        with core.connect() as db:
            self.job = dict(db.execute("SELECT * FROM jobs").fetchone())
        self.key = self.job["id"]

    def test_capitalized_prose_is_not_a_skill_or_a_requirement(self):
        noise = "Code Full Living Poland Join Explore Learn Almost Recent Flexibility More".split()
        skills = "Kotlin C# C++ Go Rust Swift Ruby English".split()
        with core.connect() as db:
            db.execute("UPDATE jobs SET description=? WHERE id=?",
                       ("Requirements:\n- " + "\n- ".join(noise + skills), self.key))
        result = resume.advisory(1, self.key, include_skills=True)
        self.assertEqual({row["name"] for row in result["skills"]}, set(skills))
        self.assertIn("of 8", result["signals"]["requirements"]["evidence"])

    def test_styles_change_cache_without_overwriting_profile(self):
        base = core.settings()
        for style in ("concise", "professional", "conversational", "custom", "custom"):
            cfg = dict(base, letter_style=style, letter_custom="Short sentences")
            core.generate(self.job, cfg)
        self.assertEqual(self.provider.call_count, 4)
        core.generate(self.job, dict(base, letter_style="custom", letter_custom="No greetings"))
        self.assertEqual(self.provider.call_count, 5)
        for call in self.provider.call_args_list:
            self.assertIn("Never invent skills", call.args[0])
        self.assertNotIn("Short sentences", self.provider.call_args_list[0].args[0])

    def test_one_time_override_and_revision_guard(self):
        core.save_settings({"letter_style": "professional"})
        rev = self.job["revision"]
        core.generate_one(self.key, rev, 1, letter_style="conversational")
        self.assertIn("conversational", self.provider.call_args.args[0])
        self.assertEqual(core.settings()["letter_style"], "professional")
        with self.assertRaises(ValueError):
            core.generate_one(self.key, rev, 1)
        self.provider.assert_called_once()

    def test_invalid_styles_and_non_main_generation(self):
        for style, custom in [("unknown", ""), ("custom", " "), ("custom", "x"*401), ([], None)]:
            with self.assertRaises(ValueError):
                core.save_settings({"letter_style": style, "letter_custom": custom})
        with self.assertRaises(ValueError):
            core.generate_one(self.key, self.job["revision"], 2)
        self.provider.assert_not_called()

    def test_evidence_by_owner_aliases_and_negation(self):
        resume.save(1, "", "Used k8s for deployment. JavaScript", 0)
        self.assertNotIn("skills", resume.advisory(1, self.key))
        report = resume.advisory(1, self.key, include_skills=True)
        rows = {r["name"]: r for r in report["skills"]}
        self.assertEqual(rows["Python"]["source"], "profile")
        self.assertEqual(rows["Kubernetes"]["source"], "cv")
        self.assertIn("k8s", rows["Kubernetes"]["evidence"])
        self.assertEqual(rows["Java"]["kind"], "preferred")
        self.assertEqual(rows["Java"]["status"], "missing")
        self.assertEqual(rows["Kafka"]["status"], "review")
        self.assertEqual(rows["PostgreSQL"]["status"], "missing")
        second = filter_review.save_profile(1, {"name":"Fixture B", "profile":"PostgreSQL",
                                               "letter_style":"professional"}, create=True)["owner"]
        self.assertEqual(filter_review.profile(second)["letter_style"], "professional")
        self.assertEqual(filter_review.profile(1)["letter_style"], "concise")
        other = resume.advisory(second, self.key, include_skills=True)
        self.assertNotIn("k8s", str(other))
        self.assertNotIn("Built Python", str(other))
        self.provider.assert_not_called()

    def test_unavailable_pdf_and_empty_profile(self):
        cfg = dict(core.settings(), profile="", cv_path="missing-fixture.pdf")
        result = prescore.score_vacancy(self.key, cfg, include_skills=True)
        self.assertIn("cv_unreadable", result["notes"])
        self.assertTrue(result["skills"])
        self.assertEqual({row["status"] for row in result["skills"]}, {"review"})

    def test_alternatives_do_not_turn_into_two_independent_gaps(self):
        with core.connect() as db:
            db.execute("UPDATE jobs SET description=? WHERE id=?",
                       ("Requirements:\n- Python or Java\n- SQL", self.key))
        rows = {r["name"]: r for r in resume.advisory(1, self.key, include_skills=True)["skills"]}
        self.assertEqual(rows["Java"]["kind"], "alternative")
        self.assertEqual(rows["Python"]["status"], "review")
        self.assertEqual(rows["SQL"]["kind"], "required")

    def test_mcp_no_excerpts(self):
        with patch.object(mcp_server, "request", return_value=resume.advisory(1, self.key, include_skills=True)) as req:
            result = mcp_server.prescore_vacancy(self.key, include_skills=True)
            self.assertNotIn("Built Python", str(result))
            self.assertNotIn("evidence", result["skills"][0])
            mcp_server.generate_letter(self.key, 1, "custom", "Brief")
            self.assertEqual(req.call_args.args[1]["letter_custom"], "Brief")
