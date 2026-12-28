"""Offline application workflow regressions. Every browser request is intercepted."""
import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from .support import launch_browser
from playwright.sync_api import sync_playwright

from job_studio import applications as apps, core, read_api
from job_studio.browser.session import BaseParserPW


class ProxyTests(unittest.TestCase):
    def test_native_proxy_authentication(self):
        import base64
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from job_studio.browser.upwork_feed import BestMatchesParserPW

        class Proxy(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                if self.path != "http://fixture.invalid/":
                    self.send_error(404)
                    return
                expected = "Basic " + base64.b64encode(b"test:p@ss:word").decode()
                if self.headers.get("Proxy-Authorization") != expected:
                    self.send_response(407)
                    self.send_header("Proxy-Authenticate", 'Basic realm="fixture"')
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"authenticated fixture")

        with tempfile.TemporaryDirectory() as folder, patch.object(core, "DATA", Path(folder)):
            with ThreadingHTTPServer(("127.0.0.1", 0), Proxy) as proxy:
                threading.Thread(target=proxy.serve_forever, daemon=True).start()
                parser = BestMatchesParserPW(headless=True)
                setting = f"http://test:p%40ss%3Aword@127.0.0.1:{proxy.server_port}"
                try:
                    with patch("job_studio.browser.session.get_key", return_value=setting):
                        parser._setup_driver()
                    response = parser.page.goto("http://fixture.invalid/", timeout=10000)
                    self.assertEqual(response.text(), "authenticated fixture")
                finally:
                    parser.close_driver()
                    proxy.shutdown()


