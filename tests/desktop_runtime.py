"""Run with python -m tests.desktop_runtime [desktop/out/runtime/runtime.exe]."""
import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from unittest.mock import patch
from urllib.parse import urlsplit

from mcp import ClientSession, StdioServerParameters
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


async def check_mcp(env):
    params = StdioServerParameters(command=COMMAND[0], args=COMMAND[1:]+["--mcp"], env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        result = await client.call_tool("studio_status", {})
        assert not result.isError and result.content


def run(base):
    data = base / "CareerOS/workspace"
    env = dict(os.environ, LOCALAPPDATA=str(base), JOB_STUDIO_DATA=str(base/"decoy"),
               CAREEROS_BACKUP_KEY_FILE=str(base/"key"))
    subprocess.run(COMMAND+["--new"], env=env, check=True)
    with patch.object(core, "DATA", data):
        core.put(dict(title="Python Engineer", company="Fixture", location="Remote",
                      url="https://example.org/job", source="Fixture", description="Offline"))
    asyncio.run(check_mcp(env))
    with service(env) as (proc, url):
        asyncio.run(check_mcp(env))
        with service(env) as (_, second):
            assert urlsplit(url).port == urlsplit(second).port and url != second
        with sync_playwright() as pw:
            browser = launch_browser(pw)
            page = browser.new_page()
            page.goto(url)
            page.locator('[data-page="inbox"]').click(timeout=7000)
            for path, body in (("save", {"text": "Offline CV", "revision": 0}), ("pdf", {"revision": 1})):
                response = page.evaluate("""async ([path, data]) => {
                    const res = await fetch('/api/cv/'+path, {method:'POST',
                      headers:{'Content-Type':'application/json','X-Studio-Token':sessionStorage.studioToken},
                      body:JSON.stringify(data)});
                    return res.json();
                }""", [path, body])
                assert "error" not in response, response.get("error")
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
            proc.kill()
            proc.wait()
            with socket.socket() as busy:
                busy.bind(("127.0.0.1", urlsplit(url).port))
                busy.listen()
                with service(env) as (_, fresh):
                    assert urlsplit(fresh).port != urlsplit(url).port
                    page = browser.new_page()
                    page.goto(fresh)
                    expect(page.locator("#inbox .toolbar input")).to_have_value("Python")
                    expect(page.get_by_label("Черновик письма")).to_have_value("Offline draft")
            browser.close()
    assert not (base/"decoy").exists()
    print("Desktop recovery and MCP passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        run(Path(temp))
