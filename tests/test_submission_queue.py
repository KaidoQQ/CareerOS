import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from job_studio import applications, attempts, batches, core


class SubmissionQueueTests(unittest.TestCase):
    def setUp(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(core, "DATA", data))
        cv = data / "test.pdf"
        cv.write_bytes(b"fixture")
        self.enterContext(patch.object(applications, "applicant", return_value=dict(
            first_name="A", last_name="B", email="test@example.org", cv_path=str(cv))))
        self.ids = []
        for n in range(3):
            url = f"https://example.org/job/{n}"
            core.put(dict(title=f"Role {n}", company="Example", url=url, source="Fixture",
                          location="", description="Test"))
            with core.connect() as db:
                db.execute("UPDATE jobs SET draft='Prepared'")
                self.ids.append(core.job_at_url(db, url)["id"])
        self.sent = []

        def fake(runner, job):
            try:
                self.sent.append(job["id"])
                attempts.record(job["id"], "submitted", "confirmed", attempt_id=job["attempt_id"])
            finally:
                runner._finished()

        self.enterContext(patch("job_studio.browser.worker.supervise", fake))
        self.queue = batches.Queue(applications.ApplicationRunner())

    def wait(self, key):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            result = self.queue.request("status", {"operation": key})
            if not result["running"]:
                return result
            time.sleep(.02)
        self.fail("Batch stalled")

    def test_large_explicit_selection_is_ordered_and_idempotent(self):
        jobs = [dict(title=f"Role {n}", company="Example", url=f"https://example.org/job/{n}",
                     source="Fixture", location="", description="Test") for n in range(3, 60)]
        core.put_many(jobs)
        with core.connect() as db:
            ids = self.ids + [core.job_at_url(db, job["url"])["id"] for job in jobs]
        selected = ids[1:-1]
        key, fresh = batches.reserve(selected)
        self.assertTrue(fresh)
        self.assertEqual(batches.reserve(selected[::-1]), (key, False))
        self.assertEqual([item["id"] for item in batches.report(key)["items"]], selected)
        self.assertEqual(self.sent, [])

    def test_two_agents_share_one_operation(self):
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda ids: self.queue.request("start", {"ids": ids}),
                                    (self.ids, self.ids[::-1])))
        key = results[0]["operation"]
        self.assertEqual(key, results[1]["operation"])
        self.assertEqual(self.wait(key)["counts"], {"submitted": 3})
        self.assertCountEqual(self.ids, self.sent)
        self.assertFalse(self.queue.request("start", {"ids": self.ids})["running"])

    def test_restart_unknown_and_pending(self):
        key, _ = batches.reserve(self.ids)
        job = attempts.create_attempt(self.ids[0], operation=key)
        attempts.record(job["id"], "submitting", "click", attempt_id=job["attempt_id"])
        attempts.recover_interrupted_submissions()
        self.assertEqual(batches.report(key)["counts"], {"uncertain": 1, "pending": 2})
        self.queue.request("resume", {"operation": key})
        self.assertEqual(self.wait(key)["counts"], {"uncertain": 1, "submitted": 2})
        self.assertEqual(self.sent, self.ids[1:])
        self.assertEqual(batches.report(key, True)["items"][0]["attempt_id"], job["attempt_id"])

    def test_failed_claim_cannot_be_replayed(self):
        key, _ = batches.reserve(self.ids)
        job = attempts.create_attempt(self.ids[0], operation=key)
        attempts.record(job["id"], "failed", "before click", attempt_id=job["attempt_id"])
        with self.assertRaises(ValueError):
            attempts.create_attempt(job["id"], operation=key)
        with core.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM application_attempts").fetchone()[0], 1)

    def test_pause_resume_and_blocked(self):
        key, _ = batches.reserve(self.ids)
        with core.connect() as db:
            db.execute("UPDATE jobs SET draft='' WHERE id=?", (self.ids[1],))
        with self.queue.runner.lifecycle:
            self.queue.request("resume", {"operation": key})
            self.assertTrue(self.queue.request("pause", {"operation": key})["resume_required"])
        self.assertEqual(self.sent, [])
        self.queue.request("resume", {"operation": key})
        self.assertEqual(self.wait(key)["counts"], {"submitted": 2, "blocked": 1})
        self.assertEqual(self.sent, self.ids[::2])

    def test_tools_over_local_http(self):
        from job_studio import server, mcp_server
        self.enterContext(patch.object(mcp_server, "DATA", core.DATA))
        self.enterContext(patch.object(server, "BATCHES", self.queue))
        http = server.StudioServer(("127.0.0.1", 0), server.Handler)
        core.write_config(core.DATA / "endpoint.json",
                          {"url": f"http://127.0.0.1:{http.server_port}", "token": server.TOKEN})
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(http.shutdown)
        key = mcp_server.start_application_batch(self.ids)["operation"]
        self.wait(key)
        result = mcp_server.application_batch_status(key)
        self.assertEqual(result["counts"], {"submitted": 3})
        self.assertNotIn("message", result["items"][0])
        self.assertEqual(mcp_server.manual_stop_ranking()["stops"], 0)

    def test_validation_and_ranking(self):
        for ids in ([], self.ids * 2, ["unknown"], self.ids[0]):
            with self.assertRaises(ValueError):
                batches.reserve(ids)
        attempts.create_attempt(self.ids[0])
        for domain in ("a.erecruiter.pl", "b.erecruiter.pl", "other.invalid"):
            attempts.record(self.ids[0], "needs_input", "private", "https://" + domain + "/private")
        self.assertEqual(batches.platforms()["platforms"], {"eRecruiter": 2, "other.invalid": 1})
