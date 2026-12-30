"""Offline desktop connection tests. Never use the real Windows vault."""
import os
import unittest
from unittest.mock import patch

from job_studio import desktop_connections as api


class DesktopConnections(unittest.TestCase):
    def setUp(self):
        clean_env = {k: os.environ[k] for k in ("PATH","SYSTEMROOT","TEMP","TMP") if k in os.environ}
        clean_env.update(JOB_STUDIO_DESKTOP="1", PYTHON_DOTENV_DISABLED="1")
        self.enterContext(patch.dict(os.environ, clean_env, clear=True))
        self.store = {}
        self.enterContext(patch.object(api.keyring, "get_password", lambda service, k: self.store.get(k)))
        self.enterContext(patch.object(api.keyring, "set_password", lambda service, k, v: self.store.update({k:v})))
        self.enterContext(patch.object(api.keyring, "delete_password", lambda service, k: self.store.pop(k)))
        self.google = dict(owner=1, action="google", clientId="dummy.apps.googleusercontent.com", secret="test-key")

    def test_select_provider_and_protect_key(self):
        for provider, variable in api.AI.items():
            value = dict(owner=1, action="ai", provider=provider, key="test-1")
            self.assertEqual(api.setup(value), {"ok": True})
            self.assertEqual(self.store[variable], "test-1")
            with self.assertRaises(ValueError):
                api.setup(dict(value, key="test-2"))
            api.setup(dict(value, key="test-2", replace=True))
            self.assertEqual(self.store[variable], "test-2")
            with patch.dict(os.environ, {variable:"external"}), self.assertRaises(ValueError):
                api.setup(dict(value, replace=True))

    def test_local_only(self):
        for override in ({"JOB_STUDIO_ACCOUNT_WORKER":"1"}, {"JOB_STUDIO_DESKTOP":"0"}):
            with patch.dict(os.environ, override), self.assertRaises(ValueError):
                api.setup(self.google)
        self.assertFalse(self.store)

    def test_client_format_and_existing_authorization(self):
        with self.assertRaises(ValueError):
            api.setup(dict(self.google, clientId="wrong"))
        self.assertFalse(self.store)
        api.setup(self.google)
        with self.assertRaises(ValueError):
            api.setup(dict(self.google, secret="changed"))
        self.assertEqual(self.store["GOOGLE_CLIENT_SECRET"], "test-key")

    def test_partial_write_rollback(self):
        def write(_, key, value):
            if key == "GOOGLE_CLIENT_SECRET":
                raise RuntimeError()
            self.store[key] = value
        with patch.object(api.keyring, "set_password", write), self.assertRaises(RuntimeError):
            api.setup(self.google)
        self.assertEqual(self.store, {})

    def test_desktop_origin_auth_and_tour_persistence(self):
        import json
        import tempfile
        import threading
        from http.server import ThreadingHTTPServer
        from pathlib import Path
        from types import SimpleNamespace
        import httpx
        from job_studio import server
        from job_studio.desktop_service import DesktopHandler

        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(api.core, "DATA", folder))
        self.enterContext(patch.object(DesktopHandler, "sequence", -1))
        http = ThreadingHTTPServer(("127.0.0.1", 0), DesktopHandler)
        self.addCleanup(http.server_close)
        origin = f"http://127.0.0.1:{http.server_port}"
        http.recovery = SimpleNamespace(origin=origin, authorized=lambda *_: False)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)
        with httpx.Client(base_url=origin, trust_env=False, headers={
                "Origin":origin, "X-Studio-Token":server.TOKEN}) as client:
            url = "/api/desktop/connections"
            for bad in ({"Origin":"https://example.invalid"}, {"X-Studio-Token":"wrong"}):
                self.assertEqual(client.post(url, json=self.google, headers=bad).status_code, 403)
            self.assertFalse(self.store)
            self.assertEqual(client.post(url, json=self.google).json(), {"ok":True})
            info = client.post(url, json={"owner":1,"action":"status"}).json()
            self.assertTrue(info["google"])
            self.assertNotIn("test-key", json.dumps(info))
            view = dict(owner=1, tab="settings/ai", filters={}, selected=None, edit=None, discovery={}, seq=1)
            for invalid in [True, -2, 6, "3"]:
                self.assertEqual(client.post("/api/desktop/view", json=dict(view,tour=invalid)).status_code, 400)
            for i, step in enumerate([0, 3, -1], 1):
                self.assertEqual(client.post("/api/desktop/view", json=dict(view,tour=step,seq=i)).status_code, 200)
                self.assertEqual(client.get("/api/desktop/view").json()["view"]["tour"], step)
