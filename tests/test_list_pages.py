import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, list_pages, workplace, workspace_api


class ListPages(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        cfg = filter_review.profile(1)
        cfg.update(office_cities="Kraków", hybrid_cities="Warsaw, Kraków", keywords="PYTHON")
        filter_review.save_profile(1, cfg)
        self.now = datetime.now(timezone.utc) - timedelta(hours=4)
        self.jobs = [dict(title="Python", company="Łódź", location=city, work_mode=mode,
                          published_at=self.now.isoformat(), source="test", description="text",
                          url=f"https://example.org/job/{i}", external_id=str(i))
                     for i, (city, mode) in enumerate([
                         ("Cracow", "office"), ("Kraków", "hybrid"), ("Warszawa", "hybrid"),
                         ("", "remote"), ("", ""), ("Warszawa", "office"), ("", "office")])]
        self.ids = [key for key, _ in core.put_many(self.jobs)]

    def test_compare_old_ranking_and_snapshot(self):
        cfg = filter_review.profile(1)
        with core.connect() as db:
            db.execute("UPDATE jobs SET published_at=? WHERE id=?",
                       (self.now.astimezone(timezone(timedelta(hours=3))).isoformat(), self.ids[0]))
            rows = db.execute("SELECT * FROM jobs ORDER BY " + core.PROFILE_DATE + " DESC, id")
            reference = sorted((workplace.priority(r, cfg), r["id"]) for r in rows
                               if workplace.priority(r, cfg) is not None)
        page = filter_review.search(limit=2)
        actual = [r["id"] for r in page["jobs"]]
        core.put(dict(self.jobs[0], external_id="new", url="https://example.org/job/new",
                      published_at=(self.now + timedelta(hours=1)).isoformat()))
        while page["next_cursor"]:
            page = filter_review.search(limit=2, cursor=page["next_cursor"])
            self.assertEqual(page["total"], len(reference))
            actual.extend(r["id"] for r in page["jobs"])
        self.assertEqual(actual, [key for _, key in reference])
        self.assertEqual(filter_review.search()["total"], len(reference)+1)

    def test_filters_cursor_and_archive(self):
        page = workspace_api.page(1, query="ŁÓD", days="1", status="new", limit=1)
        self.assertGreater(page["total"], 1)
        with self.assertRaises(list_pages.StaleCursor):
            workspace_api.page(1, cursor=page["next_cursor"])
        with self.assertRaises(ValueError):
            filter_review.search(cursor="invalid")
        first = workspace_api.page(1, scope="all", limit=3)
        core.put(dict(self.jobs[0], external_id="other", url="https://example.org/job/other"))
        second = workspace_api.page(1, scope="all", limit=4, cursor=first["next_cursor"])
        self.assertCountEqual([j["id"] for j in first["jobs"]+second["jobs"]], self.ids)
        core.save_settings({"profile": "updated"})
        with self.assertRaises(list_pages.StaleCursor):
            workspace_api.page(1, scope="all", cursor=first["next_cursor"])

    def test_profile_cursor_excludes_expired_and_respects_title_keywords(self):
        for i, change in enumerate([{"expires_at": self.now.isoformat()}, {"title": "Java"}]):
            core.put(dict(self.jobs[i], **change))
        result = filter_review.search(limit=1)
        self.assertEqual(result["total"], 4)
        self.assertEqual(result["jobs"][0]["id"], self.ids[3])
        self.assertEqual(len(filter_review.search(offset=1)["jobs"]), 3)

    def test_migration_and_batch_preserve_history(self):
        with core.connect() as db:
            db.execute("UPDATE jobs SET location=?,draft='Edited',status='applied' WHERE id=?",
                       ('[{"address":{"addressLocality":"Kraków"}}]', self.ids[0]))
            db.execute("DROP INDEX jobs_profile_date")
        self.assertEqual(core.put_many(self.jobs), [(key, False) for key in self.ids])
        with core.connect() as db:
            row = db.execute("SELECT location,draft,status FROM jobs WHERE id=?", (self.ids[0],)).fetchone()
            self.assertEqual(tuple(row), ("Kraków", "Edited", "applied"))
        self.assertNotIn(self.ids[0], [r["id"] for r in filter_review.search()["jobs"]])
