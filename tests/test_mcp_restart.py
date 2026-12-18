"""Only loopback fixtures, no real applications or account data."""
import asyncio
import json
import os
from collections import Counter
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import AsyncMock, patch

from job_studio import mcp_server, mcp_stdio, server


class RestartTests(unittest.TestCase):
    def setUp(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = data / "endpoint.json"
        self.enterContext(patch.object(mcp_server, "DATA", data))
        self.new = self.start(server.Handler, server.TOKEN)

    def start(self, handler, token):
        service = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=service.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(service.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(service.shutdown)
        return dict(url=f"http://127.0.0.1:{service.server_port}", token=token,
                    tools=mcp_server.TOOL_VERSION)

    def test_long_lived_stdio_reads_new_endpoint(self):
        from benchmarks.m0 import Client
        from job_studio.mcp_client import ENTRY

        def endpoint(label):
            class Fixture(server.Handler):
                def do_GET(handler):
                    if handler.headers.get("X-Studio-Token") != label:
                        return handler.reply({"error": "Forbidden"}, 403)
                    handler.reply({"instance": label})
            return self.start(Fixture, label)

        metrics = dict(mcp_bytes=0, tools=Counter(), latencies=[])
        with patch.dict(os.environ, JOB_STUDIO_DATA=str(self.file.parent), PYTHON_DOTENV_DISABLED="1"):
            with Client(metrics, args=[str(ENTRY)]) as client:
                for label in ("first", "second"):
                    self.file.write_text(json.dumps(endpoint(label)))
                    self.assertEqual(client.call("studio_status"), {"instance": label})

    def test_changed_token_and_port_during_read(self):
        def rotate(handler):
            self.file.write_text(json.dumps(self.new))
            handler.reply({"error": "Forbidden"}, 403)

        class Previous(server.Handler):
            do_GET = rotate

        self.file.write_text(json.dumps(self.start(Previous, "old")))
        self.assertEqual(mcp_server.request("/api/health")["service"], "job-studio")

    def test_lost_post_is_never_replayed(self):
        received = []

        class Drop(BaseHTTPRequestHandler):
            def do_POST(handler):
                received.append(handler.path)
                self.file.write_text(json.dumps(self.new))
                handler.close_connection = True

        self.file.write_text(json.dumps(self.start(Drop, "old")))
        with patch.object(mcp_server, "_exchange", wraps=mcp_server._exchange) as calls:
            with self.assertRaisesRegex(ValueError, "Outcome unknown"):
                mcp_server.request("/fixture", {})
            self.assertEqual(calls.call_count, 1)
        self.assertEqual(received, ["/fixture"])
        self.assertEqual(mcp_server.request("/api/health")["service"], "job-studio")

    def test_catalog_refresh_requires_relisting(self):
        async def scenario():
            self.file.write_text(json.dumps(self.new))
            catalog = mcp_stdio.Catalog(mcp_server.mcp, "old", self.file)
            session = AsyncMock()
            with self.assertRaisesRegex(ValueError, "No operation"):
                await catalog.call("start_application", {"job_id": "unused"}, session)
            session.send_tool_list_changed.assert_awaited_once()
            with self.assertRaisesRegex(ValueError, "tools/list"):
                await catalog.call("studio_status", {}, session)
            self.assertIn("studio_status", {tool.name for tool in await catalog.tools()})
            self.assertFalse(catalog.needs_list)
            self.file.write_text(json.dumps(dict(self.new, tools="different checkout")))
            with self.assertRaisesRegex(ValueError, "installations differ"):
                await catalog.tools()

        asyncio.run(scenario())
