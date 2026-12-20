import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import attempts, backup, core, read_api, resume


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", CAREEROS_BACKUP_KEY_FILE=str(self.root / "backup.key")))
        self.data = self.root / "source"
        self.enterContext(patch.object(core, "DATA", self.data))
        self.url = "https://example.org/job"
        core.put(dict(title="Fixture", company="Example", url=self.url,
                      source="Fixture", description="Example", location=""))
        with core.connect() as db:
            db.execute("UPDATE jobs SET draft='Prepared'")
            self.key = core.job_at_url(db, self.url)["id"]

    def test_restore_and_reconcile(self):
        core.save_settings({"profile": "Fixture"})
        resume.save(1, "", "First", 0)
        resume.save(1, "", "Second", 1)
        attempts.create_attempt(self.key)
        attempts.record(self.key, "submitted", "confirmed")
        (self.data / "endpoint.json").write_text("PRIVATE")
        folder = backup.snapshot(self.data)
        self.assertFalse((folder / "endpoint.json").exists())
        self.assertFalse(backup.status(self.data)["overdue"])
        self.assertIsNone(backup.snapshot(self.data, "daily"))
        target = self.root / "restored"
        backup.restore(folder, target)
        with self.assertRaises(FileExistsError):
            backup.restore(folder, target)
        with patch.object(core, "DATA", target):
            attempts.recover_interrupted_submissions()
            self.assertEqual(resume.read(1)["revision"], 2)
            self.assertEqual(core.settings()["profile"], "Fixture")
            with core.connect() as db:
                self.assertEqual(core.job_at_url(db, self.url)["id"], self.key)
            with self.assertRaisesRegex(ValueError, "восстановления"):
                attempts.create_attempt(self.key)
            (target / backup.HOLD).unlink()
            with self.assertRaisesRegex(ValueError, "No repeat"):
                attempts.create_attempt(self.key)

    def test_integrity_and_low_space(self):
        with patch("shutil.disk_usage") as usage:
            usage.return_value.free = 1
            with self.assertRaises(OSError):
                backup.snapshot(self.data)
        folder = backup.snapshot(self.data)
        (folder / backup.DB).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "checksum"):
            backup.restore(folder, self.root / "bad")
        self.assertFalse((self.root / "bad").exists())

    def test_key_loss_corruption_and_legacy_import(self):
        from job_studio.sealed_backup import unpack
        folder = backup.snapshot(self.data)
        payload = folder / "snapshot.enc"
        self.assertEqual(list(folder.iterdir()), [payload])
        self.assertNotIn(b"SQLite format", payload.read_bytes())
        with unpack(folder, b"desktop", self.root) as legacy:
            backup.restore(legacy, self.root / "legacy")
            converted = backup.convert(legacy)
            self.assertTrue((legacy / "manifest.json").exists())
            portable = self.root / "portable.key"
            backup.export_key(portable)
            with self.assertRaises(FileExistsError):
                backup.export_key(portable)
            with patch.dict("os.environ", CAREEROS_BACKUP_KEY_FILE=str(portable)):
                backup.restore(converted, self.root / "portable")
        dest = self.root / "failed"
        with patch.dict("os.environ", CAREEROS_BACKUP_KEY_FILE=str(self.root / "other.key")):
            with self.assertRaises(FileNotFoundError):
                backup.restore(folder, dest)
            backup.snapshot(self.data)
            with self.assertRaisesRegex(ValueError, "Wrong backup key"):
                backup.restore(folder, dest)
        payload.write_bytes(payload.read_bytes()[:-10])
        with self.assertRaises(ValueError):
            backup.restore(folder, dest)
        self.assertFalse(dest.exists())

    def test_interrupted_seal_never_publishes_plaintext(self):
        with patch("job_studio.sealed_backup.os.fsync", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                backup.snapshot(self.data)
        self.assertIsNone(backup.status(self.data)["latest"])
        self.assertFalse(list((self.data / "backups").glob("*/manifest.json")))

    def test_http_subscriber_capacity(self):
        from benchmarks.event_wait import measure
        for size in (1, 8, 32):
            with self.subTest(clients=size):
                measure(size)

    def test_pre_migration_snapshot(self):
        with core.connect() as db:
            db.execute("DROP INDEX jobs_profile_date")
        with core.connect() as db:
            self.assertTrue(db.execute("SELECT 1 FROM sqlite_master WHERE name='jobs_profile_date'").fetchone())
        manifest = backup.verify(Path(backup.status(self.data)["latest"]))
        self.assertEqual(manifest["reason"], "migration")
        self.assertEqual(manifest["database"]["rows"]["jobs"], 1)

    def test_event_cleanup_preserves_outcome_and_recovery(self):
        attempts.create_attempt(self.key)
        with core.connect() as db:
            db.executemany("INSERT INTO application_events(job_id,created) VALUES(?,0)",
                           [(self.key,)] * (attempts.EVENT_WINDOW + 9))
        attempts.record(self.key, "submitted", "confirmed")
        self.assertEqual(attempts.prune_events(), 10)
        self.assertTrue(read_api.events()["gap"])
        self.assertEqual(read_api.events()["recovery"]["latest_state"], "submitted")
        with self.assertRaisesRegex(ValueError, "No repeat"):
            attempts.create_attempt(self.key)

    def test_notification_between_read_and_wait(self):
        attempts.create_attempt(self.key)
        original = read_api._event_page

        def race(*args):
            page = original(*args)
            if not page["events"]:
                attempts.record(self.key, "filling", "change")
            return page

        with patch.object(read_api, "_event_page", race), patch.object(
            attempts.EVENTS_COMMITTED, "wait", side_effect=AssertionError("missed wake-up")
        ):
            self.assertEqual(read_api.events(wait_seconds=2)["events"][0]["message"], "change")
