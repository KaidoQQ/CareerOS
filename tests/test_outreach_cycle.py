import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from benchmarks.domain_coverage import extended, measure
from job_studio import core, filter_review, outreach


class OutreachCycle(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        filter_review.save_profile(1, {"name":"Second"}, create=True)
        self.csv = "name,website\nAcme,https://acme.example/jobs?track=yes\nBeta,\n"
        self.preview = self.call("preview",csv=self.csv)

    def call(self, operation, owner=1, **body):
        return outreach.handle("csv",dict(owner=owner,operation=operation,**body))

    def commit(self, owner=1):
        return self.call("commit", owner, csv=self.csv, digest=self.preview["digest"], confirmed=True)

    def test_preview_repeat_and_undo(self):
        self.assertEqual(self.preview["items"][0]["website"],"https://acme.example/jobs")
        self.assertEqual(outreach.handle("list",dict(owner=1))["total"],0)
        first = self.commit()
        self.assertEqual(first["added"],2)
        self.assertEqual(self.commit(),dict(added=0,batch=first["batch"]))
        self.assertEqual(self.commit()["added"],0)
        self.assertEqual(len(self.call("history")["items"]),1)
        self.assertEqual(outreach.handle("detail",dict(owner=1,id=1))["imported"],["https://acme.example/jobs"])
        with self.assertRaises(ValueError):
            self.call("undo",2,batch=first["batch"],confirmed=True)
        second = self.commit(2)
        self.assertEqual(self.call("undo",batch=first["batch"],confirmed=True)["removed"],0)
        outreach.handle("record",dict(owner=1,id=1,state="saved",revision=0))
        self.assertEqual(self.call("undo",2,batch=second["batch"],confirmed=True)["removed"],1)
        self.assertEqual(outreach.handle("detail",dict(owner=1,id=1))["imported"],[])

    def test_assisted_domain_coverage(self):
        result = extended()
        self.assertEqual(result["assisted"], dict(short=75, aliases=75, suffix=100, plain=100, false_positive=0))
        self.assertEqual(result["blind"]["short"] + result["blind"]["aliases"], 0)

    def test_current_alias_and_checked_site_only(self):
        self.commit()
        with core.connect() as db:
            db.execute("INSERT INTO company_alias VALUES(2,1)")
            db.execute("UPDATE outreach_companies SET website='https://ax.example',checked=1 WHERE id=2")
        urls = ["https://beta.example", "https://ax.example", "https://ax.other.example"]
        def matches():
            with patch("job_studio.domain_search._brave", return_value=urls):
                result = outreach.handle("search-domains", dict(owner=1, id=1))
                return [row["match"] for row in result["external"]]
        self.assertEqual(matches(), [True, True, False])
        with core.connect() as db:
            db.execute("DELETE FROM company_alias WHERE alias=2")
        self.assertEqual(matches(), [False, False, False])

    def test_vacancy_domain_hints(self):
        self.commit()
        def lead(label, kind="careers", expired=False, shared=False):
            return dict(url=f"https://{label}.example", shared=shared,
                        evidence=[dict(kind=kind, expired=expired)])
        leads = [lead("ax"), lead("old", expired=True), lead("ats", shared=True),
                 lead("agency", "mailbox"), lead("other", "link")]
        with patch("job_studio.company_score.domains", return_value=leads), \
                patch("job_studio.domain_search._brave", return_value=[r["url"] for r in leads]):
            rows = outreach.handle("search-domains", dict(owner=1, id=1))["external"]
            self.assertEqual([r["match"] for r in rows], [True, False, False, False, False])

    def test_general_inquiry(self):
        core.save_settings({"profile":"Python development"})
        self.commit()
        draft=outreach.handle("draft",dict(owner=1,id=1))
        self.assertIsNone(draft["evidence"]["job_id"])
        self.assertNotIn("your posting",draft["body"])

    def replace_import(self, batch):
        self.call("undo", batch=batch, confirmed=True)
        self.csv = "name,website\nDelta,\n"
        self.preview = self.call("preview", csv=self.csv)
        self.commit()

    def test_scan_cannot_write_into_replacement(self):
        batch = self.commit()["batch"]

        def delayed(*_):
            self.replace_import(batch)
            return [{"email": "hr@acme.example"}]

        with patch("job_studio.company_sites.scan", delayed), self.assertRaises(ValueError):
            outreach.handle("scan", dict(owner=1, id=1, website="https://acme.example"))
        item = outreach.handle("list", dict(owner=1))["items"][0]
        self.assertEqual((item["name"], item["website"], item["contacts"]), ("Delta", "", 0))

    def test_upgrade_preserves_legacy_cards_and_retires_ids(self):
        batch = self.commit()["batch"]
        with core.connect() as db:
            db.execute("ALTER TABLE outreach_companies RENAME TO original")
            db.execute(outreach.COMPANIES.replace(" AUTOINCREMENT", ""))
            db.execute("INSERT INTO outreach_companies SELECT * FROM original")
            db.execute("DROP TABLE original")
        self.assertEqual(outreach.handle("detail", dict(owner=1, id=1))["name"], "Acme")
        self.replace_import(batch)
        self.assertGreater(outreach.handle("list", dict(owner=1))["items"][0]["id"], 2)

    def test_stale_record_after_undo(self):
        self.replace_import(self.commit()["batch"])
        with self.assertRaises(ValueError):
            outreach.handle("record", dict(owner=1, id=1, revision=0, state="saved", note="Acme"))
        self.assertEqual(outreach.handle("list", dict(owner=1))["items"][0]["state"], "new")

    def test_merged_metrics_follow_current_identity(self):
        self.commit()
        with core.connect() as db:
            db.execute("INSERT INTO mail_queue(owner,company,state,attempted) VALUES(1,2,'sent',1704067200)")
        change = dict(owner=1, id=1, other=2, name="Beta", confirmed=True)
        dates = dict(owner=1, start="2024-01-01", end="2024-01-01")
        outreach.handle("identity", dict(change, operation="merge"))
        outreach.handle("record", dict(owner=1, id=1, revision=0, state="offer"))
        self.assertEqual(outreach.handle("metrics", dates)["totals"]["offer"], 1)
        outreach.handle("identity", dict(change, operation="unmerge"))
        self.assertEqual(outreach.handle("metrics", dates)["totals"]["offer"], 0)

    def test_bad_csv(self):
        for text in ("name,website\n","bad","name,website\n=1,","name,website\nA,B,C",
                     "name,website\nA,http://localhost","name,website\nA,https://a.example\nA,https://b.example",
                     "name,website\n"+("A,\n"*501),"x"*65537):
            with self.assertRaises(ValueError):
                self.call("preview",csv=text)
        for args in [dict(confirmed=True,digest="stale"),dict(confirmed=False,digest=self.preview["digest"])]:
            with self.assertRaises(ValueError):
                self.call("commit",csv=self.csv,**args)
        self.assertEqual(self.call("history")["items"],[])

    def test_atomic_import(self):
        with core.connect() as db:
            db.execute("""CREATE TRIGGER reject_second BEFORE INSERT ON csv_links WHEN NEW.company=2
                        BEGIN SELECT RAISE(ABORT,'test'); END""")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            self.commit()
        self.assertEqual(self.call("history")["items"],[])
        self.assertEqual(outreach.handle("list",dict(owner=1))["total"],0)

    def test_cohort(self):
        self.commit()
        def report(owner=1,**kwargs):
            args=dict(owner=owner,start="2026-03-29",end="2026-03-29")
            return outreach.handle("metrics",{**args,**kwargs})
        self.assertIsNone(report()["rates"]["reply"])
        for args in (dict(end="2025-01-01"),dict(timezone="Invalid/Zone"),dict(end="2029-01-01")):
            with self.assertRaises(ValueError):
                report(**args)
        # Warsaw's spring-forward day is 23 hours long.
        ts=datetime.fromisoformat("2026-03-28T23:00:00+00:00").timestamp()
        with core.connect() as db:
            for i,offset in enumerate([0,23*3600-1,23*3600,-1],1):
                db.execute("INSERT INTO mail_queue(owner,company,state,attempted) VALUES(1,?,'sent',?)",(i,ts+offset))
            db.execute("INSERT INTO mail_queue(owner,company,state,attempted) VALUES(1,5,'unknown',?)",(ts,))
            for i,kind in enumerate(["reply","reply","auto"]):
                db.execute("INSERT INTO mail_replies VALUES(1,?,?,?)",(str(i),kind,ts+90000))
            for stage in ("interview","offer","offer"):
                db.execute("INSERT INTO outreach_events(owner,company,state,note,created) VALUES(1,1,?,'',?)",(stage,ts+90000))
        stats=report()
        self.assertEqual(stats["days"],{"2026-03-29":dict(sent=2,reply=1)})
        self.assertEqual(stats["totals"]["unknown"],1)
        for k in ("reply","auto","interview","offer"):
            self.assertEqual(stats["rates"][k],50)
        self.assertEqual(report(2)["totals"]["sent"],0)

    def test_domain_corpus(self):
        groups=measure()
        self.assertEqual(sum(r["false_positive"] for r in groups.values()),0)
        self.assertGreaterEqual(sum(r["matched"] for r in groups.values()),7)
