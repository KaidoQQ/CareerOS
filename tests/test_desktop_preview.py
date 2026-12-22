"""Run from the repo root. Only disposable demo data may be used here."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import unittest

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "desktop/out"


def commands():
    return {
        "source": [sys.executable, "-E", str(ROOT / "desktop/backend.py")],
        "frozen": [str(OUT / "preview-server/preview-server.exe")],
        "isolated": [str(OUT / "isolated/python.exe"), str(OUT / "isolated/backend.py")],
    }


@contextmanager
def sidecar(data, kind="source", cmd=None):
    env = dict(os.environ, LOCALAPPDATA=str(data), JOB_STUDIO_DATA=str(data / "must-not-open"))
    if kind != "source":
        env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
        for var in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
            env.pop(var, None)
    with subprocess.Popen(cmd or commands()[kind], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          cwd=data, env=env) as proc:
        try:
            proc.stdin.write(b"START\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("Startup failed")
            msg = json.loads(line)
            assert msg["protocol"] == 1
            url = msg["launch"]
            assert urlsplit(url).hostname == "127.0.0.1"
            yield proc, url
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
            assert not (data / "must-not-open").exists()
        assert proc.returncode == 0


class PreviewTests(unittest.TestCase):
    def test_isolated_preview(self):
        import httpx
        with tempfile.TemporaryDirectory(prefix="CareerOS-") as tmp:
            data = Path(tmp)
            with sidecar(data) as (proc, url):
                parsed = urlsplit(url)
                origin = "http://" + parsed.netloc
                with httpx.Client(base_url=origin, trust_env=False, headers={"Origin": origin}) as client:
                    ticket = {"ticket": parsed.fragment}
                    session = client.post("/api/recovery/login", json=ticket).json()["session"]
                    self.assertGreaterEqual(client.post("/api/recovery/login", json=ticket).status_code, 400)
                    client.headers["X-Studio-Token"] = session
                    for path in ("mail/send", "apply", "queue-jobs", "run", "settings", "generate"):
                        self.assertEqual(client.post("/api/" + path, json={}).status_code, 400)
                    self.assertEqual(client.get("/oauth/google").status_code, 403)
                    self.assertEqual(client.get("/api/state").status_code, 403)
                    self.assertEqual(client.get("/api/ui/bootstrap?owner=1").status_code, 200)
                    self.assertEqual(client.post("/api/job", headers={"Origin":"https://example.org"},
                                                 json={}).status_code, 400)
            self.assertFalse(list(data.rglob("endpoint.json")))


if __name__ == "__main__":
    unittest.main()
