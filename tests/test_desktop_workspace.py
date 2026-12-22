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

    def test_erase_requires_confirmation_and_exclusive_access(self):
        with patch.dict(os.environ, JOB_STUDIO_DESKTOP="1", LOCALAPPDATA=str(self.source.parent)), \
                patch("keyring.get_password", return_value=None):
            data = ws.location()
            ws.provision(data)
            sibling = data.parent / "other"
            sibling.mkdir()
            self.assertFalse(ws.erase_local(lambda path: False))
            self.assertTrue(data.is_dir())
            with FileLock(data / "server.lock"), self.assertRaises(Timeout):
                ws.erase_local(lambda path: True)
            previous = ws.retire(data)
            ws.provision(data)
            self.assertTrue(ws.erase_local(lambda path: path == data.parent))
            self.assertFalse(previous.exists() or data.exists())
            self.assertTrue(sibling.exists())
            self.assertTrue(self.source.exists())

    def test_erase_rejects_unmanaged_data(self):
        with patch.dict(os.environ, JOB_STUDIO_DESKTOP="1", LOCALAPPDATA=str(self.source.parent)):
            data = ws.location()
            data.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "Unrecognized"):
                ws.erase_local(lambda path: True)
            self.assertTrue(data.exists())

    def test_diagnostics_and_file_picker(self):
        from job_studio import desktop_tools
        with patch.object(desktop_tools.credentials, "get_key", return_value="secret-fixture"):
            self.assertNotIn("secret-fixture", json.dumps(desktop_tools.checks()))
        pdf = self.source / "fixture.pdf"
        with patch("tkinter.Tk"), patch("tkinter.filedialog.askopenfilename", return_value=str(pdf)) as dialog:
            pdf.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                desktop_tools.pick_pdf()
            pdf.write_bytes(b"%PDF-1.7")
            self.assertEqual(desktop_tools.pick_pdf(), str(pdf))
            dialog.return_value = ""
            self.assertEqual(desktop_tools.pick_pdf(), "")
