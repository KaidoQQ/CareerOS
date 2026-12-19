import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, mail_monitor, outreach


class MonitorTests(unittest.TestCase):
    def setUp(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(core, "DATA", data))
        self.real_check = mail_monitor.replies.check
        self.check = self.enterContext(patch.object(mail_monitor.replies, "check"))
        self.stop = threading.Event()
        filter_review.state()
        with core.connect() as db:
            outreach.install(db, 1)
            for statement in mail_monitor.SCHEMA:
                db.execute(statement)
            db.execute("INSERT INTO gmail_accounts VALUES(1,'me@example.org','sub','key')")
            db.execute("INSERT INTO gmail_metadata_access VALUES('key')")
            for i in range(1, 13):
                db.execute("""INSERT INTO mail_queue(id,owner,company,sender,recipient,state,attempted)
                    VALUES(?,1,?,'me@example.org',?,'sent',?)""",
                           (i, i, f"{i}@example.org", time.time() - 8 * 86400))
                db.execute("INSERT INTO gmail_receipts VALUES(?,?,'thread',0)", (i, str(i)))

    def call(self, operation="status", **kwargs):
        with core.connect() as db:
            return mail_monitor.handle(db, 1, dict(operation=operation, **kwargs))

    def enable(self):
        self.call("configure", minutes=60, days=7, confirmed=True)

    def test_explicit_consent_and_disconnect(self):
        mail_monitor.tick(self.stop)
        with self.assertRaises(ValueError):
            self.call("configure", minutes=60, days=7)
        self.enable()
        with core.connect() as db:
            db.execute("UPDATE gmail_accounts SET vault='new'")
            db.execute("INSERT INTO gmail_metadata_access VALUES('new')")
        mail_monitor.tick(self.stop)
        self.assertEqual(self.call()["minutes"], 0)
        self.check.assert_not_called()

    def test_bounded_rotation_and_retries(self):
        self.enable()
        self.check.side_effect = ValueError("private")
        mail_monitor.tick(self.stop)
        mail_monitor.tick(self.stop)
        self.assertEqual(self.check.call_count, 10)
        state = self.call()
        self.assertEqual(state["failed"], 10)
        self.assertNotIn("private", str(state))
        self.check.side_effect = None
        with core.connect() as db:
            db.execute("UPDATE mail_monitor SET next_run=0")
        mail_monitor.tick(self.stop)
        self.assertEqual(len({call.args for call in self.check.call_args_list}), 12)
        self.assertEqual(self.call()["failed"], 0)

    def test_filters_and_snooze(self):
        with core.connect() as db:
            db.execute("UPDATE mail_queue SET owner=2 WHERE id=1")
            db.execute("UPDATE mail_queue SET state='unknown' WHERE id=2")
            db.execute("INSERT INTO mail_suppression VALUES('3@example.org')")
            for i, kind in enumerate(("bounce", "reply", "uncertain", "auto"), 4):
                db.execute("INSERT INTO mail_replies VALUES(?,'mid',?,0)", (i, kind))
            db.execute("UPDATE mail_queue SET attempted=? WHERE id=8", (time.time(),))
        with self.assertRaises(ValueError):
            self.call("dismiss", id=1)
        self.call("dismiss", id=9)
        state = self.call("snooze", id=10)
        self.assertEqual({i["id"] for i in state["items"]}, {7, 11, 12})
        with patch.object(mail_monitor.time, "time", return_value=time.time() + 4 * 86400):
            self.assertEqual({i["id"] for i in self.call()["items"]}, {7, 10, 11, 12})

    def test_stop_after_disable(self):
        self.enable()
        self.check.side_effect = lambda *_: self.call("configure", minutes=0, days=7)
        mail_monitor.tick(self.stop)
        self.check.assert_called_once()

    def test_detected_reply_closes_reminder(self):
        self.enable()
        self.check.side_effect = self.real_check
        with core.connect() as db:
            db.execute("DELETE FROM gmail_receipts WHERE queue_id!=1")
        messages = [{"id": "1"}, {"id": "in", "payload": {"headers": [
            {"name": "From", "value": "1@example.org"}]}}]
        with patch.object(mail_monitor.mail_accounts, "access", return_value="token"), patch("httpx.get") as get:
            get.return_value.status_code = 200
            get.return_value.json.return_value = dict(id="thread", messages=messages)
            mail_monitor.tick(self.stop)
            self.assertEqual(get.call_args.kwargs["params"]["format"], "metadata")
        state = self.call()
        self.assertEqual(state["failed"], 0)
        self.assertNotIn(1, [r["id"] for r in state["items"]])
