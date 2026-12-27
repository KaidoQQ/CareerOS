"""Offline interview scheduling and Gmail reply boundaries."""
import base64
import tempfile
import unittest
from email import message_from_bytes
from pathlib import Path
from unittest.mock import patch

import httpx

from job_studio import (backup, calendar_service, core, filter_review, interview_replies as api,
                        interview_slots, mail_accounts, outreach, reply_review)


class InterviewSlots(unittest.TestCase):
    def parse(self, text, **fields):
        return interview_slots.extract(dict(text=text, zone="Europe/Warsaw", **fields))

    def test_multiple_options_and_explicit_zone(self):
        items = self.parse("Available 2035-05-01 10:00–10:30, 11:30-12:30 America/New_York\n"
                           "02.05.2035 2:00 pm to 3:15 pm UTC")["items"]
        self.assertEqual([x["minutes"] for x in items], [30, 60, 75])
        self.assertEqual(items[0]["start"], "2035-05-01T14:00:00+00:00")
        self.assertEqual(items[2]["start"], "2035-05-02T14:00:00+00:00")

    def test_ambiguous_dates_and_offsets(self):
        for line in ("May 1 11:00–12:00", "2035-02-31 13:00–14:00", "2035-05-01 11:00–12:00 PST",
                     "2035-05-01 11:00–12:00 UTC+2", "2035-05-01 1:00–2:00 PM",
                     "2035-05-01 11:00–12:00 2035-05-02", "2035-05-01 11:00–12:00 Invalid/Zone"):
            self.assertFalse(self.parse(line)["items"], line)

    def test_dst_and_midnight(self):
        self.assertFalse(self.parse("2026-03-29 01:30–02:30")["items"])
        self.assertEqual(self.parse("2026-03-29 01:30–03:30")["items"][0]["minutes"], 60)
        self.assertFalse(self.parse("2026-10-25 02:15–03:15")["items"])
        self.assertEqual(self.parse("2026-10-25 02:15–03:15", fold="first")["items"][0]["minutes"], 120)
        self.assertEqual(self.parse("2026-10-25 02:15–03:15", fold="second")["items"][0]["minutes"], 60)
        self.assertEqual(self.parse("2035-05-01 23:45–00:15")["items"][0]["minutes"], 30)

    def test_duplicate_and_size_limits(self):
        self.assertEqual(len(self.parse("2035-05-01 12:00–12:30, 12:00–12:30")["items"]), 1)
        with self.assertRaises(ValueError):
            self.parse("x" * 8001)


