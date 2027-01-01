import hashlib
import sqlite3
import unittest

from private_download.review import decision, pending, ROOT


class BetaReview(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        for filename in ["schema.sql", "review.sql", "review.sql"]:
            self.db.executescript((ROOT / filename).read_text("utf8"))
        self.db.execute("INSERT INTO applications VALUES(?,?,'','Test filters',unixepoch()-5,unixepoch()+500)",
                        ("tester@example.org", "Taylor's '); DELETE FROM invites;--"))
        self.item = self.db.execute(pending(0)).fetchone()

    def test_report_groups_by_source_and_excludes_expired_counts(self):
        from private_download.review import report_query
        self.db.executescript("""
            INSERT INTO daily_counts VALUES(date('now'),'beta','linkedin',3);
            INSERT INTO daily_counts VALUES(date('now','-29 days'),'application','linkedin',1);
            INSERT INTO daily_counts VALUES(date('now','-30 days'),'home','linkedin',5);
            INSERT INTO daily_counts VALUES(date('now'),'demo_click','other',2);
        """)
        rows = [tuple(row) for row in self.db.execute(report_query(30))]
        self.assertEqual(rows, [('linkedin', 0, 0, 3, 1), ('other', 0, 2, 0, 0)])
        with self.assertRaises(ValueError):
            report_query(365)

    def test_issue_once(self):
        sql, ident, code = decision(self.item, True)
        self.assertNotIn(self.item["email"], sql)
        self.assertNotIn(code.replace("-", ""), sql)
        self.db.execute(sql)
        invite = self.db.execute("SELECT *,expires-unixepoch() AS ttl FROM invites").fetchone()
        self.assertEqual(invite["id"], ident)
        self.assertTrue(604790 <= invite["ttl"] <= 604800)
        raw = self.item["email"] + "\0" + code.replace("-", "")
        self.assertEqual(invite["digest"], hashlib.sha256(raw.encode()).hexdigest())
        self.assertIsNone(self.db.execute(pending(0)).fetchone())
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(decision(self.item, True)[0])

    def test_decline(self):
        self.db.execute(decision(self.item, False)[0])
        self.assertIsNone(self.db.execute(pending(0)).fetchone())
        self.assertIsNone(self.db.execute("SELECT * FROM invites").fetchone())

    def test_expired_or_replaced(self):
        self.db.execute("UPDATE applications SET consented=unixepoch()")
        self.assertIsNone(self.db.execute(pending(0)).fetchone())
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(decision(self.item, True)[0])
        self.db.execute("UPDATE applications SET consented=?, expires=0", (self.item["consented"],))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(decision(self.item, False)[0])

    def test_rollback(self):
        self.db.execute("CREATE TRIGGER broken BEFORE INSERT ON invites BEGIN SELECT RAISE(ABORT,'error'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(decision(self.item, True)[0])
        self.assertIsNotNone(self.db.execute(pending(0)).fetchone())
