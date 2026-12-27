"""Offline Gmail metadata fixtures. No credentials or mailbox access."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from job_studio import core, delivery, mail_accounts, outreach, replies, reply_review


def message(mid, sender="jobs@acme.example", **headers):
    return dict(id=mid, threadId="other", internalDate="200000", labelIds=["INBOX"],
                payload=dict(headers=[dict(name=k, value=v) for k, v in
                                      {"From": sender, **headers}.items()]))


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(folder)))
        self.access = self.enterContext(patch.object(mail_accounts, "access", return_value="fixture"))
        self.client = self.enterContext(patch.object(httpx, "Client")).return_value.__enter__.return_value
        self.client.get.side_effect = self.get
        self.messages = {
            "out": dict(message("out", "me@example.org", **{"Message-ID": "<ref@example.org>"}), threadId="known"),
            "same": message("same"),
            "domain": message("domain", "hr@acme.example"),
            "ats": message("ats", "agent@ats.example", References="<ref@example.org>"),
            "old": dict(message("old"), internalDate="70000"),
            "spam": dict(message("spam"), labelIds=["INBOX", "SPAM"]),
            "self": message("self", "me@example.org"),
            "unrelated": message("unrelated", "jobs@notacme.example"),
            "known": dict(message("known"), threadId="known"),
        }
        with core.connect() as db:
            outreach.install(db, 1)
            db.execute("INSERT INTO gmail_accounts VALUES(1,'me@example.org','sub','vault')")
            db.execute("INSERT INTO gmail_metadata_access VALUES('vault')")
            db.execute("INSERT INTO outreach_companies(name,identity) VALUES('Acme','acme')")
            db.execute("""INSERT INTO mail_queue(owner,company,sender,recipient,state,attempted)
                VALUES(1,1,'me@example.org','jobs@acme.example','sent',100)""")
            db.execute("INSERT INTO gmail_receipts VALUES(1,'out','known',100)")

    def get(self, url, params):
        self.assertNotIn("q", params)
        self.assertNotIn("body", params["fields"])
        if url == reply_review.BASE:
            self.assertEqual(params["labelIds"], "INBOX")
            self.assertEqual(params["pageToken"], "next")
            data = dict(messages=[dict(id=k, threadId=v["threadId"]) for k,v in self.messages.items()],
                        nextPageToken="more")
        else:
            self.assertEqual(params["format"], "metadata")
            data = self.messages[url.split("/")[-1]]
        return httpx.Response(200, json=data)

    def call(self, operation, **params):
        return delivery.handle("reply-review", {**dict(owner=1, id=1, operation=operation,
                                                       confirmed=True), **params}, 1234)

    def test_preview_link_and_repeat(self):
        result = self.call("scan", cursor="next")
        self.assertEqual(result["cursor"], "more")
        self.assertEqual({i["mid"]: i["reason"] for i in result["items"]},
                         {"same":"address", "domain":"domain", "ats":"reference"})
        with core.connect() as db:
            self.assertEqual(replies.outcomes(db, 1), {})
        self.assertEqual(self.call("link", mid="ats", kind="reply"), {"added": 1})
        with self.assertRaises(ValueError):
            self.call("link", mid="ats", kind="reply")
        self.assertEqual(outreach.handle("list", {"owner":1})["items"][0]["state"], "replied")
        self.assertEqual(len(self.call("scan", cursor="next")["items"]), 2)

    def test_no_permission_no_network(self):
        for args in (dict(confirmed=False), dict(owner=2), dict(id=True), dict(id=2)):
            with self.assertRaises(ValueError):
                self.call("scan", **args)
        with core.connect() as db:
            db.execute("DELETE FROM gmail_metadata_access")
        with self.assertRaises(ValueError):
            self.call("scan")
        self.access.assert_not_called()

    def test_revalidate_selection(self):
        for mid in ("unrelated", "spam", "old", "known", "self", "../bad"):
            with self.assertRaises(ValueError):
                self.call("link", mid=mid, kind="reply")
        with core.connect() as db:
            self.assertEqual(replies.outcomes(db, 1), {})

    def test_never_claim_another_receipted_thread(self):
        with core.connect() as db:
            db.execute("""INSERT INTO mail_queue(owner,company,sender,recipient,state,attempted)
                VALUES(1,2,'me@example.org','other@acme.example','sent',100)""")
            db.execute("INSERT INTO gmail_receipts VALUES(2,'out2','other',100)")
        self.assertEqual(self.call("scan", cursor="next")["items"], [])
        with self.assertRaises(ValueError):
            self.call("link", mid="same", kind="reply")

    def test_metadata_failure_does_not_save(self):
        self.client.get.side_effect = httpx.ReadTimeout("fixture")
        with self.assertRaises(ValueError):
            self.call("link", mid="same", kind="reply")
        with core.connect() as db:
            self.assertEqual(replies.outcomes(db, 1), {})

    def test_uncertain_needs_decision(self):
        data = dict(id="known", messages=[self.messages["out"], message("maybe", "noreply@acme.example")])
        with patch("httpx.get", return_value=httpx.Response(200, json=data)):
            self.assertEqual(replies.check(1, 1)["added"], 1)
            self.assertEqual(replies.check(1, 1)["added"], 0)
        self.access.reset_mock()
        self.assertEqual(self.call("pending")["items"],
                         [dict(mid="maybe", address="noreply@acme.example", date=200000)])
        self.assertEqual(outreach.handle("list", {"owner":1})["items"][0]["state"], "new")
        self.call("resolve", mid="maybe", kind="reply")
        with self.assertRaises(ValueError):
            self.call("resolve", mid="maybe", kind="auto")
        self.assertEqual(self.call("pending")["items"], [])
        self.assertEqual(outreach.handle("list", {"owner":1})["items"][0]["state"], "replied")
        self.access.assert_not_called()

    def test_topic_accuracy_on_subject_fixtures(self):
        from job_studio.reply_topics import predict
        fixtures = {
            "interview": ["Interview invitation — Python", "Schedule your interview", "Zaproszenie na rozmowę",
                          "Приглашение на собеседование", "Invitation to a technical interview"],
            "rejection": ["Application rejected", "Your application was unsuccessful", "Not moving forward",
                          "Odrzucenie kandydatury", "Отказ по вакансии"],
            "offer": ["Job offer — Analyst", "Offer of employment", "Oferta zatrudnienia",
                      "Предложение о работе", "Оффер"],
            "auto": ["Out of office: job offer", "Автоответ", "Automatyczna odpowiedź",
                     "Automatic reply: Interview invitation", "Autoresponder"],
            "unknown": ["Re: Job offer", "Offer letter withdrawn", "Interview invitation or job offer",
                        "Interview invitation?", "Update", "", "Job offer" + "x"*600, "FW: Interview invitation",
                        "Not a job offer", "Your application", "Job offers newsletter", "Interview canceled"],
        }
        errors = [(expected, subject[:50], predict(subject, "reply"))
                  for expected, subjects in fixtures.items() for subject in subjects
                  if predict(subject, "reply") != expected]
        self.assertEqual(errors, [])
        self.assertEqual(predict("Interview invitation", "auto"), "interview")
        self.assertEqual(predict("Receipt", "auto"), "auto")

    def test_manual_topic_survives_rescan_and_stale_clients(self):
        subject = "Interview invitation — Private fixture"
        msg = message("hint", Subject=subject)
        data = dict(id="known", messages=[self.messages["out"], msg])
        with patch("httpx.get", return_value=httpx.Response(200, json=data)):
            replies.check(1, 1)
            item, = self.call("topics")["items"]
            self.assertEqual(item["topic"], "interview")
            self.assertNotIn(subject, str(item))
            self.access.reset_mock()
            args = dict(mid="hint", topic="rejection", revision=0)
            for invalid in [dict(confirmed=False), dict(mid="missing"), dict(topic="other"),
                            dict(revision=True), dict(owner=2)]:
                with self.assertRaises(ValueError):
                    self.call("correct", **{**args, **invalid})
            self.call("correct", **args)
            with self.assertRaises(ValueError):
                self.call("correct", **args)
            self.access.assert_not_called()
            self.assertEqual(replies.check(1, 1)["added"], 0)
            revised, = self.call("topics")["items"]
            self.assertEqual((revised["topic"], revised["revision"]), ("rejection", 1))
            with core.connect() as db:
                row = db.execute("SELECT * FROM gmail_reply_topics").fetchone()
                self.assertNotIn(subject, str(tuple(row)))
                self.assertEqual(replies.outcomes(db, 1), {"reply": 1})

    def test_legacy_and_other_thread_topics(self):
        self.call("link", mid="ats", kind="reply")
        with core.connect() as db:
            db.execute("DROP TABLE gmail_reply_topics")
        item, = self.call("topics")["items"]
        self.assertEqual(item["topic"], "unknown")
        saved, = self.call("correct", mid="ats", topic="offer", revision=0)["items"]
        self.assertEqual(saved["topic"], "offer")


    def test_header_signals(self):
        for headers, kind in [
            ({"Auto-Submitted":"no; extension=test"}, "reply"),
            ({"Auto-Submitted":"Auto-Replied; owner=x"}, "auto"),
            ({"Auto-Submitted":"vendor-specific"}, "uncertain"),
            ({"X-Autoreply":"false"}, "reply"),
            ({"Subject":"Out of office: test"}, "uncertain"),
            ({"List-Unsubscribe":"<mailto:list@example.org>"}, "uncertain"),
            ({"X-Auto-Response-Suppress":"All"}, "uncertain"),
            ({"Content-Type":"multipart/report; report-type=delivery-status"}, "bounce"),
        ]:
            self.assertEqual(replies.classify(message("m", **headers), "me@example.org"), kind)
        self.assertEqual(replies.classify(message("m", "no-reply@acme.example"), "me@example.org"), "uncertain")