class InterviewSend(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        with core.connect() as db:
            outreach.install(db, 1)
            db.execute("INSERT INTO gmail_accounts VALUES(1,'me@example.org','sub','vault')")
            db.execute("INSERT INTO gmail_metadata_access VALUES('vault')")
            db.execute("INSERT INTO outreach_companies(name,identity) VALUES('Acme','acme')")
            db.execute("""INSERT INTO mail_queue(owner,company,sender,recipient,state,attempted)
                VALUES(1,1,'me@example.org','jobs@example.org','sent',100)""")
            db.execute("INSERT INTO gmail_receipts VALUES(1,'out','oldthread',100)")
            db.execute("INSERT INTO mail_replies VALUES(1,'in','reply',120)")
        self.enterContext(patch.object(mail_accounts, "access", return_value="offline"))
        headers = {"From":"Example <hr@example.org>", "Subject":"Interview", "Message-ID":"<abc@example.org>"}
        self.msg = dict(id="in", threadId="thread", labelIds=["INBOX"],
                        payload=dict(headers=[dict(name=k,value=v) for k,v in headers.items()]))
        self.enterContext(patch.object(reply_review, "metadata", return_value=self.msg))
        self.post = self.enterContext(patch.object(httpx, "post", return_value=httpx.Response(
            200, json=dict(id="sent", threadId="thread"))))
        self.free = True
        self.enterContext(patch.object(calendar_service, "handle", side_effect=self.calendar))
        self.form = dict(owner=1, id=1, mid="in", zone="Europe/Warsaw", minutes=30, local="2035-05-01T12:00")
        prepared = api.handle("prepare", self.form)
        self.assertIn("12:00", prepared["draft"])
        self.form.update(prepared, target=api.handle("target", self.form), body="Edited answer", confirmed=True)

    def calendar(self, action, form, port):
        if action == "status":
            return {"address": "calendar@example.org"}
        self.assertEqual(action, "check")
        return dict(calendar_service.slot(form), free=self.free)

    def test_exact_thread_and_manual_text(self):
        self.assertEqual(api.handle("send", self.form), {"receipt": "sent"})
        payload = self.post.call_args.kwargs["json"]
        self.assertEqual(payload["threadId"], "thread")
        msg = message_from_bytes(base64.urlsafe_b64decode(payload["raw"]))
        self.assertEqual(msg["To"], "hr@example.org")
        self.assertEqual(msg["References"], msg["In-Reply-To"])
        self.assertEqual(msg["In-Reply-To"], "<abc@example.org>")
        self.assertEqual(msg.get_payload().strip(), "Edited answer")
        with self.assertRaises(ValueError):
            api.handle("send", self.form)
        self.post.assert_called_once()
        self.assertNotIn("Edited answer", str(api.handle("list", {"owner":1})))

    def test_no_automatic_replay_after_timeout(self):
        self.post.side_effect = httpx.ReadTimeout("fixture")
        with self.assertRaises(httpx.ReadTimeout):
            api.handle("send", self.form)
        with self.assertRaises(ValueError):
            api.handle("send", self.form)
        self.post.assert_called_once()
        item, = api.handle("list", self.form)["items"]
        self.assertTrue(item["attempted"])
        self.assertIsNone(item["receipt"])
        with core.connect() as db:
            reference = db.execute("SELECT reference FROM interview_confirmations").fetchone()[0]
        msg = dict(id="result", labelIds=["SENT"], payload=dict(headers=[dict(name="Message-ID",value=reference)]))
        with patch.object(httpx, "get") as get:
            get.return_value = httpx.Response(200, json=dict(id="thread", messages=[]), request=httpx.Request("GET","https://example.org"))
            self.assertIsNone(api.handle("verify", self.form)["receipt"])
            get.return_value = httpx.Response(200, json=dict(id="thread", messages=[msg]), request=httpx.Request("GET","https://example.org"))
            self.assertEqual(api.handle("verify", self.form)["receipt"], "result")
            self.assertEqual(get.call_args.kwargs["params"]["format"], "metadata")
        self.assertEqual(api.handle("list", self.form)["items"][0]["receipt"], "result")

    def test_invalid_thread_receipt_is_unknown(self):
        self.post.return_value = httpx.Response(200, json=dict(id="sent",threadId="other"))
        self.assertIsNone(api.handle("send", self.form)["receipt"])
        with self.assertRaises(ValueError):
            api.handle("send", self.form)
        self.post.assert_called_once()

    def test_no_send_after_change_or_without_scope(self):
        other = filter_review.save_profile(1, {"name":"Fixture B"}, create=True)["owner"]
        for changes in (dict(confirmed=False), dict(mid="other"), dict(owner=other), dict(start="different"),
                        dict(calendar="changed"), dict(target=dict(self.form["target"], recipient="other@example.org"))):
            with self.assertRaises(ValueError):
                api.handle("send", {**self.form, **changes})
        self.free = False
        with self.assertRaises(ValueError):
            api.handle("send", self.form)
        self.free = True
        with core.connect() as db:
            db.execute("DELETE FROM gmail_metadata_access")
        with self.assertRaises(ValueError):
            api.handle("send", self.form)
        self.post.assert_not_called()

    def test_restore_suppression_and_header_injection(self):
        flag = core.DATA / backup.HOLD
        flag.touch()
        with self.assertRaises(ValueError):
            api.handle("send", self.form)
        flag.unlink()
        with core.connect() as db:
            db.execute("INSERT INTO mail_suppression VALUES('hr@example.org')")
        with self.assertRaises(ValueError):
            api.handle("send", self.form)
        self.msg["payload"]["headers"][1]["value"] = "Unsafe\nBcc: other@example.org"
        with self.assertRaises(ValueError):
            api.handle("target", self.form)
        self.post.assert_not_called()
