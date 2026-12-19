"""C14. Two real stdio clients, temporary SQLite, loopback HTTP and simulated Gmail."""
import json
import math
import os
import statistics
import sqlite3
import time
import tempfile
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from .m0 import Client


def failures():
    from job_studio import core, delivery, mail_accounts, outreach
    core.save_settings({"profile":"Python development"})
    core.put(dict(title="Python",company="Fixture mail",location="",source="Fixture",
                  url="https://example.org/python",description="Python"))
    outreach.handle("discover",dict(owner=1))
    with core.connect() as db:
        cid=db.execute("SELECT id FROM outreach_companies WHERE identity='fixture mail'").fetchone()[0]
        db.execute("INSERT INTO gmail_accounts VALUES(1,'user@example.org','test','test')")
        db.execute("UPDATE outreach_companies SET contacts=? WHERE id=?",
                   (json.dumps([dict(email="jobs@example.org")]),cid))
    draft=outreach.handle("draft",dict(owner=1,id=cid))
    with core.connect() as db:
        key=delivery.stage(db,1,dict(id=cid,revision=draft["revision"],sender="user@example.org",
                                     recipient="jobs@example.org",subject="Test"))
    def state():
        with core.connect() as db:
            return db.execute("SELECT state FROM mail_queue WHERE id=?",(key,)).fetchone()[0]
    def approve():
        with core.connect() as db:
            delivery.approve(db,1,dict(ids=[key],sender="user@example.org",confirmed=True))
    approve()
    delivery.recover()
    assert state()=="review"
    approve()
    with patch.object(mail_accounts,"access",return_value="fixture"), patch.object(
            delivery.httpx,"post",side_effect=TimeoutError) as send:
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _:delivery.deliver_one(),range(2)))
        delivery.recover()
        assert state()=="unknown" and not delivery.deliver_one()
        assert send.call_count==1
        return dict(mock_posts=send.call_count,duplicate_posts=send.call_count-1,
                    restart_before_send="review",lost_response=state())


def analytics(folder, size=10_000, repeats=7):
    """Time report() only. Use existing fixture employers and roll back all mail."""
    from job_studio import core, outreach_metrics

    if core.DATA.resolve() != folder.resolve():
        raise RuntimeError("Requires temporary data directory")
    attempted = 1768435200  # 2026-01-15 UTC
    result = {}
    with core.connect() as db:
        db.execute("BEGIN")
        db.executemany("""INSERT INTO mail_queue(owner,company,recipient,state,attempted)
            VALUES(1,?,?,'sent',?)""",
            ((i, f"fixture{i}@example.org", attempted) for i in range(1, size+1)))
        db.execute("""INSERT INTO mail_replies(queue_id,message_id,kind,checked)
            SELECT id,'example-' || id,'reply',? FROM mail_queue WHERE owner=1 AND state='sent'""",
            (attempted+60,))
        db.execute("""INSERT INTO outreach_events(owner,company,state,note,created)
            SELECT owner,company,'interview','',? FROM mail_queue WHERE owner=1 AND state='sent'""",
            (attempted+120,))
        for key, owner, day, expected in [
            ("empty", 1, "2026-01-14", 0), ("full", 1, "2026-01-15", size),
            ("other_profile", 2, "2026-01-15", 0),
        ]:
            body = dict(start=day, end=day, timezone="UTC")
            samples = []
            for _ in range(repeats):
                start = time.perf_counter()
                report = outreach_metrics.report(db, owner, body)
                samples.append(1000 * (time.perf_counter() - start))
                assert report["totals"] == dict(sent=expected, reply=expected, interview=expected,
                    unknown=0, auto=0, bounce=0, offer=0, rejected=0)
                assert report["days"] == ({day: dict(sent=size, reply=size)} if expected else {})
                assert report["rates"]["reply"] == (100 if expected else None)
            result[key] = dict(totals=report["totals"], samples=repeats,
                median_ms=round(statistics.median(samples), 2),
                p95_ms=round(sorted(samples)[math.ceil(.95*repeats)-1], 2))
        db.rollback()
    return result


