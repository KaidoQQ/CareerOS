"""Regression cases for the high and medium findings in BUG_AUDIT.md."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from filelock import FileLock

from job_studio import core, filter_review
from job_studio.applications import applicant, save_applicant
from job_studio.browser.proxy import proxy_options
from job_studio.browser.timeout import run_reader
from job_studio.browser.upwork_feed import BestMatchesParserPW


def fixture_reader(pipe, path, hang):
    with FileLock(path):
        pipe.send(("progress", "locked"))
        if hang:
            time.sleep(60)
        return os.getpid()


class PriorityFixes(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))

    def test_bad_settings_are_repairable(self):
        path = core.DATA / "settings.json"
        for damaged in (b"{", b"[]", b"null", b"\xff", b'{"sources":1,"limit":"bad"}'):
            path.write_bytes(damaged)
            self.assertEqual(core.settings(), core.DEFAULT)
            core.save_settings({"profile": "updated"})
            self.assertEqual(core.settings()["profile"], "updated")

    def test_filter_before_open_and_continue_after_error(self):
        source = {"name": "Upwork", "url": "https://www.upwork.com/nx/find-work/best-matches"}
        core.save_settings({"sources": [source], "keywords": "Python", "limit": 2})
        titles = ["Senior Python", "Designer", "Python A", "Python B", "Python C"]
        feed = [{"title": title, "url": f"https://www.upwork.com/jobs/{i}"} for i, title in enumerate(titles)]
        runner = core.Runner()
        runner.lock.acquire()
        with patch("job_studio.browser.timeout.read_upwork", side_effect=[feed, TimeoutError(), "description"]) as read:
            runner.run(False)
        self.assertEqual([c.args[0] for c in read.call_args_list[1:]], [feed[2]["url"], feed[3]["url"]])
        with core.connect() as db:
            self.assertEqual(core.job_at_url(db, feed[3]["url"])["description"], "description")

    def test_watchdog_and_stop_release_real_profile_lock(self):
        path = str(core.DATA / "test.lock")
        progress = []
        with self.assertRaises(TimeoutError):
            run_reader(fixture_reader, (path, True), timeout=4, on_progress=progress.append)
        self.assertEqual(progress, ["locked"])
        stop = threading.Event()
        with self.assertRaises(InterruptedError):
            run_reader(fixture_reader, (path, True), timeout=10, stop=stop, on_progress=lambda _: stop.set())
        with FileLock(path, timeout=1):
            pass
        self.assertNotEqual(run_reader(fixture_reader, (path, False), timeout=10), os.getpid())

    def test_login_credentials_only_requested_for_visible_login(self):
        parser = BestMatchesParserPW()
        parser.page = MagicMock()
        form = parser.page.locator.return_value.first
        with patch("job_studio.browser.session.get_key", return_value=None) as key:
            form.is_visible.return_value = False
            parser.login_from_keyring()
            key.assert_not_called()
            form.is_visible.return_value = True
            with self.assertRaisesRegex(ValueError, "UPWORK_EMAIL"):
                parser.login_from_keyring()

    def test_proxy_validation(self):
        self.assertEqual(proxy_options("http://a%40b:p%3Ass%40x@proxy.test:3128"),
                         {"server": "http://proxy.test:3128", "username": "a@b", "password": "p:ss@x"})
        self.assertEqual(proxy_options("socks5://[::1]:8000"), {"server": "socks5://[::1]:8000"})
        for value in ("host:3128", "http://host", "http://host:0", "http://host:bad",
                      "http://host:65536", "socks5://user:secret@host:3128"):
            with self.assertRaises(ValueError) as raised:
                proxy_options(value)
            self.assertNotIn("secret", str(raised.exception))

    def test_primary_profile_and_settings_share_fields_in_both_directions(self):
        core.save_settings({"limit": 73})
        other = filter_review.save_profile(1, {"name": "Other", "profile": "Other"}, create=True)["owner"]
        cfg = filter_review.profile(1)
        cfg.update(profile="Python", prescore_roles="Backend", prescore_annual_pln="90000", cv_path="a.pdf")
        filter_review.save_profile(1, cfg)
        self.assertEqual(core.settings()["limit"], 73)
        self.assertEqual(core.settings()["profile"], "Python")
        self.assertEqual(applicant()["cv_path"], "a.pdf")
        core.save_settings({"profile": "", "prescore_roles": "Data", "prescore_annual_pln": "80000"})
        save_applicant({"cv_path": "b.pdf"})
        main = filter_review.profile(1)
        self.assertEqual((main["profile"], main["prescore_roles"], main["prescore_annual_pln"], main["cv_path"]),
                         ("", "Data", "80000", "b.pdf"))
        self.assertEqual(filter_review.profile(other)["profile"], "Other")
        self.assertEqual(filter_review.profile(other)["cv_path"], "")
