import json
import secrets
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from job_studio import recovery, server


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.manager = recovery.Recovery(54001)
        self.origin = "http://127.0.0.1:54002"

    def test_preferred_port_and_occupied_fallback(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        def start():
            return recovery.bind(server.StudioServer, server.Handler, folder)
        with start() as first:
            port = first.server_port
            (folder / "last-port.json").write_text(json.dumps({"port": port}))
        with start() as second:
            self.assertEqual(second.server_port, port)
            with start() as fallback:
                self.assertNotEqual(fallback.server_port, port)
                self.assertEqual(fallback.server_address[0], "127.0.0.1")

    def test_launch_scoped_to_port_and_server_and_once(self):
        ticket = recovery.launch_url(self.manager.origin, "test-key").split("#")[1]
        self.assertIsNone(self.manager.login(ticket, "new-key"))
        self.assertIsNone(recovery.Recovery(54003).login(ticket, "test-key"))
        with patch("time.time", return_value=int(ticket.split(".")[0]) + 60):
            self.assertIsNone(self.manager.login(ticket, "test-key"))
        session = self.manager.login(ticket, "test-key")["session"]
        self.assertNotEqual(session, "test-key")
        self.assertTrue(self.manager.authorized(session, "test-key"))
        self.assertIsNone(self.manager.login(ticket, "test-key"))

    def snapshot(self):
        ticket = self.manager.transfer("issue", {}, "session", self.manager.origin)
        _, port, ident, secret, _ = ticket["code"].split(".")
        iv = secrets.token_bytes(12)
        aad = f"C1.{port}.{ident}.{self.origin}".encode()
        snapshot = dict(owner=2, tab="mail", filters={"q": "Kraków"}, drafts={"1": "text"})
        raw = AESGCM(bytes.fromhex(secret)).encrypt(iv, json.dumps(snapshot).encode(), aad)
        return dict(id=ident, box=(iv + raw).hex()), snapshot

    def test_binding_and_atomic_consumption(self):
        body, expected = self.snapshot()
        def send(_):
            return self.manager.transfer("deposit", body, None, self.origin)
        def take(_):
            return self.manager.transfer("take", body, "session", self.manager.origin)
        self.assertEqual(take(0), {"status": "waiting"})
        self.assertIsNone(self.manager.transfer("deposit", body, None, self.manager.origin))
        self.assertIsNone(self.manager.transfer("deposit", dict(body, box="00"), None, self.origin))
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(send, range(8))), 1)
            self.assertIsNone(self.manager.transfer("take", body, "other", self.manager.origin))
            results = list(filter(None, pool.map(take, range(8))))
            self.assertEqual(results, [{"status": "ready", "state": expected}])
        self.assertIsNone(send(0))

    def test_expiry(self):
        with patch("time.monotonic", return_value=100):
            body, _ = self.snapshot()
        with patch("time.monotonic", return_value=220):
            self.assertIsNone(self.manager.transfer("deposit", body, None, self.origin))
            self.assertIsNone(self.manager.transfer("take", body, "session", self.manager.origin))