class ApplicationBrowserTests(unittest.TestCase):
    url = "https://fixture.traffit.com/public/job/test"
    form = """<form method=post action="/receipt"><label>Email<input type=email required></label>
        <label>CV<input type=file required></label><button>Submit application</button></form>"""

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(core, "DATA", folder))
        stack.enter_context(patch.object(apps, "CONFIRMATION_SECONDS", 1))
        self.posts = 0
        self.drop = False
        cv = folder / "test.pdf"
        cv.write_bytes(b"%PDF-1.4 fixture")
        apps.save_applicant(dict(first_name="Test", last_name="Candidate",
                                 cv_path=str(cv), email="fixture@example.invalid"))
        def setup(driver):
            driver.playwright_instance = sync_playwright().start()
            driver.browser = launch_browser(driver.playwright_instance)
            context = driver.browser.new_context(service_workers="block")
            context.route("**/*", self.route)
            driver.page = context.new_page()
        stack.enter_context(patch.object(BaseParserPW, "_setup_driver", setup))
        # Route handlers and assertions share the test process. Spawn is covered separately.
        stack.enter_context(patch("job_studio.browser.worker.supervise", lambda runner, job: runner.run(job)))
        self.runner = apps.ApplicationRunner()
        stack.enter_context(patch.object(self.runner, "suggest_questions", return_value={}))
        self.addCleanup(self.stop)

    def stop(self):
        self.runner.cancel.set()
        if self.runner.lock.acquire(timeout=15):
            self.runner.lock.release()

    def route(self, route):
        if route.request.url == self.url and route.request.method == "GET":
            route.fulfill(content_type="text/html", body=self.form)
        elif route.request.url.endswith("/thank-you"):
            self.posts += 1
            route.fulfill(status=503, content_type="text/html", body="Service unavailable")
        elif route.request.url.endswith(("/attachments", "/bucket/abc123")):
            route.fulfill(status=413, body="File too large")
        elif route.request.url.endswith("/receipt") and route.request.method == "POST":
            self.posts += 1
            self.payload = route.request.post_data
            if self.drop:
                route.abort()
            else:
                route.fulfill(content_type="text/html", body="<h1>Thank you for applying!</h1>")
        else:
            route.abort()

    def start(self):
        core.put(dict(url=self.url, title="Engineer", company="Fixture", source="Test",
                      location="", description=""))
        with core.connect() as db:
            self.job_id = db.execute("SELECT id FROM jobs").fetchone()[0]
            db.execute("UPDATE jobs SET draft='Test letter', status='draft'")
        self.runner.start(self.job_id)

    def finish(self):
        self.assertTrue(self.runner.lock.acquire(timeout=25), self.runner.state)
        self.runner.lock.release()
        return apps.application_events()

    def assert_challenge_pause(self):
        self.start()
        deadline = time.monotonic() + 20
        while not self.runner.state["waiting"] and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertTrue(self.runner.state["waiting"], apps.application_events())
        self.assertIn("CAPTCHA", apps.application_events()[-1]["message"])
        self.assertEqual(self.posts, 0)
        self.runner.cancel.set()
        self.finish()
        self.assertEqual(self.posts, 0)

    def test_challenge_at_entry(self):
        self.form += '<div id="challenge-stage">Manual verification</div>'
        self.assert_challenge_pause()

    def test_challenge_after_fill(self):
        self.form += """<script>document.addEventListener('input', () => {
            document.body.insertAdjacentHTML('beforeend', '<div id="challenge-stage">Verify</div>');
        }, {once:true})</script>"""
        self.assert_challenge_pause()

    def test_justjoin_modal_records_manual_step_then_submits(self):
        self.url = "https://justjoin.it/job-offer/fixture"
        self.form = """<input aria-label="Email" id="background">
          <button onclick="document.querySelector('dialog').showModal()">Apply</button>
          <dialog><h2>You apply for</h2><form action="/receipt" method="post">
          <label>First and last name*<input name="name" required></label>
          <label>Email*<input name="email" type="email" required></label>
          <label>Add document<input name="cv" type="file" hidden required></label>
          <div><label><input type="checkbox" role="switch" onchange="message.hidden=!this.checked">
          <span>Attach a message for the employer</span></label></div>
          <label id="message" hidden>Introduce yourself (LinkedIn/Github links)<textarea name="letter"></textarea></label>
          <label><input name="consent" type="checkbox" required>Fixture recruitment consent</label>
          <label><input name="marketing" type="checkbox">Marketing</label>
          <button>Apply</button></form></dialog>"""
        apps.save_applicant(dict(github="https://example.invalid/profile"))
        self.start()
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not self.runner.state["waiting"]:
            time.sleep(.05)
        events = apps.application_events()
        self.assertTrue(self.runner.state["waiting"], events)
        self.assertEqual(self.posts, 0)
        self.assertEqual(events[-1]["state"], "needs_input")
        self.assertIn("Fixture recruitment consent", events[-1]["message"])
        question, = self.runner.state["questions"]
        self.runner.accept_answers(self.job_id, {question["id"]: True})
        self.assertEqual(self.finish()[-1]["state"], "submitted")
        from urllib.parse import parse_qs
        self.assertEqual(parse_qs(self.payload), dict(name=["Test Candidate"], email=["fixture@example.invalid"],
                         cv=["test.pdf"], letter=["Test letter\r\nhttps://example.invalid/profile"],
                         consent=["on"]))

    def test_justjoin_banner_appears_after_prepare(self):
        from job_studio.site_bots import JustJoinBot
        self.url = "https://justjoin.it/job-offer/fixture"
        self.form = """<button onclick="this.remove();document.querySelector('form').hidden=false">Apply</button>
            <form hidden action="/receipt" method="post">
            <label>Email<input type=email name=email></label><input type=file name=cv>
            <button type=submit>Apply</button></form>"""
        original = JustJoinBot.opening_control
        def delayed(bot,page,progress):
            page.evaluate("""() => document.body.insertAdjacentHTML('beforeend',
                `<div id="cookiescript_injected_wrapper" style="position:fixed;inset:0;z-index:200">
                    <button onclick="document.title='bad'">ACCEPT ALL</button>
                    <button id="cookiescript_reject" onclick="this.parentNode.remove()">DECLINE ALL</button>
                </div>`)""")
            return original(bot,page,progress)
        with patch.object(JustJoinBot,"opening_control",delayed):
            self.start()
            events = self.finish()
        self.assertTrue(any("cookies" in e["message"] for e in events))
        self.assertEqual(self.posts,1)
        self.assertEqual(events[-1]["state"],"submitted")

    def test_justjoin_single_open_when_modal_delayed(self):
        from job_studio.site_bots import JustJoinBot, OpeningBlocked
        with sync_playwright() as pw:
            browser = launch_browser(pw)
            page = browser.new_page()
            page.set_content("""<button onclick="window.clicks=(window.clicks||0)+1;
                setTimeout(()=>document.querySelector('form').hidden=false,1700)">Apply</button>
                <form hidden><input type=file><button>Apply</button></form>""")
            bot = JustJoinBot()
            self.assertTrue(bot.open(page,lambda _:None))
            self.assertTrue(bot.ready(page))
            self.assertEqual(page.evaluate("window.clicks"),1)
            page.set_content('<div id="cookiescript_injected_wrapper"><button>ACCEPT ALL</button></div>')
            with self.assertRaises(OpeningBlocked):
                bot.prepare(page,lambda _:None)
            browser.close()

    def test_same_label_does_not_authorize_another_group(self):
        self.form = self.form.replace("<button>", """
          <fieldset><legend>Sponsorship</legend>
          <label><input type=radio name=visa value=yes required>Yes</label>
          <label><input type=radio name=visa value=no>No</label></fieldset>
          <fieldset><legend>Marketing</legend>
          <label><input type=radio name=ads value=yes required>Yes</label>
          <label><input type=radio name=ads value=no>No</label></fieldset>
          <label><input type=checkbox name=extra>Yes</label><button>""")
        apps.save_applicant({"answers": {"Yes": True}})
        self.start()
        deadline = time.monotonic() + 20
        while not self.runner.state["waiting"] and time.monotonic() < deadline:
            time.sleep(.05)
        questions = self.runner.state["questions"]
        self.assertEqual(len({q["id"] for q in questions}), 4, apps.application_events())
        answers = {q["id"]: True for q in questions if (q["context"], q["label"]) in
                   {("Sponsorship", "Yes"), ("Marketing", "No")}}
        self.runner.accept_answers(self.job_id, answers)
        self.assertEqual(self.finish()[-1]["state"], "submitted")
        from urllib.parse import parse_qs
        self.assertEqual(parse_qs(self.payload), {"visa": ["yes"], "ads": ["no"]})

    def test_linkedin_handoff_to_employer_popup(self):
        self.url = "https://www.linkedin.com/jobs/view/123"
        external = "https://fixture.traffit.com/public/job/123"
        employer_form = self.form
        self.form = f'<a target="_blank" href="{external}">Apply on employer site</a>'
        original_route = self.route

        def route(request):
            if request.request.url == external:
                request.fulfill(content_type="text/html", body=employer_form)
            else:
                original_route(request)
        self.route = route

        def simulate_user(message, page):
            self.assertIn("Easy Apply", message)
            self.assertEqual(self.posts, 0)
            with page.expect_popup() as popup:
                page.get_by_text("Apply on employer site").click()
            popup.value.wait_for_load_state("domcontentloaded")

        with patch.object(self.runner, "pause", side_effect=simulate_user) as pause:
            self.start()
            events = self.finish()
            self.assertEqual(events[-1]["state"], "submitted", events)
            pause.assert_called_once()
            self.assertEqual(self.posts, 1)

    def test_cv_refused_before_submit(self):
        self.form = self.form.replace("type=file", """type=file onchange="this.setCustomValidity('PDF too large')" """)
        self.start()
        event = self.finish()[-1]
        self.assertEqual(event["state"], "failed")
        self.assertIn("CV upload rejected: PDF too large", event["message"])
        self.assertEqual(self.posts, 0)
        apps.create_attempt(self.job_id)  # safe to retry

    def test_delayed_storage_put_rejected_before_submission(self):
        self.form = self.form.replace("type=file",
            """type=file onchange="setTimeout(()=>fetch('/bucket/abc123', {method:'PUT',body:this.files[0]}),500)" """)
        self.start()
        self.finish()
        self.assertIn("HTTP 413", self.runner.state["message"])
        self.assertEqual(self.posts, 0)

    def test_late_cv_rejection_prevents_submit(self):
        self.form = self.form.replace("type=file",
            """type=file onchange="setTimeout(()=>fetch('/attachments',{method:'POST',body:this.files[0]}),1800)" """)
        self.start()
        self.finish()
        self.assertEqual(self.posts, 0)
        self.assertIn("HTTP 413", self.runner.state["message"])

    def test_cv_cleared_between_fill_and_submit(self):
        def clear_selection(page):
            page.locator("input[type=file]").set_input_files([])
            return False

        with patch.object(apps, "is_success", clear_selection):
            self.start()
            self.finish()
        self.assertEqual(self.posts, 0)
        self.assertIn("CV upload rejected", self.runner.state["message"])

    def test_upload_service_rejects_file(self):
        self.form = self.form.replace("type=file",
            """type=file onchange="fetch('/attachments', {method:'POST', body:this.files[0]})" """)
        self.start()
        event = self.finish()[-1]
        self.assertEqual(event["state"], "failed")
        self.assertIn("CV upload failed: HTTP 413", event["message"])
        self.assertEqual(self.posts, 0)

    def test_failed_thank_you_page_does_not_confirm(self):
        self.form = self.form.replace("/receipt", "/thank-you")
        self.start()
        self.assertEqual(self.finish()[-1]["state"], "uncertain")
        self.assertEqual(self.posts, 1)

    def test_network_loss_after_apply(self):
        self.drop = True
        self.start()
        events = self.finish()
        self.assertEqual(events[-1]["state"], "uncertain")
        self.assertIn("submitting", [e["state"] for e in events])
        self.assertEqual(self.posts, 1)
        with self.assertRaisesRegex(ValueError, "No repeat"):
            apps.ApplicationRunner().start(self.job_id)
        self.assertEqual(self.posts, 1)

    def test_restart_during_confirmation_requires_verification(self):
        core.put(dict(url=self.url, title="Engineer", company="Fixture", source="Test",
                      location="", description=""))
        with core.connect() as db:
            job_id = db.execute("SELECT id FROM jobs").fetchone()[0]
            db.execute("UPDATE jobs SET draft='Test letter'")
        apps.create_attempt(job_id)
        apps.record(job_id, "awaiting_confirmation", "Apply clicked", self.url)
        apps.recover_interrupted_submissions()
        self.assertEqual(apps.application_events()[-1]["state"], "uncertain")
        with self.assertRaisesRegex(ValueError, "No repeat"):
            apps.create_attempt(job_id)

    def test_confirmation_survives_restart(self):
        self.start()
        events = self.finish()
        self.assertEqual([e["state"] for e in events][-3:],
                         ["submitting", "awaiting_confirmation", "submitted"])
        apps.recover_interrupted_submissions()
        status = read_api.status({"running": False, "message": ""}, apps.ApplicationRunner().state, {})
        self.assertEqual(status["application"]["outcome"], "submitted")
        with self.assertRaisesRegex(ValueError, "No repeat"):
            apps.ApplicationRunner().start(self.job_id)
        self.assertEqual(self.posts, 1)


