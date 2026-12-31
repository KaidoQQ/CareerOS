"""Run with python -m job_studio.server; serves only the loopback interface."""

import json
import secrets
import hmac
import re
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import page_format, recovery, schedule, attempts, batches, delivery, mail_accounts, outreach, outreach_api, filter_review, list_pages, linkedin, read_api, resume, workspace_api
from .applications import (
    ApplicationRunner,
    applicant,
    application_events,
    application_history,
    recover_interrupted_submissions,
    record,
    save_applicant,
)
from .core import (
    DATA,
    NEWEST_ORDER,
    generate_one,
    Runner,
    connect,
    detail,
    put_many,
    put,
    save_settings,
    write_config,
    settings,
)
from .endpoint import live_endpoint, read_endpoint, tool_version
from .parse_plus import ParsePlus

STATIC = Path(__file__).with_name("static")
TOKEN = secrets.token_urlsafe(32)
TOOL_VERSION = tool_version()
RUNNER = Runner()
APPLICATIONS = ApplicationRunner()
BATCHES = batches.Queue(APPLICATIONS)
PARSE_PLUS = ParsePlus(APPLICATIONS)


class Handler(BaseHTTPRequestHandler):
    def authorized(self):
        value = self.headers.get("X-Studio-Token")
        return value == TOKEN or (
            hasattr(self.server, "recovery") and self.server.recovery.authorized(value, TOKEN)
        )

    def log_message(self, *_):
        pass

    def reply(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        try:
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            # React may cancel a read while the server is still computing it.
            self.close_connection = True

    def do_GET(self):
        try:
            self._get()
        except ConnectionError:
            self.close_connection = True
        except Exception:
            self.reply({"error": "Unable to load requested data"}, 500)

    def _get(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            return self.reply({"error": "Invalid host"}, 403)
        if self.path == "/launch":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(b'<meta charset="utf-8"><body>Opening CareerOS...<script src="/launch.js"></script>')
            return
        if urlsplit(self.path).path == "/oauth/calendar":
            from . import calendar_google
            try:
                calendar_google.finish(parse_qs(urlsplit(self.path).query))
            except Exception:
                return self.reply({"error":"Calendar connection failed. Check consent and account."}, 400)
            return self.reply({"connected":True,"next":"Return to Outreach and refresh Calendar."})
        if urlsplit(self.path).path == "/oauth/google":
            try:
                mail_accounts.finish(parse_qs(urlsplit(self.path).query))
            except Exception:
                return self.reply({"error":"Gmail connection failed. Check consent and account, then retry."}, 400)
            return self.reply({"connected":True,"next":"Return to Outreach and refresh Gmail."})
        if urlsplit(self.path).path == "/":
            body = (
                (STATIC / "index.html")
                .read_text("utf-8")
                .replace("<html ", "<html data-desktop=true " if getattr(self, "desktop", False) else "<html ", 1)
                .encode()
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)
        elif self.path in ("/studio.css", "/studio.js", "/launch.js", "/recovery.js"):
            body = (STATIC / self.path[1:]).read_bytes()
            if self.path == "/recovery.js":
                public = self.server.recovery.signer.public_key().public_bytes_raw()
                body = body.replace(b"__PUBLIC_KEY__", public.hex().encode())
            self.send_response(200)
            self.send_header(
                "Content-Type",
                ("text/css" if self.path.endswith(".css") else "text/javascript")
                + "; charset=utf-8",
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/health":
            challenge = self.headers.get("X-Studio-Challenge", "")
            if re.fullmatch("[0-9a-f]{64}", challenge):
                return self.reply({"proof": hmac.digest(TOKEN.encode(), challenge.encode(), "sha256").hex()})
            self.reply({"service": "job-studio", "version": 1})
        elif self.path.startswith(("/api/mcp/", "/api/ui/")):
            if not self.authorized():
                return self.reply({"error": "Forbidden"}, 403)
            target = urlsplit(self.path)
            params = parse_qs(target.query, keep_blank_values=True)
            try:
                def param(key, default=""):
                    return params.get(key, [default])[0]

                if target.path == "/api/mcp/application-recovery":
                    with connect() as db:
                        db.execute("BEGIN")
                        payload = attempts.recovery_page(db, int(param("offset", 0)), int(param("limit", 10)))
                elif target.path == "/api/ui/bootstrap":
                    payload = workspace_api.bootstrap(int(param("owner", 1)))
                elif target.path == "/api/ui/revision":
                    payload = workspace_api.revisions(int(param("owner", 1)))
                elif target.path == "/api/ui/vacancies":
                    payload = workspace_api.page(int(param("owner", 1)), param("scope", "matches"),
                        param("query"), param("status"), param("days"), int(param("offset", 0)),
                        int(param("limit", 20)), param("cursor"))
                elif target.path == "/api/ui/vacancy":
                    payload = workspace_api.vacancy(param("id"))
                elif target.path == "/api/ui/activity":
                    payload = {"run_events": list(RUNNER.state.get("events", [])),
                               "application_events": application_events()}
                elif target.path == "/api/ui/workers":
                    payload = read_api.status(RUNNER.state.copy(), APPLICATIONS.state.copy(), PARSE_PLUS.state.copy())
                elif target.path == "/api/mcp/vacancies":
                    payload = read_api.vacancies(
                        query=params.get("query", [""])[0],
                        status=params.get("status", [""])[0],
                        offset=int(params.get("offset", [0])[0]),
                        limit=int(params.get("limit", [20])[0]),
                    )
                    payload = page_format.encode(payload, params.get("layout", ["objects"])[0], "jobs")
                elif target.path == "/api/mcp/events":
                    payload = read_api.events(
                        int(params.get("after_id", [0])[0]),
                        int(params.get("limit", [20])[0]),
                        int(params.get("wait_seconds", [0])[0]),
                    )
                elif target.path == "/api/mcp/status":
                    payload = read_api.status(
                        RUNNER.state.copy(),
                        APPLICATIONS.state.copy(),
                        PARSE_PLUS.state.copy(),
                    )
                elif target.path == "/api/mcp/application-diagnostics":
                    app = APPLICATIONS.state.copy()
                    payload = {
                        "job_id": app.get("job_id"),
                        "message": app.get("message", ""),
                        "diagnostics": app.get("diagnostics", {}),
                    }
                else:
                    return self.reply({"error": "Not found"}, 404)
                self.reply(payload)
            except read_api.SubscriptionLimit as exc:
                self.reply({"error": str(exc)}, 429)
            except list_pages.StaleCursor as exc:
                self.reply({"error": str(exc), "code": "stale_cursor"}, 409)
            except filter_review.MissingProfile as exc:
                self.reply({"error": str(exc), "code": "missing_profile"}, 400)
            except ValueError as exc:
                self.reply({"error": str(exc)}, 400)
        elif urlsplit(self.path).path == "/api/state":
            if not self.authorized():
                return self.reply({"error": "Forbidden"}, 403)
            query = parse_qs(urlsplit(self.path).query)
            workspace = {}
            if "owner" in query:
                try:
                    owner = int(query["owner"][0])
                    cfg = filter_review.profile(owner)
                    with connect() as db:
                        profiles = [dict(r) for r in db.execute("SELECT id,name FROM review_profiles ORDER BY id")]
                        matches = [j["id"] for j in filter_review.matching_jobs(db,cfg)]
                    workspace = {"search": {"owner": owner, "config": cfg, "profiles": profiles, "ids": matches}}
                except filter_review.MissingProfile as exc:
                    return self.reply({"error": str(exc), "code": "missing_profile"}, 400)
                except ValueError as exc:
                    return self.reply({"error":str(exc)},400)
            with connect() as db:
                jobs = [
                    dict(row)
                    for row in db.execute("SELECT * FROM jobs ORDER BY " + NEWEST_ORDER)
                ]
            self.reply(
                {
                    **workspace,
                    "jobs": jobs,
                    "settings": settings(),
                    "run": RUNNER.state,
                    "applicant": applicant(),
                    "application": APPLICATIONS.state,
                    "applications": application_history(),
                    "application_events": application_events(),
                    "parse_plus": PARSE_PLUS.state,
                }
            )
        else:
            self.reply({"error": "Not found"}, 404)

    def do_POST(self):
        from .http_rejection import discard_rejected_body

        action = self.path.removeprefix("/api/recovery/") if self.path.startswith("/api/recovery/") else ""
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            discard_rejected_body(self)
            return self.reply({"error": "Invalid host"}, 403)
        if action not in ("login", "deposit") and not self.authorized():
            discard_rejected_body(self)
            return self.reply({"error": "Forbidden"}, 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > (2900000 if self.path == "/api/mail/stage" else 200000):
                return self.reply({"error": "Request too large"}, 413)
            value = json.loads(self.rfile.read(length) or "{}")
            if not isinstance(value, dict):
                raise ValueError("Expected a JSON object")
            if action:
                origin = self.headers.get("Origin", "")
                manager = self.server.recovery
                if action == "deposit":
                    if (not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", origin)
                            or int(origin.rsplit(":", 1)[1]) > 65535):
                        return self.reply({"error": "Invalid origin"}, 403)
                elif origin != manager.origin:
                    return self.reply({"error": "Invalid origin"}, 403)
                if action == "login":
                    result = manager.login(value.get("ticket"), TOKEN)
                else:
                    result = manager.transfer(action, value, self.headers.get("X-Studio-Token"), origin)
                if result is None:
                    return self.reply({"error": "Invalid or expired confirmation"}, 403)
                if action == "deposit":
                    self.send_response(204)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                return self.reply(result)
            if self.path == "/api/schedule":
                return self.reply(schedule.handle(value))
            if self.path == "/api/queue-jobs":
                return self.reply(workspace_api.queue_jobs(value["ids"]))
            elif self.path == "/api/linkedin/search":
                limit = value.get("limit", 25)
                if type(limit) is not int or not 1 <= limit <= 100:
                    raise ValueError("Укажи лимит от 1 до 100")
                jobs = linkedin.search(value.get("url") or settings().get("linkedin_search_url") or linkedin.DEFAULT_SEARCH)
                selected = jobs[:limit]
                results = put_many(selected[::-1])
                added = sum(inserted for _, inserted in results)
                ids = [key for key, _ in results]
                return self.reply({"found": len(jobs), "added": added, "existing": len(ids)-added, "job_ids": ids[::-1]})
            elif self.path == "/api/settings":
                save_settings(value)
            elif self.path == "/api/applicant":
                save_applicant(value)
            elif self.path == "/api/review/market":
                from .career_intelligence import overview
                return self.reply(overview(value.get("owner"), value.get("filters"), gaps=value.get("gaps") is True,
                                           trends=value.get("trends") is True, salaries=value.get("salaries"),
                                           roadmap=value.get("roadmap"), pay_pages=value.get("pay_pages")))
            elif self.path == "/api/review/practice":
                from .career_roadmap import mark
                return self.reply(mark(value))
            elif self.path == "/api/review/adaptive":
                from .adaptive_scoring import change
                return self.reply(change(value))
            elif self.path == "/api/review/state":
                return self.reply(filter_review.state(value.get("owner", 1), value.get("batch")))
            elif self.path == "/api/review/start":
                return self.reply(filter_review.start(value.get("owner", 1), value.get("next_after")))
            elif self.path == "/api/review/label":
                return self.reply(filter_review.label(value.get("id"), value.get("choice"), value.get("owner", 1)))
            elif self.path == "/api/review/profile":
                return self.reply(filter_review.save_profile(value.get("owner", 1), value.get("config"),
                                                             create=value.get("create") is True))
            elif self.path == "/api/profiles":
                filter_review.profile()
                with connect() as db:
                    return self.reply({"profiles":[dict(r) for r in db.execute("SELECT id,name FROM review_profiles ORDER BY id")]})
            elif self.path == "/api/search":
                page = filter_review.search(value.get("owner",1), value.get("offset",0), value.get("limit",20), value.get("cursor",""))
                return self.reply(page_format.encode(page, value.get("layout", "objects"), "jobs"))
            elif self.path == "/api/prescore":
                return self.reply(resume.advisory(value.get("owner",1), value["id"],
                    include_skills=value.get("include_skills") is True))
            elif self.path.startswith("/api/cv/"):
                owner, job_id = value.get("owner",1), value.get("job_id","")
                if self.path == "/api/cv/read":
                    return self.reply(resume.read(owner,job_id))
                if self.path == "/api/cv/save":
                    return self.reply(resume.save(owner,job_id,value.get("text"),value.get("revision")))
                if self.path == "/api/cv/preview":
                    return self.reply(resume.preview(owner,job_id,value.get("text","")))
                if self.path == "/api/cv/guidance":
                    return self.reply(resume.guidance(owner,job_id))
                if self.path == "/api/cv/pdf":
                    from . import resume_pdf
                    return self.reply(resume_pdf.export(owner, job_id, value.get("revision")))
                if self.path == "/api/cv/export":
                    return self.reply(resume.export(owner,job_id,download=value.get("download") is True))
                return self.reply({"error":"Not found"},404)
            elif self.path.startswith("/api/mcp/outreach/"):
                action = self.path.removeprefix("/api/mcp/outreach/")
                result = outreach_api.handle(action, value)
                if action in ("companies", "queue"):
                    result = page_format.encode(result, value.get("layout", "objects"))
                return self.reply(result)
            elif self.path.startswith("/api/mcp-setup/"):
                from . import mcp_setup
                return self.reply(mcp_setup.handle(self.path.removeprefix("/api/mcp-setup/"), value,
                                                   getattr(self, "desktop", False)))
            elif self.path.startswith("/api/interview/"):
                from . import interview_replies
                return self.reply(interview_replies.handle(self.path.removeprefix("/api/interview/"), value))
            elif self.path.startswith("/api/calendar/"):
                from . import calendar_service
                return self.reply(calendar_service.handle(
                    self.path.removeprefix("/api/calendar/"), value, self.server.server_port))
            elif self.path.startswith("/api/mail/"):
                return self.reply(delivery.handle(self.path.removeprefix("/api/mail/"), value, self.server.server_port))
            elif self.path.startswith("/api/outreach/"):
                return self.reply(outreach.handle(self.path.removeprefix("/api/outreach/"), value))
            elif self.path == "/api/manual-platforms":
                return self.reply(batches.platforms())
            elif self.path.startswith("/api/submissions/"):
                return self.reply(BATCHES.request(self.path.removeprefix("/api/submissions/"), value))
            elif self.path == "/api/apply/gmail":
                from . import sent_mail
                return self.reply(sent_mail.link(value))
            elif self.path == "/api/apply":
                APPLICATIONS.start(value["id"])
            elif self.path in ("/api/apply/resume", "/api/apply/cancel"):
                APPLICATIONS.control(self.path.rsplit("/", 1)[-1], value.get("id", APPLICATIONS.state.get("job_id")), value.get("attempt_id"))
            elif self.path == "/api/apply/answers":
                APPLICATIONS.accept_answers(
                    value["id"], value.get("answers", {}), value.get("remember", False), value.get("attempt_id")
                )
            elif self.path == "/api/apply/finish":
                APPLICATIONS.finish_manual(value["id"], value.get("attempt_id"))
            elif self.path == "/api/parse-plus":
                PARSE_PLUS.start(
                    value["url"].strip(),
                    value.get("title", ""),
                    value.get("apply", False),
                )
            elif self.path == "/api/apply/resolve":
                return self.reply(attempts.resolve(value["id"], value.get("attempt_id"), value.get("result")))
            elif self.path == "/api/key":
                import keyring

                key = value.get("key", "").strip()
                if not key:
                    raise ValueError("Enter a key")
                from .credentials import vault
                keyring.set_password(vault(), "INFERCOM_API_KEY", key)
            elif self.path == "/api/run":
                owner = value.get("owner")
                search_profile = filter_review.profile(owner) if owner is not None else None
                if owner not in (1, None) and value.get("drafts", True):
                    raise ValueError("Автоматические письма используют основной профиль отклика.")
                if value.get("drafts", True) and not (search_profile or settings())["profile"].strip():
                    raise ValueError(
                        "Save your verified profile before generating letters"
                    )
                if not RUNNER.start(value.get("drafts", True), search_profile):
                    return self.reply({"error": "A run is already active"}, 409)
            elif self.path == "/api/filter-decision":
                RUNNER.decide(value.get("token"), value.get("approved"))
                return self.reply({"ok": True})
            elif self.path == "/api/stop":
                RUNNER.stop.set()
            elif self.path == "/api/job/card":
                from .job_card import card
                return self.reply(card(value.get("owner", 1), value.get("id")))
            elif self.path == "/api/job/preview":
                return self.preview_letter(value)
            elif self.path == "/api/job/generate":
                return self.reply(generate_one(value.get("id"), value.get("revision"), value.get("owner"),
                    letter_style=value.get("letter_style"), letter_custom=value.get("letter_custom", "")))
            elif self.path == "/api/job":
                return self.reply(workspace_api.save_letter(
                    value["id"], value.get("draft", workspace_api.UNCHANGED), value.get("status"), value.get("revision")
                ))
            elif self.path == "/api/import":
                put(
                    detail(
                        value["url"],
                        value.get("title", "Imported vacancy"),
                        "Manual import",
                    )
                )
            else:
                return self.reply({"error": "Not found"}, 404)
            self.reply({"ok": True})
        except KeyError:
            self.reply({"error": "Missing required field"}, 400)
        except workspace_api.MissingVacancy as exc:
            self.reply({"error": str(exc)}, 404)
        except workspace_api.Conflict as exc:
            self.reply({"error": str(exc)}, 409)
        except ValueError as exc:
            self.reply({"error": str(exc)}, 400)
        except Exception as exc:
            self.reply({"error": type(exc).__name__ + ": operation failed"}, 500)


    def preview_letter(self, value):
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

        def send(**event):
            self.wfile.write((json.dumps(event) + "\n").encode())
            self.wfile.flush()

        try:
            try:
                result = generate_one(value.get("id"), value.get("revision"), value.get("owner"),
                                      letter_style=value.get("letter_style"),
                                      letter_custom=value.get("letter_custom", ""),
                                      on_delta=lambda piece: send(delta=piece))
            except Exception:
                send(error=True)
                return
            send(done=result)
        except OSError:
            # Browser closed the preview. No draft or submission to replay.
            return


class StudioServer(ThreadingHTTPServer):
    request_queue_size = 64

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
        self.recovery = recovery.Recovery(self.server_port)


def serve(*, ready=None, handler=Handler):
    from . import backup
    recover_interrupted_submissions()
    delivery.recover()
    backup.schedule(DATA)
    signer = recovery.signing_key(DATA, write_config)
    server = recovery.bind(StudioServer, handler, DATA)
    server.recovery.signer = signer
    write_config(DATA / "last-port.json", {"port": server.server_port})
    url = f"http://127.0.0.1:{server.server_port}"
    DATA.mkdir(parents=True, exist_ok=True)
    endpoint = DATA / "endpoint.json"
    write_config(endpoint, {"url": url, "token": TOKEN, "tools": TOOL_VERSION}, private=True)
    from . import mail_monitor
    schedule_stop = schedule.start(RUNNER)
    mail_monitor.start(schedule_stop)
    try:
        if ready is not None:
            ready(server, recovery.launch_url(url, TOKEN))
        else:
            print(url, flush=True)
            if "--no-browser" not in sys.argv:
                webbrowser.open(recovery.launch_url(url, TOKEN))
        server.serve_forever()
    except KeyboardInterrupt:
        RUNNER.stop.set()
    finally:
        schedule_stop.set()
        RUNNER.stop.set()
        with APPLICATIONS.lifecycle:
            BATCHES.closed = True
        APPLICATIONS.shutdown()
        server.server_close()
        if read_endpoint(endpoint).get("token") == TOKEN:
            endpoint.unlink(missing_ok=True)


def main():
    from filelock import FileLock, Timeout

    DATA.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(str(DATA / "server.lock"), timeout=0):
            serve()
    except Timeout:
        endpoint = DATA / "endpoint.json"
        active = live_endpoint(endpoint)
        if active:
            url = active["url"]
            print(url, flush=True)
            if "--no-browser" not in sys.argv:
                webbrowser.open(recovery.launch_url(url, active["token"]))
        else:
            print("CareerOS is starting; try again shortly.", file=sys.stderr)


if __name__ == "__main__":
    main()
