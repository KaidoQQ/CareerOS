"""Exercise the built UI against a real temporary database, without Gmail."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from job_studio import attempts, core
from tests.test_outreach_history import seed
from .support import launch_browser


def run():
    with tempfile.TemporaryDirectory() as folder, patch.object(core, "DATA", Path(folder)):
        with core.connect() as db:
            seed(db)
            attempts.ensure_schema(db)
            db.execute("INSERT INTO application_events(job_id,state,message,url,created) VALUES(?,?,?,?,?)",
                       ("a","needs_input","Complete CAPTCHA","https://www.forms.example/apply",time.time()))
        with subprocess.Popen([sys.executable, "-m", "job_studio.server", "--no-browser"],
                              stdout=subprocess.PIPE, text=True, env=dict(os.environ, JOB_STUDIO_DATA=folder,
                                                                         PYTHON_DOTENV_DISABLED="1")) as server:
            try:
                url = server.stdout.readline().strip()
                token = json.loads(Path(folder, "endpoint.json").read_text())["token"]
                with sync_playwright() as pw:
                    browser = launch_browser(pw)
                    page = browser.new_page(viewport={"width":390, "height":844})
                    page.set_default_timeout(7000)
                    page.goto(url + "/#studio=" + token)
                    page.locator('[data-page="outreach"]').click()
                    page.get_by_text("Отправленные", exact=True).click()
                    rows = page.locator(".mail-entry")
                    expect(rows).to_have_count(20)
                    page.get_by_text("Следующие письма", exact=True).click()
                    expect(rows.first).to_contain_text("Company 45")
                    page.get_by_text("Предыдущие письма", exact=True).click()
                    expect(rows.first).to_contain_text("Company 65")
                    page.get_by_label("Поиск писем").fill("РЕЗЮМЕ")
                    expect(rows).to_have_count(1)
                    expect(rows.first).to_contain_text("Ответ отмечен вручную")
                    page.get_by_label("Статус отправки").select_option("without")
                    expect(page.get_by_text("Нет совпадений", exact=True)).to_be_visible()
                    page.get_by_text("Сбросить фильтры", exact=True).click()
                    expect(rows).to_have_count(20)
                    page.get_by_label("Статус отправки").select_option("reply")
                    expect(rows).to_have_count(1)
                    assert page.locator(".outreach").evaluate("e => e.scrollWidth <= e.clientWidth+1")
                    page.get_by_text("Аналитика", exact=True).click()
                    expect(page.get_by_text("CAPTCHA · 1", exact=True)).to_be_visible()
                    expect(page.get_by_text("forms.example · 1", exact=True)).to_be_visible()
                    page.get_by_label("Период с").fill("2024-01-01")
                    page.get_by_label("По", exact=True).fill("2024-01-02")
                    page.get_by_text("Письма с ответом", exact=True).click()
                    expect(rows).to_have_count(1)
                    expect(rows.first).to_contain_text("Company 1")
                    browser.close()
            finally:
                server.terminate()


if __name__ == "__main__":
    run()
