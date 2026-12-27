"""Regression cases for interrupted workflows and partial updates."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from job_studio import core, linkedin, resume, site_bots, workspace_api
from job_studio.browser.session import BaseParserPW
from job_studio.parse_plus import ParsePlus


class RegressionTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))

    def test_bad_linkedin_ports(self):
        for port in ("abc", "99999"):
            url = f"https://www.linkedin.com:{port}/jobs/view/42"
            self.assertEqual(linkedin.job_url(url), "")
            with self.assertRaisesRegex(ValueError, "LinkedIn"):
                core.validate_url(url)

    def test_thread_failure_releases_parse_plus(self):
        runner = ParsePlus(None)
        with patch("threading.Thread.start", side_effect=RuntimeError("busy")):
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    runner.start("https://justjoin.it/job-offer/example")
                self.assertFalse(runner.state["running"])
        runner.state["events"].append("local")
        self.assertEqual(runner.state["events"], [])

    def test_session_loss_is_distinct_from_login_failure(self):
        self.assertTrue(BaseParserPW._browser_crashed("Target page, context or browser has been closed"))
        self.assertFalse(BaseParserPW._browser_crashed("session expired, please login"))
        driver = MagicMock()
        driver._handle_captcha.return_value = False
        with self.assertRaisesRegex(RuntimeError, "CAPTCHA"):
            BaseParserPW._require_clear_page(driver)

    def test_collectors_never_interact_with_challenges(self):
        driver = MagicMock()
        with patch("job_studio.browser.captcha_status.captcha_pending", return_value=True):
            self.assertFalse(BaseParserPW._handle_captcha(driver))
        self.assertFalse(driver.sb.mock_calls)
        driver._step.assert_called_once()

    def test_redirect_rechecks_page(self):
        driver = MagicMock()
        driver._browser_crashed = BaseParserPW._browser_crashed
        with patch("job_studio.browser.captcha_status.captcha_pending",
                   side_effect=[RuntimeError("Frame detached"), False]):
            self.assertTrue(BaseParserPW._handle_captcha(driver))
        driver.page.wait_for_load_state.assert_called_once()

    def test_dropdown_timeout_does_not_hide_next(self):
        page, buttons, empty, loaded = [MagicMock() for _ in range(4)]
        page.locator.side_effect = [MagicMock(), buttons, empty, loaded]
        buttons.count.return_value = 2
        buttons.nth.return_value.inner_text.return_value = "Select"
        empty.first.wait_for.side_effect = PlaywrightTimeout("empty")
        site_bots.ERecruiterBot().prepare_form(page, {}, None)
        loaded.all_inner_texts.assert_called_once()
        self.assertEqual(page.keyboard.press.call_count, 2)

    def test_locked_docx(self):
        resume.save(1, "", "Test candidate", 0)
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaisesRegex(ValueError, "Word"):
                resume.export(1)

    def test_status_only_and_unknown_vacancy(self):
        core.put(dict(title="Fixture", company="Example", url="https://example.org/job",
                      source="Fixture", description="Example", location=""))
        with core.connect() as db:
            db.execute("UPDATE jobs SET draft='Keep'")
            key, revision = db.execute("SELECT id, revision FROM jobs").fetchone()
        workspace_api.save_letter(key, workspace_api.UNCHANGED, "reviewed", revision)
        self.assertEqual(workspace_api.vacancy(key)["job"]["draft"], "Keep")
        with self.assertRaises(workspace_api.MissingVacancy):
            workspace_api.save_letter("unknown", workspace_api.UNCHANGED, "reviewed", revision)
