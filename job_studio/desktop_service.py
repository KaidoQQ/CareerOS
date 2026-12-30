"""Desktop-only API and the supervised lifetime shared by the GUI and MCP."""
import json
import os
import threading
import time

from filelock import FileLock, Timeout

from . import core, desktop_tools, desktop_workspace, endpoint, recovery, server


def read_language(directory):
    try:
        lang = json.loads((directory / "language.json").read_text("utf8"))
        return lang if lang in ("ru", "en") else None
    except (OSError, ValueError):
        return None


def save_language(directory, lang):
    if lang not in ("ru", "en"):
        raise ValueError("Invalid language")
    core.write_config(directory / "language.json", lang)


class DesktopHandler(server.Handler):
    desktop = True
    guard = threading.Lock()
    sequence = -1

    def end_headers(self):
        if self.path == "/":
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                             "object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; "
                             "img-src 'self' data:; form-action 'none'")
            self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def _get(self):
        if self.path not in ("/api/desktop/view", "/api/desktop/diagnostics", "/api/desktop/updates"):
            return super()._get()
        if self.headers.get_all("Host") != [self.server.recovery.origin[7:]] or not self.authorized():
            return self.reply({"error": "Forbidden"}, 403)
        if self.path == "/api/desktop/updates":
            return self.reply(self.server.updates.status())
        if self.path == "/api/desktop/diagnostics":
            return self.reply(desktop_tools.checks())
        with self.guard:
            try:
                view = json.loads((core.DATA / "desktop-view.json").read_text("utf8"))
            except (OSError, ValueError):
                view = {}
            self.reply({"view": view, "language": read_language(core.DATA), "hold": (core.DATA / "review-before-submit").exists()})

    def do_POST(self):
        from .http_rejection import discard_rejected_body

        if self.path not in ("/api/desktop/view", "/api/desktop/pdf", "/api/desktop/language", "/api/desktop/connections", "/api/desktop/updates"):
            return super().do_POST()
        origin = self.server.recovery.origin
        if (self.headers.get_all("Host") != [origin[7:]] or self.headers.get_all("Origin") != [origin]
                or not self.authorized()):
            discard_rejected_body(self)
            return self.reply({"error": "Forbidden"}, 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 200000:
                raise ValueError()
            value = json.loads(self.rfile.read(length))
            if self.path == "/api/desktop/updates":
                try:
                    return self.reply(self.server.updates.action(value))
                except (ValueError, OSError):
                    return self.reply({"error": "Update request rejected"}, 400)
            if self.path == "/api/desktop/connections":
                from .desktop_connections import setup
                try:
                    result = setup(value)
                except (KeyError, TypeError, ValueError) as exc:
                    code = str(exc) if str(exc) in ("external", "exists", "local") else "invalid"
                    return self.reply({"error": "Check connection settings", "code": code}, 400)
                except Exception:
                    return self.reply({"error": "Connection setup unavailable", "code": "vault"}, 500)
                return self.reply(result)
            if self.path == "/api/desktop/language":
                with self.guard:
                    try:
                        save_language(core.DATA, value["language"])
                    except OSError:
                        return self.reply({"error": "Could not save language"}, 500)
                return self.reply({"ok": True})
            if self.path == "/api/desktop/pdf":
                try:
                    return self.reply({"path": desktop_tools.pick_pdf(read_language(core.DATA))})
                except Exception:
                    return self.reply({"error": "Не удалось открыть PDF. Проверьте формат и доступ."}, 400)
            if not isinstance(value, dict) or type(value.get("seq")) is not int:
                raise ValueError()
            state = {k: value[k] for k in ("owner", "tab", "selected", "filters", "edit", "discovery", "seq")}
            if "tour" in value:
                if type(value["tour"]) is not int or not -1 <= value["tour"] <= 5:
                    raise ValueError()
                state["tour"] = value["tour"]
            if (type(state["owner"]) is not int or state["owner"] < 1 or not isinstance(state["tab"], str)
                    or not isinstance(state["filters"], dict) or not isinstance(state["discovery"], dict)
                    or state["selected"] is not None and not isinstance(state["selected"], str)
                    or state["edit"] is not None and not isinstance(state["edit"], dict)):
                raise ValueError()
            with self.guard:
                if state["seq"] > type(self).sequence:
                    core.write_config(core.DATA / "desktop-view.json", state, private=True)
                    type(self).sequence = state["seq"]
            self.reply({"ok": True})
        except (ValueError, KeyError, TypeError, RecursionError):
            self.reply({"error": "Invalid desktop view"}, 400)


def announce(url):
    print(json.dumps({"protocol": 1, "pid": os.getpid(), "launch": url}), flush=True)


def wait_for_shell():
    """Keep stdin idle while frozen Windows workers initialise inherited handles."""
    import sys
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        handle = wintypes.HANDLE(msvcrt.get_osfhandle(sys.stdin.fileno()))
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        if kernel.GetFileType(handle) == 3:  # FILE_TYPE_PIPE
            available = wintypes.DWORD()
            while kernel.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None):
                if available.value:
                    return sys.stdin.buffer.readline(16).strip() == b"QUIT"
                time.sleep(.2)
            return  # shell closed its write end
    return sys.stdin.buffer.readline(16).strip() == b"QUIT"


def run(*, headless=False, stop=None, online=None):
    data = core.DATA
    # Coordinate with offline import and rollback before taking the shared BAT lock.
    with FileLock(data.parent / "provision.lock", timeout=10):
        if not (data / "desktop.json").is_file():
            raise ValueError("Initialize CareerOS Desktop first")
        lock = FileLock(data / "server.lock", timeout=0)
        try:
            lock.acquire()
        except Timeout:
            lock = None
    if lock is None:
        for _ in range(50):
            current = endpoint.live_endpoint(data / "endpoint.json")
            if current:
                if current.get("tools") != server.TOOL_VERSION:
                    raise ValueError("Restart the other instance after update")
                if headless:
                    online.set()
                else:
                    announce(recovery.launch_url(current["url"], current["token"]))
                    wait_for_shell()
                return
            time.sleep(.1)
        raise TimeoutError("Workspace busy without a verified endpoint")

    from .update_center import Center, installed
    handoff = threading.Event()

    def ready(http, url):
        http.updates = Center(data, installed(), headless=headless, busy=lambda: bool(
            server.RUNNER.state.get("running") or server.APPLICATIONS.state.get("running")))
        http.updates.schedule()
        def watch():
            try:
                if headless:
                    stop.wait()
                elif wait_for_shell() and http.updates.finish():
                    handoff.set()
            finally:
                http.updates.stop.set()
                http.shutdown()
        threading.Thread(target=watch, daemon=True).start()
        if headless:
            online.set()
        else:
            announce(url)

    try:
        desktop_workspace.check_version(data / "jobs.sqlite3")
        server.serve(ready=ready, handler=DesktopHandler)
        return handoff.is_set()
    finally:
        lock.release()


def mcp(*, read_only=False):
    """Only start a private service when the window is closed and setup is complete."""
    from . import mcp_server
    if not (core.DATA / "desktop.json").exists():
        raise ValueError("Initialize CareerOS Desktop before connecting MCP")
    stop = threading.Event()
    ready = threading.Event()
    worker = threading.Thread(target=run, kwargs=dict(headless=True, stop=stop, online=ready), daemon=True)
    worker.start()
    try:
        if not ready.wait(30):
            raise TimeoutError("Desktop endpoint unavailable")
        mcp_server.main(read_only=read_only)
    finally:
        stop.set()
        worker.join(timeout=8)
