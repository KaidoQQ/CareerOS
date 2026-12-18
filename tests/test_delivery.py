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

    def test_wrong_recipient_and_confirmation(self):
        for changes in (dict(recipient="jobs@other.example"), dict(sender="other@example.org"),
                        dict(subject="bad\nBcc: other@example.org")):
            with self.assertRaises(ValueError):
                self.call("stage", **{**self.row, **changes})
        self.call("stage", **self.row)
        for ids, approved in (([],True), ([1],False), ([1]*6,True), ([1,2],True)):
            with self.assertRaises(ValueError):
                self.call("approve", ids=ids, sender=self.sender, confirmed=approved)
        self.assertEqual(self.state(),"review")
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

    def stage_pdf(self):
        import io
        from pypdf import PdfWriter
        out = io.BytesIO()
        pdf = PdfWriter()
        pdf.add_blank_page(width=400, height=600)
        pdf.write(out)
        data = base64.b64encode(out.getvalue()).decode()
        self.call("stage", cv={"name":"Test CV.pdf", "data":data}, **self.row)
        item = self.call("status")["items"][0]
        self.assertNotIn(data, json.dumps(item))
        self.assertEqual(self.call("preview", id=1, digest=item["digest"])["data"], data)
        return item["digest"], out.getvalue()

    def test_cv_pinned_and_sent(self):
        digest, raw = self.stage_pdf()
        filter_review.save_profile(1, {"name":"Second"}, create=True)
        with self.assertRaises(ValueError):
            self.call("preview", 2, id=1, digest=digest)
        with self.assertRaises(ValueError):
            self.call("approve", ids=[1], sender=self.sender, confirmed=True)
        with patch.object(delivery.threading, "Thread"):
            self.call("approve", ids=[1], sender=self.sender, confirmed=True, attachments={"1":digest})
        self.post.side_effect = None
        self.post.return_value = Mock(status_code=200, json=lambda: {"id":"sent"})
        with patch.object(mail_accounts, "access", return_value="token"):
            delivery.deliver_one()
        mail = BytesParser(policy=policy.default).parsebytes(
            base64.urlsafe_b64decode(self.post.call_args.kwargs["json"]["raw"]))
        part, = mail.iter_attachments()
        self.assertEqual(part.get_filename(), "Test CV.pdf")
        self.assertEqual(part.get_payload(decode=True), raw)
        with core.connect() as db:
            self.assertIsNone(db.execute("SELECT content FROM mail_cv").fetchone()[0])

    def test_cv_changed_after_approval(self):
        for name in ("bad.pdf", "../file.pdf"):
            with self.assertRaises(ValueError):
                self.call("stage", cv={"name":name, "data":"AAAA"}, **self.row)
        digest, _ = self.stage_pdf()
        with patch.object(delivery.threading, "Thread"):
            self.call("approve", ids=[1], sender=self.sender, confirmed=True, attachments={"1":digest})
        with core.connect() as db:
            db.execute("UPDATE mail_cv SET content=x'00'")
        with patch.object(mail_accounts, "access", return_value="token"):
            delivery.deliver_one()
        self.post.assert_not_called()
        self.assertEqual(self.state(),"blocked")

    def test_optional_metadata_scope(self):
        self.call("disconnect")
        with patch.object(mail_accounts, "client", return_value={"client_id":"test"}):
            params = parse_qs(urlsplit(self.call("connect", metadata=True)["url"]).query)
        self.assertIn(mail_accounts.METADATA, params["scope"][0].split())
        self.assertNotIn("gmail.readonly",params["scope"][0])

    def test_reply_preserves_hiring_stage(self):
        self.queue()
        with core.connect() as db:
            db.execute("UPDATE mail_queue SET state='sent'")
            db.execute("INSERT INTO gmail_receipts VALUES(1,'out','thread',0)")
            db.execute("INSERT INTO gmail_metadata_access VALUES('key')")
        messages = [{"id": "out"}]
        self.get.side_effect = None
        self.get.return_value = Mock(status_code=200, json=lambda: dict(id="thread", messages=messages))
        with patch.object(mail_accounts, "access", return_value="token"):
            for stage in ("interview", "offer", "rejected"):
                item = outreach.handle("list", dict(owner=1))["items"][0]
                outreach.handle("record", dict(owner=1, id=1, revision=item["revision"], state=stage))
                messages.append(dict(id=stage, payload=dict(headers=[dict(name="From", value=self.recipient)])))
                self.assertEqual(self.call("replies", id=1)["added"], 1)
                self.assertEqual(self.call("replies", id=1)["added"], 0)
                self.assertEqual(outreach.handle("list", dict(owner=1, state=stage))["total"], 1)

    def test_reply_sync(self):
        self.queue()
        with core.connect() as db:
            db.execute("UPDATE mail_queue SET state='sent'")
            db.execute("INSERT INTO gmail_receipts VALUES(1,'out','thread',0)")
        with self.assertRaises(ValueError):
            self.call("replies", id=1)
        with core.connect() as db:
            db.execute("INSERT INTO gmail_metadata_access VALUES('key')")
        filter_review.save_profile(1, {"name":"Second"}, create=True)
        with self.assertRaises(ValueError):
            self.call("replies", 2, id=1)
        self.get.assert_not_called()

        def msg(mid, sender, *headers):
            return {"id":mid,"payload":{"headers":[{"name":"From","value":sender}, *headers]}}
        messages = [msg("old",self.recipient),msg("out",self.sender),msg("self",self.sender),
                    msg("auto",self.recipient,{"name":"Auto-Submitted","value":"auto-replied"}),
                    msg("dsn","mailer-daemon@example.com")]
        thread = {"id":"wrong", "messages":messages}
        self.get.side_effect = None
        self.get.return_value = Mock(status_code=200,json=lambda:thread)
        with patch.object(mail_accounts, "access", return_value="token"):
            with self.assertRaises(ValueError):
                self.call("replies",id=1)
            thread["id"] = "thread"
            self.assertEqual(self.call("replies",id=1)["added"],2)
            self.assertEqual(outreach.handle("list",{"owner":1})["items"][0]["state"],"new")
            messages.append(msg("human","Recruiter <hr@example.org>"))
            self.assertEqual(self.call("replies",id=1)["added"],1)
            from job_studio import outreach_api
            result = outreach_api.handle("replies", dict(owner=1, id=1, authorized=True))
            self.assertEqual(result, {"added":0, "outcomes":{"reply":1, "auto":1, "bounce":1}})
        self.assertEqual(self.get.call_args.kwargs["params"]["format"],"metadata")
        self.assertEqual(set(self.call("status")["items"][0]["outcomes"].split(",")),{"auto","bounce","reply"})
        self.assertEqual(len(outreach.handle("detail",{"owner":1,"id":1})["events"]),1)
        self.assertEqual(outreach.handle("detail",{"owner":2,"id":1})["events"],[])

    def test_identity_change_rolls_back_during_review(self):
        self.call("stage", **self.row)
        with core.connect() as db:
            db.execute("INSERT INTO outreach_companies(name,identity) VALUES('Acme Ltd','acme ltd')")
        with self.assertRaises(ValueError):
            outreach.handle("identity", dict(owner=1,id=2,other=1,name="Acme",
                                             operation="merge",confirmed=True))
        self.assertEqual(outreach.handle("list",{"owner":1})["total"],2)
        self.assertEqual(self.state(),"review")

    def test_large_review_queue_only_sends_selected(self):
        for i in range(60):
            core.put(dict(title="Python", company=f"Example {i}", location="", source="Fixture",
                          url=f"https://justjoin.it/job-offer/example-{i}", description="Python"))
        outreach.handle("discover", {"owner":1})
        with core.connect() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM outreach_companies WHERE id!=1")]
            for cid in ids:
                db.execute("UPDATE outreach_companies SET contacts=? WHERE id=?",
                           (json.dumps([{"email":f"jobs@c{cid}.example"}]),cid))
        for cid in ids:
            draft = outreach.handle("draft", {"owner":1,"id":cid})
            self.call("stage", id=cid, revision=draft["revision"], recipient=f"jobs@c{cid}.example",
                      sender=self.sender, subject="Test")
        rows = self.call("status")["items"]
        self.assertEqual(len(rows),60)
        chosen = [r["id"] for r in rows[::2]]
        with patch.object(delivery.threading,"Thread"):
            self.call("approve", ids=chosen, confirmed=True, sender=self.sender)
        self.post.side_effect = None
        self.post.return_value = Mock(status_code=200,json=lambda:{"id":"fixture"})
        with patch.object(mail_accounts,"access",return_value="fixture"):
            for _ in chosen:
                self.assertTrue(delivery.deliver_one())
            self.assertFalse(delivery.deliver_one())
        self.assertEqual(self.post.call_count,len(chosen))
        states = {r["id"]:r["state"] for r in self.call("status")["items"]}
        self.assertEqual(states,{r["id"]:"sent" if r["id"] in chosen else "review" for r in rows})

    def test_metadata_upgrade_preserves_account_on_failure(self):
        def start():
            with patch.object(mail_accounts, "client", return_value={"client_id":"test"}):
                result = self.call("enable-replies", confirmed=True)
            params = parse_qs(urlsplit(result["url"]).query)
            self.assertEqual(params["login_hint"], [self.sender])
            self.assertIn(mail_accounts.METADATA, params["scope"][0].split())
            return {"state":params["state"],"code":["fixture"]}

        with self.assertRaises(ValueError):
            self.call("enable-replies")
        response = dict(refresh_token="new", access_token="temp", scope=mail_accounts.SEND)
        with patch.object(mail_accounts,"exchange",return_value=response), patch.object(
                mail_accounts,"identity",return_value=("wrong",self.sender)) as identity:
            with self.assertRaisesRegex(ValueError,"consent"):
                mail_accounts.finish(start())
            response["scope"] += " " + mail_accounts.METADATA
            with self.assertRaisesRegex(ValueError,"mismatch"):
                mail_accounts.finish(start())
            self.vault.set_password.assert_not_called()
            identity.return_value = ("sub",self.sender)
            self.vault.set_password.side_effect = RuntimeError("locked")
            with self.assertRaises(RuntimeError):
                mail_accounts.finish(start())
            self.assertEqual(self.call("status"),dict(address=self.sender,items=[]))
            self.vault.set_password.side_effect = None
            mail_accounts.finish(start())
        self.assertTrue(self.call("status")["metadata"])
        self.vault.set_password.assert_called_with("JobStudio.Gmail","key","new")

    def test_agent_cv_digest_and_scope(self):
        from job_studio import applicant_profile, outreach_api
        from pypdf import PdfWriter
        path = core.DATA / "example.pdf"
        pdf = PdfWriter()
        pdf.add_blank_page(width=200,height=300)
        pdf.write(str(path))
        applicant_profile.save_applicant({"cv_path":str(path)})
        info = outreach_api.handle("cv", dict(owner=1))
        self.assertEqual(set(info), {"filename","digest","size"})
        filter_review.save_profile(1, {"name":"Other"}, create=True)
        with self.assertRaises(ValueError):
            outreach_api.handle("cv", dict(owner=2))
        payload = dict(self.row,owner=1,cv_digest=info["digest"])
        original = path.read_bytes()
        path.write_bytes(original + b"\n")
        with self.assertRaises(ValueError):
            outreach_api.handle("stage",payload)
        path.write_bytes(original)
        self.assertEqual(outreach_api.handle("stage",payload),dict(ok=True,id=1,state="review"))
        other = dict(owner=2,id=1)
        with self.assertRaises(ValueError):
            outreach_api.handle("diagnostics",other)
        self.assertEqual(outreach_api.handle("queue",other)["items"],[])
        result = outreach_api.handle("diagnostics",dict(owner=1,id=1))
        self.assertEqual(result["digest"],info["digest"])
        self.assertNotIn("content",result)
        self.post.assert_not_called()

    def test_queue_cursor_stable_on_insert(self):
        from job_studio import outreach_api
        self.call("stage", **self.row)
        def insert(i):
            with core.connect() as db:
                db.execute("INSERT INTO mail_queue(owner,company,revision,state,recipient) VALUES(1,1,?,'cancelled',?)",
                           (self.row["revision"],str(i)))
        insert(2)
        page = outreach_api.handle("queue", dict(owner=1,limit=1))
        self.assertEqual(page["next_before_id"],2)
        insert(3)
        page = outreach_api.handle("queue", dict(owner=1,limit=1,before_id=2))
        self.assertEqual(page["items"][0]["id"],1)
        self.assertIsNone(page["next_before_id"])
        self.assertNotIn("body",page["items"][0])
        self.assertEqual(len(outreach_api.handle("queue",dict(owner=1,state="cancelled"))["items"]),2)
        for args in ({"limit":51},{"limit":False},{"state":"invalid"},{"before_id":-2}):
            with self.assertRaises(ValueError):
                outreach_api.handle("queue",dict(owner=1,**args))
