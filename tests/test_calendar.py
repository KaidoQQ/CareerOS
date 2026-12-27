"""Offline Calendar OAuth, DST and write-safety regression tests."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx

from job_studio import calendar_google as google, calendar_service as calendar, core, filter_review
from job_studio.calendar_google import api as real_api


class CalendarTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        self.enterContext(patch.object(google, "pending", {}))
        self.vault = {}
        self.enterContext(patch.object(google.keyring, "set_password",
                                      side_effect=lambda s, k, v: self.vault.update({(s, k): v})))
        self.enterContext(patch.object(google.keyring, "get_password",
                                      side_effect=lambda s, k: self.vault.get((s, k))))
        self.enterContext(patch.object(google.keyring, "delete_password",
                                      side_effect=lambda s, k: self.vault.pop((s, k))))
        self.enterContext(patch.object(google.mail_accounts, "client", return_value={"client_id": "test"}))
        self.exchange = self.enterContext(patch.object(google.mail_accounts, "exchange", return_value=dict(
            refresh_token="fixture-secret", access_token="fixture", scope=" ".join(google.SCOPES))))
        self.identity = self.enterContext(patch.object(google.mail_accounts, "identity",
                                                       return_value=("sub", "test@example.org")))
        self.calls = []
        self.free = True
        self.fail = ""
        self.enterContext(patch.object(google, "api", side_effect=self.api))
        self.form = dict(local="2028-05-01T12:00", minutes=30, zone="Europe/Warsaw")

    def api(self, token, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/freeBusy":
            return {"calendars": {i["id"]: {"busy": [] if self.free else [{}]} for i in body["items"]}}
        if path == "/calendars":
            return {"id": "test@calendar"}
        if self.fail == method:
            raise httpx.ReadTimeout("fixture")
        if method == "GET":
            return {"id": path.split("/")[-1], "status": "confirmed"}
        if method == "POST":
            self.assertNotIn("attendees", body)
            return {"id": body["id"], "status": "confirmed"}
        return {}

    def call(self, action, **fields):
        return calendar.handle(action, {"owner": 1, "confirmed": True, **fields}, 50000)

    def connect(self):
        params = parse_qs(urlsplit(self.call("connect")["url"]).query)
        self.assertEqual(set(params["scope"][0].split()), google.SCOPES | {"openid", "email"})
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertTrue(params["redirect_uri"][0].endswith("/oauth/calendar"))
        callback = dict(state=params["state"], code=["fake"])
        google.finish(callback)
        return callback

    def test_oauth_and_revoke(self):
        callback = self.connect()
        with self.assertRaises(ValueError):
            google.finish(callback)
        self.assertEqual(self.call("status")["address"], "test@example.org")
        self.assertNotIn("fixture-secret", str(self.call("status")))
        with patch.object(google.httpx, "post", return_value=httpx.Response(400)) as revoke:
            with self.assertRaises(ValueError):
                self.call("revoke")
            self.assertTrue(self.vault)
            revoke.return_value = httpx.Response(200)
            self.call("revoke")
        self.assertFalse(self.vault)
        self.assertIsNone(self.call("status")["address"])

    def test_denied_or_expired(self):
        self.exchange.return_value["scope"] = ""
        with self.assertRaises(ValueError):
            self.connect()
        params = parse_qs(urlsplit(self.call("connect")["url"]).query)
        with patch.object(google.time, "monotonic", return_value=float("inf")), self.assertRaises(ValueError):
            google.finish(dict(state=params["state"], code=["fake"]))
        self.assertFalse(self.vault)

    def test_dst(self):
        with self.assertRaisesRegex(ValueError, "Nonexistent"):
            calendar.slot(dict(self.form, local="2026-03-29T02:30"))
        fall = dict(self.form, local="2026-10-25T02:30")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            calendar.slot(fall)
        self.assertIn("T00:30", calendar.slot(dict(fall, fold="first"))["start"])
        self.assertIn("T01:30", calendar.slot(dict(fall, fold="second"))["start"])
        self.assertIn("T03:00", calendar.slot(dict(self.form, local="2026-03-29T01:30"))["localEnd"])

    def test_conflict_after_check_and_wrong_identity(self):
        self.connect()
        checked = self.call("check", **self.form)
        self.assertTrue(checked["free"])
        self.free = False
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.call("create", expected=checked["start"], **self.form)
        self.identity.return_value = ("other", "other@example.org")
        with self.assertRaises(ValueError):
            self.call("check", **self.form)
        self.assertEqual([x[1] for x in self.calls], ["/freeBusy"] * 2)

    def test_unknown_create_and_cancel_no_replay(self):
        self.connect()
        fields = dict(self.form, expected=self.call("check", **self.form)["start"])
        with self.assertRaises(ValueError):
            self.call("create", confirmed=False, **fields)
        self.fail = "POST"
        with self.assertRaises(httpx.ReadTimeout):
            self.call("create", **fields)
        with self.assertRaises(ValueError):
            self.call("create", **fields)
        self.assertEqual(sum("events?" in path for _, path, _ in self.calls), 1)
        item, = self.call("status")["holds"]
        self.assertEqual(item["state"], "unknown")
        key = item["id"]
        self.assertEqual(self.call("verify", id=key)["state"], "confirmed")
        other = filter_review.save_profile(1, {"name":"Fixture B"}, create=True)["owner"]
        self.assertIsNone(self.call("status", owner=other)["address"])
        with self.assertRaises(ValueError):
            self.call("cancel", owner=other, id=key)
        self.fail = "DELETE"
        with self.assertRaises(httpx.ReadTimeout):
            self.call("cancel", id=key)
        with self.assertRaises(ValueError):
            self.call("cancel", id=key)
        self.assertEqual(sum(method == "DELETE" for method, _, _ in self.calls), 1)

    def test_create_disconnect_reconnect_cancel(self):
        self.connect()
        checked = self.call("check", **self.form)
        key = self.call("create", expected=checked["start"], **self.form)["id"]
        self.call("disconnect")
        self.assertFalse(self.vault)
        self.connect()
        self.assertEqual(self.call("cancel", id=key)["state"], "cancelled")
        self.assertFalse(self.call("status")["holds"])

    def test_partial_availability_fails_closed(self):
        self.connect()
        with patch.object(google, "api", return_value={"calendars": {"primary": {"errors": [{}]}}}), \
                self.assertRaises(ValueError):
            self.call("check", **self.form)

    def test_definitive_denial_vs_missing_calendar_receipt(self):
        self.connect()
        fields = dict(self.form, expected=self.call("check", **self.form)["start"])
        for error in (google.Rejected("permission"), httpx.ReadTimeout("fixture")):
            with patch.object(google, "api", side_effect=[
                    {"calendars": {"primary": {"busy": []}}}, error]), self.assertRaises(type(error)):
                self.call("create", **fields)
            self.assertEqual(self.call("status")["setupUnknown"], isinstance(error, httpx.ReadTimeout))
        with self.assertRaisesRegex(ValueError, "setup manually"):
            self.call("create", **fields)

    def test_http_transport_never_follows_redirects(self):
        with patch.object(google.httpx, "request", return_value=httpx.Response(403)) as request:
            with self.assertRaises(google.Rejected):
                real_api("fixture", "POST", "/calendars", {"summary": "Test"})
            self.assertFalse(request.call_args.kwargs["follow_redirects"])
