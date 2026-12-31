"""Exercise the React UI against an isolated Job Studio server with local test data."""
from unittest.mock import patch
import os
import re
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone
import subprocess
import sys
import tempfile

from job_studio import core
from .support import launch_browser
from playwright.sync_api import expect, sync_playwright


def test_browser():
    with tempfile.TemporaryDirectory() as data, patch.dict(os.environ, JOB_STUDIO_DATA=data):
        with patch.object(core, "DATA", Path(data)):
            run_session(core, data)


def run_session(core, data):
    core.save_settings({"sources": [
        {"name": "Disabled", "url": "https://justjoin.it/jobs", "enabled": False}
    ]})
    core.put(dict(title="Python Engineer", company="Example", location="Remote", salary="6000–8000 PLN MONTH gross UoP",
                  url="https://justjoin.it/job-offer/example", source="Fixture",
                  description="Test role\nRequirements:\n- Python\n- Kafka\nPreferred qualifications:\n- Kubernetes"))
    process = subprocess.Popen([sys.executable, "-m", "job_studio.server", "--no-browser"],
                               stdout=subprocess.PIPE, text=True)
    try:
        url = process.stdout.readline().strip()
        if not url:
            raise RuntimeError("Test server failed to start")
        with sync_playwright() as playwright:
            browser = launch_browser(playwright)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            token = json.loads(Path(data, "endpoint.json").read_text())["token"]
            check_workspace(page, url, token, core)
            check_pagination(page, url, core)
            page.locator('[data-page="outreach"]').click()
            page.get_by_text("Собрать из вакансий", exact=True).click()
            page.locator(".company-row").first.click()
            page.locator(".company-detail").get_by_text("История", exact=True).click()
            page.locator(".company-detail textarea").fill("Test note")
            page.locator(".company-detail select").select_option("saved")
            page.get_by_text("Записать в историю", exact=True).click()
            expect(page.locator(".company-detail article")).to_contain_text("Test note")
            page.get_by_label("Порядок компаний").select_option("intern")
            page.locator(".company-row").filter(has_text="/100").first.click()
            page.locator(".company-detail").get_by_text("Письмо", exact=True).click()
            page.get_by_text("Локальный черновик", exact=True).click()
            draft = page.get_by_label("Текст черновика")
            expect(draft).to_be_visible(timeout=8000)
            draft.fill("Reviewed message")
            page.get_by_text("Сохранить версию", exact=True).click()
            expect(page.locator(".draft-box small")).to_contain_text("edit")
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.locator(".outreach").evaluate("e => e.scrollWidth <= e.clientWidth+1")
            picker = page.get_by_label("Профиль Outreach")
            other = picker.evaluate("s => [...s.options].find(o => !o.selected).value")
            picker.select_option(other)
            expect(picker).to_have_value(other)
            expect(page.locator(".company-detail")).to_have_count(0)
            page.locator(".company-row").first.click()
            page.locator(".company-detail").get_by_text("История", exact=True).click()
            expect(page.locator(".company-detail textarea")).to_be_visible()
            expect(page.locator(".company-detail article")).to_have_count(0)
            expect(draft).to_have_count(0)
            check_mail_review(page)
            page.locator('[data-page="outreach"]').click()
            page.get_by_text("Аналитика", exact=True).click()
            expect(page.get_by_text("За эти даты нет подтверждённых отправок.")).to_be_visible()
            page.get_by_text("Импорт CSV", exact=True).click()
            page.get_by_label("CSV компаний").set_input_files(dict(name="fixture.csv",mimeType="text/csv",
                buffer=b"name,website\nSynthetic Labs,https://synthetic.example\n"))
            expect(page.get_by_text("Предпросмотр · 1")).to_be_visible()
            page.once("dialog",lambda d:d.accept())
            page.get_by_text("Добавить компании",exact=True).click()
            expect(page.get_by_text("Новых компаний · 1")).to_be_visible()
            page.once("dialog",lambda d:d.accept())
            page.get_by_text("Отменить импорт",exact=True).click()
            expect(page.get_by_text("Удалено карточек · 1")).to_be_visible()
            assert not errors, errors
            check_private_feedback(browser.new_page(), url, token)
            browser.close()
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        finally:
            process.stdout.close()


def check_demo(page):
    dialog = page.get_by_role("dialog", name="CareerOS Demo")
    start = page.get_by_text("Try CareerOS", exact=True).first
    expect(start).to_be_visible()
    before = page.url
    writes = []

    def observe(request):
        if request.method != "GET" and not request.url.endswith("/desktop/view"):
            writes.append(request.url.split("?")[0])

    page.on("request", observe)
    start.click()
    expect(dialog).to_be_visible()
    dialog.get_by_text("Resume", exact=True).click()
    expect(dialog).to_contain_text("Alex Rivera")
    dialog.get_by_text("Compare with jobs").click()
    search = dialog.get_by_role("searchbox")
    search.fill("no-result")
    dialog.get_by_text("Clear search").click()
    search.fill("Melbourne")
    expect(dialog).to_contain_text("3/4")
    draft = dialog.get_by_text("Draft sample letter")
    draft.click()
    expect(dialog.get_by_role("status")).to_be_visible()
    text = dialog.locator("textarea")
    expect(text).to_have_value(re.compile("Orbit Yard"))
    text.fill("Demo edit")
    dialog.get_by_text("Simulate sending").click()
    dialog.get_by_text("Simulate reply").click()
    dialog.get_by_text("View history").click()
    dialog.get_by_role("button", name=re.compile("Orbit Yard.*Invitation")).click()
    dialog.get_by_text("Sent letter", exact=True).click()
    expect(dialog.locator(".demo-sent")).to_have_text("Demo edit")
    dialog.get_by_text("Reset", exact=True).click()
    expect(draft).to_be_visible()
    draft.click()
    page.keyboard.press("Control+k")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    start.click()
    expect(draft).to_be_visible()
    dialog.get_by_text("Exit demo").click()
    assert page.url == before and not writes, writes
    page.remove_listener("request", observe)


