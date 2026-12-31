import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, prescore, skill_gap
from job_studio.career_intelligence import overview


class GapTests(unittest.TestCase):
    def test_requirements_by_section(self):
        signals = skill_gap.requirements("Python Developer", """Requirements:
- K8s, SQL and Postgres
- Kubernetes
Nice-to-have:
- SQL, Docker
Benefits:
- Git
Python or Java required
Rust not required""")
        self.assertEqual(signals, dict(python=0, kubernetes=2, sql=2, postgresql=2,
                                      docker=1, git=0, java=0, rust=0))

    def test_language_and_aliases(self):
        self.assertEqual(skill_gap.technologies("React React.js ReactJS"), {"react"})
        self.assertEqual(skill_gap.requirements("", "Wymagania: C++\nMile widziane: C#\nТребования: JS"),
                         {"c++": 2, "c#": 1, "javascript": 2})
        self.assertEqual(skill_gap.technologies("Go to Poland. Join Learn Living Go ahead"), set())
        self.assertEqual(skill_gap.technologies("Golang, PostgreSQL, K8s"), {"go","postgresql","kubernetes"})

    def test_weight_and_gain(self):
        rows = [({"id":i, "title":"Dev"}, signals) for i, signals in enumerate([
            {"python":2,"sql":2,"docker":1}, {"sql":2}, {"sql":2,"git":2}, {"python":2}, {"js":0}])]
        result = skill_gap.analyze(rows, "Python; no SQL experience", "SQL")
        self.assertEqual(result["coverage"], 30.8)
        self.assertEqual((result["covered"], result["eligible"]), (1,4))
        top = result["items"][0]
        self.assertEqual((top["skill"], top["gain"], top["required"]), ("sql",2,3))
        self.assertTrue(top["cv"])
        self.assertFalse(top["confirmed"])
        self.assertTrue(top["examples"][0]["sole"])
        self.assertEqual(skill_gap.analyze(rows, "SQL, Python")["covered"], 3)

    def test_mixed_clauses(self):
        for text in ("Python required, Java optional", "Required: Python, Java is a plus",
                     "Python required and Java preferred"):
            self.assertEqual(skill_gap.requirements("",text), {"python":2,"java":1})
        self.assertEqual(skill_gap.requirements("", "Python and Java required"), {"python":2,"java":2})
        self.assertEqual(skill_gap.confirmed("I know Python, planning to study AWS"), {"python"})
        self.assertEqual(skill_gap.confirmed("I have never used AWS, but I use SQL"), {"sql"})
        self.assertEqual(skill_gap.confirmed("Python required for my next job"), set())
        self.assertEqual(skill_gap.confirmed("No AWS, Azure and Docker"), set())

    def test_missing_title(self):
        sample = [({"id":"1","title":None},{"sql":2})]
        self.assertEqual(skill_gap.analyze(sample,"")["items"][0]["examples"][0]["title"],"")

    def test_no_evidence(self):
        self.assertIsNone(skill_gap.analyze([], "")["coverage"])
        self.assertEqual(skill_gap.confirmed("Python. Learning SQL. No Python. Не работал с Java."), set())


class MarketIntegration(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(path)))
        self.enterContext(patch.object(core, "read_settings", return_value={"profile":"Python"}))
        filter_review.save_profile(1, {"name":"Two", "profile":"SQL", "cv_path":"two.pdf"}, create=True)
        with core.connect() as db:
            db.executemany("""INSERT INTO jobs(id,title,description,created,status,source,location,work_mode)
                VALUES(?,?,?,datetime('now',?),'new',?,?,'remote')""", [
                ("a","Junior Developer","Required: Python","-1 hour","Fixture","Kraków"),
                ("b","Senior Engineer","Required: SQL","-3 days","Other","Madrid")])

    def test_filters_and_owner(self):
        for filters in [{"days":1},{"title":"DEVELOPER"},{"location":"Krakow"},
                        {"level":"junior"},{"source":"fixture"}]:
            result = overview(1, filters, gaps=True)
            self.assertEqual((result["count"], result["gap"]["coverage"]), (1,100))
            self.assertEqual(result["gap"]["items"][0]["examples"][0]["id"], "a")
        self.assertEqual(overview(2, {"level":"junior"}, gaps=True)["gap"]["coverage"], 0)
        self.assertEqual(overview(2, {"level":"senior"}, gaps=True)["gap"]["coverage"], 100)
        self.assertEqual(overview(1, {"source":"%' OR 1=1"})["count"], 0)
        for filters in [{"days":True},{"days":0},{"owner":1},{"title":[]},{"source":"a"*101}]:
            with self.assertRaises(ValueError):
                overview(1, filters)

    def test_local_pdf_opt_in(self):
        with patch.object(prescore, "read_pdf_text", return_value="Python PRIVATE_EXAMPLE") as read:
            self.assertNotIn("gap", overview(2))
            read.assert_not_called()
            result = overview(2, {"level":"junior"}, gaps=True)
            read.assert_called_once_with("two.pdf",2)
            self.assertTrue(result["gap"]["items"][0]["cv"])
            self.assertNotIn("PRIVATE_EXAMPLE", json.dumps(result))
        with patch.object(prescore, "read_pdf_text", side_effect=OSError):
            self.assertTrue(overview(2, gaps=True)["gap"]["unreadable"])
