import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request

from job_studio import core, network, operations, prescore, questions, resume
from job_studio.parse_plus import ParsePlus


class ResilienceTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        self.enterContext(patch.dict(network._paused, clear=True))
        self.cfg = dict(core.DEFAULT, profile="Python", prescore_roles="Developer", limit=1)
        self.job = dict(title="Python Developer", description="Python", company="Fixture",
                        url="https://justjoin.it/job-offer/test", source="Fixture", location="")
        core.put(self.job)
        with core.connect() as db:
            self.job.update(dict(db.execute("SELECT * FROM jobs").fetchone()))

    def test_bulk_and_parse_plus_share_claim(self):
        entered, release = threading.Event(), threading.Event()

        def provider(*args):
            entered.set()
            self.assertTrue(release.wait(5))
            return "shared"

        single = ParsePlus(None)
        single.lock.acquire()
        runner = core.Runner()
        runner.stop.wait = Mock()
        with patch.object(core, "settings", return_value=self.cfg), patch.object(
            core, "complete_prompt", side_effect=provider
        ) as ai, ThreadPoolExecutor(2) as pool:
            bulk = pool.submit(runner.draft_new, self.cfg)
            self.assertTrue(entered.wait(5))
            waiting = threading.Event()
            with patch.object(operations.time, "sleep", side_effect=lambda _: waiting.set()):
                one = pool.submit(single.run, self.job["url"], "", False)
                try:
                    self.assertTrue(waiting.wait(5))
                finally:
                    release.set()
                bulk.result()
                one.result()
            ai.assert_called_once()
        with core.connect() as db:
            self.assertEqual(db.execute("SELECT draft FROM jobs").fetchone()[0], "shared")

    def test_expired_operation_and_disabled_cache(self):
        with core.connect() as db:
            db.execute("INSERT INTO ai_operations VALUES('x','j','letter','generating','old',0,0,NULL)")
        fn = Mock(return_value="ok")
        for _ in range(2):
            self.assertEqual(operations.run(core.connect, "letter", "j", "x", fn), "ok")
        fn.assert_called_once()
        with patch.dict("os.environ", JOB_STUDIO_AI_CACHE="0"):
            operations.run(core.connect, "letter", "j", "x", fn)
        self.assertEqual(fn.call_count, 2)

    def test_changed_question_only_and_new_facts(self):
        cfg = dict(self.cfg, job_id=self.job["id"])
        qs = [dict(id=str(n), kind="text", label=f"Question {n}") for n in range(2)]
        with patch.object(core, "complete_prompt", return_value="{}") as ai:
            questions.suggest(qs, "1 month", cfg)
            questions.suggest(qs, "1 month", cfg)
            ai.assert_called_once()
            qs[1]["label"] = "Updated"
            questions.suggest(qs, "1 month", cfg)
            self.assertNotIn("Question 0", ai.call_args.args[0])
            questions.suggest(qs, "2 months", cfg)
            self.assertEqual(ai.call_count, 3)

    def test_retry_after_and_get_only(self):
        req = Request("https://a.example/jobs")
        send = Mock(side_effect=HTTPError(req.full_url, 429, "", {"Retry-After": "120"}, None))
        with self.assertRaises(HTTPError):
            network.get(req, send, 32)
        self.assertGreater(network.remaining("a.example"), 115)
        with self.assertRaises(TimeoutError):
            network.get(req, send, 32)
        with self.assertRaises(ValueError):
            network.get(Request(req.full_url, data=b""), send, 32)
        send.assert_called_once()

    def test_bounded_reads(self):
        for i, error in enumerate([TimeoutError(), HTTPError("", 503, "", {}, None)]):
            send = Mock(side_effect=error)
            with patch.object(network.time, "sleep"), self.assertRaises(OSError):
                network.get(Request(f"https://host{i}.example/jobs"), send, 32)
            self.assertEqual(send.call_count, 3)

    def test_failed_source_isolated(self):
        runner = core.Runner()
        runner.lock.acquire()
        cfg = dict(self.cfg, sources=[dict(name=n, url=f"https://{n}.example") for n in ("a","b")])
        with patch.object(core, "settings", return_value=cfg), patch.object(
            core, "public_feed", side_effect=[TimeoutError(), [self.job]]
        ):
            runner.run(False)
        self.assertTrue(runner.state["partial"])
        self.assertEqual(runner.state["sources"][1]["duplicates"], 1)

    def test_failed_job_does_not_starve_next(self):
        core.put(dict(self.job, url=self.job["url"]+"2", title="Other"))
        runner = core.Runner()
        runner.stop.wait = Mock()
        with patch.object(core, "generate", side_effect=[RuntimeError("AI unavailable"), "ok"]) as ai:
            runner.draft_new(self.cfg)
            runner.draft_new(self.cfg)
            self.assertEqual(ai.call_count, 2)
        with core.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM draft_retry").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM jobs WHERE draft='ok'").fetchone()[0], 1)

    def test_known_attempt_skips_generation(self):
        with core.connect() as db:
            db.execute("CREATE TABLE applications(job_id TEXT)")
            db.execute("INSERT INTO applications VALUES(?)", (self.job["id"],))
        with patch.object(core, "generate") as ai:
            core.Runner().draft_new(self.cfg)
            ai.assert_not_called()

    def test_provider_timeout_never_replays_same_post(self):
        with patch("job_studio.providers.urlopen", side_effect=TimeoutError()) as send, \
                patch.object(core, "get_key", return_value="test"):
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    core.complete_prompt("fixture", dict(self.cfg, provider="infercom", fallback=False))
            send.assert_called_once()

    def test_pdf_reuse_and_invalidation(self):
        path = core.DATA / "example.pdf"
        path.write_bytes(b"fixture")
        with patch("pypdf.PdfReader") as reader:
            reader.return_value.pages = [Mock(extract_text=lambda: "Python")]
            prescore.scoring_inputs(self.cfg, cv_path=path)
            questions.profile_facts(self.cfg, {"cv_path": str(path)})
            reader.assert_called_once()
            prescore.read_pdf_text(path, owner=2)
            path.write_bytes(b"another fixture")
            prescore.read_pdf_text(path)
            self.assertEqual(reader.call_count, 3)

    def test_advisory_and_guidance_share_score(self):
        core.save_settings(self.cfg)
        with patch.object(prescore, "_score", wraps=prescore._score) as score:
            resume.advisory(1, self.job["id"])
            resume.guidance(1, self.job["id"])
            score.assert_called_once()
            resume.save(1, "", "New CV", 0)
            resume.advisory(1, self.job["id"])
            self.assertEqual(score.call_count, 2)
