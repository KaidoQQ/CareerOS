"""Isolated Windows beta delivery, with no network or user credentials."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from desktop import beta_delivery, inventory, release
from job_studio import update_package
from website import build


def fixture(folder):
    key = Ed25519PrivateKey.generate()
    public = base64.b64encode(key.public_key().public_bytes_raw())
    number = "1.0.0-beta.3"
    installer = folder / update_package.name(number)
    installer.write_bytes(b"synthetic test installer")
    release.sign(folder, number, base64.b64encode(key.private_bytes_raw()), public)
    folder_id = "syntheticFolder1234567890"
    record = beta_delivery.handoff(folder, folder_id, public, number)
    pin = hashlib.sha256(folder_id.encode()).hexdigest()
    return public, number, installer, record, pin


class BetaDelivery(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.public, self.number, self.installer, self.record, self.pin = fixture(self.root)

    def test_delivery_cli_argument_parsing(self):
        with patch("sys.argv", ["beta_delivery", self.number, "folder", "out", "--verify-download", "copy"]):
            with patch("sys.stderr"), self.assertRaises(SystemExit) as result:
                beta_delivery.main()
        self.assertEqual(result.exception.code, 2)

    def test_copy_from_invited_browser(self):
        import shutil
        copy = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        for name in ("update.json", "update.sig", self.installer.name):
            shutil.copyfile(self.root / name, copy / name)

        def verify(pin=self.pin):
            return beta_delivery.verify_download(copy, self.record, self.public, self.number, pin)

        self.assertEqual(verify(), update_package.digest(self.installer))
        with self.assertRaises(ValueError):
            verify("0" * 64)
        extra = copy / "site-record.json"
        extra.write_text(self.record)
        with self.assertRaises(ValueError):
            verify()
        extra.unlink()
        (copy / self.installer.name).write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            verify()
        (copy / "update.sig").unlink()
        with self.assertRaises(ValueError):
            verify()

    def test_only_verified_metadata_is_rendered(self):
        html = build.beta_access(self.record, self.public, self.pin)
        self.assertIn("https://drive.google.com/drive/folders/syntheticFolder1234567890", html)
        self.assertIn(update_package.digest(self.installer), html)
        self.assertNotIn(".exe\"", html)
        for record in ["", "not-json", "null", self.record * 40,
                       self.record.replace("synthetic", "attacker"),
                       self.record.replace("synthetic", "invalid/../"),
                       json.dumps(dict(json.loads(self.record), signature="AA=="))]:
            self.assertNotIn("drive.google.com", build.beta_access(record, self.public, self.pin))
        self.assertNotIn("drive.google.com", build.beta_access(self.record, self.public, ""))

    def test_handoff_rejects_tampering_and_wrong_version(self):
        for version in ["1.0.0-beta.2", "1.0.0"]:
            with self.assertRaises(ValueError):
                beta_delivery.handoff(self.root, "a"*24, self.public, version)
        self.installer.write_bytes(b"x" * self.installer.stat().st_size)
        with self.assertRaises(ValueError):
            beta_delivery.handoff(self.root, "a"*24, self.public, self.number)
        (self.root / "update.sig").write_bytes(b"AA==")
        with self.assertRaises(InvalidSignature):
            beta_delivery.handoff(self.root, "a"*24, self.public, self.number)

    def test_stable_manifest_never_becomes_beta(self):
        key = Ed25519PrivateKey.generate()
        raw = json.dumps(dict(version="1.0.0", file=update_package.name("1.0.0"),
                              size=12, sha256="0"*64)).encode()
        record = json.dumps(dict(folder="a"*24, manifest=base64.b64encode(raw).decode(),
                                 signature=base64.b64encode(key.sign(raw)).decode()))
        with self.assertRaisesRegex(ValueError, "Expected a beta"):
            beta_delivery.validate(record, base64.b64encode(key.public_key().public_bytes_raw()))

    def test_beta_inventory_is_exact_and_not_signpath_approval(self):
        version = self.number
        name = "example@1"
        component = {"notices": ["notice"], "review": ["signpath-eligibility"]}
        report = {"components": {"CareerOS@" + version: {"review": []}, name: component},
                  "files": {"example.dll": "original"}, "attribution": {"example.dll": name},
                  "review_keys": {name: "untrusted"}}
        with patch.object(inventory, "ROOT", self.root):
            (self.root / "desktop").mkdir()
            (self.root / "desktop/beta-distribution.json").write_text(json.dumps({
                name: dict(conditions="Keep notice", evidence="https://example.org/license",
                           fingerprint=inventory.fingerprint(report, name))}))
            inventory.verify_beta_inventory(report, version)
            with self.assertRaises(ValueError):
                inventory.audit(report, strict=True)
            with self.assertRaises(ValueError):
                inventory.verify_beta_inventory(report, "1.0.0")
            report["files"]["example.dll"] = "changed"
            with self.assertRaises(ValueError):
                inventory.verify_beta_inventory(report, version)
