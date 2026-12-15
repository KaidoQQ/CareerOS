import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from job_studio import applications as apps, attempts, core, questions, read_api, server, workplace


class StageOne(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.data = Path(folder) / "nested" / "data"
        self.enterContext(patch.object(core, "DATA", self.data))

    def test_idle_only_after_release(self):
        runner = apps.ApplicationRunner()
        runner.state["running"] = True
        class Lock:
            def release(inner):
                self.assertTrue(runner.state["running"])
        runner.lock = Lock()
        runner._finished()
        self.assertFalse(runner.state["running"])

    def test_nullable_letter_and_restart(self):
        with core.connect() as db:
            db.execute("INSERT INTO jobs(id,draft) VALUES('job',NULL)")
        with self.assertRaisesRegex(ValueError, "letter"):
            attempts.create_attempt("job")
        with core.connect() as db:
            db.execute("UPDATE jobs SET draft='Letter'")
        job = attempts.create_attempt("job")
        attempts.record("job", "filling", "Fill")
        attempts.recover_interrupted_submissions()
        self.assertNotEqual(job["attempt_id"], attempts.create_attempt("job")["attempt_id"])

    def test_two_clients_reserve_once(self):
        with core.connect() as db:
            db.execute("INSERT INTO jobs(id,draft) VALUES('job','Letter')")
        barrier = threading.Barrier(2)
        def reserve(_):
            barrier.wait(timeout=3)
            try:
                return attempts.create_attempt("job")["attempt_id"]
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(reserve, range(2))), 1)

    def test_concurrent_partial_updates(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(apps.save_applicant, [{"city": "Test"}, {"phone": "123"}] * 8))
            list(pool.map(core.save_settings, [{"limit": 35}, {"profile": "Fixture"}] * 8))
        self.assertEqual((apps.applicant()["city"], apps.applicant()["phone"]), ("Test", "123"))
        self.assertEqual((core.settings()["limit"], core.settings()["profile"]), (35, "Fixture"))

    def test_evidence_from_values_only_and_broken_pdf(self):
        self.data.mkdir(parents=True)
        pdf = self.data / "bad.pdf"
        pdf.write_bytes(b"invalid")
        with self.assertLogs("job_studio.questions"):
            profile = questions.profile_facts({"profile": "Kotlin projects"},
                                              {"cv_path": str(pdf), "salary_expectation": "Example"})
        q = [{"id": "id", "kind": "text"}]
        for answer, evidence in [("3", "Kotlin"), ("salary_expectation", "salary_expectation"),
                                 ("Kot", "Kot"), ("Kotlin", "Kotlin projects")]:
            payload = {"id": dict(answer=answer, evidence=evidence, needs_user=False)}
            with patch.object(core, "complete_prompt", return_value=json.dumps(payload)):
                self.assertEqual(bool(questions.suggest(q, profile, {})), answer == "Kotlin")

    def test_sources_and_run_failure(self):
        runner = core.Runner()
        runner.lock.acquire()
        with patch.object(core, "settings", side_effect=OSError("private")):
            runner.run(False)
        self.assertIn("OSError", runner.state["message"])
        self.assertNotIn("private", runner.state["message"])
        runner.lock.acquire()
        cfg = dict(core.DEFAULT, sources=[{}, {"name": "Good", "url": "https://justjoin.it/"}])
        with patch.object(core, "settings", return_value=cfg), patch.object(core, "public_feed", return_value=[]) as feed:
            runner.run(False)
            feed.assert_called_once_with(cfg["sources"][1])

    def test_bad_provider_and_addresses(self):
        with patch.object(core, "get_key") as key:
            with self.assertRaises(ValueError):
                core.complete_prompt("prompt", dict(core.DEFAULT, provider="bad"))
            with self.assertRaises(ValueError):
                core.save_settings({"provider": "bad"})
            key.assert_not_called()
        self.assertEqual(workplace.city_label({"address": [42, {"addressLocality": "Berlin"}]}), "Berlin")
        self.assertEqual(workplace.city_label({"address": 42}), "")

    def test_commit_during_read_does_not_block_or_sleep(self):
        results = [{"events": [], "gap": False}, {"events": [1], "gap": False}]
        def read(*_):
            if len(results) == 2:
                thread = threading.Thread(target=attempts._notify)
                thread.start()
                thread.join(1)
                self.assertFalse(thread.is_alive())
            return results.pop(0)
        with patch.object(read_api, "_event_page", read), patch.object(attempts.EVENTS_COMMITTED, "wait") as wait:
            self.assertEqual(read_api.events(wait_seconds=2)["events"], [1])
            wait.assert_not_called()

    def test_local_handler_and_stale_endpoint(self):
        http = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), server.Handler))
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.shutdown)
        def request(path, body=None, auth=True):
            client = HTTPConnection("127.0.0.1", http.server_port, timeout=3)
            try:
                client.request("GET" if body is None else "POST", path, body,
                               {"X-Studio-Token": server.TOKEN} if auth else {})
                r = client.getresponse()
                return r.status, r.read().decode()
            finally:
                client.close()
        self.assertNotIn(server.TOKEN, request("/", auth=False)[1])
        self.assertEqual(request("/api/state", auth=False)[0], 403)
        for body in ("[]", "false", "null", "1", '"str"'):
            self.assertEqual(request("/api/settings", body)[0], 400)
        with patch.object(server, "connect", side_effect=RuntimeError("private")):
            status, body = request("/api/state")
            self.assertEqual(status, 500)
            self.assertNotIn("private", body)
        path = self.data / "endpoint.json"
        endpoint = dict(url=f"http://127.0.0.1:{http.server_port}", token=server.TOKEN)
        core.write_config(path, endpoint, private=True)
        self.assertEqual(server.live_endpoint(path), endpoint)
        for content in ("{", "null", "[]", json.dumps(dict(endpoint, token="old")),
                        json.dumps(dict(endpoint, url="https://example.org"))):
            path.write_text(content)
            self.assertIsNone(server.live_endpoint(path))
