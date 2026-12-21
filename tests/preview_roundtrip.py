"""Run a real React round trip in a disposable copy without WebView2 debugging."""
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

import psutil
from tests.desktop_smoke import close_window


def run(exe, root):
    # Only the temporary copy has a test driver. Never modify a build artifact.
    target = root / exe.name
    shutil.copyfile(exe, target)
    sidecar = shutil.copytree(exe.parent / "preview-server", root / "preview-server")
    bundle = sidecar / "_internal/job_studio/static/studio.js"
    with bundle.open("ab") as stream:
        stream.write(b"\n;")
        stream.write(Path(__file__).with_name("preview_roundtrip.js").read_bytes())
    db = root / "CareerOS-Preview/demo-v1/jobs.sqlite3"
    env = dict(os.environ, LOCALAPPDATA=str(root), WEBVIEW2_USER_DATA_FOLDER=str(root / "WebView"),
               PATH=str(Path(os.environ["SystemRoot"]) / "System32"))
    env.pop("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", None)
    proc = subprocess.Popen([target], cwd=root, env=env)
    shell = psutil.Process(proc.pid)
    try:
        until = time.monotonic() + 55
        saved = None
        while time.monotonic() < until:
            if proc.poll() is not None:
                raise RuntimeError(f"Shell exited during startup ({proc.returncode})")
            if db.exists():
                try:
                    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
                        saved = conn.execute("SELECT draft FROM jobs WHERE title='Python Engineer'").fetchone()
                except sqlite3.OperationalError:
                    pass  # Schema creation may be in progress.
                if saved == ("Verified after reload",):
                    break
            time.sleep(.25)
        else:
            raise TimeoutError(f"Preview round trip failed. DB={db.exists()}, initial save={bool(saved and saved[0])}, "
                               f"children={[c.name() for c in shell.children(recursive=True)]}")
        subprocess.run([target], cwd=root, env=env, timeout=12, check=True)
        children = shell.children(recursive=True)
        assert sum(p.name() == "preview-server.exe" for p in children) == 1
        close_window(proc.pid)
        assert proc.wait(timeout=15) == 0
        _, alive = psutil.wait_procs(children, timeout=12)
        assert not alive, [p.name() for p in alive]
        print("WebView2 draft, reload, second save, single instance and shutdown passed")
    finally:
        if proc.poll() is None:
            close_window(proc.pid)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        time.sleep(2)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="CareerOS-test-") as tmp:
        run(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