class RecruiterFixtures(unittest.TestCase):
    def test_confirmed_answers_and_changed_question(self):
        from job_studio import site_bots
        from job_studio.browser.forms import fill_form
        with sync_playwright() as pw:
            browser = launch_browser(pw)
            page = browser.new_page()
            page.set_default_timeout(1000)
            from unittest.mock import Mock
            from job_studio import mcp_server
            person = {"notice": "1 month", "country": "Poland"}

            def exercise(portal):
                transport = Mock(return_value={"ok": True})
                missing = fill_form(page, person, "", portal=portal)
                if missing:
                    with patch.object(mcp_server, "request", transport):
                        mcp_server.answer_questions("fixture", {"choice": option})
                    page.locator("select").select_option(label=option)
                self.assertEqual(page.locator("select").input_value(), option)
                return transport.call_count

            for label, option in [("Kraj", "Polska"), ("Od kiedy możesz rozpocząć pracę?", "Za miesiąc")]:
                with self.subTest(label=label):
                    html = f'<meta charset=utf-8><label for=q>{label} *</label><select id=q required><option value=""></option><option>{option}</option></select>'
                    page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html))
                    page.goto("https://form.erecruiter.pl/fixture")
                    self.assertEqual(exercise(site_bots.PortalBot()), 1)
                    page.locator("select").select_option(value="")
                    self.assertEqual(exercise(site_bots.bot_for(page.url)), 0)
                    page.unroute("**/*")
            page.set_content('<label>Available on weekends? *<input required></label>')
            self.assertIn("Available on weekends?", fill_form(page, person, "", portal=site_bots.bot_for(page.url))[0])
            browser.close()


if __name__ == "__main__":
    unittest.main()
