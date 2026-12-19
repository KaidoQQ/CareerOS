"""Two real launches, a disconnected tab and a different loopback listener."""
import json
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright
from job_studio.recovery import launch_url
from .support import launch_browser


@contextmanager
def instance(folder):
    with subprocess.Popen([sys.executable, "-m", "job_studio.server", "--no-browser"],
                          stdout=subprocess.PIPE, text=True,
                          env=dict(os.environ, JOB_STUDIO_DATA=folder, PYTHON_DOTENV_DISABLED="1")) as proc:
        try:
            url = proc.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            yield url, json.loads(Path(folder, "endpoint.json").read_text())["token"]
        finally:
            proc.terminate()
            proc.wait(timeout=10)


def open_tab(browser, url, token):
    page = browser.new_page()
    # Isolate the backend contract from the two versions of React.
    page.route(url + "/studio.js", lambda route: route.fulfill(content_type="text/javascript", body=""))
    page.goto(launch_url(url, token))
    page.wait_for_url(url + "/")
    assert page.evaluate("sessionStorage.studioToken") not in (None, token)
    page.evaluate("async () => { window.bridge = await import('/recovery.js') }")
    return page


def run():
    hits = []

    class Foreign(BaseHTTPRequestHandler):
        def do_POST(self):
            hits.append(self.path)
            self.close_connection = True

    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = launch_browser(pw)
        with instance(folder) as (url, token):
            old = open_tab(browser, url, token)
            old_port = int(url.rsplit(":", 1)[1])
            lost = []
            def drop(route):
                lost.append(route.request.url)
                route.abort("connectionreset")
            old.route("**/api/mail/send", drop)
            old.evaluate("fetch('/api/mail/send', {method:'POST'}).catch(() => null)")
        with ThreadingHTTPServer(("127.0.0.1", old_port), Foreign) as stranger:
            Thread(target=stranger.serve_forever, daemon=True).start()
            try:
                with instance(folder) as (new_url, new_token):
                    assert url != new_url and token != new_token
                    new = open_tab(browser, new_url, new_token)
                    ticket = new.evaluate("bridge.issue()")
                    snapshot = dict(owner=2, tab="vacancies", filters={"q": "Łódź"}, drafts={"3": "Добрый день"})
                    forged = ticket["code"].split(".")
                    forged[1] = str(old_port)
                    assert old.evaluate("args => bridge.deposit(...args).then(()=>false,()=>true)",
                                        [".".join(forged), snapshot])
                    old.evaluate("args => bridge.deposit(...args)", [ticket["code"], snapshot])
                    assert new.evaluate("id => bridge.take(id)", ticket["id"]) == dict(status="ready", state=snapshot)
                    assert new.evaluate("id => bridge.take(id).then(()=>false,()=>true)", ticket["id"])
                    assert not hits and len(lost) == 1
            finally:
                stranger.shutdown()
        browser.close()


if __name__ == "__main__":
    run()
