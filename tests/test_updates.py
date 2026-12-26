import base64
from contextlib import closing
from io import BytesIO
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from filelock import FileLock, Timeout

from desktop import release
from tests import desktop_transfer
from job_studio import backup, desktop_workspace, update_package as package, upgrade


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = self.root / "workspace"
        self.enterContext(patch.dict(os.environ, CAREEROS_BACKUP_KEY_FILE=str(self.root / "secret")))

    def test_signed_download_is_atomic(self):
        key = Ed25519PrivateKey.generate()
        public = base64.b64encode(key.public_key().public_bytes_raw())
        folder = self.root / "dist"
        folder.mkdir()
        target = self.root / "ready"
        payload = b"synthetic release"
        (folder / package.name("1.2.3")).write_bytes(payload)
        release.sign(folder, "1.2.3", base64.b64encode(key.private_bytes_raw()), public)
        raw, sig = [(folder / f).read_bytes() for f in ("update.json", "update.sig")]
        for invalid in [payload[:-1], payload + b"!", b"x"*len(payload)]:
            with self.assertRaises(ValueError):
                package.stage(BytesIO(invalid), target, raw, sig, public, "1.2.2")
            self.assertFalse(list(target.iterdir()))
        with self.assertRaises(InvalidSignature):
            package.verify(raw + b" ", sig, public, "1.2.2")
        with self.assertRaises(ValueError):
            package.verify(raw, sig, public, "1.2.3")
        with patch.object(package.shutil, "disk_usage") as disk, self.assertRaises(OSError):
            disk.return_value.free = 1
            package.stage(BytesIO(payload), target, raw, sig, public, "1.2.2")
        ready = package.stage(BytesIO(payload), target, raw, sig, public, "1.2.2")
        self.assertEqual(ready.read_bytes(), payload)

    def test_portable_restore(self):
        source = self.root / "source"
        desktop_transfer.create(source)
        desktop_transfer.restore(source)
        key = self.root / "wrong"
        key.write_text("00" * 32, "ascii")
        key.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "Wrong backup key"):
            upgrade.recover_portable(self.data, source / "encrypted", key)
        self.assertFalse(self.data.exists())
        with self.assertRaisesRegex(ValueError, "encrypted snapshot"):
            upgrade.recover_portable(self.data, source, key)
        desktop_workspace.provision(self.data)
        with self.assertRaises(FileExistsError):
            upgrade.recover_portable(self.data, source / "encrypted", key)

    def test_signed_rollback_requires_exact_checkpoint_and_intact_package(self):
        desktop_workspace.provision(self.data)
        upgrade.prepare(self.data, "0.1.0", "0.2.0")
        key = Ed25519PrivateKey.generate()
        public = base64.b64encode(key.public_key().public_bytes_raw())
        def sign(number):
            folder = self.root / number
            folder.mkdir()
            installer = folder / package.name(number)
            installer.write_bytes(b"synthetic release")
            release.sign(folder, number, base64.b64encode(key.private_bytes_raw()), public)
            return installer
        def rollback(current="0.2.0"):
            return upgrade.rollback(self.data, signed_package=(installer.parent, public, current))
        installer = sign("0.0.9")
        with self.assertRaises(ValueError):
            rollback()
        installer = sign("0.1.0")
        with self.assertRaises(ValueError):
            rollback("0.3.0")
        installer.write_bytes(b"modified release!")
        with self.assertRaises(ValueError):
            rollback()
        self.assertFalse(list(self.root.glob("previous-*")))
        installer.write_bytes(b"synthetic release")
        self.assertTrue((rollback() / backup.DB).is_file())
        self.assertTrue((self.data / backup.HOLD).exists())

    def test_switch_on_failure_preserves_both_databases(self):
        desktop_workspace.provision(self.data)
        upgrade.prepare(self.data, "0.1.0", "0.2.0")
        with closing(sqlite3.connect(self.data / backup.DB)) as db:
            db.execute("CREATE TABLE new_data(value)")
            db.commit()
        original = Path.rename
        def fail_switch(path, target):
            if path.name == "restored":
                raise OSError("simulated failure")
            return original(path, target)
        with patch.object(Path, "rename", fail_switch), self.assertRaises(OSError):
            upgrade.rollback(self.data)
        self.assertIn("new_data", backup.inspect(self.data / backup.DB)["rows"])
        old = upgrade.rollback(self.data)
        self.assertNotIn("new_data", backup.inspect(self.data / backup.DB)["rows"])
        self.assertIn("new_data", backup.inspect(old / backup.DB)["rows"])
        self.assertTrue((self.data / backup.HOLD).exists())

    def test_busy_or_incompatible_upgrade(self):
        desktop_workspace.provision(self.data)
        with FileLock(self.data / "server.lock"), self.assertRaises(Timeout):
            upgrade.prepare(self.data, "0.1.0", "0.2.0")
        with self.assertRaises(ValueError):
            upgrade.prepare(self.data, "0.2.0", "0.1.0")
        with closing(sqlite3.connect(self.data / backup.DB)) as db:
            db.execute("INSERT INTO mail_queue(owner,company,state) VALUES(1,1,'sending')")
            db.commit()
        with self.assertRaisesRegex(ValueError, "sends"):
            upgrade.prepare(self.data, "0.1.0", "0.2.0")
        self.assertFalse((self.data / "upgrade.json").exists())