def check_private_feedback(page, url, token):
    def desktop(route):
        response = route.fetch()
        html = response.text().replace("<html ", '<html data-desktop="true" ', 1)
        route.fulfill(response=response, body=html)

    page.route(url + "/", desktop)
    page.add_init_script("localStorage.setItem('careeros.language','en')")
    probes = []

    def diagnostic(route):
        probes.append(route.request.method)
        route.fulfill(json={"checks": [["Python", True, "private path"], ["Career-Ops", False, "private message"],
                                       ["Google OAuth", True, "private account"]]})

    writes = []

    def connections(route):
        value = route.request.post_data_json
        if value["action"] == "status":
            route.fulfill(json={"keys": {"gemini": any(v["action"] == "ai" for v in writes),
                                         "infercom": False}, "external": [],
                                "google": any(v["action"] == "google" for v in writes), "linked": False})
        else:
            writes.append(value)
            route.fulfill(json={"ok": True})

    view = {}
    def persist(route):
        if route.request.method == "POST":
            view.update(route.request.post_data_json)
        route.fulfill(json={"view":view})

    changes = []
    update_state = dict(version="0.1.0-beta.2", auto=False, beta=True, job="", checked=0,
                        history=[{"version": "0.1.0-beta.2"}])
    def respond_update(route):
        if route.request.method == "POST":
            body = route.request.post_data_json
            changes.append(body["action"])
            if body["action"] == "check":
                update_state["offer"] = dict(version="0.1.0-beta.3", size=50200000,
                                             notes={"en": "Better setup and recovery"})
            if body["action"] == "auto":
                update_state["auto"] = body["enabled"]
                update_state["days"] = body.get("days", 1)
            if body["action"] == "download":
                update_state["ready"] = True
            if body["action"] in ("install", "cancel"):
                update_state["queued"] = body["action"] == "install"
            if body["action"] == "skip":
                update_state["hidden"] = True
        route.fulfill(json=update_state)
    page.route("**/api/desktop/updates", respond_update)
    page.route("**/api/desktop/view", persist)
    page.route("**/api/desktop/connections", connections)
    page.route("**/api/desktop/diagnostics*", diagnostic)
    page.goto(url + "/#studio=" + token)
    tour = page.locator(".first-tour")
    check_demo(page)
    tour.get_by_text("Start tour", exact=True).click()
    expect(page.locator("#connections")).to_be_visible()
    tour.get_by_text("Show me", exact=True).click()
    expect(page.locator(".connection-tabs button").first).to_be_focused()
    tour.get_by_text("Next", exact=True).click()
    expect(page.locator(".search-profile")).to_be_visible()
    tour.get_by_text("Next", exact=True).click()
    tour.get_by_text("Show me", exact=True).click()
    expect(page.locator(".discovery input[type=search]")).to_be_focused()
    tour.get_by_text("Back", exact=True).click()
    expect(tour).to_contain_text("2 / 5")
    for step in (3, 4, 5):
        tour.get_by_text("Next", exact=True).click()
        expect(tour).to_contain_text(f"{step} / 5")
    with page.expect_response(lambda r: r.url.endswith("/desktop/view") and
                              r.request.method == "POST" and r.request.post_data_json.get("tour")==-1):
        tour.get_by_text("Finish", exact=True).click()
    page.reload()
    page.locator('[data-page="overview"]').click()
    expect(tour).to_have_count(0)
    guides = page.locator(".overview-guides button")
    expect(guides).to_have_text(["Try CareerOS", "Replay tour"])
    positions = guides.evaluate_all("""buttons => buttons.map(button => {
        const range = document.createRange();
        range.selectNodeContents(button.lastChild);
        const box = range.getBoundingClientRect();
        return box.y + box.height / 2;
    })""")
    assert abs(positions[0] - positions[1]) <= 1, positions
    check_demo(page)
    page.get_by_text("Replay tour", exact=True).click()
    tour.get_by_text("Skip tour", exact=True).click()
    assert not writes
    page.locator('[data-page="settings"]').click()
    expect(guides).to_have_count(0)
    setup = page.locator("#connections")
    setup.locator("select").select_option("gemini")
    setup.locator('input[type="password"]').fill("synthetic-key")
    setup.get_by_role("button", name="Save key").click()
    expect(setup.locator('input[type="password"]')).to_have_value("")
    expect(setup).to_contain_text("Key present")
    assert writes[0]["provider"] == "gemini"
    setup.get_by_role("button", name="Gmail", exact=True).click()
    upload = setup.locator('input[type="file"]')
    upload.set_input_files(dict(name="wrong.json", mimeType="application/json", buffer=b'{"web":{}}'))
    expect(setup.get_by_role("alert")).to_be_visible()
    assert len(writes) == 1
    page.once("dialog", lambda dialog: dialog.accept())
    upload.set_input_files(dict(name="client.json", mimeType="application/json", buffer=json.dumps({
        "installed":{"client_id":"test.apps.googleusercontent.com","client_secret":"demo","other":"ignore"}
    }).encode()))
    expect(setup).to_contain_text("Google client configured")
    assert set(writes[-1]) == {"action","owner","clientId","secret"}
    setup.get_by_role("button", name="MCP", exact=True).click()
    expect(setup.locator("textarea")).to_be_visible()
    panel = page.locator(".beta-feedback")
    panel.locator("summary").click()
    panel.get_by_text("Report a bug", exact=True).click()
    assert not probes
    panel.get_by_text("Include Python", exact=False).click()
    panel.get_by_text("Remove diagnostics", exact=True).wait_for()
    preview = panel.locator("textarea")
    assert json.loads(preview.input_value()) == {
        "format": 1, "type": "bug", "step": "launch", "issue": "error",
        "diagnostics": {"python": True, "scoring": False}}
    panel.get_by_text("Remove diagnostics", exact=True).click()
    assert "diagnostics" not in json.loads(preview.input_value())
    assert probes == ["GET"]
    assert not changes
    page.locator('[data-page="about"]').click()
    panel = page.locator(".updates")
    panel.get_by_role("checkbox").check()
    expect(panel.get_by_role("checkbox")).to_be_enabled()
    expect(panel.get_by_role("checkbox")).to_be_checked()
    panel.get_by_role("combobox").select_option("7")
    expect(panel.get_by_role("combobox")).to_be_enabled()
    expect(panel.get_by_role("combobox")).to_have_value("7")
    panel.get_by_role("button", name="What’s new").click()
    expect(panel.get_by_role("dialog")).to_contain_text("0.1.0-beta.2")
    page.keyboard.press("Escape")
    expect(panel.get_by_role("dialog")).to_have_count(0)
    panel.get_by_role("button", name="Check for updates").click()
    expect(panel).to_contain_text("Better setup and recovery")
    expect(panel.locator("a")).to_have_attribute("href", "https://kaidoqq.github.io/CareerOS/beta.html")
    page.locator('[data-page="overview"]').click()
    page.locator(".update-badge").click()
    panel.get_by_role("button", name="Select installer").click()
    panel.get_by_role("button", name="Install", exact=True).click()
    assert changes == ["auto", "auto", "check", "download"]
    panel.get_by_role("button", name="Install on quit").click()
    expect(panel).to_contain_text("confirm quit")
    panel.get_by_role("button", name="Cancel installation").click()
    panel.locator("summary").click()
    expect(panel.locator("article")).to_contain_text("0.1.0-beta.2")
    page.set_viewport_size({"width": 480, "height": 720})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    panel.get_by_role("button", name="Hide notification").click()
    page.locator('[data-page="overview"]').click()
    expect(page.locator(".update-badge")).to_have_count(0)
    assert changes == ["auto", "auto", "check", "download", "install", "cancel", "skip"]


