"""Profile-scoped mail history and retained browser pause aggregates."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import attempts, core, delivery, filter_review, outreach

DAY = 1704067200
DATES = dict(start="2024-01-01", end="2024-01-01", timezone="UTC")


def seed(db, count=65):
    outreach.install(db, 1)
    for i in range(1, count+1):
        db.execute("INSERT INTO outreach_companies(id,name,identity) VALUES(?,?,?)",
                   (i, f"Company {i}", str(i)))
        db.execute("INSERT INTO outreach_drafts VALUES(?,1,?,'v','local','private','{}',?)", (i,i,DAY))
        db.execute("""INSERT INTO mail_queue(id,owner,company,revision,sender,recipient,subject,state,created,attempted)
            VALUES(?,1,?,?,'me@example.org',?,?,'sent',?,?)""",
            (i,i,i,f"hr{i}@example.org", "Резюме" if i == 1 else f"Role {i}",DAY,DAY+i))
    db.execute("INSERT INTO outreach_events(owner,company,state,note,created) VALUES(1,1,'replied','manual',?)", (DAY+10,))


class HistoryTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        filter_review.save_profile(1, {"name":"Second"}, create=True)
        with core.connect() as db:
            seed(db)

    def history(self, owner=1, **filters):
        return delivery.handle("status", dict(owner=owner, history=filters), 0)["history"]

    def metrics(self, owner=1):
        return outreach.handle("metrics", dict(DATES, owner=owner, include_pauses=True))

    def test_manual_and_verified_once(self):
        self.assertEqual(self.metrics()["totals"]["reply"], 1)
        with core.connect() as db:
            db.execute("INSERT INTO mail_replies VALUES(1,'m','reply',?)", (DAY+20,))
            db.executemany("INSERT INTO outreach_events(owner,company,state,note,created) VALUES(?,?,'replied','',?)",
                           [(1,1,DAY+30),(2,2,DAY+20),(1,3,DAY)])
        report = self.metrics()
        self.assertEqual(report["days"]["2024-01-01"]["reply"], 1)
        self.assertEqual(report["rates"]["reply"], 1.54)
        self.assertEqual(self.metrics(2)["totals"]["reply"], 0)

    def test_gmail_event_does_not_spread_on_merge(self):
        with core.connect() as db:
            db.execute("INSERT INTO company_alias VALUES(2,3)")
            db.execute("INSERT INTO mail_replies VALUES(2,'m','reply',?)", (DAY+20,))
            db.execute("INSERT INTO outreach_events(owner,company,state,note,created) VALUES(1,2,'replied','Gmail · #2',?)",
                       (DAY+20,))
        self.assertEqual(self.metrics()["totals"]["reply"], 2)
        self.assertEqual([r["id"] for r in self.history(state="reply")["items"]], [2,1])

    def test_pages_and_search(self):
        ids, before = [], 0
        while True:
            page = self.history(before=before)
            self.assertLessEqual(len(page["items"]), 20)
            ids.extend(r["id"] for r in page["items"])
            before = page["next_before"]
            if not before:
                break
        self.assertEqual(ids, list(range(65,0,-1)))
        for query in ("РЕЗЮМЕ", "hr1@", "Company 1"):
            self.assertIn(1, [r["id"] for r in self.history(query=query)["items"]])
        self.assertEqual(self.history(owner=2)["items"], [])
        self.assertNotIn("body", self.history()["items"][0])
        self.assertEqual(len(delivery.handle("status", {"owner":1}, 0)["items"]), 50)

    def test_state_period_and_pending(self):
        with core.connect() as db:
            db.execute("UPDATE mail_queue SET state='review', attempted=NULL WHERE id=65")
            db.execute("INSERT INTO mail_replies VALUES(3,'a','auto',?)", (DAY+5,))
        result = delivery.handle("status", dict(owner=1, history=dict(state="auto")), 0)
        self.assertEqual(result["items"][0]["body"], "private")
        self.assertEqual([i["id"] for i in result["history"]["items"]], [3])
        self.assertEqual(self.history(state="without", query="hr1@")["items"], [])
        self.assertEqual(self.history(state="without", query="hr3@")["items"][0]["id"], 3)
        self.assertEqual(self.history(start="2024-01-02")["items"], [])
        self.assertEqual(self.history(end="2023-12-31")["items"], [])
        self.assertEqual(self.history(**DATES)["items"][0]["id"], 64)
        for args in (dict(before=True), dict(state="review"), dict(start="bad"),
                     dict(start="2024-02-01",end="2024-01-01")):
            with self.assertRaises(ValueError):
                self.history(**args)

    def test_primary_pauses_no_private_details(self):
        self.assertEqual(self.metrics()["pauses"]["total"], 0)
        with core.connect() as db:
            attempts.ensure_schema(db)
            db.executemany("INSERT INTO application_events(job_id,state,message,url,created) VALUES(?,?,?,?,?)", [
                ("a","needs_input","Complete CAPTCHA","https://www.example.org/x?secret",DAY),
                ("a","needs_input","Нужно заполнить private","https://example.org/y",DAY+1),
                ("b","needs_input","Sign in","https://other.example/x",DAY+2),
                ("c","submitted","done","",DAY+2),
                ("d","needs_input","other","",DAY+86400)])
        stats = self.metrics()["pauses"]
        self.assertEqual((stats["total"],stats["jobs"]), (3,2))
        self.assertEqual(dict(stats["reasons"]), dict(captcha=1,fields=1,login=1))
        self.assertEqual(dict(stats["sites"])["example.org"], 2)
        self.assertNotIn("private", str(stats))
        self.assertNotIn("secret", str(stats))
        self.assertNotIn("pauses", self.metrics(2))
