import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from job_studio import core, outreach


class OutreachMigrationTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))

    def test_warm_open_no_ddl_still_validates_owner(self):
        with core.connect() as db:
            outreach.install(db, 1)
        with core.connect() as db:
            calls = []
            db.set_trace_callback(calls.append)
            outreach.install(db, 1)
            self.assertLessEqual(len(calls), 5)
            self.assertFalse(any(c.upper().startswith(("CREATE", "BEGIN", "ALTER")) for c in calls))
            for invalid in [True, 99]:
                with self.assertRaises(ValueError):
                    outreach.install(db, invalid)

    def test_restored_or_partial_database(self):
        with core.connect() as db:
            outreach.install(db, 1)
            db.execute("DROP INDEX mail_owner_page")
        with core.connect() as db:
            outreach.install(db, 1)
            self.assertTrue(db.execute("SELECT 1 FROM sqlite_master WHERE name='mail_owner_page'").fetchone())
        with closing(sqlite3.connect(":memory:")) as db:
            outreach.install(db, 1)
            self.assertEqual(db.execute("SELECT count(*) FROM outreach_companies").fetchone()[0], 0)

    def test_failed_upgrade_rolls_back_and_can_retry(self):
        with core.connect() as db:
            with patch.object(outreach, "SCHEMA", (*outreach.SCHEMA, "INVALID SQL")):
                with self.assertRaises(sqlite3.Error):
                    outreach.install(db, 1)
            self.assertFalse(db.in_transaction)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='mail_queue'").fetchone())
            outreach.install(db, 1)

    def test_gmail_objects_on_fresh_and_pre_review_databases(self):
        for version in (0, outreach.SCHEMA_VERSION):
            with self.subTest(version=version), closing(sqlite3.connect(":memory:")) as db:
                outreach.install(db, 1)
                db.execute("INSERT INTO mail_replies VALUES(7,'existing','reply',10)")
                # Reproduce a database created before the Gmail review objects,
                # including installations that already ran the D6 migration.
                db.execute("DROP INDEX gmail_reply_message")
                db.execute("DROP TABLE gmail_review_details")
                db.execute(f"PRAGMA user_version={version}")
                db.commit()
                outreach.install(db, 1)
                self.assertEqual(["message_id", "queue_id"], [
                    row[2] for row in db.execute("PRAGMA index_info(gmail_reply_message)")])
                db.execute("INSERT INTO gmail_review_details VALUES(7,'existing','hr@example.org',11)")
                db.commit()
                outreach.install(db, 1)
                self.assertEqual(db.execute("""SELECT kind,address FROM mail_replies
                    JOIN gmail_review_details USING(queue_id,message_id)""").fetchall(),
                    [("reply", "hr@example.org")])

    def test_future_version_never_downgraded(self):
        with core.connect() as db:
            outreach.install(db, 1)
            future = outreach.SCHEMA_VERSION + 1
            db.execute(f"PRAGMA user_version={future}")
            with self.assertRaisesRegex(ValueError, "newer"):
                outreach.install(db, 1)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], future)

    def test_concurrent_first_open(self):
        with core.connect():
            pass
        barrier = threading.Barrier(4, timeout=15)

        def open_database(_):
            with core.connect() as db:
                barrier.wait()
                outreach.install(db, 1)
                return db.execute("SELECT count(*) FROM review_profiles").fetchone()[0]

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(open_database, range(4))), [1]*4)
