"""Offline desktop connection tests. Never use the real Windows vault."""
import os
import unittest
from unittest.mock import patch

from job_studio import desktop_connections as api


class DesktopConnections(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"JOB_STUDIO_DESKTOP": "1"}, clear=True))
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
