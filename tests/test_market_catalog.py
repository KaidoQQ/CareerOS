import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, source_catalog as catalog
from job_studio.career_intelligence import overview


class MarketTests(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(path)))

    def test_factory_and_disabled(self):
        sources = core.settings()["sources"]
        self.assertEqual(len(sources), 6)
        profile = dict(remote=True, office=False, hybrid=False, unknown=False)
        found = list(catalog.resolve(sources, "Java, java", profile))
        self.assertEqual(found[0]["url"], "https://justjoin.it/job-offers/remote/java")
        self.assertEqual(sources[0]["url"], catalog.ALL)
        blocked = dict(found[0], enabled=False)
        self.assertEqual(list(catalog.resolve([sources[0], blocked], "java", profile)), [])
        self.assertEqual(list(catalog.resolve(sources, "nurse"))[0]["url"], catalog.ALL)

    def test_explicit_enabled_copy_wins_in_both_orders(self):
        on = dict(name="Mine", url=catalog.ALL+"/java", enabled=True)
        off = dict(on, enabled=False)
        for entries in ([off,on], [on,off]):
            self.assertEqual(list(catalog.resolve(entries,"java")), [on])

    def test_custom_sources_survive(self):
        custom = dict(name="Mine", url=catalog.ALL+"/python", enabled=True)
        core.save_settings({"sources": [custom, custom]})
        core.save_settings({"keywords": "java"})
        self.assertEqual(list(catalog.resolve(core.settings()["sources"], "java")), [custom])
        self.assertEqual(core.settings()["sources"], [custom, custom])

    def test_profile_and_technology_counts(self):
        filter_review.save_profile(1, {"name":"React", "keywords":"react"}, create=True)
        with core.connect() as db:
            db.executemany("""INSERT INTO jobs(id,title,description,created,status,company,work_mode)
                 VALUES(?,?,?,datetime('now','-1 minute'),?,'Acme','remote')""", [
                     ("1","Junior Python","Python python K8s Join Living","new"),
                     ("2","React developer","JS JavaScript","draft"),
                     ("3","Java","Java","applied")])
        data = overview(1)
        self.assertEqual((data["count"], data["companies"]), (2,1))
        self.assertEqual(dict(data["skills"]), {"python":1,"kubernetes":1,"react":1,"javascript":1})
        self.assertEqual(overview(2)["count"], 1)
        with self.assertRaises(ValueError):
            overview(True)
        with self.assertRaises(filter_review.MissingProfile):
            overview(999)