def check_mail_review(page):
    approved = []
    classified = []
    reminders = [dict(id=41, subject="Reminder", recipient="test@example.org", attempted=1)]
    def fixture(route):
        if route.request.url.endswith("/monitor"):
            body = route.request.post_data_json
            if body.get("operation") == "snooze":
                assert body["id"] == 41
                reminders.clear()
            return route.fulfill(json=dict(minutes=0, days=7, items=reminders))
        if route.request.url.endswith("/reply-review"):
            body = route.request.post_data_json
            if body["operation"] == "pending":
                return route.fulfill(json={"items": [{"mid":"reply-42","address":"jobs@example.org"}]})
            classified.append(body)
            return route.fulfill(json={"ok":True})
        if route.request.url.endswith("/approve"):
            approved.append(route.request.post_data_json)
            return route.fulfill(json={"ok": True})
        if route.request.url.endswith("/preview"):
            return route.fulfill(json={"data":"JVBERi0xLjQ="})
        if route.request.url.endswith("/replies"):
            return route.fulfill(json={"added":0})
        assert route.request.url.endswith("/status")
        if approved:
            return route.fulfill(json=dict(address="user@example.org",metadata=True,items=[
                dict(id=42,state="sent",sender="user@example.org",recipient="jobs@example.org",
                     name="Example",subject="Test",has_thread=True,result="receipt",
                     outcomes="reply" if classified else "uncertain")]))
        items = [dict(id=i, name=f"Example {i}", sender="user@example.org", recipient=f"jobs{i}@example.org",
                      state="review", subject="Internship", body="Test only") for i in range(42, 54)]
        items[0].update(filename="CV.pdf", size=1024, digest="a"*64)
        return route.fulfill(json={"address": "user@example.org", "items": [] if approved else items})
    page.route("**/api/mail/*", fixture)
    page.get_by_text("Gmail", exact=True).click()
    page.get_by_text("Обновить Gmail", exact=True).click()
    page.get_by_role("button", name="Отложить на 3 дня").click()
    expect(page.get_by_text("Напоминаний пока нет.")).to_be_visible()
    upgrade = page.get_by_role("button", name="Включить проверку ответов")
    page.once("dialog", lambda dialog: dialog.dismiss())
    upgrade.click()
    page.get_by_role("button",name="На проверке").click()
    send = page.locator(".mail-queue .primary")
    expect(page.locator(".mail-queue pre")).to_have_count(12)
    expect(page.locator(".mail-queue pre").first).to_have_text("Test only")
    expect(send).to_be_disabled()
    page.get_by_text("Проверить CV · CV.pdf").click()
    expect(page.locator(".mail-queue iframe")).to_be_visible()
    page.get_by_text("Закрыть просмотр").click()
    for index in range(11):
        page.locator(".mail-queue input").nth(index).check()
    expect(send).to_be_enabled()
    expect(send).to_contain_text("11")
    page.once("dialog", lambda dialog: dialog.dismiss())
    send.click()
    assert not approved
    page.once("dialog", lambda dialog: dialog.accept())
    send.click()
    expect(page.locator(".mail-queue pre")).to_have_count(0)
    page.get_by_text("Отправленные", exact=True).click()
    page.get_by_text("Проверить ответы",exact=True).click()
    expect(page.get_by_text("Новых ответов нет",exact=False)).to_be_visible()
    page.get_by_text("Другие цепочки и спорные ответы").click()
    page.get_by_text("Уточнить тип ответа").click()
    answer = page.get_by_role("button", name="Ответ", exact=True)
    page.once("dialog", lambda dialog: dialog.dismiss())
    answer.click()
    assert not classified
    page.once("dialog", lambda dialog: dialog.accept())
    answer.click()
    expect(page.locator(".mail-tags").get_by_text("Ответ", exact=True)).to_be_visible()
    assert len(classified) == 1
    assert classified[0]["operation"] == "resolve" and classified[0]["confirmed"] is True
    assert classified[0]["kind"] == "reply" and classified[0]["mid"] == "reply-42"
    page.locator('[data-page="inbox"]').click()
    page.go_back()
    expect(page.locator(".mail-entry")).to_be_visible()
    page.go_forward()
    expect(page.locator('[data-page="inbox"]')).to_have_attribute("aria-current","page")
    assert approved[0]["attachments"] == {"42": "a"*64}
    assert len(approved) == 1 and approved[0]["ids"] == list(range(42, 53)) and approved[0]["confirmed"] is True


