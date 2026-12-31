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
