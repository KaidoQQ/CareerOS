"""C19/C22. Offline fixtures only, isolated from the active workspace."""
import json
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import httpx

from job_studio import backup, core, filter_review, mcp_server, outreach, schedule, server
from job_studio.company_sources import imports


def stamp(iso):
    return int(datetime.fromisoformat(iso + "+00:00").timestamp())


class Fixtures(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(core, "DATA", folder))
        filter_review.save_profile(1, {"name": "Other", "keywords": "golang"}, create=True)
        self.enterContext(patch.object(core, "generate", side_effect=AssertionError))
        self.enterContext(patch.object(core.Runner, "draft_new", side_effect=AssertionError))


class ScheduleTests(Fixtures):
    now = stamp("2026-03-23T07:00")
    config = dict(owner=2, operation="set", confirmed=True, at="09:00", zone="Europe/Warsaw", days=[1, 3])

    def test_collection_only_busy_hold_and_restart(self):
        core.save_settings({"sources": [dict(name="Example", url="https://jobs.ashbyhq.com/example")]})
        self.assertFalse(schedule.handle({"owner": 2})["enabled"])
        slot = schedule.handle(self.config, now=self.now)["due"]
        self.assertEqual(slot, self.now + 3600)
        runner = core.Runner()
        self.assertFalse(schedule.tick(runner, now=slot-1))
        self.assertTrue(runner.reserve())
        self.assertFalse(schedule.tick(runner, now=slot))
        runner.release()
        hold = core.DATA / backup.HOLD
        hold.touch()
        self.assertFalse(schedule.tick(runner, now=slot))
        hold.unlink()
        feed = [dict(title=title, company="Studio", source="Test", description="Test", location="",
                     url="https://jobs.ashbyhq.com/example/" + str(i))
                for i, title in enumerate(["Python developer", "Golang engineer"])]
        with patch.object(core, "public_feed", return_value=feed) as provider:
            self.assertTrue(schedule.tick(runner, now=slot+30))
            self.assertFalse(schedule.tick(core.Runner(), now=slot+90))
            provider.assert_called_once()
        info = schedule.handle(dict(owner=2))
        self.assertEqual((info["outcome"], info["added"], info["last_slot"]), ("done", 1, slot))
        self.assertFalse(schedule.handle(dict(owner=1))["enabled"])
        with core.connect() as db:
            self.assertEqual(tuple(db.execute("SELECT title,draft FROM jobs").fetchone()), ("Golang engineer", ""))
        disabled = schedule.handle(dict(owner=2, operation="disable", confirmed=True))
        self.assertFalse(disabled["enabled"])
        self.assertFalse(schedule.tick(runner, now=info["due"]))

    def test_expired_slot_does_not_consume_todays_grace(self):
        slot = schedule.handle(self.config, now=self.now)["due"]
        current = slot + 2 * 86400
        runner = core.Runner()
        self.assertTrue(schedule.tick(runner, now=current+10))
        record = schedule.handle(dict(owner=2))
        self.assertEqual((record["outcome"], record["due"]), ("missed", current))
        with patch.object(core, "settings", return_value=dict(core.DEFAULT, sources=[])):
            self.assertTrue(schedule.tick(runner, now=current+10))
        self.assertFalse(runner.lock.locked())

    def test_interruption_after_claim_does_not_repeat(self):
        slot = schedule.handle(self.config, now=self.now)["due"]
        with patch.object(schedule, "finish", side_effect=OSError), \
                patch.object(core, "settings", return_value=dict(core.DEFAULT, sources=[])):
            with self.assertRaises(OSError):
                schedule.tick(core.Runner(), now=slot)
        schedule.recover()
        self.assertEqual(schedule.handle({"owner":2})["outcome"], "interrupted")
        self.assertFalse(schedule.tick(core.Runner(), now=slot+1))

    def test_weekly_clock_changes(self):
        def sunday(now):
            return schedule.next_slot(stamp(now), "02:30", "Europe/Warsaw", [7])
        self.assertEqual(sunday("2026-03-28T00:00"), stamp("2026-04-05T00:30"))
        self.assertEqual(sunday("2026-10-24T00:00"), stamp("2026-10-25T00:30"))
        self.assertEqual(sunday("2026-10-25T00:45"), stamp("2026-11-01T01:30"))

    def test_validation(self):
        for key, value in [("owner", True), ("owner", 9), ("days", []), ("days", [True]),
                           ("days", [1,1]), ("zone", "../UTC"), ("at", "25:31"), ("confirmed", 1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                schedule.handle({**self.config, key:value})


class ImportTests(Fixtures):
    def call(self, operation, owner=1, **body):
        return outreach.handle("import", dict(operation=operation, owner=owner, **body))

    def test_jsonld_reversible_idempotent_cross_profile(self):
        doc = {"@graph": [{"@type":"WebSite"}, {"@type":"JobPosting", "hiringOrganization":{
            "name":"Acme", "sameAs":"https://acme.example/jobs?track=123"}}]}
        def preview(owner):
            return self.call("preview", owner, source="jsonld", text=json.dumps(doc))["preview"]
        token = preview(1)
        self.assertEqual(outreach.handle("list", {"owner":1})["total"], 0)
        with self.assertRaises(ValueError):
            self.call("commit", 2, preview=token, confirmed=True)
        with self.assertRaises(ValueError):
            self.call("commit", preview=token)
        batch = self.call("commit", preview=token, confirmed=True)["batch"]
        self.assertEqual(self.call("commit", preview=preview(1), confirmed=True), dict(batch=batch,added=0))
        self.assertEqual(self.call("history")["items"][0]["source"], "jsonld")
        self.assertEqual(self.call("commit", 2, preview=preview(2), confirmed=True)["added"], 0)
        self.assertEqual(self.call("undo", batch=batch, confirmed=True)["removed"], 0)
        self.assertEqual(outreach.handle("detail", {"owner":2,"id":1})["imported"], ["https://acme.example/jobs"])

    def test_untrusted_input_and_expiry(self):
        for text in ['[{"name":"=calc"}]', '[{"name":"A","website":"http://localhost"}]', '[1]', '{}']:
            with self.assertRaises(ValueError):
                self.call("preview", source="json", text=text)
        preview = self.call("preview", source="json", text=json.dumps([dict(name=str(i)) for i in range(26)]))
        self.assertEqual(preview["next_offset"], 25)
        self.assertEqual(self.call("page", preview=preview["preview"], offset=25)["items"], [dict(name="25", website="")])
        with patch.object(imports, "TTL", -1):
            expired = self.call("preview", source="csv", text="name,website\nAcme,")
        with self.assertRaises(ValueError):
            self.call("commit", preview=expired["preview"], confirmed=True)

    def test_remote_requires_consent_and_filters_locally(self):
        with patch.object(httpx, "stream") as stream:
            with self.assertRaises(ValueError):
                self.call("preview", source="arbeitnow")
            stream.assert_not_called()
            response = stream.return_value.__enter__.return_value
            response.iter_bytes.return_value = [json.dumps({"data":[
                dict(company_name="One", remote=True, title="Python Developer"),
                dict(company_name="Two", remote=False, title="Python Developer"),
                dict(company_name="Three", remote=True, title="Sales")]}).encode()]
            result = self.call("preview", source="arbeitnow", authorized=True, query="python", remote=True)
            self.assertEqual(result["items"], [dict(name="One", website="")])
            self.assertEqual(stream.call_args.kwargs["params"], {"page":1})
            self.assertFalse(stream.call_args.kwargs["follow_redirects"])

    def test_mcp_http_bridge(self):
        service = server.StudioServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=service.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(service.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(service.shutdown)
        (core.DATA / "endpoint.json").write_text(json.dumps(dict(
            url=f"http://127.0.0.1:{service.server_port}", token=server.TOKEN)))
        with patch.object(mcp_server, "DATA", core.DATA):
            self.assertFalse(mcp_server.collection_schedule(1)["enabled"])
            active = mcp_server.collection_schedule(1, "set", "09:00", "UTC", [1], True)
            self.assertTrue(active["enabled"])
            self.assertFalse(mcp_server.collection_schedule(1, "disable", confirmed=True)["enabled"])
            row = mcp_server.company_import(1, "preview", source="json", text='[{"name":"Test"}]')
            saved = mcp_server.company_import(1, "commit", preview=row["preview"], confirmed=True)
            self.assertEqual(saved["added"], 1)
