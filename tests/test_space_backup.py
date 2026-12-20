import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from filelock import FileLock, Timeout
from job_studio import accounts, space_backup


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data, self.archive = base / "accounts", base / "backup"
        accounts.Accounts(self.data).check()
        space = self.data / "spaces" / "example"
        space.mkdir(parents=True)
        self.file = space / "applicant.json"
        self.file.write_text('{"city":"Example"}')
        with closing(sqlite3.connect(space / "jobs.sqlite3")) as db, db:
            db.execute("CREATE TABLE sample(job TEXT)")
            db.execute("INSERT INTO sample VALUES ('example')")

    def test_roundtrip_to_empty_volume_only(self):
        name = space_backup.create(self.data, self.archive)
        with self.assertRaises(FileExistsError):
            space_backup.restore(self.data, self.archive, name)
        target = self.data.parent / "restored"
        space_backup.restore(target, self.archive, name)
        self.assertEqual((target / self.file.relative_to(self.data)).read_bytes(), self.file.read_bytes())
        with closing(sqlite3.connect(target / "spaces/example/jobs.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT job FROM sample").fetchone()[0], "example")

    def test_refuse_running_and_corrupt_snapshot(self):
        with FileLock(self.data / "accounts.lock"), self.assertRaises(Timeout):
            space_backup.create(self.data, self.archive)
        name = space_backup.create(self.data, self.archive)
        folder = space_backup.verify(self.archive, name)
        (folder / self.file.relative_to(self.data)).write_text("changed")
        target = self.data.parent / "restored"
        with self.assertRaises(ValueError):
            space_backup.restore(target, self.archive, name)
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            space_backup.verify(self.archive, "../accounts")
