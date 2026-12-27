"""Exercise the schedule, company preview and recovery without external services."""
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright
from .support import launch_browser


def check(page, url, token):
    page.set_default_timeout(9000)
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(url + "/#studio=" + token)
    language = page.locator(".locale-toggle")
    expect(language).to_have_text("RU")
    page.get_by_role("button", name="Переключить на английский").click()
    expect(language).to_have_text("EN")
    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page.locator('[data-page="settings"]')).to_have_text("Settings")
    page.reload()
    expect(language).to_have_text("EN")
    expect(page.locator('[data-page="inbox"]')).to_have_text("Jobs")
    page.locator('[data-page="schedule"]').click()
    expect(page.get_by_text("Mon", exact=True)).to_be_visible()
    page.get_by_role("button", name="Switch to Russian").click()
    expect(language).to_have_text("RU")
    expect(page.locator("html")).to_have_attribute("lang", "ru")
    expect(page.get_by_text("Пн", exact=True)).to_be_visible()
    response = page.request.post(url + "/api/outreach/career-opportunities",
                                 headers={"X-Studio-Token": token}, data={"owner": 1})
    prior = next(row for row in response.json()["items"] if row["job_id"] == "prior")
    assert page.request.post(url + "/api/outreach/career-stage", headers={"X-Studio-Token": token},
        data=dict(owner=1, opportunity="job:prior", stage="interview",
                  revision=prior["revision"], request_id="fixture-interview")).ok
    page.locator('[data-page="inbox"]').click()
    suggestions = page.locator("details").filter(has_text="Подборка по успешным откликам")
    suggestions.locator("summary").click()
    expect(suggestions).to_contain_text("Совпадает в названии")
    suggestions.get_by_text("Python Developer", exact=True).click()
    expect(page.get_by_role("heading", name="Python Developer", exact=True)).to_be_visible()
    page.locator('[data-page="schedule"]').click()
    page.get_by_label("Время запуска").fill("09:15")
    page.get_by_label("Часовой пояс").fill("UTC")
    page.get_by_text("Пт", exact=True).click()
    page.get_by_text("Включить расписание", exact=True).click()
    expect(page.get_by_text("Расписание включено", exact=True)).to_be_visible()
    page.get_by_text("Отключить", exact=True).click()
    expect(page.get_by_text("Расписание отключено", exact=True)).to_be_visible()
    page.locator('[data-page="imports"]').click()
    source = page.get_by_label("Источник импорта")
    source.select_option("json")
    field = page.get_by_label("Данные компаний")
    field.fill(json.dumps([{"name": f"Company {i}"} for i in range(26)]))
    preview = page.get_by_text("Предпросмотр", exact=True)
    preview.click()
    page.get_by_text("Дальше", exact=True).click()
    expect(page.locator(".import-row").first).to_contain_text("Company 25")
    page.get_by_label("Фильтр на этой странице").fill("zzz")
    expect(page.get_by_text("Компаний не найдено")).to_be_visible()
    page.get_by_text("Импортировать все (26)", exact=True).click()
    page.get_by_text("Отменить импорт", exact=True).click()
    expect(page.get_by_text("Импорт отменён", exact=False)).to_be_visible()
    source.select_option("arbeitnow")
    def feed(route):
        body = route.request.post_data_json
        assert body["authorized"] and body["remote"] and body["page"] == 2
        route.fulfill(json={"items": [], "total": 0, "source": "arbeitnow"})
    page.route("**/api/outreach/import", feed)
    page.get_by_label("Страница Arbeitnow").fill("2")
    page.get_by_label("Только удалённые вакансии").check()
    preview.click()
    expect(page.get_by_text("Компаний не найдено")).to_be_visible()
    page.unroute("**/api/outreach/import", feed)
    for fmt, data in [("jsonld", '{"@type":"Organization","name":"Acme"}'),
                      ("csv", "name,website\nAcme,")]:
        source.select_option(fmt)
        field.fill(data)
        preview.click()
        expect(page.get_by_text("Acme", exact=True)).to_be_visible()
        page.get_by_text("Отменить", exact=True).click()
    page.emulate_media(reduced_motion="no-preference")
    page.locator('[data-page="overview"]').click()
    logo = page.locator(".brand img").first
    expect(logo).to_be_visible()
    logo.evaluate("img => img.decode()")
    animation = page.locator(".copper-wave animate")
    expect(animation.first).to_be_attached()
    page.emulate_media(reduced_motion="reduce")
    expect(animation).to_have_count(0)
    expect(page.locator(".copper-wave").first).to_be_visible()
    page.emulate_media(reduced_motion="no-preference")
    expect(animation.first).to_be_attached()
    for width in (320, 390, 1024, 1440):
        page.set_viewport_size({"width":width, "height":800})
        for tab in ("overview","schedule","imports","restore"):
            page.locator(f'[data-page="{tab}"]').click()
            expect(page.locator("main > header h1")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (tab,width)


def check_desktop_navigation(page, url, token):
    def desktop_html(route):
        response = route.fetch()
        route.fulfill(response=response, body=response.text().replace(
            "<html ", '<html data-desktop="true" ', 1))

    page.route(url + "/", desktop_html)
    page.route("**/api/desktop/view", lambda route: route.fulfill(json={"view": {}}))
    page.goto(url + "/#studio=" + token)
    tab = page.locator('[data-page="diagnostics"]')
    tab.click()
    expect(page.locator("main > header h1")).to_contain_text("Диагностика")
    expect(tab.locator("svg")).to_be_visible()


def run():
    with tempfile.TemporaryDirectory() as folder, subprocess.Popen(
        [sys.executable, "-m", "job_studio.server", "--no-browser"], stdout=subprocess.PIPE,
        text=True, env=dict(os.environ, JOB_STUDIO_DATA=folder, PYTHON_DOTENV_DISABLED="1")
    ) as server:
        try:
            url = server.stdout.readline().strip()
            token = json.loads(Path(folder,"endpoint.json").read_text())["token"]
            with closing(sqlite3.connect(Path(folder, "jobs.sqlite3"))) as db, db:
                db.executemany("""INSERT INTO jobs(id,title,company,url,created,status,work_mode)
                    VALUES(?,?,'Fixture','https://example.org/'||?,datetime('now','-1 minute'),?,'remote')""",
                    [("prior","Python Engineer","prior","applied"),("candidate","Python Developer","candidate","new")])
            with sync_playwright() as pw:
                browser = launch_browser(pw)
                check(browser.new_context().new_page(), url, token)
                check_desktop_navigation(browser.new_context().new_page(), url, token)
                browser.close()
        finally:
            server.terminate()


if __name__ == "__main__":
    run()
