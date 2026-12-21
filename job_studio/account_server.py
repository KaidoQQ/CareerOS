"""Opt-in loopback login gateway, separate from the trusted desktop launcher."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from filelock import FileLock

from .account_worker import Spaces, allowed

STATIC = Path(__file__).with_name("static")
ASSETS = {"/": "index.html", "/studio.js": "studio.js", "/studio.css": "studio.css"}


class Gateway(ThreadingHTTPServer):
    daemon_threads = False
    allow_reuse_address = False

    def __init__(self, accounts, port=0, *, container=False):
        self.accounts = accounts
        self.spaces = Spaces(accounts.root)
        self.capacity = threading.BoundedSemaphore(32)
        super().__init__(("0.0.0.0" if container else "127.0.0.1", port), Handler)

    def server_close(self):
        super().server_close()
        self.spaces.close()


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *_):
        pass

    def respond(self, status, value, mime="application/json"):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                         "object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.server.capacity.acquire(False):
            return self.respond(503, {"error": "Server busy"})
        try:
            self.dispatch()
        except (ValueError, RecursionError):
            self.respond(400, {"error": "Invalid request"})
        except BlockingIOError:
            self.respond(429, {"error": "Слишком много попыток. Подождите минуту."})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            self.respond(503, {"error": "Связь прервана. Проверьте результат перед повтором."})
        finally:
            self.server.capacity.release()

    do_POST = do_GET

    def dispatch(self):
        from .http_rejection import discard_rejected_body
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get_all("Host") != [host]:
            discard_rejected_body(self)
            return self.respond(403, {"error": "Invalid host"})
        if (self.headers.get_all("Origin") not in (None, ["http://" + host])
                or any(k.lower() == "forwarded" or k.lower().startswith("x-forwarded-")
                       for k in self.headers)):
            discard_rejected_body(self)
            return self.respond(403, {"error": "Local access only"})
        post = self.command == "POST"
        if not post and self.path == "/healthz":
            self.server.accounts.check()
            return self.respond(200, {"ok": True})
        if not post and self.path in ASSETS:
            data = (STATIC / ASSETS[self.path]).read_bytes()
            if self.path == "/":
                data = data.replace(b'<html lang="ru">', b'<html lang="ru" data-accounts="true">')
            return self.respond(200, data, {"/": "text/html", "/studio.css": "text/css",
                                          "/studio.js": "text/javascript"}[self.path])
        if not self.path.startswith("/api/"):
            return self.respond(404, {"error": "Not found"})
        body = {}
        if post:
            if self.headers.get_all("Origin") != ["http://" + host]:
                discard_rejected_body(self)
                return self.respond(403, {"error": "Invalid origin"})
            if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
                discard_rejected_body(self)
                return self.respond(415, {"error": "Expected JSON"})
            if len(self.headers.get_all("Content-Length", [])) != 1:
                return self.respond(400, {"error": "Missing length"})
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 200000:
                return self.respond(413, {"error": "Invalid size"})
            body = json.loads(self.rfile.read(size).decode())
            if not isinstance(body, dict):
                raise ValueError
        accounts = self.server.accounts
        if post and self.path == "/api/account/login":
            token = accounts.login(body.get("name"), body.get("password"))
            if not token:
                return self.respond(401, {"error": "Неверное имя или пароль."})
            return self.respond(200, {"token": token})
        token = self.headers.get("X-Studio-Token")
        principal = accounts.resolve(token)
        if not principal:
            return self.respond(401, {"error": "Войдите в CareerOS."})
        if post and self.path == "/api/account/logout":
            accounts.logout(token)
            return self.respond(200, {"ok": True})
        if not post and self.path == "/api/account/me":
            return self.respond(200, {"name": principal.name, "role": principal.role})
        if not allowed(principal.role, self.command, self.path, body):
            return self.respond(403, {"error": "Недоступно для этой роли или в режиме учётных записей."})
        workspace = self.server.spaces.get(principal.space)
        status, result = workspace.request(principal.role, self.command, self.path, body)
        self.respond(status, result)


def serve(accounts, port, *, container=False):
    with FileLock(str(accounts.root / "accounts.lock"), timeout=0), Gateway(accounts, port, container=container) as gateway:
        print(f"http://127.0.0.1:{gateway.server_port}", flush=True)
        try:
            gateway.serve_forever()
        except KeyboardInterrupt:
            pass
