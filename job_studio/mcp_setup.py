"""Local configuration templates and a bounded stdio check of this installation."""
import asyncio
import json
import os
from pathlib import Path
import sys
import threading

from . import core

_check_lock = threading.Lock()


def launch_spec(desktop, read_only):
    command = str(Path(sys.executable).absolute())
    if desktop:
        args = [] if getattr(sys, "frozen", False) else [str(core.ROOT / "desktop/runtime.py")]
        args.append("--mcp-read-only" if read_only else "--mcp")
        return dict(command=command, args=args)
    if getattr(sys, "frozen", False):
        raise ValueError("MCP is unavailable in the preview")
    entry = Path(__file__).with_name("mcp_entry.py").resolve(strict=True)
    return dict(command=command, args=[str(entry)] + (["--read-only"] if read_only else []),
                env={"JOB_STUDIO_DATA": str(core.DATA), "PYTHON_DOTENV_DISABLED": "1"})


def template(spec, client):
    def dump(item):
        return json.dumps(item, ensure_ascii=False)

    if client == "codex":
        lines = ["[mcp_servers.job_studio]", "command = " + dump(spec["command"]),
                 "args = " + dump(spec["args"])]
        if spec.get("env"):
            lines.extend(["", "[mcp_servers.job_studio.env]"])
            lines.extend(f"{key} = {dump(value)}" for key, value in spec["env"].items())
        return "\n".join(lines)
    if client == "vscode":
        data = {"servers": {"job_studio": {"type": "stdio", **spec}}}
    elif client == "claude":
        data = {"mcpServers": {"job_studio": spec}}
    else:
        raise ValueError("Unknown client")
    return json.dumps(data, ensure_ascii=False, indent=2)


async def probe(spec, read_only):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from .mcp_stdio import READ_TOOLS

    params = StdioServerParameters(**spec)
    async with asyncio.timeout(30):
        with open(os.devnull, "w") as log:
            async with stdio_client(params, errlog=log) as streams, ClientSession(*streams) as session:
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}
                if (read_only and names != READ_TOOLS) or not READ_TOOLS.issubset(names):
                    return {"errorCode": "catalog"}
                if not read_only and "start_application" not in names:
                    return {"errorCode": "catalog"}
                status = await session.call_tool("studio_status", {})
                if status.isError:
                    return {"errorCode": "workspace"}
                return {"count": len(names)}


def handle(action, value, desktop):
    if set(value) != {"client", "mode"} or value["mode"] not in ("read", "full"):
        raise ValueError("Invalid MCP options")
    read_only = value["mode"] == "read"
    spec = launch_spec(desktop, read_only)
    config = template(spec, value["client"])
    if action == "config":
        return {"config": config, "desktop": desktop}
    if action != "check":
        raise ValueError("Unknown MCP action")
    if not _check_lock.acquire(blocking=False):
        return {"errorCode": "busy"}
    try:
        return asyncio.run(probe(spec, read_only))
    except Exception:
        # Never pass subprocess output, local endpoints or workspace content to the UI.
        return {"errorCode": "launch"}
    finally:
        _check_lock.release()
