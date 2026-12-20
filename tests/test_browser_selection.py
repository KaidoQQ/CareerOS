import os
import unittest
from unittest.mock import Mock, patch

from playwright.sync_api import Error

from tests.browser.support import launch_browser


class BrowserSelection(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, STUDIO_TEST_BROWSER=""))
        self.pw = Mock()
        self.launch = self.pw.chromium.launch
        self.missing = Error("Executable doesn't exist")

    def test_missing_shell_uses_full_chromium_then_chrome(self):
        self.launch.side_effect = [self.missing, self.missing, "browser"]
        self.assertEqual(launch_browser(self.pw), "browser")
        self.assertEqual([call.kwargs["channel"] for call in self.launch.call_args_list],
                         [None, "chromium", "chrome"])

    def test_no_browser_offline_does_not_attempt_installation(self):
        self.launch.side_effect = self.missing
        with self.assertRaisesRegex(RuntimeError, "playwright install chromium"):
            launch_browser(self.pw)
        self.assertEqual(self.launch.call_count, 3)

    def test_no_fallback_after_explicit_choice_or_other_error(self):
        self.launch.side_effect = self.missing
        with patch.dict(os.environ, STUDIO_TEST_BROWSER="chromium"):
            with self.assertRaises(RuntimeError):
                launch_browser(self.pw)
        self.launch.assert_called_once_with(channel="chromium")
        self.launch.reset_mock()
        self.launch.side_effect = Error("permission denied")
        with self.assertRaisesRegex(Error, "permission denied"):
            launch_browser(self.pw)
        self.launch.assert_called_once()
