"""Five reproducible Windows desktop launches with synthetic data only."""
from pathlib import Path
from statistics import median
import sys
import tempfile
import time
from unittest.mock import patch

from playwright.sync_api import expect

from benchmarks.list_pages import seed
from job_studio import core
from tests.browser.ui import measure_search
from tests.desktop_smoke import exercise


def main(exe):
    rows = []

    def metrics(page, process, folder):
        page.wait_for_timeout(500)
        idle = sum(p.memory_info().rss for p in [process, *process.children(recursive=True)]
                   if p.is_running()) / 1048576
        with patch.object(core, "DATA", folder / "CareerOS/workspace"), core.connect() as db:
            seed(db, 1999)
        page.get_by_label("Область поиска").select_option("all")
        cards = page.locator(".list .job")
        expect(cards).to_have_count(20)
        field = page.get_by_label("Поиск", exact=True)
        field.fill("Engineer CompanyE8")
        expect(cards).to_have_count(1)
        times = measure_search(page, field, cards, "Engineer CompanyE8")
        field.fill("Engineer CompanyE8")
        expect(cards).to_have_count(1)
        rows.append([idle, sorted(times)[28]])

    for _ in range(5):
        with tempfile.TemporaryDirectory(prefix="CareerOS-") as tmp:
            folder = Path(tmp) / "Проверка"
            folder.mkdir()
            try:
                first, stop = exercise(exe, folder, metrics)
                rows[-1].extend([first, stop])
            finally:
                time.sleep(2)
    print("Median idle RSS MiB, search p95 ms, first card s, stop s incl. dialog",
          *(round(median(series), 3) for series in zip(*rows)))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
