"""Exercise the actual HTTP event endpoint with isolated synthetic subscribers."""
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from job_studio import attempts, core, mcp_server, read_api, server


def measure(n):
    with ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for module in (core, mcp_server):
            stack.enter_context(patch.object(module, "DATA", folder))
        with core.connect() as db:
            db.execute("INSERT INTO jobs(id,status,draft) VALUES('fixture','draft','test')")
        attempts.create_attempt("fixture")
        http = server.StudioServer(("127.0.0.1", 0), server.Handler)
        core.write_config(folder / "endpoint.json",
                          {"url": f"http://127.0.0.1:{http.server_port}", "token": server.TOKEN})
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        stack.callback(http.server_close)
        stack.callback(thread.join)
        stack.callback(http.shutdown)
        ready = threading.Event()
        waiting = set()
        original = attempts.EVENTS_COMMITTED.wait

        def watch(timeout):
            waiting.add(threading.get_ident())
            if len(waiting) == n:
                ready.set()
            return original(timeout)

        def subscribe():
            return mcp_server.request("/api/mcp/events?after_id=0&wait_seconds=8", timeout=12)

        with patch.object(attempts.EVENTS_COMMITTED, "wait", watch), ThreadPoolExecutor(n) as pool:
            clients = [pool.submit(subscribe) for _ in range(n)]
            assert ready.wait(6), len(waiting)
            if n == 32:
                try:
                    subscribe()
                except ValueError as exc:
                    assert "Too many" in str(exc)
                else:
                    raise AssertionError("excess subscriber accepted")
            start = time.monotonic()
            attempts.record("fixture", "filling", "change")
            results = [c.result() for c in clients]
            elapsed = time.monotonic() - start
        assert all(not r["gap"] and [e["message"] for e in r["events"]] == ["change"] for r in results)
        attempts.record("fixture", "submitted", "confirmed")
        resumed = read_api.events(results[0]["next_cursor"])
        assert [e["state"] for e in resumed["events"]] == ["submitted"]
        return round(elapsed * 1000, 1)


if __name__ == "__main__":
    for size in (1, 8, 32):
        print(size, measure(size), "ms to last reply")