def check_workspace(page, url, token, core):
    page.goto(url + "/#studio=" + token, wait_until="domcontentloaded")
    sidebar = page.locator(".shell > aside")
    initial_bounds = sidebar.bounding_box()
    assert initial_bounds["width"] == 220
    page.locator('[data-page="overview"]').click()
    expect(page.locator(".metrics strong").first).to_have_text("1")
    expect(page.locator(".bars > div")).to_have_count(7)
    assert sidebar.bounding_box() == initial_bounds
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    assert sidebar.bounding_box() == initial_bounds
    page.locator('[data-page="pipeline"]').click()
    expect(page.locator(".pipeline button").first).to_contain_text("Python Engineer")
    assert sidebar.bounding_box() == initial_bounds
    page.locator('[data-page="discovery"]').click()
    expect(page.locator(".discovery article h2")).to_have_text("Python Engineer")
    signals = page.locator(".discovery details")
    expect(signals.first).to_be_visible(timeout=15000)
    signals.first.locator("summary").click()
    expect(signals.first.locator("p")).to_be_visible()
    page.locator('[data-page="assistant"]').click()
    page.get_by_label("Найти действие").fill("резюме")
    expect(page.locator(".narrow button.field")).to_have_count(1)
    page.locator('[data-page="about"]').click()
    expect(page.locator(".poster")).to_have_count(4)
    download = page.get_by_role("link", name="Скачать бета-версию CareerOS")
    expect(download).to_have_attribute("target", "_blank")
    beta_url = "https://kaidoqq.github.io/CareerOS/beta.html"
    expect(download).to_have_attribute("href", beta_url)
    expect(page.locator(".showcase a[href$='main.zip']")).to_have_count(1)
    page.context.route(beta_url, lambda route: route.fulfill(body="Beta fixture"))
    try:
        for keyboard in (False, True):
            with page.expect_popup() as popup:
                if keyboard:
                    download.press("Enter")
                else:
                    download.click()
            expect(popup.value).to_have_url(beta_url)
            popup.value.close()
    finally:
        page.context.unroute(beta_url)
    page.locator('[data-page="setup"]').click()
    page.get_by_label("Название профиля").fill("Test profile")
    page.get_by_text("Продолжить →").click()
    expect(page.get_by_text("Шаг 2 из 5")).to_be_visible()
    page.get_by_role("button", name="Гибрид", exact=True).click()
    expect(page.get_by_label("Города для гибридной работы")).to_be_visible()
    page.keyboard.press("Control+k")
    expect(page.locator("#inbox .toolbar input")).to_be_focused()
    page.get_by_role("button", name="Настройки", exact=True).click()
    feedback = page.locator(".beta-feedback")
    feedback.locator("summary").click()
    feedback.locator('input[type="checkbox"]').check()
    for result in feedback.locator("select").all():
        result.select_option("passed")
    preview = feedback.locator("textarea")
    from job_studio.beta import STEPS
    assert json.loads(preview.input_value()) == {
        "format": 1, "version": "0.1.0-beta.1", "checks": dict.fromkeys(STEPS, "passed")}
    feedback.locator("button").first.click()
    assert json.loads(preview.input_value()) == {
        "format": 1, "type": "bug", "step": "launch", "issue": "error"}
    feedback.locator("summary").click()
    panel = page.locator(".mcp-setup")
    panel.locator("summary").click()
    snippet = panel.locator("textarea")
    expect(snippet).to_have_value(re.compile(r"--read-only"))
    panel.get_by_role("button", name="Проверить MCP локально").click()
    expect(panel.get_by_role("status")).to_contain_text("· 5", timeout=40000)
    panel.locator("select").first.select_option("claude")
    expect(snippet).to_have_value(re.compile(r'"mcpServers"'))
    panel.locator("select").first.select_option("vscode")
    panel.locator("select").last.select_option("full")
    expect(snippet).to_have_value(re.compile(r'"servers"'))
    assert "--read-only" not in snippet.input_value()
    panel.locator("summary").click()
    profile = page.get_by_label("Подтверждённый опыт для генерации писем")
    bulk_filter = page.get_by_role("checkbox", name="Пропускать слабые совпадения", exact=False)
    expect(bulk_filter).not_to_be_checked()
    sources = page.get_by_label("Источники: название", exact=False)
    expect(sources).not_to_be_visible()
    page.get_by_text("Дополнительно · источники поиска", exact=True).click()
    expect(sources).to_be_visible()
    expect(sources).to_have_value("# Disabled | https://justjoin.it/jobs")
    sources.fill("# Disabled | https://justjoin.it/jobs\nEnabled | https://justjoin.it/jobs/python")
    bulk_filter.check()
    page.get_by_label("Если Career-Ops", exact=False).select_option("ask")
    profile.fill("Python and SQL")
    page.get_by_label("Целевые должности для Career-Ops", exact=False).fill("Python Engineer")
    page.get_by_label("Стиль письма").select_option("professional")
    page.get_by_role("button", name="Сохранить настройки").click()
    expect(page.get_by_text("Настройки сохранены", exact=True)).to_be_visible()
    assert core.settings()["prescore_failure"] == "ask"
    assert core.settings()["letter_style"] == "professional"
    assert [s["enabled"] for s in core.settings()["sources"]] == [False, True]
    page.get_by_role("button", name="Parse plus").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Parse plus")
    link = page.get_by_label("Ссылка на вакансию")
    link.fill("http://justjoin.it/job-offer/example")
    expect(link).to_have_accessible_description("Введите полную ссылку, начинающуюся с https://")
    for name in ("Разобрать и подготовить письмо", "Разобрать и начать отклик"):
        expect(page.get_by_role("button", name=name)).to_be_disabled()
    link.fill("https://justjoin.it/job-offer/example")
    expect(page.locator("#parse-url-error")).to_have_count(0)
    expect(page.get_by_role("button", name="Разобрать и подготовить письмо")).to_be_enabled()
    page.get_by_role("button", name="Вакансии", exact=True).click()
    market = page.locator(".market")
    market.locator(":scope > summary").click()
    expect(market.locator(".market-grid")).to_be_visible()
    market.get_by_role("button", name="План развития").click()
    plan = market.locator(".career-plan")
    expect(plan).to_contain_text("Kafka")
    market.locator(".market-filter summary").click()
    market.get_by_label("Должность", exact=True).fill("DO_NOT_APPLY")
    with page.expect_request("**/api/review/market") as pending_plan:
        plan.get_by_label("Часов в неделю").select_option("2")
    assert pending_plan.value.post_data_json["filters"] == {}
    market.get_by_label("Должность", exact=True).fill("")
    market.locator(".market-filter summary").click()
    practice = plan.get_by_role("checkbox").first
    expect(practice).to_be_enabled()
    practice.check()
    expect(practice).to_be_checked()
    market.get_by_role("button", name="Скрыть план").click()
    market.get_by_role("button", name="План развития").click()
    expect(practice).to_be_checked()
    writes = []
    def lose_ack(route):
        writes.append(route.fetch().status)
        route.fulfill(status=503, json={"error":"Lost acknowledgement"})
    page.route("**/api/review/practice", lose_ack)
    try:
        practice.click()
        expect(plan.get_by_role("alert")).to_contain_text("Сохранение не подтверждено")
        assert practice.evaluate("el => el.indeterminate")
        expect(practice).to_be_disabled()
        assert writes == [200]
    finally:
        page.unroute("**/api/review/practice", lose_ack)
    market.get_by_text("Обновить", exact=True).click()
    expect(practice).to_be_enabled()
    expect(practice).not_to_be_checked()
    practice.check()
    expect(practice).to_be_enabled()
    practice.uncheck()
    expect(practice).not_to_be_checked()
    market.get_by_role("button", name="Скрыть план").click()
    market.get_by_role("button", name="Зарплаты и компании").click()
    pay = market.locator(".pay-panel")
    expect(pay).to_contain_text("PLN / мес.")
    expect(pay).to_contain_text("gross · UoP")
    pay.get_by_label("Группировать зарплаты").select_option("company")
    expect(pay.locator(".pay-groups")).to_contain_text("Example")
    market.get_by_role("button", name="Скрыть зарплаты").click()
    expect(pay).to_have_count(0)
    market.get_by_text("Сравнить периоды", exact=True).click()
    expect(market.locator(".market-trends")).to_contain_text("Динамика спроса")
    expect(market.locator(".trend-periods section")).to_have_count(2)
    expect(market.locator(".trend-scroll").first).to_contain_text("Python")
    market.get_by_text("Скрыть динамику", exact=True).click()
    expect(market.locator(".market-trends")).to_have_count(0)
    market.get_by_text("Сравнить с профилем и CV", exact=True).click()
    expect(market.locator(".skill-gap")).to_contain_text("Покрытие требований")
    market.locator(".skill-gap summary").first.click()
    expect(market.locator(".skill-gap button.job").first).to_be_visible()
    market.locator(".market-filter summary").click()
    market.get_by_label("Должность", exact=True).fill("NO_RESULTS_SYNTHETIC")
    market.get_by_role("button", name="Применить", exact=True).click()
    expect(market.locator(".market-grid")).to_have_count(0)
    market.get_by_role("button", name="Сбросить", exact=True).click()
    expect(market.locator(".market-grid")).to_be_visible()
    market.locator(":scope > summary").click()
    adaptive = page.locator(".adaptive")
    adaptive.locator("summary").first.click()
    adaptive.get_by_text("Включить обучение", exact=True).click()
    expect(adaptive.get_by_text("Для старта", exact=False)).to_be_visible()
    adaptive.get_by_text("Интересно", exact=True).first.click()
    expect(adaptive.locator('[aria-pressed="true"]')).to_have_count(1)
    adaptive.get_by_text("Настройки и статистика").click()
    expect(adaptive.get_by_text("Интересно · 1", exact=False)).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    adaptive.get_by_text("Сбросить обучение").click()
    expect(adaptive.get_by_text("Включить обучение", exact=True)).to_be_visible()
    adaptive.locator("summary").first.click()
    page.get_by_role("button", name="Python Engineer", exact=False).click()
    expect(page.get_by_role("heading", name="Предварительная оценка", exact=False)).to_be_visible()
    apply = page.get_by_role("button", name="Откликнуться", exact=True)
    expect(apply).to_be_disabled()
    sent = page.get_by_text("Уже отправили через Gmail?", exact=True)
    sent.click()
    link_sent = page.get_by_role("button", name="Проверить и привязать")
    expect(link_sent).to_be_disabled()
    page.get_by_label("ID сообщения Gmail").fill("abc123456789")
    page.get_by_label("Email получателя", exact=True).fill("hr@example.org")
    expect(link_sent).to_be_enabled()
    sent.click()
    generate = page.get_by_role("button", name="Сгенерировать письмо", exact=True)
    comparison = page.locator(".detail .skill-comparison")
    expect(comparison).to_contain_text("Желательные")
    comparison.locator("summary").filter(has_text="Kafka").click()
    expect(comparison).to_contain_text("В доступных данных нет подтверждения опыта.")
    style = page.locator(".detail .letter-style select")
    expect(style).to_have_value("profile")
    style.select_option("custom")
    expect(generate).to_be_disabled()
    page.locator(".detail .letter-style textarea").fill("Short paragraphs")
    expect(generate).to_be_enabled()
    style.select_option("conversational")
    page.route("**/api/job/preview", lambda route: route.fulfill(status=400,json={"error":"Fixture error"}))
    generate.click()
    expect(page.locator(".detail [role=alert]")).to_contain_text("Fixture error")
    page.unroute("**/api/job/preview")
    expect(apply).to_be_disabled()
    letter = page.get_by_label("Черновик письма")
    history = page.locator(".job-history")
    history.locator("summary").click()
    expect(history).to_contain_text("Версия карточки")
    history.locator("summary").click()
    pending = []
    page.route("**/api/job/preview", lambda route: pending.append(route))
    with page.expect_request("**/api/job/preview"):
        generate.click()
    page.get_by_role("button", name="Остановить генерацию").click()
    expect(page.locator(".draft-preview")).to_have_count(0)
    expect(letter).to_have_value("")
    pending[0].abort()
    page.unroute("**/api/job/preview")
    page.route("**/api/job/preview", lambda route: route.fulfill(
        content_type="application/x-ndjson", body='{"delta":"incomplete"}\n'))
    generate.click()
    expect(page.locator(".detail [role=alert]")).to_contain_text("Поток прерван")
    expect(letter).to_have_value("")
    page.unroute("**/api/job/preview")
    def fixture_letter(route):
        args = route.request.post_data_json
        with patch.object(core, "complete_prompt", return_value="Generated fixture"):
            assert args["letter_style"] == "conversational"
            result = core.generate_one(args["id"], args["revision"], args["owner"],
                                       letter_style=args["letter_style"], on_delta=lambda text: None)
        route.fulfill(content_type="application/x-ndjson", body=json.dumps({"delta":"Generated"})+"\n"+json.dumps({"done":result})+"\n")
    page.route("**/api/job/preview", fixture_letter)
    generate.click()
    expect(page.locator(".draft-preview")).to_contain_text("Generated fixture")
    expect(letter).to_have_value("")
    letter.fill("Manual text")
    use = page.get_by_role("button", name="Использовать текст")
    expect(use).to_be_disabled()
    page.get_by_role("button", name="Оставить исходный текст").click()
    expect(letter).to_have_value("Manual text")
    generate.click()
    use.click()
    expect(letter).to_have_value("Generated fixture", timeout=10000)
    expect(apply).to_be_enabled()
    page.unroute("**/api/job/preview")
    letter.fill("First draft")
    expect(apply).to_be_enabled()
    with page.expect_response(lambda response: "/api/ui/activity" in response.url):
        page.get_by_role("button", name="Активность", exact=True).click()
    page.get_by_role("button", name="Вакансии", exact=True).click()
    expect(letter).to_have_value("First draft")
    page.get_by_role("button", name="Сохранить", exact=True).click()
    expect(page.get_by_text("Сохранено", exact=True)).to_be_visible()
    page.reload(wait_until="domcontentloaded")
    page.get_by_role("button", name="Python Engineer", exact=False).click()
    expect(letter).to_have_value("First draft")
    page.get_by_role("button", name="Настройки", exact=True).click()
    expect(profile).to_have_value("Python and SQL")
    page.get_by_role("button", name="Проверка фильтра").click()
    page.get_by_role("button", name="Начать проверку").click()
    review = page.get_by_role("region", name="Проверка фильтра")
    expect(review.get_by_text("Python Engineer", exact=True)).to_be_visible()
    expect(review.get_by_text("/ 5", exact=False)).to_have_count(0)
    review.get_by_role("button", name="Не уверен").click()
    expect(review.get_by_text("Проверка завершена")).to_be_visible()
    page.reload()
    page.get_by_role("button", name="Настройки", exact=True).click()
    expect(bulk_filter).to_be_checked()
    page.get_by_role("button", name="Проверка фильтра").click()
    expect(review.get_by_text("Проверка завершена")).to_be_visible()
    page.get_by_role("button", name="Вакансии", exact=True).click()
    page.get_by_role("button", name="Моё CV").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Текст CV").fill("Test Candidate\nPython and SQL")
    dialog.get_by_role("button", name="Сохранить CV").click()
    with page.expect_download() as downloaded:
        dialog.get_by_role("button", name="Скачать DOCX").click()
    assert downloaded.value.suggested_filename == "CV.docx"
    dialog.get_by_role("button", name="Закрыть").click()
    page.get_by_role("button", name="Python Engineer", exact=False).click()
    page.get_by_role("button", name="CV под вакансию").click()
    expect(dialog.get_by_label("Текст CV")).to_have_value("Test Candidate\nPython and SQL")
    pdf = dialog.get_by_role("button", name="Скачать PDF")
    expect(pdf).to_be_disabled()
    dialog.get_by_label("Текст CV").fill("Tailored Candidate")
    dialog.get_by_role("button", name="Сохранить CV").click()
    with page.expect_download(timeout=30000) as downloaded:
        pdf.click()
    from pypdf import PdfReader
    assert downloaded.value.suggested_filename.endswith("-v1.pdf")
    assert "Tailored Candidate" in PdfReader(downloaded.value.path()).pages[0].extract_text()
    dialog.get_by_role("button", name="Закрыть").click()
    page.get_by_role("button", name="Создать профиль").click()
    page.get_by_label("Имя профиля", exact=True).fill("Друг")
    expect(page.get_by_label("Подтверждённый опыт", exact=True)).to_have_value("")
    page.get_by_label("Фильтр заголовков", exact=False).fill("Rust")
    page.get_by_role("button", name="Сохранить профиль").click()
    expect(page.get_by_role("button", name="Python Engineer", exact=False)).to_have_count(0)
    expect(page.get_by_label("Профиль поиска")).to_have_value("2")
    requests = []
    def review_response(route):
        requests.append(route.request.post_data_json["owner"])
        if len(requests) == 1:
            route.fulfill(status=500, json={"error": "fixture error"})
        else:
            route.continue_()
    page.route("**/api/review/state", review_response)
    page.get_by_role("button", name="Настройки", exact=True).click()
    review.get_by_role("button", name="Обновить").click()
    expect(review.get_by_role("button", name="Начать проверку")).to_be_visible()
    assert requests == [2, 2], requests
    page.get_by_role("button", name="Вакансии", exact=True).click()
    page.get_by_label("Профиль поиска").select_option(label="Основной")
    expect(page.get_by_role("button", name="Python Engineer", exact=False)).to_be_visible()
    # Populate after calibration so this geometry fixture does not affect the review cohort.
    now = datetime.now(timezone.utc)
    for i, age in enumerate((0.2, 0.5, 2, 8)):
        core.put(dict(title=f"Fixture {i} Python developer for machine learning infrastructure",
                      company="Example long employer name", url=f"https://justjoin.it/job-offer/layout-{i}",
                      source="Fixture", location="Remote", description="Test",
                      published_at=(now-timedelta(days=age)).isoformat()))
    page.reload()
    page.get_by_label("Область поиска").select_option("all")
    page.get_by_label("Поиск", exact=True).fill("Fixture")
    fresh = page.get_by_label("Свежесть")
    cards = page.locator(".list .job")
    fresh.select_option("1")
    expect(cards).to_have_count(2)
    fresh.select_option("7")
    expect(cards).to_have_count(3)
    fresh.select_option("")
    expect(cards).to_have_count(5)
    page.set_viewport_size({"width": 375, "height": 667})
    previous_bottom = 0
    for card in cards.all():
        bounds = card.bounding_box()
        assert bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= 376, bounds
        assert bounds["y"] >= previous_bottom, bounds
        previous_bottom = bounds["y"] + bounds["height"]
        for child in card.locator(".job-title, .muted").all():
            box = child.bounding_box()
            assert box and box["height"] > 0 and box["y"] >= bounds["y"] and box["y"] + box["height"] <= previous_bottom, (bounds, box)
    cards.filter(has_text="Fixture 3 Python developer").click()
    expect(page.locator(".detail")).to_contain_text("Fixture 3 Python developer")
    page.get_by_role("button", name="Настройки", exact=True).click()
    search = page.get_by_label("Ссылка на поиск вакансий LinkedIn")
    fixture_url = "https://www.linkedin.com/jobs/search/?keywords=Backend&location=Poland"
    search.fill(fixture_url)
    def linkedin_response(route):
        assert route.request.post_data_json["url"] == fixture_url
        route.fulfill(json={"found": 2, "added": 1, "existing": 1})
    page.route("**/api/linkedin/search", linkedin_response)
    page.get_by_role("button", name="Собрать с сайта LinkedIn").click()
    expect(page.get_by_text("Найдено на странице: 2. Добавлено: 1. Уже в списке: 1.")).to_be_visible()
    for suffix in ("", "?reads=legacy"):
        page.evaluate("localStorage.setItem('reviewOwner', '9999')")
        page.goto(url + "/" + suffix)
        expect(page.get_by_label("Профиль поиска")).to_have_value("1")
        assert page.evaluate("localStorage.getItem('reviewOwner')") is None


