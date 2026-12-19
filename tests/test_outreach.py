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

    def test_ranked_domains_and_expiry(self):
        with core.connect() as db:
            db.execute("UPDATE jobs SET description=?, url=? WHERE company='Acme Lab'",
                       ("https://random.example https://bücher.example jobs@acme.example", "https://careers.acme.example/1"))
            db.execute("UPDATE jobs SET expires_at='2001-01-01' WHERE company!='Acme Lab'")
        result = self.call("detail", id=self.cid)
        first = result["domains"][0]
        self.assertEqual(first["url"], "https://acme.example")
        self.assertTrue(first["brand"])
        self.assertTrue(any(e["expired"] for e in first["evidence"]))
        self.assertIn("https://xn--bcher-kva.example", result["candidates"])
        self.assertTrue(all(e["job_id"] for e in first["evidence"]))

    def test_external_redirect_not_followed(self):
        with patch.object(company_sites, "fetch", return_value=(None, "https://elsewhere.example")) as fetch:
            with self.assertRaises(ValueError):
                company_sites.scan("https://acme.example")
            self.assertEqual(fetch.call_count, 1)

    def test_scores(self):
        core.save_settings({"profile": "Python SQL Flask", "prescore_roles": "Python"})
        with core.connect() as db:
            db.execute("UPDATE jobs SET title='Junior Python', description='SQL Flask', work_mode='remote'")
            db.execute("UPDATE jobs SET title='Python intern' WHERE company='Acme Labs'")
        rows = self.call("list", ranked=True)["items"]
        self.assertEqual(rows[0]["rating"]["score"], 100)
        preferred = self.call("list", ranked=True, internships=True)["items"]
        self.assertEqual(preferred[0]["name"], "Acme Labs")
        self.assertEqual(preferred, self.call("list", ranked=True, internships=True)["items"])
        with core.connect() as db:
            db.execute("UPDATE jobs SET expires_at='2000-01-01'")
        self.assertEqual(self.call("detail", id=self.cid)["rating"]["score"], 0)

    def test_versions_and_profiles(self):
        core.save_settings({"profile": "Private first profile"})
        filter_review.save_profile(1, {"name":"Other", "profile":"Private second profile"}, create=True)
        first = self.call("draft", id=self.cid)
        second = self.call("draft", 2, id=self.cid)
        self.assertNotEqual(first["version"], second["version"])
        with self.assertRaises(ValueError):
            self.call("draft", id=self.cid, mode="edit", text="old", revision=0)
        edited = self.call("draft", id=self.cid, mode="edit", text="updated", revision=first["revision"])
        self.assertEqual(self.call("detail", id=self.cid)["draft"], edited)
        core.save_settings({"profile":"Changed first"})
        self.assertTrue(self.call("detail", id=self.cid)["draft"]["stale"])
        self.assertEqual(self.call("detail", 2, id=self.cid)["draft"], second)

    def test_provider_reuse_and_conflict(self):
        core.save_settings({"profile": "Approved fact"})
        with patch.object(core, "complete_prompt", return_value="Sample letter") as ai:
            result = self.call("draft", id=self.cid, mode="ai")
            self.assertEqual(result, self.call("draft", id=self.cid, mode="ai"))
            self.assertEqual(ai.call_count, 1)
            self.assertIn("Approved fact", ai.call_args.args[0])
        def change(*args):
            core.save_settings({"profile": "new profile"})
            return "obsolete draft"
        with patch.object(core, "complete_prompt", side_effect=change):
            with self.assertRaises(ValueError):
                self.call("draft", id=self.cid, mode="ai", revision=result["revision"], internships=True)
        self.assertEqual(self.call("detail", id=self.cid)["draft"]["body"], "Sample letter")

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
        for tool, field in [(mcp_server.list_vacancies, "jobs"), (mcp_server.search_vacancies, "jobs"),
                            (mcp_server.list_companies, "items"), (mcp_server.score_companies, "items"),
                            (mcp_server.outreach_queue_status, "items")]:
            with self.subTest(tool=tool.__name__):
                args = {} if field == "jobs" else {"owner":1}
                original = tool(**args)
                result = tool(layout="rows", **args)
                columns = result.pop("columns")
                result[field] = [dict(zip(columns, row)) for row in result.pop("rows")]
                self.assertEqual(original, result)
        core.save_settings({"profile":"Verified profile"})
        page = mcp_server.score_companies(1, limit=1)
        self.assertEqual(page["next_offset"], 1)
        self.assertNotIn("profiles", page)
        item = page["items"][0]
        self.assertNotIn("website", item)
        self.assertEqual(set(item["rating"]), {"score", "allowed", "job_id"})
        self.assertIsNone(mcp_server.score_companies(1, offset=page["next_offset"])["next_offset"])
        with self.assertRaisesRegex(ValueError, "authorization"):
            mcp_server.analyze_company(1, self.cid)
        with self.assertRaisesRegex(ValueError, "authorization"):
            mcp_server.find_company_contacts(1, self.cid, "https://acme.example")
        with self.assertRaisesRegex(ValueError, "authorization"):
            mcp_server.prepare_outreach_draft(1, self.cid, mode="ai")
        with patch.object(core, "complete_prompt", return_value="Advisory only") as ai:
            self.assertEqual(mcp_server.analyze_company(1,self.cid,authorized=True)["advice"], "Advisory only")
            self.assertIn("Verified profile", ai.call_args.args[0])
        self.assertEqual(mcp_server.prepare_outreach_draft(1,self.cid)["mode"], "local")
        with patch.object(outreach, "detail", side_effect=AssertionError("Unexpected full card")):
            recorded = mcp_server.record_company_activity(1, self.cid, 0, "saved")
        self.assertEqual(recorded, dict(id=self.cid, state="saved", revision=1))
        with patch.object(company_sites, "scan", return_value=[]):
            mcp_server.find_company_contacts(1, self.cid, "https://acme.example", authorized=True)
        self.assertEqual(mcp_server.company_detail(1, self.cid)["events"][0]["state"], "saved")

    def test_merge_and_inverse(self):
        filter_review.save_profile(1, {"name":"Second"}, create=True)
        other = self.call("list")["items"][1]
        args = dict(id=self.cid, other=other["id"], name=other["name"], confirmed=True)
        self.call("record", 2, id=other["id"], revision=0, state="contacted", note="private")
        self.call("identity", operation="merge", **args)
        self.assertEqual(self.call("discover")["total"],1)
        self.assertEqual(self.call("list", query="Labs")["items"][0]["jobs"],3)
        self.assertEqual(self.call("detail", id=self.cid)["events"],[])
        self.assertEqual(self.call("detail",2,id=self.cid)["events"][0]["note"],"private")
        with self.assertRaises(ValueError):
            self.call("identity", operation="merge", **args)
        self.call("identity", operation="unmerge", **args)
        self.assertEqual(self.call("detail",2,id=self.cid)["events"],[])
        self.assertEqual(self.call("detail",2,id=other["id"])["events"][0]["note"],"private")
        self.assertEqual(self.call("list")["total"],2)

    def test_split_survives_import(self):
        job = self.call("sources",id=self.cid)["items"][0]["id"]
        args = dict(id=self.cid,job=job,confirmed=True)
        result = self.call("identity",operation="split",name="Acme Lab",**args)
        self.assertEqual(self.call("discover")["total"],3)
        self.assertEqual(len(self.call("detail",id=self.cid)["jobs"]),1)
        self.assertEqual(self.call("detail",id=result["other"])["jobs"][0]["id"],job)
        self.call("record",id=result["other"],state="saved",revision=0,note="retained")
        self.call("identity",operation="restore",**args)
        self.assertEqual(self.call("discover")["total"],2)
        detail = self.call("detail",id=self.cid)
        self.assertEqual(len(detail["jobs"]),2)
        self.assertEqual(detail["events"][0]["note"],"retained")

    def test_reuse_directory_connection_across_profiles(self):
        filter_review.save_profile(1, {"name":"Second"}, create=True)
        self.call("record",id=self.cid,state="saved",revision=0)
        with core.connect() as db:
            for owner, expected in ((1,1),(2,0),(1,1)):
                page = outreach.listing(db,owner,dict(ranked=True,state="saved"))
                self.assertEqual(page["total"],expected)

    def test_agent_permission_required_before_effect(self):
        from job_studio import outreach_api
        with patch.object(company_sites, "fetch") as fetch, patch.object(core,"complete_prompt") as ai:
            for action in ("scan","analysis","draft","replies"):
                for permission in (False, None, "yes", 1):
                    with self.assertRaisesRegex(ValueError,"authorization"):
                        outreach_api.handle(action,dict(owner=1,id=1,mode="ai",authorized=permission))
            fetch.assert_not_called()
            ai.assert_not_called()

    def test_deep_contact_scan(self):
        posting = "https://acme.example/join-us/engineer"
        def fake(url, deadline):
            if url == posting:
                return (b'<a href="mailto:hello%40acme.example?subject=Test">Apply</a> '
                        b'jane@acme.example <a href="https://other.example/jobs">Jobs</a>'), None
            return b'<a href="/join-us/engineer">Role</a> grow@acme.example', None
        with patch.object(company_sites, "fetch", side_effect=fake) as fetch:
            result = self.call("scan", id=self.cid, website=posting+"?foo=1#test")
            self.assertEqual(fetch.call_args_list[0].args[0],posting)
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(result["contacts"],[dict(email="hello@acme.example",source=posting),
                dict(email="grow@acme.example",source="https://acme.example/")])
            self.assertEqual(len(company_sites.scan("https://acme.example")),2)
        with patch.object(company_sites,"fetch",return_value=(b"",None)) as fetch:
            company_sites.scan("https://acme.example",[posting,"https://other.example/jobs"])
            self.assertEqual([x.args[0] for x in fetch.call_args_list],["https://acme.example/",posting])
