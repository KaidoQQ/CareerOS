"""Offline UI check for cross-thread attribution and uncertain replies."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from .support import launch_browser


def run():
    with tempfile.TemporaryDirectory() as folder, subprocess.Popen(
        [sys.executable, "-m", "job_studio.server", "--no-browser"],
        stdout=subprocess.PIPE, text=True, env=dict(os.environ, JOB_STUDIO_DATA=folder,
                                                   PYTHON_DOTENV_DISABLED="1")
    ) as server:
        try:
            url = server.stdout.readline().strip()
            token = json.loads(Path(folder, "endpoint.json").read_text())["token"]
            with sync_playwright() as pw:
                browser = launch_browser(pw)
                page = browser.new_page(viewport={"width":390, "height":844})
                actions = []

                def route(r):
                    body = r.request.post_data_json
                    if r.request.url.endswith("/status"):
                        return r.fulfill(json=dict(address="user@example.org", metadata=True, items=[
                            dict(id=42, state="sent", sender="user@example.org", recipient="jobs@example.org",
                                 name="Example", subject="Test", has_thread=True, outcomes="uncertain")]))
                    assert r.request.url.endswith("/reply-review")
                    assert body["id"] == 42 and body["confirmed"]
                    actions.append(body["operation"])
                    if body["operation"] in ("topics", "correct"):
                        return r.fulfill(json=dict(items=[dict(mid="example", kind="reply",
                            topic=body.get("topic", "unknown"), revision=int("topic" in body))]))
                    if body["operation"] in ("scan", "pending"):
                        return r.fulfill(json=dict(items=[dict(mid="fixture", date=1700000000000,
                            address="hr@example.org", reason="domain", kind="reply")]))
                    return r.fulfill(json={"added":1})

                page.route("**/api/mail/*", route)
                page.goto(url + "/#studio=" + token)
                page.locator('[data-page="outreach"]').click()
                page.get_by_text("Отправленные", exact=True).click()
                page.get_by_text("Другие цепочки и спорные ответы").click()
                click = lambda name: page.get_by_role("button", name=name, exact=True).click(timeout=5000)
                click("Проверить другие цепочки")
                expect(page.get_by_text("hr@example.org", exact=True)).to_be_visible()
                page.once("dialog", lambda d: d.dismiss())
                click("Ответ")
                assert actions == ["scan"]
                page.once("dialog", lambda d: d.accept())
                click("Ответ")
                expect(page.get_by_text("Результат сохранён")).to_be_visible()
                click("Уточнить тип ответа")
                page.once("dialog", lambda d: d.accept())
                click("Автоответ")
                expect(page.get_by_text("Результат сохранён")).to_be_visible()
                assert actions == ["scan", "link", "pending", "resolve"]
                click("Категории ответов")
                field = page.get_by_label("Категория ответа example")
                field.select_option("interview")
                page.once("dialog", lambda d: d.accept())
                click("Сохранить категорию")
                expect(page.get_by_text("Вручную", exact=False).first).to_be_visible()
                expect(field).to_have_value("interview")
                assert actions[-2:] == ["topics", "correct"]
                page.get_by_role("button", name="Календарь", exact=True).click()
                expect(page.get_by_role("button", name="Подключить календарь")).to_be_visible()
                holds = []
                writes = []

                def calendar(r):
                    op = r.request.url.split("/")[-1]
                    fields = r.request.post_data_json
                    interval = dict(start="2028-05-01T10:00:00+00:00", end="2028-05-01T10:30:00+00:00")
                    if op == "status":
                        return r.fulfill(json=dict(address="user@example.org", holds=holds))
                    if op == "check":
                        return r.fulfill(json=dict(**interval, free=True, localStart="12:00", localEnd="12:30"))
                    assert fields["confirmed"]
                    writes.append(op)
                    if op == "create":
                        assert fields["expected"].endswith("T10:00:00+00:00")
                        holds.append(dict(id="test", state="confirmed", **interval))
                        return r.fulfill(json=dict(id="test", state="confirmed"))
                    assert op == "cancel" and fields["id"] == "test"
                    holds.clear()
                    return r.fulfill(json=dict(state="cancelled"))

                page.route("**/api/calendar/*", calendar)
                click("Обновить календарь")
                page.locator(".calendar input[type=datetime-local]").fill("2028-05-01T12:00")
                page.get_by_label("Часовой пояс IANA").fill("Europe/Warsaw")
                click("Проверить занятость")
                page.once("dialog", lambda d: d.dismiss())
                click("Добавить в CareerOS Calendar")
                assert not writes
                page.once("dialog", lambda d: d.accept())
                click("Добавить в CareerOS Calendar")
                expect(page.get_by_text("Встреча подтверждена")).to_be_visible()
                page.once("dialog", lambda d: d.accept())
                click("Отменить встречу")
                expect(page.get_by_text("Встреча отменена")).to_be_visible()
                assert writes == ["create", "cancel"]
                def interview(r):
                    op = r.request.url.split("/")[-1]
                    fields = r.request.post_data_json
                    if op == "extract":
                        return r.continue_()
                    if op == "prepare":
                        return r.fulfill(json=dict(free=True, draft="Hello fixture", calendar="user@example.org"))
                    if op == "list":
                        return r.fulfill(json=dict(items=[dict(id=1,mid="a1",name="Example",checked=100)]))
                    if op == "target":
                        return r.fulfill(json=dict(sender="user@example.org",recipient="hr@example.org",subject="Interview"))
                    assert op == "send" and fields["confirmed"] and fields["body"] == "Edited"
                    writes.append(op)
                    return r.fulfill(json=dict(receipt="sent123"))

                page.route("**/api/interview/*", interview)
                page.locator(".interview summary").click()
                page.get_by_label("Интервалы приглашения").fill("2035-05-01 12:00–12:30 Europe/Warsaw")
                click("Найти интервалы")
                page.locator(".interview").get_by_role("button", name="Проверить занятость").click(timeout=5000)
                page.get_by_label("Черновик подтверждения").fill("Edited")
                click("Загрузить ответы Gmail")
                page.get_by_label("Ответ работодателя", exact=True).select_option("a1")
                page.once("dialog", lambda d: d.dismiss())
                click("Отправить подтверждение")
                assert writes == ["create", "cancel"]
                page.once("dialog", lambda d: d.accept())
                click("Отправить подтверждение")
                expect(page.get_by_text("Отправка подтверждена Gmail")).to_be_visible()
                assert writes == ["create", "cancel", "send"]
                page.once("dialog", lambda d: d.accept())
                click("Создать встречу отдельно")
                expect(page.locator(".interview")).to_contain_text("Встреча подтверждена")
                assert writes == ["create", "cancel", "send", "create"]
                browser.close()
        finally:
            server.terminate()


if __name__ == "__main__":
    run()