def run(folder, *, compact=False):
    from job_studio import core, filter_review, outreach, server
    from job_studio.mcp_client import ENTRY
    if core.DATA.resolve()!=folder.resolve():
        raise RuntimeError("Requires temporary data directory")
    filter_review.save_profile(1,{"name":"Second"},create=True)
    with core.connect() as db:
        outreach.install(db,1)
        db.executemany("INSERT INTO outreach_companies(id,name,identity) VALUES(?,?,?)",
                       ((i,f"Employer {i:05}",f"employer {i:05}") for i in range(1,10001)))
        db.executemany("INSERT INTO outreach_events(owner,company,state,note,created) VALUES(?,?,?,'',0)",
                       ((owner,i,state) for owner,state in [(1,"saved"),(2,"skip")] for i in range(1,10001)))
    original=core.connect
    open_db=sqlite3.connect
    counts=Counter()
    lock=threading.Lock()

    def meter(key):
        def trace(sql):
            with lock:
                counts[key] += 1
                statement = sql.lstrip().upper()
                if statement.startswith("CREATE "):
                    counts["create_statements"] += 1
                    if not statement.startswith("CREATE TEMP "):
                        counts["persistent_creates"] += 1
        return trace

    def traced_connect(path, *args, **kwargs):
        db = open_db(path, *args, **kwargs)
        if path == folder / "jobs.sqlite3":
            with lock:
                counts["connections"] += 1
            db.set_trace_callback(meter("sql_on_open"))
        return db

    @contextmanager
    def metered():
        with original() as db:
            db.set_trace_callback(meter("sql_after_open"))
            yield db

    class Handler(server.Handler):
        def send_header(self,name,value):
            if name.lower()=="content-length":
                with lock:
                    counts["http_json_bytes"]+=int(value)+int(self.headers.get("Content-Length",0))
            super().send_header(name,value)

    barrier=threading.Barrier(2,timeout=30)
    def browse(owner):
        m=dict(mcp_bytes=0,tools=Counter(),latencies=[])
        with Client(m,args=[str(ENTRY)]) as client:
            barrier.wait()
            for page in range(20):
                options = {"layout": "rows"} if compact else {}
                result=client.call("list_companies",owner=owner,offset=page*500,limit=20,**options)
                if compact:
                    result["items"] = [dict(zip(result["columns"], row)) for row in result["rows"]]
                assert [r["id"] for r in result["items"]] == list(range(page*500+1, page*500+21))
                assert result["total"]==10000 and len(result["items"])==20
                assert all(row["state"]==("saved" if owner==1 else "skip") for row in result["items"])
            stats=client.call("outreach_metrics",owner=owner,start="2026-01-01",end="2026-01-31")
            assert stats["totals"]["sent"]==0
        return m

    with ExitStack() as stack:
        stack.enter_context(patch.object(sqlite3,"connect",traced_connect))
        stack.enter_context(patch.object(core,"connect",metered))
        service=stack.enter_context(ThreadingHTTPServer(("127.0.0.1",0),Handler))
        (folder/"endpoint.json").write_text(json.dumps(dict(url=f"http://127.0.0.1:{service.server_port}",token=server.TOKEN)))
        threading.Thread(target=service.serve_forever,daemon=True).start()
        stack.callback(service.shutdown)
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(browse,[1,2]))
    timings=sorted(t for m in results for t in m["latencies"])
    assert len(timings)==42 and counts["http_json_bytes"] and counts["sql_after_open"]
    assert counts["connections"] and counts["sql_on_open"]
    counts.setdefault("create_statements", 0)
    assert counts["create_statements"] == 0, "Warm directory reads should not create tables"
    counts.setdefault("persistent_creates", 0)
    assert counts["persistent_creates"] == 0, "Warm reads should not reinstall the schema"
    print(json.dumps(dict(counts,layout="rows" if compact else "objects",analytics=analytics(folder),companies=10000,profiles=2,calls=len(timings),
          median_ms=round(statistics.median(timings),2),p95_ms=round(timings[math.ceil(.95*len(timings))-1],2),
          mcp_json_bytes=sum(m["mcp_bytes"] for m in results),faults=failures()),indent=2))


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", action="store_true", help="Request the compact company page layout")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(JOB_STUDIO_DATA=tmp,PYTHON_DOTENV_DISABLED="1")
        run(Path(tmp), compact=args.rows)
