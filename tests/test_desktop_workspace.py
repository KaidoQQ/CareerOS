import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from filelock import FileLock, Timeout

from job_studio import backup, core, desktop_workspace as ws


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        env = patch.dict(os.environ, CAREEROS_BACKUP_KEY_FILE=str(base / "key"))
        env.start()
        self.addCleanup(env.stop)
        self.data = base / "desktop" / "workspace"
        self.source = base / "old"
        ws.provision(self.source)
        with patch.object(core, "DATA", self.source):
            core.put(dict(title="Engineer", company="Fixture", location="Remote",
                          url="https://example.org/job", source="Fixture", description="Offline"))
        (self.source / "applicant.json").write_text(json.dumps({
            "cv_path": str(base / "missing.pdf"), "token": "discard"}))

    def test_import_and_rollback(self):
        original = (self.source / backup.DB).read_bytes()
        self.assertEqual(ws.provision(self.data, self.source), 1)
        self.assertTrue((self.data / backup.HOLD).exists())
        self.assertNotIn("discard", (self.data / "applicant.json").read_text())
        self.assertTrue(list(self.data.rglob(backup.PAYLOAD)))
        with self.assertRaises(FileExistsError):
            ws.provision(self.data, self.source)
        previous = ws.retire(self.data)
        ws.provision(self.data)
        with self.assertRaises(FileExistsError):
            ws.reinstate(self.data, previous)
        ws.retire(self.data)
        ws.reinstate(self.data, previous)
        with closing(sqlite3.connect(self.data / backup.DB)) as db:
            self.assertEqual(db.execute("SELECT title FROM jobs").fetchone()[0], "Engineer")
        self.assertEqual(original, (self.source / backup.DB).read_bytes())

    def test_failure_is_atomic(self):
        with FileLock(self.source / "server.lock"), self.assertRaises(Timeout):
            ws.provision(self.data, self.source)
        with patch.object(ws.shutil, "disk_usage") as disk, self.assertRaises(OSError):
            disk.return_value.free = 1
            ws.provision(self.data, self.source)
        with patch.object(ws, "_prepare", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            ws.provision(self.data, self.source)
        self.assertFalse(self.data.exists())
        self.assertFalse(list(self.data.parent.glob(".import-*")))
        with closing(sqlite3.connect(self.source / backup.DB)) as db:
            db.execute("PRAGMA user_version=999999")
        with self.assertRaisesRegex(ValueError, "newer"):
            ws.provision(self.data, self.source)
        (self.source / "accounts.sqlite3").touch()
        with self.assertRaisesRegex(ValueError, "isolated"):
            ws.provision(self.data, self.source)

    def test_interrupted_mail_and_schedule_are_not_replayed(self):
        from job_studio import schedule
        with closing(sqlite3.connect(self.source / backup.DB)) as db:
            db.execute(schedule.TABLE)
            db.execute("INSERT INTO collection_schedule(owner,at,zone,days,due) VALUES(1,'12:00','UTC','1',1)")
            db.execute("INSERT INTO gmail_accounts VALUES(1,'fixture@example.org','subject','old-vault')")
            db.executemany("INSERT INTO mail_queue(owner,company,state) VALUES(1,?,?)",
                           [(1,"sent"), (2,"queued"), (3,"sending")])
            db.commit()
        ws.provision(self.data, self.source)
        with closing(sqlite3.connect(self.data / backup.DB)) as db:
            self.assertIsNone(db.execute("SELECT due FROM collection_schedule").fetchone()[0])
            self.assertFalse(db.execute("SELECT * FROM gmail_accounts").fetchall())
            self.assertEqual(db.execute("SELECT state FROM mail_queue ORDER BY id").fetchall(),
                             [("sent",), ("review",), ("unknown",)])

    def test_abrupt_exit_before_commit(self):
        import subprocess
        import sys
        child = subprocess.run([sys.executable, "-c", """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("UPDATE jobs SET title='Incomplete collection'")
os._exit(42)
""", str(self.source / backup.DB)])
        self.assertEqual(child.returncode, 42)
        ws.provision(self.data, self.source)
        with closing(sqlite3.connect(self.data / backup.DB)) as db:
            self.assertEqual(db.execute("SELECT title FROM jobs").fetchone()[0], "Engineer")

    def test_desktop_oauth_uses_separate_vault(self):
        from job_studio import mail_accounts
        with patch.dict(os.environ, JOB_STUDIO_DESKTOP="1", GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET=""), \
                patch("keyring.get_password", side_effect=["fixture-id","fixture-secret"]) as vault:
            self.assertEqual(mail_accounts.client()["client_id"], "fixture-id")
            self.assertEqual([call.args[0] for call in vault.call_args_list], ["CareerOS.Desktop"]*2)
