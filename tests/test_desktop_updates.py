"""Use synthetic releases and an offline HTTP transport only."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from job_studio import desktop_updates as updates, update_package


class DesktopUpdates(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "downloads"
        self.payload = b"fixture" * 15000
        self.name = update_package.name("1.2.0")
        key = Ed25519PrivateKey.generate()
        self.public = base64.b64encode(key.public_key().public_bytes_raw())
        raw = json.dumps(dict(version="1.2.0", file=self.name, size=len(self.payload),
                              sha256=hashlib.sha256(self.payload).hexdigest())).encode()
        self.files = {"update.json": raw, "update.sig": base64.b64encode(key.sign(raw)),
                      self.name: self.payload}
        self.calls = []
        self.redirect = None
        self.client = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.respond)))
        self.publisher = self.enterContext(patch.object(updates, "check_publisher"))

    def respond(self, request):
        self.calls.append(str(request.url))
        if self.redirect:
            return httpx.Response(302, headers={"Location": self.redirect})
        if str(request.url) == updates.BETA_FEED:
            return httpx.Response(200, json={
                "manifest": base64.b64encode(self.files["update.json"]).decode(),
                "signature": self.files["update.sig"].decode()})
        return httpx.Response(200, content=self.files[request.url.path.split("/")[-1]])

    def download(self, pin="a"*64):
        return updates.fetch(self.client, self.public, "1.1.0", self.root, pin)

    def beta_fixture(self):
        from desktop import release
        folder = self.root.parent / "release"
        folder.mkdir()
        number = "1.2.0-beta.10"
        key = Ed25519PrivateKey.generate()
        self.public = base64.b64encode(key.public_key().public_bytes_raw())
        self.name = update_package.name(number)
        (folder / self.name).write_bytes(self.payload)
        release.sign(folder, number, base64.b64encode(key.private_bytes_raw()), self.public)
        self.files = {p.name: p.read_bytes() for p in folder.iterdir()}

    def test_beta_signed_without_windows_publisher(self):
        self.beta_fixture()
        from io import BytesIO
        current = "1.2.0-beta.9"
        info, raw, sig = updates.discover(self.client, self.public, current)
        self.assertEqual(self.calls, [updates.BETA_FEED])
        with self.assertRaisesRegex(ValueError, "invited"):
            updates.fetch(self.client, self.public, current, self.root)
        folder = updates.stage_verified(BytesIO(self.payload), self.root, raw, sig, self.public, current, None)
        self.assertEqual((folder / self.name).read_bytes(), self.payload)
        self.assertFalse(any(url.endswith(".exe") for url in self.calls))
        self.publisher.assert_not_called()
        for current in ("1.2.0-beta.10", "1.2.0-beta.11", "1.3.0-beta.1"):
            self.assertFalse(updates.fetch(self.client, self.public, current)["available"])

    def test_beta_requires_authentic_metadata_and_payload(self):
        self.beta_fixture()
        from io import BytesIO
        with self.assertRaises(ValueError):
            updates.stage_verified(BytesIO(b"x" * len(self.payload)), self.root, self.files["update.json"],
                                   self.files["update.sig"], self.public, "1.2.0-beta.9", None)
        self.assertEqual(list(self.root.iterdir()), [])
        self.files["update.json"] += b" "
        with self.assertRaises(InvalidSignature):
            updates.fetch(self.client, self.public, "1.2.0-beta.9", self.root)

    def test_channels_cannot_cross_even_with_valid_signatures(self):
        with self.assertRaisesRegex(ValueError, "channel"):
            updates.fetch(self.client, self.public, "1.1.0-beta.2", self.root)
        self.beta_fixture()
        with self.assertRaisesRegex(ValueError, "channel"):
            self.download()
        self.assertFalse(any(url.endswith(".exe") for url in self.calls))

    def test_windows_version_and_beta_configuration(self):
        from desktop.release import configure_beta
        from desktop.runtime_version import resource
        config = self.root.parent / "config.json"
        config.write_text('{"version":"1.2.0"}')
        for bad in ["1.2.0-beta.0", "1.2.0-beta.01", "1.2.0-beta.65536",
                    "1.2.0-beta.1/..", "1.2.1-beta.1", "1.2.0", "1.2.0-beta.1+build"]:
            with self.assertRaises(ValueError):
                configure_beta(config, bad)
        configure_beta(config, "1.2.0-beta.11")
        self.assertEqual(json.loads(config.read_text())["version"], "1.2.0-beta.11")
        self.assertIn("filevers=(1, 2, 0, 11)", resource("1.2.0-beta.11"))
        self.assertLess(update_package.version("1.2.0-beta.11"), update_package.version("1.2.0"))

    def test_check_does_not_download(self):
        for current, expected in (("1.1.0", True), ("1.2.0", False), ("2.0.0", False)):
            self.assertEqual(updates.fetch(self.client, self.public, current)["available"], expected)
        self.assertEqual(len(self.calls), 6)
        self.publisher.assert_not_called()

    def test_publish_only_verified_directory(self):
        result = self.download()
        self.assertEqual(self.calls[-1], updates.RELEASES + "/download/careeros-v1.2.0/" + self.name)
        folder = Path(result["folder"])
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, self.files)
        self.publisher.assert_called_once()
        with self.assertRaises(FileExistsError):
            self.download()

    def test_rejects_bad_metadata_before_installer(self):
        self.files["update.json"] += b" "
        with self.assertRaises(InvalidSignature):
            self.download()
        self.files["update.json"] = b"x"*4097
        with self.assertRaises(ValueError):
            self.download()
        self.assertFalse(self.root.exists())
        self.assertFalse(any(url.endswith(".exe") for url in self.calls))

    def test_rejects_bad_redirects(self):
        for url in ("http://github.com/x", "https://github.com.invalid/x",
                    "https://u@github.com/x", "https://github.com:8000/x"):
            self.redirect = url
            with self.assertRaisesRegex(ValueError, "origin"):
                self.download()
        self.assertEqual(len(self.calls), 4)
        self.redirect = "https://github.com/loop"
        with self.assertRaisesRegex(ValueError, "redirects"):
            self.download()

    def test_corruption_and_truncation_leave_no_executable(self):
        for bad in (self.payload[:-1], self.payload + b"x", b"x"*len(self.payload)):
            self.files[self.name] = bad
            with self.assertRaises(ValueError):
                self.download()
            self.assertFalse(list(self.root.iterdir()))
        self.publisher.assert_not_called()

    def test_missing_or_untrusted_publisher(self):
        with self.assertRaisesRegex(ValueError, "publisher"):
            self.download("")
        self.assertEqual(len(self.calls), 2)
        self.publisher.side_effect = ValueError("untrusted")
        with self.assertRaisesRegex(ValueError, "untrusted"):
            self.download()
        self.assertFalse(list(self.root.iterdir()))
