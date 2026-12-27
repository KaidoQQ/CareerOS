import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import AsyncMock, Mock, patch

from job_studio import core, mcp_setup, mcp_stdio
from job_studio.account_worker import allowed


class SetupTests(unittest.TestCase):
    def test_client_formats_and_workspace(self):
        with patch.object(core, "DATA", Path("test path/данные")), \
                patch.object(mcp_setup.sys, "executable", "Test App/python.exe"):
            def config(client):
                return mcp_setup.handle("config", {"client": client, "mode": "read"}, False)["config"]
            codex = tomllib.loads(config("codex"))["mcp_servers"]["job_studio"]
            self.assertEqual(json.loads(config("claude"))["mcpServers"]["job_studio"], codex)
            self.assertEqual(json.loads(config("vscode"))["servers"]["job_studio"], dict(codex, type="stdio"))
            self.assertEqual(codex["args"][-1], "--read-only")
            self.assertEqual(codex["env"], {"JOB_STUDIO_DATA": str(core.DATA), "PYTHON_DOTENV_DISABLED":"1"})
            self.assertTrue(Path(codex["command"]).is_absolute())

    def test_packaged_runtime_has_no_workspace_or_secrets(self):
        with patch.object(mcp_setup.sys, "frozen", True, create=True):
            for mode, flag in (("read", "--mcp-read-only"), ("full", "--mcp")):
                config = mcp_setup.handle("config", {"client":"codex","mode":mode}, True)
                server = tomllib.loads(config["config"])["mcp_servers"]["job_studio"]
                self.assertEqual(server["args"], [flag])
                self.assertEqual(set(server), {"command", "args"})

    def test_unknown_options_and_managed_clients(self):
        for changes in ({"mode":"custom"}, {"command":"other"}, {"args":[]}, {"client":"external"}):
            with self.assertRaises(ValueError):
                mcp_setup.handle("check", {"client":"codex","mode":"read", **changes}, False)
        for action in ("config","check"):
            self.assertFalse(allowed("admin", "POST", "/api/mcp-setup/" + action, {}))

    def test_probe_errors_are_sanitized(self):
        with patch.object(mcp_setup, "probe", AsyncMock(side_effect=RuntimeError("private"))):
            self.assertEqual(mcp_setup.handle("check", {"client":"codex","mode":"read"}, False),
                             {"errorCode":"launch"})


class CatalogRights(unittest.IsolatedAsyncioTestCase):
    async def test_hidden_and_denied_even_by_direct_call(self):
        adapter = Mock()
        adapter.call_tool = AsyncMock()
        tools = [Mock() for _ in range(2)]
        tools[0].name, tools[1].name = "studio_status", "start_application"
        adapter.list_tools = AsyncMock(return_value=tools)
        with tempfile.TemporaryDirectory() as folder:
            catalog = mcp_stdio.Catalog(adapter, "test", Path(folder)/"endpoint.json", read_only=True)
            self.assertEqual(await catalog.tools(), tools[:1])
            with self.assertRaises(ValueError):
                await catalog.call("start_application", {}, None)
            adapter.call_tool.assert_not_called()
            await catalog.call("studio_status", {}, None)
            adapter.call_tool.assert_awaited_once()
