"""Offline smoke test with an ephemeral database and a fixed provider."""
import tempfile
from pathlib import Path
from unittest.mock import patch

from . import core


def main():
    job = dict(url="https://fixture.invalid/jobs/1", title="Python", company="Fixture",
               description="Example", location="Remote", source="Fixture")
    with tempfile.TemporaryDirectory() as folder, patch.object(core, "DATA", Path(folder)), \
            patch.object(core, "complete_prompt", return_value="Fixture draft"):
        core.save_settings({"sources": [{"name": "Fixture", "url": "https://justjoin.it/jobs"}],
                            "profile": "Fixture", "limit": 1})
        runner = core.Runner()
        runner.lock.acquire()
        with patch.object(core, "public_feed", return_value=[job]):
            runner.run(True)
        with core.connect() as db:
            if db.execute("SELECT COUNT(*) FROM jobs WHERE draft='Fixture draft'").fetchone()[0] != 1:
                raise RuntimeError("Fixture draft missing")
    print("Offline workflow passed")


if __name__ == "__main__":
    main()
