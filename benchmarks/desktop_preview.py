"""Compare clean runtime starts through first card, local edit and shutdown."""
import argparse
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time

import psutil
from playwright.sync_api import sync_playwright, expect
from tests.browser.support import launch_browser
from tests.test_desktop_preview import commands, sidecar


def measure(browser, kind, runs):
    times, stops, memory = [], [], []
    cmd = commands()[kind]
    size = None
    with tempfile.TemporaryDirectory(prefix="CareerOS-") as tmp:
        base = Path(tmp) / "Проверка пути"
        base.mkdir()
        if kind != "source":
            folder = Path(cmd[0]).parent
            size = round(sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) / 1048576, 1)
            portable = shutil.copytree(folder, base / "Программа")
            copy = [str(portable / Path(arg).name) for arg in cmd]
            cmd = copy
        probe = subprocess.run([*cmd, "--probe-child"], capture_output=True, timeout=30, cwd=base)
        assert probe.returncode == 0 and b"child-ok" in probe.stdout, probe.stderr[-200:]
        for n in range(runs):
            data = base / str(n)
            data.mkdir()
            page = browser.new_page()
            start = time.perf_counter()
            with sidecar(data, kind, cmd) as (proc, url):
                page.goto(url)
                card = page.get_by_role("button", name="Python Engineer", exact=False)
                expect(card.first).to_be_visible(timeout=12000)
                times.append(time.perf_counter() - start)
                card.first.click()
                draft = page.get_by_label("Черновик письма")
                draft.fill("Preview draft")
                page.get_by_role("button", name="Сохранить", exact=True).click()
                expect(page.get_by_text("Сохранено", exact=True)).to_be_visible()
                page.reload()
                card.first.click()
                expect(draft).to_have_value("Preview draft")
                memory.append(psutil.Process(proc.pid).memory_info().rss / 1048576)
                page.close()
                stop = time.perf_counter()
            stops.append(time.perf_counter() - stop)
    print(kind, "runs", runs, "MiB", size, "median first card s / backend RSS MiB / stop s",
          *(round(statistics.median(values), 3) for values in (times, memory, stops)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kinds", nargs="+", choices=list(commands()))
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = launch_browser(pw)
        for k in args.kinds:
            measure(browser, k, args.runs)
        browser.close()
