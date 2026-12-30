"""Synthetic update lifecycle. No real network, Windows launches or user storage."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from job_studio import update_center as uc, update_package as package


class UpdateCenterTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.base / "workspace"
        self.key = Ed25519PrivateKey.generate()
        self.public = base64.b64encode(self.key.public_key().public_bytes_raw())
        self.identity = ("0.1.0-beta.2", self.public, "")
        self.payload = b"offline" * 25000
        self.source = self.base / "fixture.exe"
        self.source.write_bytes(self.payload)
        self.enterContext(patch.object(uc, "choose_installer", return_value=str(self.source)))
        self.enterContext(patch.object(uc, "client", side_effect=lambda: httpx.Client(
            transport=httpx.MockTransport(self.respond))))
        self.calls = []
        self.fixture("0.1.0-beta.3")
        self.center = uc.Center(self.data, self.identity)

    def fixture(self, version):
        self.version = version
        self.info = dict(version=version, file=package.name(version), size=len(self.payload),
                         sha256=hashlib.sha256(self.payload).hexdigest(),
                         notes={"ru": "Проверка", "en": "Changes"})
        self.raw = json.dumps(self.info).encode()
        self.sig = base64.b64encode(self.key.sign(self.raw))

    def respond(self, request):
        self.calls.append(str(request.url))
        if str(request.url) == uc.transport.BETA_FEED:
            return httpx.Response(200, json=dict(manifest=base64.b64encode(self.raw).decode(),
                                                 signature=self.sig.decode()))
        name = request.url.path.split("/")[-1]
        return httpx.Response(200, content={"update.json": self.raw, "update.sig": self.sig,
                                            self.info["file"]: self.payload}[name])

    def act(self, action):
        self.center.action({"action": action, "version": self.version})
        if self.center.task:
            self.center.task.join(5)
            self.assertFalse(self.center.task.is_alive())
        return self.center.status()

    def test_desktop_update_endpoint_checks_session_origin_and_payload(self):
        from http.server import ThreadingHTTPServer
        from types import SimpleNamespace
        from job_studio import desktop_service as desktop

        with ThreadingHTTPServer(("127.0.0.1", 0), desktop.DesktopHandler) as server:
            origin = f"http://127.0.0.1:{server.server_port}"
            server.recovery = SimpleNamespace(origin=origin, authorized=lambda *_: False)
            server.updates = self.center
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with httpx.Client(base_url=origin, trust_env=False) as api:
                    route = "/api/desktop/updates"
                    self.assertEqual(api.get(route).status_code, 403)
                    api.headers["X-Studio-Token"] = desktop.server.TOKEN
                    self.assertFalse(api.get(route).json()["auto"])
                    enable = {"action": "auto", "enabled": True}
                    for foreign in ("null", "https://example.invalid", origin + ".invalid"):
                        self.assertEqual(api.post(route, json=enable, headers={"Origin": foreign}).status_code, 403)
                    api.headers["Origin"] = origin
                    for invalid in (dict(enable, path="bad.exe"), dict(enable, enabled=1), dict(enable, days=0), {"action":"execute"}):
                        self.assertEqual(api.post(route, json=invalid).status_code, 400)
                    self.assertFalse(self.center.auto)
                    self.assertTrue(api.post(route, json=enable).json()["auto"])
                    with patch.object(self.center, "save", side_effect=OSError):
                        self.assertEqual(api.post(route, json=dict(enable, enabled=False)).status_code, 400)
                    self.assertTrue(api.get(route).json()["auto"])
                    self.assertFalse(self.calls)
            finally:
                server.shutdown()
                worker.join(3)

    def test_auto_is_opt_in_limited_and_read_only(self):
        self.center.check_due()
        self.assertFalse(self.calls)
        self.center.action({"action": "auto", "enabled": True})
        self.center = uc.Center(self.data, self.identity)
        self.center.check_due()
        self.center.task.join(5)
        self.center.check_due()
        self.assertEqual(self.calls, [uc.transport.BETA_FEED])
        self.assertFalse(self.center.ready)
        self.assertFalse(self.center.queued)
        self.assertTrue(self.act("skip")["hidden"])
        self.center = uc.Center(self.data, self.identity)
        self.assertTrue(self.center.status()["hidden"])
        self.assertFalse(self.act("check")["hidden"])
        self.assertEqual(self.center.offer["notes"]["en"], "Changes")

    def test_weekly_schedule_survives_restart(self):
        self.center.checked = int(time.time()) - 2 * 86400
        self.center.action({"action": "auto", "enabled": True, "days": 7})
        self.center = uc.Center(self.data, self.identity)
        self.center.check_due()
        self.assertEqual(self.center.status()["days"], 7)
        self.assertIsNone(self.center.task)
        self.center.checked -= 5 * 86400
        self.center.check_due()
        self.center.task.join(5)
        self.assertEqual(self.calls, [uc.transport.BETA_FEED])

    def test_cancel_and_one_shot_handoff(self):
        self.act("check")
        self.assertTrue(self.act("download")["ready"])
        self.assertTrue(self.act("install")["queued"])
        self.assertFalse(self.act("cancel")["queued"])
        self.assertFalse(self.center.finish())
        self.center = uc.Center(self.data, self.identity)
        self.assertFalse(self.center.queued)
        self.assertTrue(self.act("install")["queued"])
        self.assertTrue(self.center.finish())
        self.assertFalse(self.center.finish())
        self.assertEqual(uc.claim(self.data, self.identity).offer, self.info)
        with self.assertRaises(FileNotFoundError):
            uc.claim(self.data, self.identity)
        resumed = uc.Center(self.data, self.identity)
        self.assertEqual(resumed.result, "interrupted")
        self.assertFalse(resumed.queued)
        updated = uc.Center(self.data, (self.version, self.public, ""))
        self.assertEqual(updated.result, "installed")
        self.assertIsNone(updated.offer)
        self.assertEqual(updated.history, [self.version, self.identity[0]])

    def test_expired_approval_and_invalid_action(self):
        with self.assertRaises(ValueError):
            self.center.action({"action": "install", "path": str(self.source)})
        self.act("check")
        self.act("download")
        self.act("install")
        self.center.finish()
        with patch.object(uc.time, "time", return_value=time.time() + 100):
            with self.assertRaises(ValueError):
                uc.claim(self.data, self.identity)
        self.assertFalse((self.center.root / "handoff.json").exists())

    def test_wrong_digest_and_tampering_after_staging(self):
        self.act("check")
        self.source.write_bytes(b"bad")
        self.assertEqual(self.act("download")["error"], "verification")
        self.source.write_bytes(self.payload)
        self.assertTrue(self.act("download")["ready"])
        path = self.center.root / self.version / self.info["file"]
        path.write_bytes(b"x" * len(self.payload))
        self.assertEqual(self.act("install")["error"], "verification")
        self.assertFalse(self.center.ready)
        self.assertTrue(self.act("download")["ready"])
        self.assertEqual(path.read_bytes(), self.payload)
        self.center.busy = lambda: True
        self.assertEqual(self.act("install")["error"], "busy")
        self.assertFalse(self.center.finish())

    def test_invalid_notes_cannot_forge_a_release(self):
        self.raw = self.raw.replace(b"Changes", b"Altered")
        self.assertEqual(self.act("check")["error"], "verification")
        self.assertIsNone(self.center.offer)
        with self.assertRaises(InvalidSignature):
            package.signed_manifest(self.raw, self.sig, self.public)

    def test_stable_stream_checks_publisher_and_version(self):
        self.fixture("0.2.0")
        self.center = uc.Center(self.data, ("0.1.0", self.public, "a"*64))
        self.act("check")
        with patch.object(uc.transport, "check_publisher") as verify:
            self.assertTrue(self.act("download")["ready"])
            self.assertEqual(self.center.progress, 100)
            verify.assert_called_once()
            self.assertTrue(self.act("install")["queued"])
            self.assertEqual(verify.call_count, 2)

    def test_duplicate_click_and_cancel(self):
        self.act("check")
        entered, resume = threading.Event(), threading.Event()

        def wait():
            entered.set()
            resume.wait(3)
            return str(self.source)

        with patch.object(uc, "choose_installer", side_effect=wait) as picker:
            self.center.action({"action":"download", "version":self.version})
            self.assertTrue(entered.wait(2))
            self.center.action({"action":"download", "version":self.version})
            self.center.action({"action":"cancel"})
            resume.set()
            self.center.task.join(5)
            picker.assert_called_once()
        self.assertEqual(self.center.error, "cancelled")
        self.assertFalse(self.center.ready)
        self.assertFalse((self.center.root / self.version).exists())

    def test_offline_and_unpublished_are_distinct(self):
        with patch.object(uc.transport, "discover", side_effect=httpx.ConnectError("offline")):
            self.assertEqual(self.act("check")["error"], "network")
        with patch.object(uc.transport, "discover", side_effect=uc.transport.Unpublished()):
            self.assertEqual(self.act("check")["result"], "unpublished")
        self.assertFalse(self.center.error)

    def test_headless_never_installs_or_polls(self):
        self.center = uc.Center(self.data, self.identity, headless=True)
        self.center.auto = True
        self.center.check_due()
        self.assertFalse(self.calls)
        self.act("check")
        self.act("download")
        with self.assertRaises(ValueError):
            self.act("install")
        self.assertFalse(self.center.finish())
