import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from job_studio import (attempts, core, delivery, filter_review, job_card,
                        outreach_drafts, providers, resume, server, workspace_api)


class StreamTests(unittest.TestCase):
    part = b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n'

    def run_stream(self, *responses, emit):
        with patch.object(providers.network, "remaining", return_value=0), \
                patch.object(providers, "urlopen", side_effect=responses) as self.requests:
            return providers.complete_prompt("Test", {"provider": "infercom", "fallback": True},
                                             get_key=lambda _: "test", model_name=str, on_delta=emit)

    def response(self, body, mime="text/event-stream"):
        response = io.BytesIO(body)
        response.headers = {"Content-Type": mime}
        return response

    def test_complete(self):
        chunks = []
        self.assertEqual(self.run_stream(self.response(self.part + b"data: [DONE]\n"),
                                         emit=chunks.append), "Hello")
        self.assertEqual(chunks, ["Hello"])

    def test_cancel_or_truncation_never_restarts(self):
        for emit in (Mock(side_effect=BrokenPipeError), Mock()):
            with self.assertRaises(RuntimeError):
                self.run_stream(self.response(self.part), emit=emit)
            emit.assert_called_once_with("Hello")
            self.assertEqual(self.requests.call_count, 1)

    def test_non_streaming_fallback(self):
        error = HTTPError("https://example.org", 400, "", {}, io.BytesIO(b"stream unsupported"))
        plain = self.response(b'{"choices":[{"message":{"content":"Normal"}}]}', "application/json")
        self.assertEqual(self.run_stream(error, plain, emit=Mock()), "Normal")
        self.assertNotIn("stream", json.loads(self.requests.call_args.args[0].data))


class CardTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        core.save_settings({"profile": "Built Python APIs."})
        for i in range(2):
            core.put(dict(title="Backend Developer", company="Fixture", source="Test", location="Remote",
                          url=f"https://example.org/job/{i}", description="Python APIs"))
        with core.connect() as db:
            first, second = db.execute("SELECT id,revision FROM jobs").fetchall()
        self.key, self.rev = first
        self.other = second[0]

    def test_preview_transport_no_save(self):
        handler = Mock(wfile=io.BytesIO())
        def generate(*args, **kwargs):
            kwargs["on_delta"]("Hello")
            return "Hello there"
        with patch.object(providers, "complete_prompt", side_effect=generate):
            server.Handler.preview_letter(handler, dict(id=self.key, revision=self.rev, owner=1))
        events = [json.loads(line) for line in handler.wfile.getvalue().splitlines()]
        self.assertEqual(events, [{"delta": "Hello"}, {"done": {"draft": "Hello there", "revision": self.rev}}])
        self.assertEqual(job_card.card(1, self.key)["revision"], self.rev)

    def test_manual_edit_wins(self):
        def generate(*args, **kwargs):
            workspace_api.save_letter(self.key, "Manual", "draft", self.rev)
            return "AI"
        with patch.object(core, "complete_prompt", side_effect=generate), self.assertRaises(ValueError):
            core.generate_one(self.key, self.rev, 1, on_delta=Mock())
        with core.connect() as db:
            self.assertEqual(db.execute("SELECT draft FROM jobs WHERE id=?", (self.key,)).fetchone()[0], "Manual")

    def test_exact_job_profile_and_receipt(self):
        other = filter_review.save_profile(1, {"name": "Fixture B"}, create=True)["owner"]
        resume.save(1, self.key, "Python developer", 0)
        with core.connect() as db:
            attempts.ensure_schema(db)
            for sql in (*delivery.SCHEMA, outreach_drafts.SCHEMA):
                db.execute(sql)
            db.execute("""INSERT INTO application_attempts
                (attempt_id,job_id,owner,worker_id,state,stage,stage_message,message,url,updated)
                VALUES('id',?,1,'test','uncertain','submit','','','',1)""", (self.key,))
            for i, (owner, key) in enumerate([(1, self.key), (1, self.other), (other, self.key),
                                               (1, self.key), (1, None)], 1):
                db.execute("INSERT INTO outreach_drafts VALUES(?,?,?,'v','local','PRIVATE BODY',?,1)",
                           (i, owner, i, json.dumps({"job_id": key}) if key else "invalid"))
                db.execute("""INSERT INTO mail_queue(id,owner,company,revision,state,subject,created)
                              VALUES(?,?,?,?,'sent','Role',1)""", (i, owner, i, i))
                db.execute("INSERT INTO gmail_receipts VALUES(?,?,?,1)", (i, str(i), f"thread{i}"))
                db.execute("INSERT INTO mail_replies VALUES(?,?,?,1)", (i, str(i), "reply" if i == 1 else "auto"))
            db.executemany("INSERT INTO gmail_reply_topics VALUES(?,?,?,?,?)", [
                (1, "1", "unknown", "offer", 1), (2, "2", "interview", None, 0),
                (3, "3", "rejection", None, 0), (4, "4", "auto", None, 0)])
        result = job_card.card(1, self.key)
        self.assertEqual([m["topics"] for m in result["mail"]], [{"auto": 1}, {"offer": 1}])
        self.assertEqual(result["cv"]["source"], "tailored")
        self.assertEqual(result["attempts"][0]["state"], "uncertain")
        self.assertEqual([(m["thread_id"], m["replies"][0]["kind"]) for m in result["mail"]],
                         [("thread4", "auto"), ("thread1", "reply")])
        self.assertNotIn("PRIVATE BODY", str(result))
        isolated = job_card.card(other, self.key)
        self.assertIsNone(isolated["cv"])
        self.assertFalse(isolated["attempts"])
        self.assertEqual([m["id"] for m in isolated["mail"]], [3])
        self.assertEqual(isolated["mail"][0]["topics"], {"rejection": 1})
