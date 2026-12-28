import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop import signpath_check as check


class SignPathEvidenceTests(unittest.TestCase):
    def test_only_published_executable_assets_count(self):
        release = {"published_at": "2026-01-01", "draft": False, "assets": [{"name": "setup.EXE"}]}
        self.assertEqual(check.release_evidence([
            release, dict(release, draft=True), dict(release, published_at=None),
            dict(release, assets=[{"name": "app.exe.sha256"}]),
        ]), {"published": 2, "with_exe": 1})
        self.assertEqual(check.release_evidence([]), {"published": 0, "with_exe": 0})

    def test_source_scan_is_offline_and_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in {
                "README.md": "Code signing policy",
                "website/src/index.html": "Privacy Policy",
                "LICENSE": "MIT License",
                ".github/workflows/release.yml": "runs-on: windows-latest\n"
                    "uses: signpath/github-action-submit-signing-request@v3",
                ".github/workflows/ci.yml": "  runs-on: self-hosted # example",
                "job_studio/browser/example.py": "example.solve_captcha()",
            }.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf8")
            with patch.object(check.subprocess, "check_output", side_effect=AssertionError):
                result = check.source_evidence(root)
            self.assertEqual(result["runner_labels"], ["self-hosted", "windows-latest"])
            self.assertTrue(result["signpath_action_declared"])
            self.assertFalse(result["artifact_upload_declared"])
            self.assertTrue(result["code_signing_policy_mentions"]["README.md"])
            self.assertFalse(result["code_signing_policy_mentions"]["website/src/index.html"])
            self.assertEqual(result["browser_review_files"], ["job_studio/browser/example.py"])

    def test_browser_helper_requires_signpath_review(self):
        self.assertIn("job_studio/browser/session.py", check.review_files(check.ROOT))
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "job_studio"
            src.mkdir()
            (src / "example.py").write_text("# x.solve_captcha()\ncallback = client.solve_captcha")
            self.assertEqual(list(check.review_files(Path(tmp))), ["job_studio/example.py"])

    def test_public_signals_do_not_count_drafts_or_unrelated_assets(self):
        repo = dict(private=False, full_name=check.REPO, stargazers_count=3, forks_count=1)
        asset = dict(state="uploaded", size=123, name="CareerOS-0.1.0-windows-x64.exe", download_count=2)
        item = dict(draft=False, published_at="2026-01-01", html_url="https://example.invalid/release",
                    prerelease=True, assets=[asset])
        report = check.public_evidence(repo, [
            item, dict(item, draft=True), dict(item, assets=[dict(asset, name="other.exe")]),
            dict(item, assets=[dict(asset, size=0)]), dict(item, assets=[dict(asset, state="new")])])
        self.assertEqual(len(report["windows_releases"]), 1)
        self.assertEqual(report["windows_releases"][0]["downloads"], 2)
        self.assertTrue(report["review_required"])
        self.assertFalse(check.public_evidence(repo, [])["windows_releases"])
        with self.assertRaises(ValueError):
            check.public_evidence(dict(repo, private=True), [])

    def test_windows_version_resources_are_trimmed(self):
        with patch.dict("os.environ", SystemRoot="Windows"), patch.object(
            check.subprocess, "check_output", return_value=b'["CareerOS   ","0.1.0  "," "]'
        ):
            result = check.windows_metadata(Path(__file__), "0.1.0")
        self.assertTrue(result["product_name_matches"])
        self.assertTrue(result["product_version_matches"])
        self.assertFalse(result["file_version_present"])
