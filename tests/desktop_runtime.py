"""Run with python -m tests.desktop_runtime [desktop/out/runtime/runtime.exe]."""
import asyncio
from contextlib import contextmanager, closing
import sqlite3
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.parse import urlsplit

from mcp import ClientSession, StdioServerParameters
from filelock import FileLock
from mcp.client.stdio import stdio_client
from playwright.sync_api import sync_playwright, expect
from job_studio import core
from tests.browser.support import launch_browser

COMMAND = [str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 else [sys.executable, "desktop/runtime.py"]


@contextmanager
def service(env):
    child = subprocess.Popen(COMMAND, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        child.stdin.write("START\n")
        child.stdin.flush()
        line = child.stdout.readline()
        assert line.startswith("{"), "no startup handshake"
        msg = json.loads(line)
        assert msg["pid"] == child.pid and msg["protocol"] == 1
        yield child, msg["launch"]
    finally:
        child.stdin.close()
        try:
            child.wait(12)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise


async def check_mcp(env, read_only=False):
    flag = "--mcp-read-only" if read_only else "--mcp"
    params = StdioServerParameters(command=COMMAND[0], args=COMMAND[1:]+[flag], env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        names = {tool.name for tool in (await client.list_tools()).tools}
        if read_only:
            assert names == {"studio_status", "list_vacancies", "get_vacancy", "job_card", "list_search_profiles"}
            assert (await client.call_tool("stop_collection", {})).isError
        else:
            assert {"studio_status", "list_vacancies", "recent_events"} <= names
        result = await client.call_tool("studio_status", {})
        assert not result.isError and result.content
        listing = await client.call_tool("list_vacancies", {"query": "Python Engineer", "limit": 1})
        assert not listing.isError and "Python Engineer" in listing.content[0].text
        invalid = await client.call_tool("list_vacancies", {"limit": 0})
        assert invalid.isError
        assert not (await client.call_tool("studio_status", {})).isError


def check_worker(data, page, post):
    """Reproduce a frozen spawn while the desktop shell still holds stdin open."""
    pdf = data / "fixture.pdf"
    pdf.write_bytes(b"%PDF")
    (data / "applicant.json").write_text(json.dumps(dict(
        first_name="Offline", last_name="Test", email="test@example.org", cv_path=str(pdf))))
    with patch.object(core, "DATA", data):
        core.put(dict(title="Worker", company="Fixture", location="", url="http://127.0.0.1:1/test",
                      source="Fixture", description="x" * 64000))
        with core.connect() as db:
            db.execute("UPDATE jobs SET draft='Test' WHERE title='Worker'")
            key = db.execute("SELECT id FROM jobs WHERE title='Worker'").fetchone()[0]
    locks = data / "chrome_profiles"
    locks.mkdir(exist_ok=True)
    # Prevent any real navigation, even if cancellation is delayed.
    with FileLock(locks / "job_studio_applications.lock", timeout=1):
        post("apply", {"id": key})
        with closing(sqlite3.connect(data / "jobs.sqlite3")) as db:
            end = time.monotonic() + 35
            while not db.execute("SELECT 1 FROM application_events WHERE job_id=? AND state='starting'",
                                 (key,)).fetchone():
                assert time.monotonic() < end, "Worker never reached driver initialisation"
                time.sleep(.1)
            post("apply/cancel", {"id": key})
            end = time.monotonic() + 12
            while page.evaluate("""async () => {
                const state = await (await fetch('/api/state',{headers:{'X-Studio-Token':sessionStorage.studioToken}})).json();
                return state.application.running;
            }"""):
                assert time.monotonic() < end, "Cancelled worker still running"
                time.sleep(.15)
            outcome = db.execute("SELECT state,message FROM applications WHERE job_id=?", (key,)).fetchone()
            assert outcome[0] == "cancelled", outcome


def run(base):
    data = base / "CareerOS/workspace"
    env = dict(os.environ, LOCALAPPDATA=str(base), JOB_STUDIO_DATA=str(base/"decoy"),
               CAREEROS_BACKUP_KEY_FILE=str(base/"key"))
    subprocess.run(COMMAND+["--new"], env=env, check=True)
    with patch.object(core, "DATA", data):
        core.put(dict(title="Python Engineer", company="Fixture", location="Remote",
                      url="https://justjoin.it/job-offer/careeros-fixture", source="Fixture", description="Offline"))
        with core.connect() as db:
            db.execute("UPDATE jobs SET draft='Fixture letter'")
            job = db.execute("SELECT id, url FROM jobs").fetchone()
    asyncio.run(check_mcp(env))
    with service(env) as (proc, url):
        asyncio.run(check_mcp(env))
        asyncio.run(check_mcp(env, read_only=True))
        with service(env) as (_, second):
            assert urlsplit(url).port == urlsplit(second).port and url != second
        with sync_playwright() as pw:
            browser = launch_browser(pw)
            page = browser.new_page()
            page.goto(url)
            page.locator('[data-page="about"]').click(timeout=10000)
            updates = page.locator(".updates")
            expect(updates.get_by_role("button", name="Проверить обновления")).to_be_visible(timeout=10000)
            expect(updates.get_by_role("checkbox")).not_to_be_checked()
            updates.locator("summary").click()
            expect(updates.locator("article").first).to_be_visible()
            page.locator('[data-page="overview"]').click(timeout=10000)
            page.get_by_role("button", name="Попробовать CareerOS", exact=True).click()
            demo = page.locator("dialog.demo-workspace")
            expect(demo).to_contain_text("Pineworks")
            demo.get_by_role("button", name="Выйти из демо").click()
            expect(demo).to_have_count(0)
            page.locator('[data-page="settings"]').click()
            connections = page.locator("#connections")
            expect(connections.locator('input[type="password"]')).to_be_visible(timeout=10000)
            connections.get_by_role("button", name="MCP", exact=True).click()
            panel = page.locator(".mcp-setup")
            expect(panel.locator("textarea")).not_to_have_value("")
            assert "--mcp-read-only" in panel.locator("textarea").input_value()
            panel.locator("select").last.select_option("full")
            panel.locator("button.primary").click()
            expect(panel.get_by_role("status")).to_be_visible(timeout=40000)
            page.locator('[data-page="diagnostics"]').click(timeout=10000)
            expect(page.locator(".desktop-checks")).to_contain_text("Playwright")
            for width in (480, 320, 240):
                page.set_viewport_size({"width":width, "height":600})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
            page.set_viewport_size({"width":1280, "height":820})
            page.locator('[data-page="inbox"]').click(timeout=7000)

            def post(path, body):
                result = page.evaluate("""async ([path, data]) => {
                    const res = await fetch('/api/'+path, {method:'POST',
                      headers:{'Content-Type':'application/json','X-Studio-Token':sessionStorage.studioToken},
                      body:JSON.stringify(data)});
                    return res.json();
                }""", [path, body])
                assert "error" not in result, result.get("error")
                return result

            assert post("schedule", dict(owner=1, operation="set", confirmed=True, zone="UTC",
                                         days=[1, 3], at="09:30"))["enabled"]
            assert not post("schedule", dict(owner=1, operation="disable", confirmed=True))["enabled"]
            assert post("parse-plus", dict(url=job[1], apply=False))["ok"]
            page.wait_for_function("""async id => {
                const state = await (await fetch('/api/state',{headers:{'X-Studio-Token':sessionStorage.studioToken}})).json();
                return !state.parse_plus.running && state.parse_plus.job_id === id;
            }""", arg=job[0], timeout=8000)
            for path, body in (("save", {"text": "Offline CV", "revision": 0}), ("pdf", {"revision": 1})):
                response = post("cv/"+path, body)
            assert response["base64"].startswith("JVBER")
            page.locator("#inbox .toolbar input").fill("Python")
            page.get_by_role("button", name="Python Engineer").first.click(timeout=6500)
            page.get_by_label("Черновик письма").fill("Offline draft", timeout=6000)
            for _ in range(60):
                saved = data/"desktop-view.json"
                if saved.exists() and "Offline draft" in saved.read_text("utf8"):
                    break
                page.wait_for_timeout(100)
            else:
                raise AssertionError("Desktop snapshot missing")
            # Durable boundaries immediately before a simulated transport failure.
            with closing(sqlite3.connect(data/"jobs.sqlite3")) as db:
                db.execute("INSERT INTO mail_queue(owner,company,state) VALUES(1,7,'sending')")
                db.execute("INSERT INTO applications VALUES(?, 'submitting', '', ?, 1)", tuple(job))
                db.commit()
                db.execute("UPDATE jobs SET title='Incomplete collection'")
                proc.kill()
                proc.wait()
                db.rollback()
            with socket.socket() as busy:
                busy.bind(("127.0.0.1", urlsplit(url).port))
                busy.listen()
                with service(env) as (_, fresh):
                    assert urlsplit(fresh).port != urlsplit(url).port
                    with closing(sqlite3.connect(data/"jobs.sqlite3")) as db:
                        assert db.execute("SELECT state FROM mail_queue").fetchall() == [("unknown",)]
                        assert db.execute("SELECT state FROM applications").fetchall() == [("uncertain",)]
                        assert db.execute("SELECT title FROM jobs").fetchone()[0] == "Python Engineer"
                    page = browser.new_page()
                    page.goto(fresh)
                    expect(page.locator("#inbox .toolbar input")).to_have_value("Python")
                    expect(page.get_by_label("Черновик письма")).to_have_value("Offline draft")
                    if os.name == "nt":
                        check_worker(data, page, post)
            browser.close()
    assert not (base/"decoy").exists()
    print("Desktop recovery and MCP passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        run(Path(temp))
