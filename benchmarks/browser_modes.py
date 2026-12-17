"""Local-only browser pilot. Requires psutil and Playwright's matching Chromium pair."""
import argparse
import json
import statistics
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

import psutil
from playwright.sync_api import sync_playwright


def private_mb(processes):
    total = 0
    for process in processes:
        try:
            info = process.memory_info()
            total += info.private if hasattr(info, "private") else process.memory_full_info().uss
        except psutil.NoSuchProcess:
            pass
    return round(total / 2**20, 2)


def pilot(mode, cycles, ttl):
    root = psutil.Process()
    started = time.monotonic
    samples = []
    peak = 0
    seen = set()
    posts = []
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        baseline = set(root.children(recursive=True))
        pdf = Path(folder, "fixture.pdf")
        pdf.write_bytes(b"%PDF-1.4 fixture")
        browser = None
        for i in range(cycles):
            begin = started()
            if browser is None:
                browser = pw.chromium.launch(channel=None if mode == "shell" else "chromium")
                engine = browser.version
            launch = started()
            ctx = browser.new_context(service_workers="block")

            def route(r):
                if r.request.method == "POST":
                    posts.append(r.request.post_data)
                    r.fulfill(body="received", content_type="text/html")
                else:
                    r.fulfill(content_type="text/html", body="""<form method=post>
                      <input name=id><input type=file required><button>Apply</button></form>""")

            ctx.route("**/*", route)
            page = ctx.new_page()
            page.goto("https://fixture.invalid/")
            ready = started()
            assert not ctx.cookies() and not page.evaluate("localStorage.length")
            page.evaluate("localStorage.owner='fixture';document.cookie='fixture=1'")
            page.fill("[name=id]", str(i))
            with page.expect_file_chooser() as chooser:
                page.click("[type=file]")
            chooser.value.set_files(pdf)
            assert page.eval_on_selector("[type=file]", "el=>el.files[0].name") == pdf.name
            procs = set(root.children(recursive=True)) - baseline
            seen.update(procs)
            memory = private_mb(procs)
            peak = max(peak, memory)
            page.click("button")
            page.wait_for_selector("text=received")
            assert len(posts) == i+1 and posts[-1] == f"id={i}"
            action = started()
            ctx.close()
            if mode != "warm" or (i+1) % 20 == 0 or memory > 900:
                browser.close()
                browser = None
            samples.append([launch-begin, ready-launch, action-ready, started()-action])
        if browser:
            idle_since = started()
            while started() - idle_since < ttl:
                time.sleep(.05)
            browser.close()
    # Windows can reuse a PID between launches. Match process identity, not PID alone.
    end = started() + 5
    alive = [p for p in seen if p.is_running()]
    while alive and started() < end:
        time.sleep(.1)
        alive = [p for p in alive if p.is_running()]
    assert not alive, [(p.pid, p.name()) for p in alive]
    return dict(mode=mode, cycles=cycles, playwright=version("playwright"), engine=engine,
                median_ms=dict(zip(("launch","ready","action","close"),
                                   [round(statistics.median(col)*1000, 2) for col in zip(*samples)])),
                peak_sampled_private_mb=peak, idle_private_mb=private_mb(alive), submissions=len(posts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cycles", type=int, default=101)
    parser.add_argument("--mode", choices=["shell", "chromium", "warm"])
    args = parser.parse_args()
    for mode in ([args.mode] if args.mode else ["chromium", "shell", "warm"]):
        print(json.dumps(pilot(mode, args.cycles, 1)), flush=True)
