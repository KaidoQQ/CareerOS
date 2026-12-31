import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import career_roadmap, core, filter_review, skill_gap
from job_studio.career_intelligence import overview


class RoadmapTests(unittest.TestCase):
    def plan(self, **options):
        sample = [({"id":i, "title":"Dev"}, row) for i,row in enumerate([
            {"python":2,"sql":2,"docker":2}, {"sql":2}, {"git":1}, {"java":0},
            {"python":2}, {"kafka":2,"docker":2}])]
        gap = skill_gap.analyze(sample, "Python", "SQL")
        return career_roadmap.plan(sample,gap,options,[])

    def test_combined_gains(self):
        plan = self.plan(hours=5)
        self.assertEqual([x["skill"] for x in plan["steps"]], ["sql","docker","kafka","git"])
        self.assertEqual([x["gain"] for x in plan["steps"]], [1,1,1,0])
        self.assertEqual((plan["before"],plan["after"],plan["eligible"]), (1,4,4))
        self.assertTrue(plan["steps"][0]["cv"])
        self.assertEqual(plan["weeks"],5)
        self.assertEqual(plan["steps"][1]["start"],2)
        self.assertEqual(plan["steps"][1]["end"],3)

    def test_custom_path(self):
        self.assertEqual(self.plan(goal="short")["steps"][0]["skill"],"git")
        other = self.plan(first="docker",hours=40)
        self.assertEqual(other["steps"][0]["gain"],0)
        self.assertEqual(other["steps"][1]["gain"],2)
        self.assertEqual(other["weeks"],1)
        self.assertEqual(other["after"],4)
        for kwargs in ({"hours":True},{"hours":0},{"hours":41},{"goal":"bad"},{"first":"other"}):
            with self.assertRaises(ValueError):
                self.plan(**kwargs)

    def test_profile_progress(self):
        with tempfile.TemporaryDirectory() as path, patch.object(core,"DATA",Path(path)), patch.object(core,"read_settings",return_value={}):
            filter_review.save_profile(1,{"name":"Two"},create=True)
            self.assertNotIn("roadmap",overview(1))
            self.assertEqual(overview(1,roadmap={})["roadmap"]["steps"],[])
            body = dict(owner=1,skill="sql",done=True)
            for _ in range(2):
                self.assertEqual(career_roadmap.mark(body)["completed"],["sql"])
            self.assertEqual(overview(2,roadmap={})["roadmap"]["completed"],[])
            self.assertEqual(overview(1,roadmap={})["roadmap"]["completed"],["sql"])
            self.assertEqual(career_roadmap.mark(dict(body,done=False))["completed"],[])
            for bad in (dict(owner=99),dict(owner=False),dict(skill=""),dict(done=1)):
                with self.assertRaises(ValueError):
                    career_roadmap.mark({**body,**bad})
