import base64
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from job_studio import backup, core, delivery, filter_review, mail_accounts, outreach


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(core, "DATA", data))
        self.post = self.enterContext(patch("httpx.post", side_effect=AssertionError("unexpected network")))
        self.get = self.enterContext(patch("httpx.get", side_effect=AssertionError("unexpected network")))
        self.vault = self.enterContext(patch.object(mail_accounts, "keyring"))
        self.sender = "user@example.org"
        self.recipient = "jobs@acme.example"
        core.save_settings({"profile":"Private Python experience"})
        core.put(dict(title="Python", company="Acme", location="", source="Fixture",
                      url="https://justjoin.it/job-offer/test", description="Python"))
        outreach.handle("discover", {"owner":1})
        draft = outreach.handle("draft", {"owner":1, "id":1})
        with core.connect() as db:
            db.execute("UPDATE outreach_companies SET contacts=?", (json.dumps([{"email":self.recipient}]),))
            db.execute("INSERT INTO gmail_accounts VALUES(1,?,'sub','key')", (self.sender,))
        self.row = dict(id=1, revision=draft["revision"], recipient=self.recipient,
                        sender=self.sender, subject="Internship")

    def call(self, action, owner=1, **values):
        return delivery.handle(action, dict(owner=owner, **values), 1234)

    def queue(self):
        self.call("stage", **self.row)
        with patch.object(delivery.threading, "Thread"):
            self.call("approve", ids=[1], sender=self.sender, confirmed=True)

    def state(self):
        return self.call("status")["items"][0]["state"]

    def test_explicit_approval_and_single_send(self):
        self.queue()
        self.assertEqual(self.state(), "queued")
        with self.assertRaises(ValueError):
            self.call("approve", ids=[1], sender=self.sender, confirmed=True)
        self.post.side_effect = None
        self.post.return_value = Mock(status_code=200, json=lambda: {"id":"confirmed"})
        with patch.object(mail_accounts, "access", return_value="token"):
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sum(pool.map(lambda _: delivery.deliver_one(), range(2))), 1)
        self.post.assert_called_once()
        raw = base64.urlsafe_b64decode(self.post.call_args.kwargs["json"]["raw"])
        email = BytesParser(policy=policy.default).parsebytes(raw)
        self.assertEqual(email["To"], self.recipient)
        self.assertEqual(email["From"], self.sender)
        self.assertIn("Acme", email.get_content())
        self.assertEqual(self.state(), "sent")
        self.assertTrue(outreach.handle("list", {"owner":1})["items"][0]["contacted"])

    def test_uncertain_is_never_replayed(self):
        self.queue()
        self.post.side_effect = TimeoutError
        with patch.object(mail_accounts, "access", return_value="token"):
            delivery.deliver_one()
        delivery.recover()
        self.assertFalse(delivery.deliver_one())
        self.assertEqual(self.state(), "unknown")
        with self.assertRaises(ValueError):
            self.call("stage", **self.row)
        self.post.assert_called_once()

    def test_recover(self):
        self.queue()
        delivery.recover()
        self.assertEqual(self.state(), "review")
        with core.connect() as db:
            db.execute("UPDATE mail_queue SET state='sending'")
        delivery.recover()
        self.assertEqual(self.state(), "unknown")

    def test_stale_and_suppressed(self):
        self.call("stage", **self.row)
        core.save_settings({"profile":"Updated"})
        with self.assertRaises(ValueError):
            self.call("approve", ids=[1], sender=self.sender, confirmed=True)
        self.call("suppress", recipient=self.recipient)
        self.assertEqual(self.state(), "blocked")
        self.post.assert_not_called()

    def test_wrong_recipient_confirmation_and_limit(self):
        for changes in (dict(recipient="jobs@other.example"), dict(sender="other@example.org"),
                        dict(subject="bad\nBcc: other@example.org")):
            with self.assertRaises(ValueError):
                self.call("stage", **{**self.row, **changes})
        self.call("stage", **self.row)
        for ids, approved in (([1],False), ([1]*6,True), ([1,2],True)):
            with self.assertRaises(ValueError):
                self.call("approve", ids=ids, sender=self.sender, confirmed=approved)
        self.assertEqual(self.state(),"review")
        with patch.object(delivery,"DAILY",0), self.assertRaises(ValueError):
            self.call("approve", ids=[1], sender=self.sender, confirmed=True)
        self.call("cancel", id=1)
        self.assertEqual(self.state(),"cancelled")
        (core.DATA / backup.HOLD).touch()
        with self.assertRaises(ValueError):
            self.call("stage", **self.row)
        self.post.assert_not_called()

    def test_profile_isolation_and_account_mismatch(self):
        self.queue()
        filter_review.save_profile(1, {"name":"Second"}, create=True)
        self.assertEqual(self.call("status",2), {"address":"","items":[]})
        with patch.object(mail_accounts,"exchange",return_value={"access_token":"fake"}), patch.object(
            mail_accounts,"identity",return_value=("other",self.sender)):
            delivery.deliver_one()
        self.assertEqual(self.state(),"blocked")
        self.post.assert_not_called()

    def test_expired_grant_blocks_before_send(self):
        self.queue()
        self.post.side_effect = None
        self.post.return_value.status_code = 400
        with patch.object(mail_accounts, "client", return_value={"client_id":"test"}):
            delivery.deliver_one()
        self.assertEqual(self.state(),"blocked")
        self.assertEqual(self.post.call_count,1)
        self.assertEqual(self.post.call_args.args[0], mail_accounts.TOKEN)

    def test_web_application_after_review(self):
        self.queue()
        with core.connect() as db:
            db.execute("UPDATE jobs SET status='applied'")
        with patch.object(mail_accounts,"access",return_value="token"):
            delivery.deliver_one()
        self.assertEqual(self.state(),"blocked")
        self.post.assert_not_called()

    def test_oauth_state_and_revocation(self):
        self.call("disconnect")
        with patch.object(mail_accounts,"client",return_value={"client_id":"test"}):
            params = parse_qs(urlsplit(self.call("connect")["url"]).query)
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertNotIn("gmail.readonly",params["scope"][0])
        args = {"state":params["state"],"code":["test"]}
        reply = dict(refresh_token="private", access_token="token", scope=mail_accounts.SEND)
        with patch.object(mail_accounts,"exchange",return_value=reply), patch.object(
            mail_accounts,"identity",return_value=("sub",self.sender)):
            mail_accounts.finish(args)
            with self.assertRaises(ValueError):
                mail_accounts.finish(args)
        self.vault.set_password.assert_called_once()
        self.assertNotIn("private", json.dumps(self.call("status")))
        self.post.side_effect = None
        self.post.return_value.status_code = 200
        self.call("revoke")
        self.assertFalse(self.call("status")["address"])

    def test_search_data_minimization(self):
        self.get.side_effect = None
        self.get.return_value = Mock(status_code=200, json=lambda: {"web":{"results":[
            {"url":"https://acme.example/jobs?track=123"}, {"url":"https://www.acme.example"},
            {"url":"https://linkedin.com/jobs"}, {"url":"http://localhost"}]}})
        with patch.object(core,"get_key",return_value="fixture"):
            result = outreach.handle("search-domains",{"owner":1,"id":1})
        self.assertEqual(self.get.call_args.kwargs["params"]["q"], "Acme official careers")
        self.assertEqual(len(result["external"]),1)
        self.assertEqual(outreach.handle("detail",{"owner":1,"id":1})["external"], [])
        with core.connect() as db:
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name IN ('external_domains','domain_reviews','domain_queries')").fetchone())
            self.assertNotIn("acme.example/jobs", "\n".join(db.iterdump()))
        self.assertEqual(result["external"][0]["source"],"https://acme.example/jobs")

    def test_bing_no_key(self):
        import base64
        token = base64.urlsafe_b64encode(b"https://acme.example/jobs?track=yes").decode()
        self.get.side_effect = None
        self.get.return_value = Mock(status_code=200, content=f"""
            <li class="b_algo"><h2>
            <a href="https://www.bing.com/ck/a?u=a1{token}">Acme</a>
            <a href="https://other.example/">Other</a>
            <a href="https://linkedin.com/">Acme</a>
            </h2></li>""".encode())
        with patch.object(core, "get_key", side_effect=AssertionError):
            result = outreach.handle("search-domains", {"owner":1, "id":1, "provider":"bing"})
        self.assertEqual(result["external"], [{"website":"https://acme.example",
                         "source":"https://acme.example/jobs", "match":True}])
        self.get.return_value.status_code = 429
        with self.assertRaisesRegex(ValueError, "429"):
            outreach.handle("search-domains", {"owner":1, "id":1, "provider":"bing"})
