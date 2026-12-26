"""Exercise the actual OAuth callback on loopback. Google and Windows Vault are local fakes."""
import base64
import hashlib
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from job_studio import core, desktop_workspace, mail_accounts as gmail
from job_studio.desktop_service import DesktopHandler


class LocalGoogle(unittest.TestCase):
    def test_browser_callback_token_refresh_and_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp) / "workspace"
            desktop_workspace.provision(data)
            with patch.object(core, "DATA", data), patch.dict(os.environ, JOB_STUDIO_DESKTOP="1"):
                self.exercise()

    def exercise(self):
        vault = {("CareerOS.Desktop","GOOGLE_CLIENT_ID"): "local-id",
                 ("CareerOS.Desktop","GOOGLE_CLIENT_SECRET"): "local-secret"}
        server = ThreadingHTTPServer(("127.0.0.1", 0), DesktopHandler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        seen = []

        def exchange(url, data, timeout):
            self.assertEqual(url, gmail.TOKEN)
            self.assertEqual(data["client_secret"], "local-secret")
            seen.append(data["grant_type"])
            if data["grant_type"] == "authorization_code":
                digest = hashlib.sha256(data["code_verifier"].encode()).digest()
                self.assertEqual(base64.urlsafe_b64encode(digest).decode().rstrip("="), query["code_challenge"][0])
                self.assertEqual(data["redirect_uri"], query["redirect_uri"][0])
            else:
                self.assertEqual(data["refresh_token"], "fake-refresh")
            return httpx.Response(200, json=dict(refresh_token="fake-refresh", access_token="local-access",
                                                 scope=gmail.SEND+" "+gmail.METADATA))

        def identity(url, headers, timeout):
            self.assertEqual(headers["Authorization"], "Bearer local-access")
            return httpx.Response(200, request=httpx.Request("GET", url),
                                  json=dict(sub="fixture", email="test@example.org", email_verified=True))

        with patch.dict(os.environ, GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET=""), \
                patch.object(gmail.keyring,"get_password",side_effect=lambda service,k: vault.get((service,k))), \
                patch.object(gmail.keyring,"set_password",side_effect=lambda s,k,v: vault.update({(s,k):v})), \
                patch.object(gmail.httpx,"post",side_effect=exchange), patch.object(gmail.httpx,"get",side_effect=identity), \
                httpx.Client(trust_env=False) as browser:
            minimal = gmail.begin(1, server.server_port)["url"]
            scopes = parse_qs(urlsplit(minimal).query)["scope"][0].split()
            self.assertCountEqual(scopes, ["openid", "email", gmail.SEND])
            url = gmail.begin(1, server.server_port, metadata=True)["url"]
            query = parse_qs(urlsplit(url).query)
            self.assertCountEqual(query["scope"][0].split(), ["openid", "email", gmail.SEND, gmail.METADATA])
            self.assertEqual(query["client_id"], ["local-id"])
            callback = query["redirect_uri"][0] + "?" + urlencode(dict(code="test", state=query["state"][0]))
            self.assertEqual(browser.get(callback).status_code, 200)
            self.assertEqual(browser.get(callback).status_code, 400)
            with core.connect() as db:
                account = dict(db.execute("SELECT * FROM gmail_accounts").fetchone())
                self.assertEqual(db.execute("SELECT count(*) FROM gmail_metadata_access").fetchone()[0], 1)
            self.assertEqual(gmail.access(account), "local-access")
            self.assertEqual(seen, ["authorization_code", "refresh_token"])
            self.assertNotIn(b"fake-refresh", (core.DATA / "jobs.sqlite3").read_bytes())
            with patch.object(gmail.httpx, "post", return_value=httpx.Response(503)), \
                    self.assertRaises(ValueError):
                gmail.disconnect(1, revoke=True)
            self.assertEqual(gmail.access(account), "local-access")
            with patch.object(gmail.httpx, "post", return_value=httpx.Response(200)) as revoke, \
                    patch.object(gmail.keyring, "delete_password", side_effect=lambda s,k: vault.pop((s,k))):
                gmail.disconnect(1, revoke=True)
                revoke.assert_called_once_with("https://oauth2.googleapis.com/revoke",
                                               data={"token": "fake-refresh"}, timeout=10)
            with self.assertRaisesRegex(ValueError, "Reconnect Gmail"):
                gmail.access(account)
            with core.connect() as db:
                self.assertIsNone(db.execute("SELECT 1 FROM gmail_accounts").fetchone())
                self.assertIsNone(db.execute("SELECT 1 FROM gmail_metadata_access").fetchone())
