import io
from cryptography.exceptions import InvalidSignature
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from tests.test_beta_delivery import fixture
from private_download import invites, publish
from website import invite


class PrivateDownload(unittest.TestCase):
    def test_delivery_uses_original_private_draft(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/release.yml").read_text("utf8")
        job = workflow.split("\n  private-download:", 1)[1]
        self.assertIn("environment: beta-delivery", job)
        self.assertIn("contents: write", job)
        self.assertIn("DRAFT: ${{ needs.beta-package.outputs.draft }}", job)
        self.assertIn('select(.isDraft and .isPrerelease) | .databaseId', job)
        self.assertLess(job.index('= "$DRAFT"'), job.index("gh release download"))

    def test_operator(self):
        ident, code, sql = invites.issue("Demo@example.org", 7)
        self.assertNotIn("example", sql)
        self.assertNotIn(code.replace("-", ""), sql)
        self.assertIn(ident, invites.revoke(ident))
        with self.assertRaises(ValueError):
            invites.revoke("'; DELETE FROM invites")
        with self.assertRaises(ValueError):
            invites.issue("demo@example.org", 31)

    def test_publish_pointer_last(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("sys.modules", {
                "googleapiclient": Mock(), "googleapiclient.http": Mock()}):
            root = Path(tmp)
            key, version, path, _, _ = fixture(root)
            drive = Mock()
            drive.permissions().list().execute.return_value = {"permissions":[{"role":"owner"}]}
            files = drive.files()
            files.list().execute.return_value = {"files":[]}
            upload = {"id":"private", "size":path.stat().st_size, "sha256Checksum":"invalid"}
            files.create.return_value.execute.return_value = upload
            with self.assertRaisesRegex(ValueError, "integrity"):
                publish.publish(root, version, key, drive, "folder")
            self.assertEqual(files.create.call_count, 1)
            upload["sha256Checksum"] = publish.package.digest(path)
            publish.publish(root, version, key, drive, "folder")
            self.assertEqual(files.create.call_count, 3)
            self.assertEqual(files.create.call_args.kwargs["body"]["name"], "release.json")

    def test_signed_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            key, version, path, record, _ = fixture(root)
            with patch("urllib.request.build_opener") as opener:
                origin = "https://beta.example.workers.dev"
                for bad in [origin+"/path", "http://example.org", origin+"@example.org"]:
                    with self.assertRaises(ValueError):
                        invite.prepare(bad, key, {})
                opener.return_value.open.return_value = io.BytesIO(record.encode())
                feed = {}
                self.assertIn(version, invite.prepare(origin, key, feed))
                request = opener.return_value.open.call_args.args[0]
                self.assertEqual(request.full_url, origin + "/release")
                self.assertEqual(request.get_header("User-agent"), "CareerOS-Site/1.0")
                self.assertEqual(set(feed), {"manifest", "signature"})
                with self.assertRaises(InvalidSignature):
                    publish.verify(dict(feed, signature="AA=="), key)
            drive = Mock()
            drive.permissions().list().execute.return_value = {"permissions":[{"role":"reader"}]}
            with self.assertRaisesRegex(ValueError, "owner-only"):
                publish.publish(root, version, key, drive, "folder")
            path.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "Unexpected installer"):
                publish.publish(root, version, key, drive, "folder")
            drive.files.assert_not_called()
