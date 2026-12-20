"""Loopback-only preview sidecar. No operator secrets or production workspace."""
import json
import multiprocessing
import os
from pathlib import Path
import sys
import threading


def probe():
    """Exercise spawned processes from the installed runtime."""
    print("child-ok", flush=True)


def main():
    if len(sys.argv) == 2 and sys.argv[1] == "--probe-child":
        probe()
        return
    if not getattr(sys, "frozen", False):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    # No startup until the supervisor has put us inside its Windows job.
    if sys.stdin.buffer.readline(16) != b"START\n":
        return
    # Windows may supply an 8.3 alias for the user's temp directory.
    # Canonicalize the parent first, then reject redirected workspace children.
    base = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
    root = base / "CareerOS-Preview" / "demo-v1"
    if root.parent.is_symlink() or root.is_symlink() or root.resolve() != root:
        raise ValueError("Invalid preview location")
    root.mkdir(parents=True, exist_ok=True)
    for name in list(os.environ):
        if name.upper().startswith(("JOB_STUDIO_", "GOOGLE_", "GEMINI_", "INFERCOM_", "BRAVE_", "CAREEROS_")):
            del os.environ[name]
    os.environ.update(JOB_STUDIO_DATA=str(root), PYTHON_DOTENV_DISABLED="1",
                      PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring")
    from filelock import FileLock
    from job_studio import server, recovery, core
    from job_studio.desktop_preview import preview_handler, seed

    with FileLock(root / "preview.lock", timeout=0):
        if core.DATA != root.resolve():
            raise ValueError("Unexpected workspace")
        seed(core)
        with server.StudioServer(("127.0.0.1", 0), preview_handler(server.Handler)) as http:
            http.recovery.signer = recovery.signing_key(root, core.write_config)
            url = recovery.launch_url(f"http://127.0.0.1:{http.server_port}", server.TOKEN)
            def watch():
                sys.stdin.buffer.readline(16)
                http.shutdown()
            threading.Thread(target=watch, daemon=True).start()
            print(json.dumps({"protocol": 1, "launch": url}), flush=True)
            http.serve_forever(poll_interval=0.1)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