def measure_search(page, field, cards, query):
    field.focus()
    times = []
    for _ in range(30):
        times.append(page.evaluate("""async () => {
          const input = document.activeElement;
          const start = performance.now();
          const ready = new Promise(resolve => {
            const observer = new MutationObserver(() => {
              if (document.querySelectorAll('.list .job').length === 20) {
                observer.disconnect();
                document.querySelector('.list .job').getBoundingClientRect();
                resolve(performance.now() - start);
              }
            });
            observer.observe(document.querySelector('.list'), {childList:true});
            setTimeout(() => {observer.disconnect(); resolve(-1)}, 5000);
          });
          Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, '');
          input.dispatchEvent(new Event('input',{bubbles:true}));
          return ready;
        }"""))
        assert times[-1] >= 0
        expect(field).to_be_focused()
        if len(times) < 30:
            field.fill(query)
            expect(cards).to_have_count(1)
    return times


def check_pagination(page, url, core):
    cards = page.locator(".list .job")
    from benchmarks.list_pages import seed
    with core.connect() as db:
        seed(db, 1995)
    page.goto(url + "/")
    page.get_by_label("Область поиска").select_option("all")
    expect(cards).to_have_count(20)
    field = page.get_by_label("Поиск", exact=True)
    # Complete a superseded request after the current result is already visible.
    page.evaluate("""() => {
      const original = window.fetch;
      window.fetch = function(url, options) {
        if (String(url).includes('ui/vacancies?') && new URL(url, location.href).searchParams.get('query') === 'delayed') {
          window.fetch = original;
          return new Promise((_, reject) => {
            window.finishOld = () => {
              if (!options.signal.aborted) throw Error('stale request was not cancelled');
              reject(new TypeError('cancelled response'));
            };
          });
        }
        return original.call(this, url, options);
      };
    }""")
    field.fill("delayed")
    page.wait_for_function("typeof window.finishOld === 'function'", timeout=5000)
    field.fill("Engineer Example")
    expect(cards).to_have_count(1)
    page.evaluate("window.finishOld()")
    cards.first.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".detail")).to_contain_text("Python Engineer")
    times = measure_search(page, field, cards, "Engineer Example")
    nodes = page.locator("*").count()
    print("2000 jobs, cards", cards.count(), "DOM", nodes, "p95 ms", sorted(times)[28])
    assert nodes <= 1200
    page.get_by_role("button", name="Дальше", exact=True).click()
    expect(page.get_by_text("21–40 из 2000")).to_be_visible()
    expect(page.locator(".detail")).to_contain_text("Python Engineer")
    page.get_by_role("button", name="Назад", exact=True).click()
    expect(page.get_by_text("1–20 из 2000")).to_be_visible()
    page.set_viewport_size({"width": 900, "height": 900})
    page.evaluate("document.body.style.zoom='200%'")
    expect(cards).to_have_count(20)
    assert cards.evaluate_all("""items => items.every((el,i) =>
        !i || el.getBoundingClientRect().top >= items[i-1].getBoundingClientRect().bottom)""")


if __name__ == "__main__":
    test_browser()
