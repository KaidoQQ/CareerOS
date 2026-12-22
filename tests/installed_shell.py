"""Verify the installed release-mode WebView without exposing a debug port."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import psutil

from tests.desktop_smoke import close_window


def check(exe, folder):
    env = dict(os.environ, LOCALAPPDATA=str(folder), WEBVIEW2_USER_DATA_FOLDER=str(folder / "WebView"),
               CAREEROS_BACKUP_KEY_FILE=str(folder / "key"), PATH=str(Path(os.environ["SystemRoot"]) / "System32"))
    env.pop("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", None)
    subprocess.run([exe.parent / "runtime/runtime.exe", "--new"], env=env, cwd=folder, check=True, timeout=60)
    data = folder / "CareerOS/workspace"
    view = data / "desktop-view.json"
    assert not view.exists()
    proc = subprocess.Popen([exe], cwd=folder, env=env)
    try:
        until = time.monotonic() + 60
        while not view.exists():
            if proc.poll() is not None or time.monotonic() > until:
                raise RuntimeError(f"No React startup snapshot. Exit={proc.poll()}, endpoint={(data/'endpoint.json').exists()}")
            time.sleep(.25)
        state = json.loads(view.read_text("utf8"))
        assert state["owner"] == 1 and state["seq"] > 0 and isinstance(state["filters"], dict)
        subprocess.run([exe], cwd=folder, env=env, check=True, timeout=20)
        children = psutil.Process(proc.pid).children(recursive=True)
        assert sum(p.name() == "runtime.exe" for p in children if p.is_running()) == 1
        close_window(proc.pid, 6)
        assert proc.wait(20) == 0
        assert not psutil.wait_procs(children, timeout=12)[1]
        print("Installed WebView initialized React, saved local state and exited cleanly")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        time.sleep(2)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="CareerOS-") as tmp:
        check(Path(sys.argv[1]).resolve(), Path(tmp))
