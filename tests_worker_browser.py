"""Exercise the actual spawn, containment, acknowledgement and recovery boundaries."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from filelock import FileLock
from playwright.sync_api import sync_playwright

from job_studio import applications as apps, attempts, core
from job_studio.browser.worker import Session


def crash():
    os._exit(73)


def fixture_setup(driver):
    folder = core.DATA
    point = (folder / "point").read_text()
    driver._get_profile_path()
    if point == "profile":
        raise RuntimeError("Profile creation failure")
    driver.playwright_instance = sync_playwright().start()
    if point == "launch":
        raise RuntimeError("Browser launch failure")
    driver.browser = driver.playwright_instance.chromium.launch(channel=os.getenv("STUDIO_TEST_BROWSER"))
    if point == "connect":
        # An independently locked descendant must not survive the browser session.
        proc = subprocess.Popen([sys.executable, "-c",
            "import time,sys; from pathlib import Path; from filelock import FileLock; "
            "lock=FileLock(sys.argv[1]); lock.acquire(); Path(sys.argv[2]).touch(); time.sleep(60)",
            str(folder / "descendant.lock"), str(folder / "ready")])
        deadline = time.monotonic() + 8
        while not (folder / "ready").exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(.05)
        raise RuntimeError("CDP connection failure")
    context = driver.browser.new_context(service_workers="block")
    form = """<form method=post action="/receipt"><label>Email<input type=email required></label>
        <label>CV<input type=file required></label><button>Submit application</button></form>"""

    if point in ("pause", "resume", "cancel", "stall"):
        form = form.replace("<button>", '<label><input type="checkbox" required>Fixture recruitment consent</label><button>')

    def route(request):
        if request.request.method == "POST":
            with (folder / "posts").open("a") as out:
                out.write("1")
            if point == "post":
                crash()
            request.fulfill(content_type="text/html", body="<h1>Thank you for applying!</h1>")
        elif request.request.url.endswith("/test"):
            request.fulfill(content_type="text/html", body=form)
        else:
            request.abort()

    context.route("**/*", route)
    driver.page = context.new_page()
    update = Session.update

    def stage(self, status, message, page=None):
        if status == "submitting" and point == "before":
            crash()
        if status == "submitted" and point == "success":
            crash()
        update(self, status, message, page)
        if status == "submitted" and point == "commit":
            crash()
        if status == "needs_input" and point == "stall":
            time.sleep(60)
        if status == "needs_input" and point == "pause":
            crash()

    Session.update = stage


class IsolatedBrowserTests(unittest.TestCase):
    def test_interruption_matrix(self):
        for point, expected, posts in (
            ("profile", "failed", 0), ("launch", "failed", 0), ("connect", "failed", 0),
            ("before", "failed", 0), ("post", "uncertain", 1), ("pause", "uncertain", 0),
            ("success", "uncertain", 1), ("commit", "submitted", 1),
            ("stall", "uncertain", 0), ("cancel", "uncertain", 0), ("resume", "submitted", 1),
        ):
            with self.subTest(point=point), tempfile.TemporaryDirectory() as tmp:
                with patch.object(core, "DATA", Path(tmp)):
                    with patch("job_studio.browser.worker.PAUSE_STALL_SECONDS", 0.6 if point == "stall" else 15):
                        self.exercise(point, expected, posts)

    def exercise(self, point, expected, posts):
        folder = core.DATA
        (folder / "point").write_text(point)
        (folder / "posts").write_text("")
        cv = folder / "test.pdf"
        cv.write_bytes(b"%PDF-1.4 fixture")
        apps.save_applicant(dict(first_name="Test", last_name="Candidate",
                                 cv_path=str(cv), email="fixture@example.invalid"))
        core.put(dict(title="Fixture", company="Fixture", location="", description="", source="Test",
                      url="https://fixture.traffit.com/public/job/test"))
        with core.connect() as db:
            db.execute("UPDATE jobs SET draft='Fixture'")
            key = db.execute("SELECT id FROM jobs").fetchone()[0]
        runner = apps.ApplicationRunner(browser_setup=fixture_setup)
        original = Session.update
        runner.start(key)
        try:
            if point in ("resume", "cancel"):
                deadline = time.monotonic() + 25
                while runner.state["running"] and not runner.state["waiting"] and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertTrue(runner.state["waiting"], runner.state)
                if point == "resume":
                    question, = runner.state["questions"]
                    runner.accept_answers(key, {question["id"]: True})
                else:
                    runner.control(point, key)
            self.assertTrue(runner.lock.acquire(timeout=35), runner.state)
            runner.lock.release()
        finally:
            runner.shutdown()
        self.assertIs(Session.update, original)
        with FileLock(folder / "chrome_profiles/job_studio_applications.lock", timeout=1):
            pass
        if point == "connect":
            self.assertTrue((folder / "ready").exists())
            with FileLock(folder / "descendant.lock", timeout=2):
                pass
        attempts.recover_interrupted_submissions()
        with core.connect() as db:
            result = attempts.current_for_job(db, key)
        self.assertEqual(result["state"], expected, (result, runner.state))
        self.assertEqual(result["next_action"], {"failed": "retry_application", "uncertain": "verify_submission",
                                                 "submitted": "none"}[expected])
        if expected != "failed":
            with self.assertRaises(ValueError):
                runner.start(key)
        self.assertEqual((folder / "posts").read_text(), "1" * posts)


if __name__ == "__main__":
    unittest.main()
