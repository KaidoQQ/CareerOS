# Gmail reply review

## Reply categories

In Outreach → Sent, expand the reply review panel and choose **Reply categories**. Review up to 100 recent messages per sent item. Choose a category, save and confirm. Refresh the list if a different tab changed the same message. The vacancy history and MCP `job_card` show counts for linked mail.

CareerOS uses local English, Polish and Russian subject patterns plus existing metadata signals. It can suggest an interview invitation, rejection, job offer, automatic response or unclear outcome. A message can be automated and still contain an interview invitation. An unresolved sender still needs review. Bounces and excluded messages are omitted.

Repeated checks preserve corrections. Older replies without a stored prediction can be labelled manually or checked again. The local topic table stores message and queue IDs, a prediction, optional correction and revision. It stores no subject or body. No extra Google scopes or AI calls are needed. Topic changes never advance the CRM stage, schedule an interview or send mail.

Only explicit subject wording is covered. Generic updates and ambiguous or forwarded subjects often remain unclear. Verify the original in Gmail. Offline examples in `tests/test_gmail_review.py` are regression checks, not a production accuracy estimate.

## Review a sent message

In Outreach, open **Отправленные**. Use the same Gmail account and profile that sent the message. A Gmail receipt and the optional metadata grant are required. The existing **Проверить ответы** button reads only the original conversation.

Expand **Другие цепочки и спорные ответы** and choose **Проверить другие цепочки** to check one page of up to 15 inbox messages. Use **Следующие входящие** for older pages. This action reads selected headers, IDs, labels and timestamps, including metadata from unrelated messages on the page. It never requests bodies, snippets or attachments. There is no background polling.

Gmail [messages.list](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list) does not support a search query with gmail.metadata. Studio filters the INBOX label and reads [selected headers](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get) locally. Archived messages and replies from a different domain without a matching reference can be missed.

Only messages after the send attempt are eligible. Studio checks the original Message-ID against References and In-Reply-To, then the exact sender or matching domain. Common personal email domains are excluded from domain-only matches. Matching is a suggestion. Check the sender, date and conversation in Gmail before confirming. Messages in a known Studio thread are left to that thread. An incoming Gmail ID can be attributed once per sending account.

## Classification

Delivery reports take precedence. Explicit automation headers indicate automated mail. Ambiguous signals such as a no-reply address, mailing-list headers or an out-of-office subject require review. Other eligible messages in the original conversation are treated as likely human replies. Headers alone cannot prove authorship.

Use **Уточнить тип ответа** for uncertain items. Choose a human reply, automatic response, delivery failure or exclusion. Confirming a human reply preserves existing interview, offer, rejection and skip decisions. Uncertain and excluded messages do not contribute to reply rates. Existing classifications are not recalculated. Confirmed choices are final in this interface.

The local database retains the message ID, classification, queue ID and check time. Sender and received time for uncertain items are removed from the review table on resolution. Previewing a separate conversation stores no candidates. The subject is used only for classification.

## HTTP and testing

POST /api/mail/reply-review uses the existing Studio session. Example payloads follow.

```json
{"owner":1,"id":42,"operation":"scan","confirmed":true}
{"owner":1,"id":42,"operation":"link","mid":"example","kind":"reply","confirmed":true}
{"owner":1,"id":42,"operation":"pending"}
{"owner":1,"id":42,"operation":"resolve","mid":"example","kind":"auto","confirmed":true}
```

Scan returns items and a cursor for the next page. Pending returns unresolved items. Link returns an added count and resolve returns an updated count. Valid choices are reply, auto, bounce and ignored. The MCP thread check retains its original scope.

Run `python -m unittest tests.test_gmail_review tests.test_delivery` and `python -m tests.browser.gmail_review`. These tests use mock Gmail data and intercepted browser requests.
