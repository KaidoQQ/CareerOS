import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from job_studio import company_sites, core, filter_review, outreach, server, mcp_server


class OutreachTests(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for mod in (core, mcp_server):
            self.enterContext(patch.object(mod, "DATA", path))
        for i, company in enumerate(("Acme Lab", " ACME  lab ", "Acme Labs", "Unknown")):
            core.put(dict(title="Engineer", company=company, location="", source="Fixture",
                          url=f"https://justjoin.it/job-offer/{i}",
                          description="https://justjoin.it/something https://acme.example/jobs"))
        self.discovery = self.call("discover")
        self.cid = self.call("list")["items"][0]["id"]

    def call(self, action, owner=1, **body):
        return outreach.handle(action, dict(owner=owner, **body))

    def test_import_idempotent(self):
        self.assertEqual(self.discovery, dict(added=2, total=2, linked=3))
        self.assertEqual(self.call("discover")["added"], 0)
        self.assertEqual(self.call("list", query="ACME", limit=1)["items"][0]["jobs"], 2)
        self.assertEqual(self.call("list", offset=1)["items"][0]["name"], "Acme Labs")
        self.assertEqual(self.call("detail", id=self.cid)["candidates"], ["https://acme.example"])

    def test_separate_profiles(self):
        filter_review.save_profile(1, {"name": "Second"}, create=True)
        self.call("record", id=self.cid, state="contacted", revision=0, note="private")
        self.call("discover")
        self.assertEqual(self.call("list", state="contacted")["total"], 1)
        self.assertEqual(self.call("list", 2, state="contacted")["total"], 0)
        self.assertEqual(self.call("detail", 2, id=self.cid)["events"], [])
        self.call("record", 2, id=self.cid, state="saved", revision=0)
        self.assertEqual(self.call("detail", id=self.cid)["events"][0]["note"], "private")
        with self.assertRaises(ValueError):
            self.call("record", id=self.cid, state="contacted", revision=1)

    def test_conflict(self):
        def change(_):
            try:
                self.call("record", id=self.cid, state="saved", revision=0)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(change, range(2)), [True, False])

    def test_invalid_inputs(self):
        for args in [dict(owner=True), dict(owner=999), dict(limit=51), dict(offset=-1), dict(state="sent")]:
            with self.assertRaises(ValueError):
                self.call("list", **args)

    def test_public_contacts(self):
        def fake(url, deadline):
            if url.endswith("/careers"):
                return b'<a href="mailto:jobs@acme.example">Jobs</a> jane@acme.example info@evil.example', None
            return b'<a href="/careers">Jobs</a><a href="https://evil.example/contact">Contact</a>', None
        with patch.object(company_sites, "fetch", side_effect=fake) as fetch:
            data = self.call("scan", id=self.cid, website="https://acme.example")
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(data["contacts"], [dict(email="jobs@acme.example", source="https://acme.example/careers")])
        self.assertEqual(self.call("detail", id=self.cid)["contacts"], data["contacts"])

    def test_reject_private_and_board(self):
        for url in ("file:///abc", "https://127.0.0.1", "https://a.traffit.com", "https://x@y.example"):
            with self.assertRaises(ValueError):
                company_sites.site(url)
        with patch("socket.getaddrinfo", return_value=[(2, 1, 0, "", ("127.0.0.1",443))]), patch("socket.create_connection") as connect:
            with self.assertRaises(ValueError):
                company_sites.scan("https://acme.example")
            connect.assert_not_called()

    def test_mcp_http(self):
        http = server.StudioServer(("127.0.0.1", 0), server.Handler)
        core.write_config(core.DATA / "endpoint.json",
                          {"url": f"http://127.0.0.1:{http.server_port}", "token": server.TOKEN})
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(http.shutdown)
        self.assertEqual(mcp_server.discover_companies(1)["added"], 0)
        self.assertEqual(mcp_server.list_companies(1)["total"], 2)
        mcp_server.record_company_activity(1, self.cid, 0, "saved")
        with patch.object(company_sites, "scan", return_value=[]):
            mcp_server.find_company_contacts(1, self.cid, "https://acme.example")
        self.assertEqual(mcp_server.company_detail(1, self.cid)["events"][0]["state"], "saved")
