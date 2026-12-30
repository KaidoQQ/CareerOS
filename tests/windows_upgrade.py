"""Destructive installation checks on an empty hosted Windows runner only."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def install(path, expected=0):
    result = subprocess.run([str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"], timeout=180)
    if result.returncode != expected:
        raise RuntimeError(f"Expected setup exit {expected}, got {result.returncode}")


async def blocked(runtime, setup):
    params = StdioServerParameters(command=str(runtime), args=["--mcp-read-only"])
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        for attempt in range(2):
            assert not (await client.call_tool("studio_status", {})).isError
            if not attempt:
                await asyncio.to_thread(install, setup, 7)
    print("Active MCP blocked setup and remained responsive")


def main(base):
    if os.name != "nt" or os.getenv("RUNNER_ENVIRONMENT") != "github-hosted" or os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Requires disposable Windows runner")
    local = Path(os.environ["LOCALAPPDATA"])
    app = local / "Programs/CareerOS"
    data = local / "CareerOS/workspace"
    if app.exists() or data.parent.exists():
        raise RuntimeError("Expected an empty runner")
    old, new = [f"{base}-beta.{n}" for n in (2, 3)]
    def setup(version):
        return Path(os.environ["RUNNER_TEMP"]) / f"CareerOS-{version}-windows-x64.exe"
    def digest(path):
        return hashlib.sha256(path.read_bytes()).digest()
    runtime = app / "runtime/runtime.exe"
    config = runtime.parent / "_internal/desktop/tauri.conf.json"
    install(setup(old))
    subprocess.run([runtime, "--new"], check=True, timeout=90)
    assert json.loads(config.read_text("utf8"))["version"] == old
    db = data / "jobs.sqlite3"
    before = digest(runtime)
    asyncio.run(blocked(runtime, setup(new)))
    assert digest(runtime) == before and not (data / "upgrade.json").exists()
    time.sleep(2)
    original = digest(db)
    install(setup(new))
    assert digest(runtime) != before and digest(db) == original
    assert json.loads(config.read_text("utf8"))["version"] == new
    checkpoint = json.loads((data / "upgrade.json").read_text("utf8"))
    assert checkpoint["previous"] == old and checkpoint["target"] == new
    subprocess.run([runtime, "--doctor"], check=True, timeout=120)
    print(f"Upgrade {old} to {new} preserved SQLite and created a verified checkpoint")


if __name__ == "__main__":
    main(sys.argv[1])
