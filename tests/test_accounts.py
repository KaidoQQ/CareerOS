import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from job_studio import accounts
from job_studio.account_server import Gateway


class AccountTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.store = accounts.Accounts(folder)
        self.password = "non-production fixture"
        self.store.change("add", "alice", self.password)

    def test_expiry_revocation_reset_and_throttle(self):
        def login():
            return self.store.login("alice", self.password)
        token = login()
        self.assertEqual(self.store.resolve(token).role, "editor")
        with patch("time.monotonic", return_value=10**12):
            self.assertIsNone(self.store.resolve(token))
        token = login()
        self.store.change("disable", "alice")
        self.assertIsNone(self.store.resolve(token))
        self.assertIsNone(login())
        self.store.change("enable", "alice")
        token = login()
        self.store.change("password", "alice", "different test password")
        self.assertIsNone(self.store.resolve(token))
        for _ in range(5):
            self.assertIsNone(login())
        with self.assertRaises(BlockingIOError):
            login()

    def test_no_operator_keys_in_workers(self):
        from job_studio import credentials
        with patch.dict("os.environ", JOB_STUDIO_ACCOUNT_WORKER="1", GEMINI_API="fixture"):
            self.assertIsNone(credentials.get_key("GEMINI_API"))

    def test_account_gateway(self):
        self.store.change("add", "bob", self.password)
        self.store.change("add", "reader", self.password, share="alice", role="viewer")
        gateway = self.enterContext(Gateway(self.store))
        thread = threading.Thread(target=gateway.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(gateway.shutdown)
        url = f"http://127.0.0.1:{gateway.server_port}"
        client = self.enterContext(httpx.Client(base_url=url, headers={"Origin": url},
                                                 trust_env=False, timeout=30))

        def session(name):
            response = client.post("/api/account/login", json=dict(name=name, password=self.password))
            return {"X-Studio-Token": response.json()["token"]}

        bootstrap = "/api/ui/bootstrap?owner=1"
        self.assertEqual(client.get(bootstrap).status_code, 401)
        self.assertEqual(client.post("/api/account/login", headers={"Origin": "https://example.org"},
                                     json={}).status_code, 403)
        self.assertEqual(client.get("/", headers={"Host": "example.org"}).status_code, 403)
        alice, bob, reader = map(session, ["alice", "bob", "reader"])
        self.assertEqual(client.post("/api/applicant", headers=alice, json={"city": "private"}).status_code, 200)
        for headers, city in ((alice,"private"), (reader,"private"), (bob,"")):
            response = client.get(bootstrap, headers=headers)
            self.assertEqual(response.status_code, 200, response.text[:100])
            self.assertEqual(response.json()["applicant"]["city"], city)
        for header in ({"Origin":"https://example.org"}, {"X-Forwarded-Host":"example.org"},
                       {"Forwarded":"proto=https"}, {"Host":"localhost"}):
            self.assertEqual(client.get(bootstrap, headers={**alice, **header}).status_code, 403)
        self.assertEqual(client.post("/api/applicant", headers=reader, json={"city":"bad"}).status_code, 403)
        self.assertEqual(client.post("/api/review/profile", headers=alice, json={
            "create":True, "owner":1, "config":{"name":"private-team"}}).status_code, 200)
        self.assertEqual(client.get("/api/ui/bootstrap?owner=2", headers=bob).status_code, 400)
        for path, data in [("applicant", {"cv_path":"outside.pdf"}),
                           ("review/profile", {"config":{"cv_path":"outside.pdf"}}),
                           ("apply", {}), ("key", {}), ("recovery/login", {}), ("mail/send", {}),
                           ("settings", {"sources":[]}), ("run", {"drafts":True})]:
            self.assertEqual(client.post("/api/"+path, headers=alice, json=data).status_code, 403)
        self.assertEqual(client.post("/api/account/logout", headers=alice, json={}).status_code, 200)
        self.assertEqual(client.get(bootstrap, headers=alice).status_code, 401)
        self.store.change("revoke", "bob")
        self.assertEqual(client.get(bootstrap, headers=bob).status_code, 401)
