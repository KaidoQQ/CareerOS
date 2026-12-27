"""Keep one stdio session while the local HTTP service restarts."""
import asyncio
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.stdio import stdio_server

from .endpoint import read_endpoint, tool_version

READ_TOOLS = frozenset({"studio_status", "list_search_profiles", "list_vacancies", "get_vacancy", "job_card"})


def _installed_adapter():
    # Only import the packaged sibling. Never load a path from endpoint.json.
    spec = spec_from_file_location("job_studio.mcp_server", Path(__file__).with_name("mcp_server.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Catalog:
    def __init__(self, adapter, version, file, *, read_only=False):
        self.read_only = read_only
        self.adapter = adapter
        self.version = version
        self.file = file
        self.needs_list = False

    def refresh(self):
        version = read_endpoint(self.file).get("tools")
        if not version or version == self.version:
            return False
        if version != tool_version():
            raise ValueError("Studio and MCP installations differ. Restart both from the same checkout.")
        updated = _installed_adapter()
        if updated.TOOL_VERSION != version:
            raise ValueError("Studio changed during update. Restart the MCP client.")
        self.adapter = updated.mcp
        self.version = version
        self.needs_list = True
        return True

    async def tools(self):
        self.refresh()
        tools = await self.adapter.list_tools()
        self.needs_list = False
        return [tool for tool in tools if tool.name in READ_TOOLS] if self.read_only else tools

    async def call(self, name, arguments, session):
        if self.read_only and name not in READ_TOOLS:
            raise ValueError("This CareerOS MCP session is read-only")
        if self.refresh():
            await session.send_tool_list_changed()
            raise ValueError("Studio tools changed. Refresh tools/list. No operation was started.")
        if self.needs_list:
            raise ValueError("Refresh tools/list or restart the MCP client before continuing.")
        return await self.adapter.call_tool(name, arguments)


async def serve(catalog):
    server = Server("Job Studio", instructions=catalog.adapter.instructions)
    server.list_tools()(catalog.tools)

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        return await catalog.call(name, arguments, server.request_context.session)

    options = server.create_initialization_options(NotificationOptions(tools_changed=True))
    options_io = {}
    import sys
    if getattr(sys, "frozen", False):
        # The bootloader flushes the original streams at exit. Keep their buffers open.
        import anyio
        import os
        options_io = {name: anyio.wrap_file(os.fdopen(stream.fileno(), mode, encoding="utf-8", closefd=False))
                      for name, stream, mode in (("stdin", sys.stdin, "r"), ("stdout", sys.stdout, "w"))}
    async with stdio_server(**options_io) as streams:
        await server.run(*streams, options)


def run(adapter, version, file, *, read_only=False):
    asyncio.run(serve(Catalog(adapter, version, file, read_only=read_only)))
