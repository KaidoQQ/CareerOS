"""Exercise the schedule, company preview and recovery without external services."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright
from .support import launch_browser


def check(page, url, token):
    page.set_default_timeout(9000)
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(url + "/#studio=" + token)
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
    field.fill("unsaved")
    writes = []
    page.on("request", lambda r: writes.append(r.url) if r.method == "POST" else None)
    page.route("**/api/ui/workers", lambda r: r.abort())
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.get_by_text("Нет соединения с CareerOS", exact=False)).to_be_visible()
    page.unroute("**/api/ui/workers")
    page.evaluate("sessionStorage.setItem('studioToken','expired'); window.dispatchEvent(new Event('online'))")
    page.get_by_text("Получить код").click()
    code = page.locator(".recovery input").input_value()
    other = page.context.new_page()
    other.on("dialog", lambda d: d.accept())
    other.goto(url + "/#studio=" + token)
    other.locator('[data-page="restore"]').click()
    other.get_by_label("Код из прежней вкладки").fill(code)
    other.get_by_text("Подтвердить доступ").click()
    expect(other.get_by_text("Подключение восстановлено", exact=False)).to_be_visible()
    other.close()
    page.bring_to_front()
    expect(page.locator(".recovery")).to_have_count(0)
    expect(field).to_have_value("unsaved")
    assert page.url.endswith("#imports") and not writes
    for width in (320, 390, 1024, 1440):
        page.set_viewport_size({"width":width, "height":800})
        for tab in ("schedule","imports","restore"):
            page.locator(f'[data-page="{tab}"]').click()
            expect(page.locator("main > header h1")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (tab,width)


def run():
    with tempfile.TemporaryDirectory() as folder, subprocess.Popen(
        [sys.executable, "-m", "job_studio.server", "--no-browser"], stdout=subprocess.PIPE,
        text=True, env=dict(os.environ, JOB_STUDIO_DATA=folder, PYTHON_DOTENV_DISABLED="1")
    ) as server:
        try:
            url = server.stdout.readline().strip()
            token = json.loads(Path(folder,"endpoint.json").read_text())["token"]
            with sync_playwright() as pw:
                browser = launch_browser(pw)
                check(browser.new_context().new_page(), url, token)
                browser.close()
        finally:
            server.terminate()


if __name__ == "__main__":
    run()
