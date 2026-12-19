"""C23 parity with the canonical directory views and existing MCP responses."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, outreach, page_format


class DirectoryPages(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        filter_review.save_profile(1, {"name":"Second"}, create=True)
        with core.connect() as db:
            outreach.install(db, 1)
            db.executemany("INSERT INTO outreach_companies(id,name,identity) VALUES(?,?,?)",
                           [(i,name,name.casefold()) for i,name in enumerate(
                               ["Alpha", "Beta", "Omega", "ŁÓDŹ", "Other"], 1)])
            db.executemany("INSERT INTO company_alias VALUES(?,?)", [(2,1), (5,4)])
            db.executemany("INSERT INTO outreach_sources(job_id,company,applied) VALUES(?,?,?)",
                           [("a",1,0), ("b",2,1), ("c",2,1), ("d",3,1)])
            db.executemany("INSERT INTO company_split VALUES(?,?,?)", [("c",2,5), ("d",3,1)])
            db.executemany("INSERT INTO outreach_events(owner,company,state,note,created) VALUES(?,?,?,'',0)",
                           [(1,2,"contacted"), (1,1,"saved"), (2,1,"skip"), (1,5,"offer")])

    def page(self, owner=1, **opts):
        return outreach.handle("list", dict(owner=owner, **opts), compact=True)

    def test_links_and_activity_follow_aliases_and_splits(self):
        page = self.page()
        self.assertEqual(page["total"], 3)
        self.assertEqual([(i["id"], i["jobs"], i["applied"], i["revision"], i["contacted"], i["state"])
                          for i in page["items"]], [
            (1,3,2,2,1,"saved"), (3,0,0,0,0,"new"), (4,1,1,4,1,"offer")])
        self.assertEqual(self.page(query="BETA",state="saved")["items"], page["items"][:1])
        self.assertEqual(self.page(query="łódź",state="offer")["items"], page["items"][2:])
        self.assertEqual(self.page(state="new")["items"], page["items"][1:2])
        self.assertEqual(self.page(state="contacted")["total"], 0)
        second = self.page(2, query="beta")["items"][0]
        self.assertEqual((second["state"],second["applied"],second["contacted"]), ("skip",0,0))

    def test_stable_ranking_and_empty_page(self):
        scores = {4:dict(score=8, allowed=True), 1:dict(score=2, allowed=False)}
        with patch.object(outreach.company_score, "rank", return_value=scores):
            page = self.page(ranked=True, limit=1)
            self.assertEqual(page["items"][0]["id"], 4)
            self.assertEqual(self.page(ranked=True, offset=page["next_offset"])["items"][0]["id"], 1)
            self.assertEqual(self.page(ranked=True, state="saved", offset=4),
                             dict(total=1, items=[], next_offset=None))
        self.assertEqual(self.page(offset=10), dict(total=3, items=[], next_offset=None))

    def test_no_temp_ddl_or_per_employer_writes(self):
        with core.connect() as db:
            db.execute("PRAGMA query_only=ON")
            for body in ({}, {"ranked":True}, {"query":"Alpha"}, {"state":"new"}):
                calls = []
                db.set_trace_callback(calls.append)
                outreach.listing(db, 1, body, compact=True)
                self.assertEqual(sum(sql.lstrip().startswith("WITH") for sql in calls), 1)

    def test_optional_cells_and_empty_page(self):
        items = [dict(id=1,outcomes="reply"),dict(id=2),dict(id=3,outcomes=None)]
        result = page_format.encode(dict(items=items, next_before_id=3), "rows")
        self.assertEqual(result["next_before_id"], 3)
        self.assertEqual([dict(zip(result["columns"], row)) for row in result["rows"]], items)
        self.assertEqual(page_format.encode({"jobs":[]}, "rows", "jobs"), dict(rows=[],columns=[]))
        with self.assertRaises(ValueError):
            page_format.encode({"items":[]}, "bad")
