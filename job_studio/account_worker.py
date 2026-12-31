"""One process per data directory. No listener or addressable workspace token."""
import io
import json
import multiprocessing
import os
import threading
from types import SimpleNamespace

READS = frozenset("bootstrap revision vacancies vacancy activity workers".split())
QUERIES = frozenset("""
    profiles review/market review/state search prescore cv/read cv/preview cv/guidance
    outreach/list outreach/detail outreach/metrics outreach/career-opportunities
    outreach/career-history outreach/career-funnel outreach/career-recommendations
""".split())
EDITS = frozenset("""
    applicant settings review/profile review/label review/adaptive review/start job cv/save
    outreach/discover outreach/record outreach/csv outreach/identity outreach/career-stage
    queue-jobs run stop
""".split())


def allowed(role, method, target, body):
    # Exact paths only. No fallback to new local APIs, file pickers or dispatch tools.
    if method == "GET":
        return target.split("?", 1)[0] in {"/api/ui/" + name for name in READS}
    if not target.startswith("/api/") or method != "POST":
        return False
    action = target[5:]
    if action in QUERIES:
        return True
    if role != "editor" or action not in EDITS:
        return False
    if action == "run":
        return body.get("drafts") is False
    if action == "settings":
        return not ({"sources", "linkedin_search_url"} & body.keys())
    if action in ("applicant", "review/profile"):
        cfg = body if action == "applicant" else body.get("config")
        return isinstance(cfg, dict) and cfg.get("cv_path", "") == ""
    return True


def worker(conn, folder):
    # Spawn before importing modules that capture DATA or initialize runners.
    for name in list(os.environ):
        if name.upper().startswith(("GOOGLE_", "GEMINI_", "INFERCOM_", "BRAVE_", "JOB_STUDIO_")):
            del os.environ[name]
    os.environ.update(JOB_STUDIO_DATA=str(folder), JOB_STUDIO_ACCOUNT_WORKER="1", PYTHON_DOTENV_DISABLED="1",
                      PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring")
    from . import server
    if server.DATA != folder:
        raise RuntimeError("Incorrect workspace binding")

    class LocalRequest(server.Handler):
        """Reuse Studio's JSON handlers on a private pipe, never a public socket."""
        def __init__(self, path, body):
            raw = json.dumps(body, ensure_ascii=False).encode()
            self.server = SimpleNamespace(server_port=0)
            self.headers = {"Host": "127.0.0.1:0", "Content-Length": str(len(raw))}
            self.path = path
            self.rfile = io.BytesIO(raw)
            self.result = (500, {"error": "Internal request failed"})

        def authorized(self):
            return True

        def reply(self, data, status=200):
            self.result = status, data

    while True:
        try:
            role, method, target, body = json.loads(conn.recv_bytes())
        except EOFError:
            return
        try:
            if not allowed(role, method, target, body):
                result = 403, {"error": "Access denied"}
            else:
                request = LocalRequest(target, body)
                if method == "GET":
                    request.do_GET()
                else:
                    request.do_POST()
                result = request.result
            payload = json.dumps(result).encode()
        except Exception:
            payload = b'[500,{"error":"Workspace request failed"}]'
        conn.send_bytes(payload)


class Workspace:
    def __init__(self, folder):
        self.folder = folder
        self.lock = threading.Lock()
        self.process = None

    def close(self):
        if self.process:
            self.pipe.close()
            self.process.join(1)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join()
            self.process.close()
            self.process = None

    def request(self, role, method, target, body):
        with self.lock:
            if not self.process or not self.process.is_alive():
                self.close()
                ctx = multiprocessing.get_context("spawn")
                self.pipe, child = ctx.Pipe()
                self.process = ctx.Process(target=worker, args=(child, self.folder), daemon=True)
                self.process.start()
                child.close()
            try:
                self.pipe.send_bytes(json.dumps([role, method, target, body]).encode())
                if not self.pipe.poll(30):
                    raise TimeoutError
                return json.loads(self.pipe.recv_bytes())
            except (OSError, EOFError) as exc:
                self.close()
                raise ConnectionError("Workspace unavailable") from exc


class Spaces:
    def __init__(self, root):
        self.root = root
        self.lock = threading.Lock()
        self.active = {}

    def get(self, space):
        with self.lock:
            if space not in self.active:
                folder = self.root / "spaces" / space
                folder.mkdir(parents=True, mode=0o700, exist_ok=True)
                if folder.resolve() != folder:
                    raise ValueError("Invalid workspace path")
                self.active[space] = Workspace(folder)
            return self.active[space]

    def close(self):
        for space in self.active.values():
            with space.lock:
                space.close()
