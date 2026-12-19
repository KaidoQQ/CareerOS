"""Offline contracts covering legacy data, idempotency and profile isolation."""
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from job_studio import attempts, core, filter_review, outreach, server


def call(action, owner=1, **fields):
    return outreach.handle("career-" + action, dict(owner=owner, **fields))


class CareerTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        filter_review.save_profile(1, {"name":"Other"}, create=True)
        with core.connect() as db:
            outreach.install(db, 1)
            attempts.ensure_schema(db)
            db.execute("INSERT INTO outreach_companies(id,name,identity) VALUES(1,'Acme','acme')")
            db.execute("""INSERT INTO jobs(id,title,company,created,status)
                VALUES('j','Engineer','Acme','2025-01-01T00:00:00Z','new')""")
            db.execute("INSERT INTO outreach_sources(job_id,company,applied) VALUES('j',1,0)")

    def send(self, job="j", owner=1, company=1):
        with core.connect() as db:
            revision = db.execute("""INSERT INTO outreach_drafts(owner,company,version,mode,body,evidence,created)
                VALUES(?,?,'v','local','secret-text',?,1735689601)""",
                (owner,company,json.dumps(dict(job_id=job)))).lastrowid
            key = db.execute("""INSERT INTO mail_queue(owner,company,revision,state,attempted,recipient)
                VALUES(?,?,?,'sent',1735689610,'private@example.org')""",(owner,company,revision)).lastrowid
            db.execute("""INSERT INTO outreach_events(owner,company,state,note,created)
                VALUES(?,?,'contacted','Gmail · private@example.org',1735689610)""", (owner,company))
        return key

    def test_one_opportunity_two_channels_and_outcomes(self):
        key = self.send()
        with core.connect() as db:
            db.execute("INSERT INTO applications VALUES('j','submitted','private','',1735689605)")
            db.execute("UPDATE jobs SET status='applied'")
            db.execute("INSERT INTO mail_replies VALUES(?,'private-id','reply',1735689620)", (key,))
            db.execute("""INSERT INTO outreach_events(owner,company,state,note,created)
                VALUES(1,1,'replied',?,1735689620),(1,1,'offer','',1735689640)""", (f"Gmail · #{key}",))
        history = call("history")
        self.assertEqual(call("history"), history)
        self.assertNotIn("private", json.dumps(history))
        self.assertNotIn("secret-text", json.dumps(history))
        self.assertEqual([r["kind"] for r in history["items"]], ["offer","reply","sent","submitted","found"])
        self.assertEqual({r["opportunity"] for r in history["items"]}, {"job:j"})
        self.assertEqual(history["items"][0]["previous"], "replied")
        counts = call("funnel", start="2025-01-01", end="2025-01-01", timezone="UTC")
        self.assertEqual(counts["total"], 1)
        self.assertEqual(counts["reached"]["applied"], 1)
        self.assertEqual(counts["reached"]["interview"], 0)
        self.assertEqual(counts["current"]["offer"], 1)
        rates = {(r["from"],r["to"]):r["percent"] for r in counts["conversions"]}
        self.assertEqual(rates["applied","offer"], 100)
        self.assertIsNone(rates["interview","offer"])
        self.assertEqual(call("funnel", start="2025-01-02", end="2025-01-02")["total"], 0)

    def test_general_mail_and_other_profile(self):
        self.send(None, 2)
        self.assertEqual(call("opportunities", 2)["items"][0]["opportunity"], "company:1")
        self.assertEqual(call("history", 2)["total"], 1)
        self.assertEqual(call("history", 1)["total"], 1)
        self.assertEqual(call("funnel", 1)["reached"]["applied"], 0)
        self.assertEqual(call("funnel", 2)["reached"]["applied"], 1)
        self.assertEqual(call("funnel", 2)["reached"]["found"], 0)
        with self.assertRaises(ValueError):
            call("history", 99)

    def test_manual_revision_replay_and_late_message(self):
        key = self.send()
        item = call("opportunities")["items"][0]
        body = dict(opportunity="job:j", stage="offer", revision=item["revision"], request_id="fixture_01")
        result = call("stage", **body)
        self.assertTrue(call("stage", **body)["replay"])
        with self.assertRaises(ValueError):
            call("stage", **dict(body, stage="saved"))
        with self.assertRaises(ValueError):
            call("stage", **dict(body, request_id="fixture_02"))
        with core.connect() as db:
            db.execute("INSERT INTO mail_replies VALUES(?,'later','reply',?)", (key, result["item"]["last_at"]+0.001))
        item = call("opportunities")["items"][0]
        self.assertEqual(item["stage"], "offer")
        self.assertEqual(call("history")["items"][0]["previous"], "offer")
        self.assertEqual(call("history")["items"][0]["stage"], "offer")
        self.assertEqual(call("funnel")["reached"]["replied"], 1)
        self.assertEqual(call("history", 2)["total"], 0)

    def test_ambiguous_company_results_never_fan_out(self):
        self.send()
        with core.connect() as db:
            db.execute("INSERT INTO jobs(id,created,status) VALUES('k','2025-01-01','new')")
            db.execute("INSERT INTO outreach_sources(job_id,company,applied) VALUES('k',1,1)")
            db.execute("INSERT INTO applications VALUES('k','submitted','','',1735689611)")
            db.execute("""INSERT INTO outreach_events(owner,company,state,note,created)
                VALUES(1,1,'interview','',1735689620)""")
        self.assertEqual(call("opportunities", stage="interview")["items"][0]["opportunity"], "company:1")
        rates = call("funnel")["conversions"]
        self.assertEqual(next(r for r in rates if r["from"]=="applied" and r["to"]=="interview")["converted"],0)

    def test_unknown_and_auto_never_count_as_human(self):
        key = self.send()
        with core.connect() as db:
            db.execute("INSERT INTO mail_replies VALUES(?,'auto','auto',1735689620)", (key,))
            db.execute("INSERT INTO applications VALUES('j','uncertain','','',1735689630)")
        self.assertEqual(call("funnel")["reached"]["replied"], 0)
        self.assertEqual(call("opportunities")["items"][0]["stage"], "applied")
        self.assertEqual(call("history",limit=1)["next_offset"], 1)
        self.assertEqual(call("history",offset=1,limit=1)["items"][0]["kind"], "sent")

    def test_concurrent_idempotency(self):
        params = dict(opportunity="job:j",stage="saved",revision=0,request_id="retry_001")
        with ThreadPoolExecutor(2) as pool:
            result = list(pool.map(lambda _: call("stage", 2, **params), range(2)))
        self.assertEqual(sum(r["replay"] for r in result), 1)
        self.assertEqual(call("history", 2)["total"], 2)
        self.assertEqual(call("opportunities", 1)["items"][0]["stage"], "found")

    def test_schema_recovery_and_csv_undo(self):
        csv = "name,website\nOther,\n"
        data = dict(owner=1,csv=csv)
        digest = outreach.handle("csv", dict(data, operation="preview"))["digest"]
        batch = outreach.handle("csv",dict(data, operation="commit",confirmed=True,digest=digest))["batch"]
        call("stage",opportunity="company:2",stage="saved",revision=0,request_id="keep_card")
        with core.connect() as db:
            db.execute("DROP INDEX career_job")
        self.assertEqual(outreach.handle("csv",dict(owner=1,operation="undo",confirmed=True,batch=batch))["removed"],0)
        self.assertEqual(call("history", company_id=2)["total"],1)
        with core.connect() as db:
            self.assertTrue(db.execute("SELECT 1 FROM sqlite_master WHERE name='career_job'").fetchone())

    def test_legacy_recovery_does_not_duplicate_a_submission(self):
        with core.connect() as db:
            db.execute("INSERT INTO applications VALUES('j','submitted','','',1735689610)")
        before = call("history")
        attempts.recover_interrupted_submissions()
        self.assertEqual(call("history"), before)
        self.assertEqual(before["total"], 2)

    def test_manual_rejection_and_late_mail(self):
        key = self.send()
        row = call("opportunities")["items"][0]
        for index, stage in enumerate(("interview", "rejected")):
            row = call("stage", opportunity="job:j", stage=stage, request_id=f"stage_00{index}",
                       revision=row["revision"])["item"]
        with core.connect() as db:
            db.execute("INSERT INTO mail_replies VALUES(?,'late','reply',?)", (key,row["last_at"]+10))
        self.assertEqual(call("opportunities")["items"][0]["stage"], "rejected")
        self.assertEqual(call("funnel")["current"]["rejected"], 1)

    def test_website_attempt_wins_over_projection_and_job_flag(self):
        with core.connect() as db:
            db.execute("UPDATE jobs SET draft='test'")
        attempts.create_attempt("j")
        attempts.record("j","submitted","confirmed")
        self.assertEqual(call("history")["total"], 2)
        self.assertEqual(call("history")["items"][0]["source"], "attempt")
        self.assertEqual(call("history", 2)["total"], 0)

    def test_migration_of_existing_v1_database(self):
        with core.connect() as db:
            db.execute("DROP TABLE career_events")
            db.execute("PRAGMA user_version=1")
            db.execute("UPDATE jobs SET status='applied'")
        result = call("history")
        self.assertEqual(result["items"][0]["stage"], "applied")
        self.assertIsNone(result["items"][0]["occurred"])
        self.assertEqual(call("history"), result)

    def test_draft_links_before_directory_discovery(self):
        with core.connect() as db:
            db.execute("DELETE FROM outreach_sources")
            db.execute("UPDATE jobs SET source='Example Board'")
        self.send()
        item = call("opportunities", company_id=1)["items"][0]
        self.assertEqual(item["job_source"], "Example Board")
        self.assertEqual(item["job_id"], "j")
        self.assertEqual(call("history", company_id=1)["total"], 2)

    def test_company_merge_and_unmerge_keep_original_identity(self):
        self.send(None)
        with core.connect() as db:
            db.execute("INSERT INTO outreach_companies(id,name,identity) VALUES(2,'Parent','parent')")
        change = dict(owner=1,id=2,other=1,name="Acme",confirmed=True)
        outreach.handle("identity", dict(change,operation="merge"))
        row = call("history",opportunity="company:2")["items"][0]
        self.assertEqual((row["company_id"], row["original_company_id"]), (2,1))
        outreach.handle("identity", dict(change,operation="unmerge"))
        self.assertEqual(call("history",opportunity="company:1")["items"][0]["id"],row["id"])

    def test_http_and_validation(self):
        service = self.enterContext(ThreadingHTTPServer(("127.0.0.1",0),server.Handler))
        thread = threading.Thread(target=service.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(service.shutdown)
        url = f"http://127.0.0.1:{service.server_port}/api/outreach/career-"
        with httpx.Client(trust_env=False) as client:
            self.assertEqual(client.post(url+"history",json={"owner":1}).status_code,403)
            client.headers["X-Studio-Token"] = server.TOKEN
            for action in ("history","opportunities","funnel"):
                self.assertEqual(client.post(url+action,json={"owner":1}).status_code,200)
            for bad in (dict(limit=True),dict(offset=-1),dict(owner=False),dict(company_id=0)):
                self.assertEqual(client.post(url+"history",json={"owner":1,**bad}).status_code,400)
            self.assertEqual(client.post(url+"stage",json={"owner":1}).status_code,400)
