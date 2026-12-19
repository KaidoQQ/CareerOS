"""Offline C13 regression. Compare JSON bytes on the same 20 review items."""
import json
import os
import sys
import tempfile
import threading
from collections import Counter
from http.server import ThreadingHTTPServer
from pathlib import Path

from .m0 import Client

BODY = "Fixture paragraph. " * 50
COUNT = 20


def baseline():
    # Reproduce only the pre-C13 adapter, without adding an old tool to Studio.
    from job_studio.mcp_server import FastMCP, request
    legacy = FastMCP("Queue fixture")

    @legacy.tool()
    def outreach_queue_status(owner: int) -> dict:
        return request("/api/mail/status", {"owner": owner})

    legacy.run(transport="stdio")


def seed():
    from job_studio import core, outreach
    with core.connect() as db:
        outreach.install(db, 1)
        for i in range(1, COUNT + 1):
            db.execute("INSERT INTO outreach_companies(id,name,identity) VALUES(?,?,?)",
                       (i, f"Employer {i}", f"employer {i}"))
            db.execute("""INSERT INTO outreach_drafts(revision,owner,company,version,mode,body,evidence,created)
                       VALUES(?,1,?,'v1','local',?,'{}',0)""", (i, i, BODY))
            db.execute("""INSERT INTO mail_queue(owner,company,revision,sender,recipient,subject,state,created)
                       VALUES(1,?,?,'user@example.org',?,'Application','review',0)""",
                       (i, i, f"jobs@c{i}.example"))


def benchmark(folder):
    from job_studio import core, server
    from job_studio.mcp_client import ENTRY, TOOLS

    if core.DATA.resolve() != folder.resolve():
        raise RuntimeError("Run as a separate module with isolated data")
    seed()
    http = Counter()
    metrics = dict(mcp_bytes=0, tools=Counter(), latencies=[])
    report = {}

    class Metered(server.Handler):
        def send_header(self, name, value):
            if name.lower() == "content-length":
                http[self.path] += int(value) + int(self.headers.get("Content-Length", 0))
            super().send_header(name, value)

    def call(client, label, name, **kwargs):
        before = sum(http.values()), metrics["mcp_bytes"]
        result = client.call(name, owner=1, **kwargs)
        report[label] = dict(http_json_bytes=sum(http.values()) - before[0],
                             mcp_json_bytes=metrics["mcp_bytes"] - before[1])
        return result

    with ThreadingHTTPServer(("127.0.0.1", 0), Metered) as service:
        (folder / "endpoint.json").write_text(json.dumps({
            "url": f"http://127.0.0.1:{service.server_port}", "token": server.TOKEN}))
        worker = threading.Thread(target=service.serve_forever, daemon=True)
        worker.start()
        try:
            with Client(metrics, args=["-m", "benchmarks.outreach", "--legacy"]) as old:
                old_page = call(old, "full_queue", "outreach_queue_status")
            with Client(metrics, args=[str(ENTRY)]) as current:
                names = {t["name"] for t in current.send("tools/list", {})["tools"]}
                assert TOOLS <= names, TOOLS - names
                page = call(current, "summary", "outreach_queue_status")
                detail = call(current, "diagnostics", "outreach_diagnostics", queue_id=1)
                companies = call(current, "directory", "list_companies", limit=10)
                for label, name, objects, args in (
                    ("directory", "list_companies", companies, {"limit":10}),
                    ("summary", "outreach_queue_status", page, {}),
                ):
                    packed = call(current, label + "_rows", name, layout="rows", **args)
                    columns = packed.pop("columns")
                    packed["items"] = [dict(zip(columns, row)) for row in packed.pop("rows")]
                    assert packed == objects
                    for unit in ("http_json_bytes", "mcp_json_bytes"):
                        assert report[label + "_rows"][unit] < report[label][unit] * 0.75, report
        finally:
            service.shutdown()
            worker.join()

    assert len(page["items"]) == COUNT and page["next_before_id"] is None
    assert [r["id"] for r in page["items"]] == [r["id"] for r in old_page["items"]]
    assert all(r["body"] == BODY for r in old_page["items"])
    assert all(not {"body", "subject", "recipient", "digest", "result"}.intersection(r) for r in page["items"])
    assert detail["id"] == 1 and detail["body"] == BODY
    assert len(companies["items"]) == companies["next_offset"] == 10
    for unit in ("http_json_bytes", "mcp_json_bytes"):
        assert 0 < report["summary"][unit] < report["full_queue"][unit] / 2, report
    print(json.dumps(dict(items=COUNT, body_bytes=len(BODY.encode()), measurements=report), indent=2))


if __name__ == "__main__":
    if sys.argv[1:] == ["--legacy"]:
        baseline()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ.update(JOB_STUDIO_DATA=tmp, PYTHON_DOTENV_DISABLED="1")
            benchmark(Path(tmp))
