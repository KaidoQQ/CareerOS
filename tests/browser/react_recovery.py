"""Real React tabs and trusted launcher, including a port taken by another server."""
from contextlib import contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from job_studio import core
from job_studio.recovery import launch_url
from .recovery import instance
from .support import launch_browser


@contextmanager
def occupy(port, hits):
    class Foreign(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_error(404)
        do_POST = do_GET

    with ThreadingHTTPServer(("127.0.0.1", port), Foreign) as http:
        Thread(target=http.serve_forever, daemon=True).start()
        try:
            yield
        finally:
            http.shutdown()


def open_tab(context, url, token):
    page = context.new_page()
    page.set_default_timeout(10000)
    page.on("dialog", lambda dialog: dialog.accept())
    with page.expect_response("**/recovery.js") as module:
        page.goto(launch_url(url, token))
    assert module.value.ok
    page.wait_for_selector("#inbox")
    return page


def transfer(old, new):
    new.locator('[data-page="restore"]').click()
    new.get_by_text("Получить код", exact=True).click()
    code = new.locator(".narrow textarea").input_value()
    old.bring_to_front()
    old.locator("dialog.recovery input").fill(code)
    old.get_by_text("Передать черновики", exact=True).click()
    new.bring_to_front()
    new.get_by_text("Проверить и восстановить", exact=True).click()
    expect(new.locator("main > .recovery")).to_be_visible()


def scenario(browser, changed, lost_send=False):
    with tempfile.TemporaryDirectory() as folder, patch.object(core, "DATA", Path(folder)), patch.dict(os.environ, JOB_STUDIO_DATA=folder):
        core.put(dict(title="Python Engineer", company="Example", location="Remote",
                      url="https://example.org/1", source="Fixture", description="Test"))
        context = browser.new_context()
        hits, sends = [], []
        def drop(route):
            sends.append(route.request.url)
            route.abort("connectionreset")
        context.route("**/api/apply", drop)
        with instance(folder) as (url, token):
            old = open_tab(context, url, token)
            old.get_by_label("Область поиска").select_option("all")
            old.get_by_label("Поиск", exact=True).fill("Python")
            old.locator(".list .job").first.click()
            letter = old.get_by_label("Черновик письма")
            letter.fill("Local draft Łódź")
            if lost_send:
                old.get_by_role("button", name="Откликнуться", exact=True).click()
                old.wait_for_selector("dialog.recovery")
        old.evaluate("window.dispatchEvent(new Event('online'))")
        old.wait_for_selector("dialog.recovery")
        expect(letter).to_have_value("Local draft Łódź")
        port = int(url.rsplit(":", 1)[1])
        with occupy(port, hits) if changed else nullcontext():
            with instance(folder) as (new_url, new_token):
                assert (url != new_url) == changed
                new = open_tab(context, new_url, new_token)
                transfer(old, new)
                expect(new.get_by_label("Поиск", exact=True)).to_have_value("Python")
                expect(new.get_by_label("Область поиска")).to_have_value("all")
                expect(new.get_by_label("Черновик письма")).to_have_value("Local draft Łódź")
                expect(new.get_by_role("button",name="Откликнуться",exact=True)).to_be_disabled()
                if not lost_send:
                    with core.connect() as db:
                        assert not db.execute("SELECT draft FROM jobs").fetchone()[0]
                assert not hits and len(sends) == int(lost_send), (hits, sends)
        context.close()


def import_draft(browser, attachment):
    with tempfile.TemporaryDirectory() as folder:
        ctx = browser.new_context()
        with instance(folder) as (url, token):
            old = open_tab(ctx, url, token)
            old.locator('[data-page="imports"]').click()
            field = old.get_by_label("Данные компаний")
            if attachment:
                old.locator('input[type="file"]').first.set_input_files(
                    {"name":"contacts.csv","mimeType":"text/csv","buffer":b"attachment"}
                )
                expect(field).to_have_value("attachment")
            else:
                field.fill("unsaved")
            old.evaluate("sessionStorage.setItem('studioToken','expired'); window.dispatchEvent(new Event('online'))")
            old.wait_for_selector("dialog.recovery")
            new = open_tab(ctx, url, token)
            writes = []
            new.on("request", lambda r: writes.append(r.post_data_json["operation"])
                   if r.url.endswith("/api/outreach/import") else None)
            transfer(old, new)
            expect(new.get_by_label("Данные компаний")).to_have_value("" if attachment else "unsaved")
            assert all(op == "history" for op in writes)
            assert new.url.endswith("#imports")
        ctx.close()


def second_profile(browser):
    with tempfile.TemporaryDirectory() as folder:
        ctx = browser.new_context()
        with instance(folder) as (url, token):
            old = open_tab(ctx, url, token)
            old.get_by_role("button", name="Создать профиль").click()
            old.get_by_label("Имя профиля", exact=True).fill("QA")
            old.get_by_role("button",name="Сохранить профиль").click()
            expect(old.get_by_label("Профиль поиска")).to_have_value("2")
            old.locator('[data-page="outreach"]').click()
            old.get_by_label("Поиск компании").fill("Example")
            old.get_by_text("Отправленные", exact=True).click()
            old.get_by_label("Поиск писем").fill("Backend")
            old.get_by_label("Статус отправки").select_option("without")
            old.get_by_text("Resume Studio", exact=True).click()
            old.get_by_label("Текст CV").fill("Unsaved CV text")
            old.evaluate("localStorage.setItem('reviewOwner','1')")
        old.evaluate("window.dispatchEvent(new Event('online'))")
        old.wait_for_selector("dialog.recovery")
        with instance(folder) as (url, token):
            new = open_tab(ctx, url, token)
            transfer(old, new)
            expect(new.get_by_label("Текст CV")).to_have_value("Unsaved CV text")
            new.get_by_role("button", name="Закрыть", exact=True).click()
            expect(new.get_by_label("Профиль Outreach")).to_have_value("2")
            expect(new.get_by_label("Поиск писем")).to_have_value("Backend")
            expect(new.get_by_label("Статус отправки")).to_have_value("without")
            assert new.url.endswith("#outreach/sent")
        ctx.close()


def slow_desktop(browser):
    """An eight-second read is not a lost connection. No duplicate request."""
    with tempfile.TemporaryDirectory() as folder, patch.object(core, "DATA", Path(folder)), patch.dict(os.environ, JOB_STUDIO_DATA=folder):
        core.put(dict(title="Delayed Engineer", company="Fixture", location="Remote",
                      url="https://example.invalid/slow", source="Fixture", description="Test"))
        with instance(folder) as (url, token):
            context = browser.new_context()
            def desktop(route):
                response = route.fetch()
                html = response.text().replace("<html ", "<html data-desktop=true ", 1)
                route.fulfill(response=response, body=html)
            context.route(url + "/", desktop)
            context.add_init_script("""
                const send = window.fetch;
                window.calls = 0;
                window.fetch = async (path, opts) => {
                    if (String(path).includes('/api/ui/vacancies?')) {
                        window.calls++;
                        await new Promise(resolve => setTimeout(resolve, 9200));
                    }
                    return send(path, opts);
                };
            """)
            page = context.new_page()
            page.goto(launch_url(url, token))
            page.wait_for_function("window.calls === 1")
            expect(page.get_by_text("Delayed Engineer", exact=True).first).to_be_visible(timeout=20000)
            assert page.evaluate("window.calls") == 1
            expect(page.locator("dialog.recovery")).not_to_be_visible()
            expired = context.new_page()
            expired.goto(url + "/launch#invalid")
            expect(expired.locator("body")).to_contain_text("CareerOS")
            expired.wait_for_function("!document.body.innerText.includes('Opening')")
            assert ".bat" not in expired.locator("body").inner_text()
            context.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = launch_browser(pw)
        slow_desktop(browser)
        scenario(browser, False)
        scenario(browser, True)
        scenario(browser, True, lost_send=True)
        second_profile(browser)
        import_draft(browser, False)
        import_draft(browser, True)
        browser.close()
