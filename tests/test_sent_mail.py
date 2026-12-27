"""Verify exact receipts against a fake mailbox, never an actual provider."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import attempts, core, mail_accounts, outreach, reply_review, sent_mail


class SentMailTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(core, "DATA", root))
        for key in ("first", "second"):
            core.put(dict(title="Engineer", company="Fixture", location="", description="",
                          url="https://example.org/" + key, source="Fixture"))
        with core.connect() as db:
            outreach.install(db, 1)
            db.execute("INSERT INTO gmail_accounts VALUES(1,'me@example.org','sub','vault')")
            db.execute("INSERT INTO gmail_metadata_access VALUES('vault')")
            db.execute("UPDATE jobs SET draft='Saved letter'")
            self.job, self.other = [row[0] for row in db.execute("SELECT id FROM jobs")]
        self.body = dict(owner=1, job_id=self.job, message_id="abc123456789",
                         recipient="jobs@example.org", confirmed=True)
        self.enterContext(patch.object(mail_accounts, "access", return_value="offline"))
        self.enterContext(patch("httpx.Client"))
        self.fetch = self.enterContext(patch.object(reply_review, "fetch", return_value=dict(
            id=self.body["message_id"], labelIds=["SENT"], threadId="thread", internalDate="1700000000000", payload=dict(headers=[
                dict(name="From", value="Self <me@example.org>"),
                dict(name="To", value="Hiring <jobs@example.org>")]))))

    def test_exact_link_survives_restart_and_blocks_repeat(self):
        self.assertTrue(sent_mail.link(self.body)["linked"])
        self.assertEqual(self.fetch.call_args.kwargs["metadataHeaders"], ("From", "To", "Subject"))
        attempts.recover_interrupted_submissions()
        self.assertFalse(sent_mail.link(self.body)["linked"])
        with self.assertRaises(ValueError):
            sent_mail.link(dict(self.body, job_id=self.other))
        with self.assertRaises(ValueError):
            attempts.create_attempt(self.job)
        with core.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM application_events").fetchone()[0], 1)
            self.assertEqual(tuple(db.execute("SELECT state,attempted FROM mail_queue").fetchone()),
                             ("sent", 1700000000))
            self.assertEqual(db.execute("SELECT thread_id FROM gmail_receipts").fetchone()[0], "thread")
            self.assertEqual(db.execute("SELECT status FROM jobs WHERE id=?", (self.other,)).fetchone()[0], "new")
            self.assertEqual(tuple(db.execute("SELECT status,draft FROM jobs WHERE id=?", (self.job,)).fetchone()),
                             ("applied", "Saved letter"))

    def test_explicit_consent_and_scope_required(self):
        for bad in (dict(confirmed=False), dict(owner=2), dict(owner=True), dict(message_id="../me")):
            with self.assertRaises(ValueError):
                sent_mail.link(dict(self.body, **bad))
        with core.connect() as db:
            db.execute("DELETE FROM gmail_metadata_access")
        with self.assertRaises(ValueError):
            sent_mail.link(self.body)
        self.fetch.assert_not_called()

    def test_wrong_recipient_sender_or_label(self):
        with self.assertRaises(ValueError):
            sent_mail.link(dict(self.body, recipient="another@example.org"))
        for labels in (["INBOX"], ["SENT", "TRASH"], ["DRAFT"]):
            self.fetch.return_value["labelIds"] = labels
            with self.assertRaises(ValueError):
                sent_mail.link(self.body)
        self.fetch.return_value["labelIds"] = ["SENT"]
        self.fetch.return_value["payload"]["headers"][0]["value"] = "stranger@example.org"
        with self.assertRaises(ValueError):
            sent_mail.link(self.body)

    def test_do_not_overwrite_uncertainty(self):
        job = attempts.create_attempt(self.job)
        attempts.record(self.job, "submitting", "fixture")
        state = attempts.interrupt_attempt(self.job, job["attempt_id"], "cancel", cancelled=True)
        self.assertEqual(state, "uncertain")
        with self.assertRaises(ValueError):
            sent_mail.link(self.body)
        with core.connect() as db:
            self.assertEqual(attempts.current_for_job(db, self.job)["state"], "uncertain")

    def test_sent_sync_cursor_and_consent(self):
        import threading
        import time
        from job_studio import gmail_sync, mail_monitor
        config = dict(operation="configure", minutes=15, days=7, confirmed=True, sync_sent=True)
        with core.connect() as db:
            self.assertTrue(mail_monitor.handle(db, 1, config)["sync_sent"])
        msg = self.fetch.return_value
        msg.update(threadId=msg["id"], internalDate=str(int(time.time()*1000)+1000))
        msg["payload"]["headers"].append(dict(name="Subject", value="[CareerOS] Studio | Developer"))
        stop = threading.Event()
        with patch.object(gmail_sync, "_changes", return_value=("42", [msg["id"]])) as changes, \
                patch.object(gmail_sync.applicant_profile, "applicant", return_value=dict(first_name="",last_name="")):
            gmail_sync.run(stop, "wrong")
            changes.assert_not_called()
            gmail_sync.run(stop, "vault")
            gmail_sync.run(stop, "vault")
            self.assertEqual(changes.call_args.args[1], "42")
            with core.connect() as db:
                self.assertEqual(mail_monitor.handle(db, 1, {})["sync"]["imported"], 1)
            with core.connect() as db:
                mail_monitor.handle(db, 1, dict(config, sync_sent=False))
            gmail_sync.run(stop, "vault")
            self.assertEqual(changes.call_count, 2)

    def test_history_pages(self):
        from job_studio import gmail_sync
        with patch.object(gmail_sync, "_read", side_effect=[
                dict(nextPageToken="next", history=[dict(messagesAdded=[dict(message=dict(id="a"))])]),
                dict(historyId="43")]) as read:
            self.assertEqual(gmail_sync._changes(None, "42", 0), ("43", {"a"}))
            self.assertEqual(read.call_args.kwargs["pageToken"], "next")
