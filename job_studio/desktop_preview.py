"""A restricted adapter for the desktop UI preview; no real outbound actions."""
from urllib.parse import urlsplit

from .http_rejection import discard_rejected_body


def seed(core):
    with core.connect() as db:
        if db.execute("SELECT 1 FROM jobs LIMIT 1").fetchone():
            return
    for i, (title, company, location) in enumerate((
        ("Python Engineer", "Orbit Demo", "Kraków"),
        ("Data Science Intern", "Atlas Demo", "Remote"),
        ("Backend Developer", "River Demo", "Warszawa"),
    )):
        core.put(dict(title=title, company=company, location=location,
                      source="Preview", url=f"https://example.org/careeros/{i}",
                      description=f"Demo vacancy · {title} · Python, SQL, REST API. No real applications."))


def preview_handler(base):
    class Preview(base):
        def end_headers(self):
            if self.path == "/":
                self.send_header("Content-Security-Policy",
                                 "default-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                                 "object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; "
                                 "img-src 'self' data:; form-action 'none'")
                self.send_header("Referrer-Policy", "no-referrer")
            super().end_headers()

        def _get(self):
            path = urlsplit(self.path).path
            if path not in {"/", "/launch", "/launch.js", "/studio.js", "/studio.css", "/recovery.js",
                            "/api/ui/revision", "/api/ui/bootstrap", "/api/ui/workers", "/api/ui/vacancies",
                            "/api/ui/vacancy", "/api/ui/activity"}:
                return self.reply({"error": "Unavailable in preview"}, 403)
            super()._get()

        def do_POST(self):
            if (self.path not in {"/api/recovery/login", "/api/job"}
                    or self.headers.get_all("Origin") != [self.server.recovery.origin]):
                discard_rejected_body(self)
                return self.reply({"error": "Демо-режим. Доступно только сохранение черновика."}, 400)
            super().do_POST()
    return Preview
