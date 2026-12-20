"""Disposable Compose project. Never mount a developer's workspace or credentials."""
import json
import os
import secrets
import socket
import subprocess
from http.client import HTTPConnection


def run():
    project = "careeros-smoke-" + secrets.token_hex(6)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, CAREEROS_PORT=str(port))
    env.pop("RESTORE_ID", None)
    password = secrets.token_urlsafe(24)
    base = ["docker", "compose", "--env-file", os.devnull, "-p", project, "-f", "compose.yaml"]

    def compose(*args, restored=False, stdin=None, expect=True):
        files = ["-f", "compose.restore.yaml"] if restored else []
        result = subprocess.run([*base, *files, *args], env=env, input=stdin.encode() if stdin else None,
                                capture_output=True, timeout=600)
        if (result.returncode == 0) != expect:
            raise RuntimeError(f"{args} failed: {result.stderr[-1400:]}")
        return result.stdout.decode().strip()

    def api(path, body=None, token="", status=200):
        client = HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            client.request("GET" if body is None else "POST", path,
                           None if body is None else json.dumps(body),
                           {"Origin": url, "Content-Type": "application/json", "X-Studio-Token": token})
            resp = client.getresponse()
            assert resp.status == status, (path, resp.status)
            return json.loads(resp.read())
        finally:
            client.close()

    def login():
        return api("/api/account/login", {"name":"demo", "password":password})["token"]

    up = ("up", "-d", "--wait", "--wait-timeout", "65", "careeros")
    tool = ("run", "--rm", "-T", "maintenance")
    cleanup = ("down", "--volumes", "--remove-orphans")
    try:
        compose("build", "careeros")
        compose(*tool, "accounts", "add", "demo", stdin=f"{password}\n{password}\n")
        compose(*up)
        assert api("/healthz")["ok"]
        assert compose("exec","-T","careeros","id","-u") == "10001"
        assert compose("port","careeros",str(port)) == f"127.0.0.1:{port}"
        compose("exec", "-T", "careeros", "node", "--version")
        compose("exec", "-T", "careeros", "python", "-c",
                "from pathlib import Path; assert not list(Path('/app').rglob('.env*'))")
        token = login()
        api("/api/applicant", {"city":"Example"}, token)
        compose(*tool, "backup", expect=False)
        compose("restart", "careeros")
        compose(*up)
        api("/api/account/me", token=token, status=401)
        assert api("/api/ui/bootstrap?owner=1", token=login())["applicant"]["city"] == "Example"
        compose("stop", "careeros")
        snapshot = compose(*tool, "backup")
        assert snapshot in compose(*tool, "list").splitlines()
        compose(*tool, "verify", snapshot)
        compose(*tool, "restore", snapshot, expect=False)
        env["RESTORE_ID"] = snapshot
        compose(*tool, "restore", snapshot, restored=True)
        compose(*up, restored=True)
        assert api("/api/ui/bootstrap?owner=1", token=login())["applicant"]["city"] == "Example"
        print("Compose login, restart, backup and isolated restore passed")
    finally:
        if "RESTORE_ID" in env:
            compose(*cleanup, restored=True)
        compose(*cleanup)
        subprocess.run(["docker", "image", "rm", project + "-careeros:local"], capture_output=True)


if __name__ == "__main__":
    run()
