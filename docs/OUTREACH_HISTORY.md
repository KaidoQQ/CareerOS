# Mail history and browser pauses (D13–D15)

## Replies in analytics

Open **Outreach → Аналитика** and select a local calendar period. Each confirmed Studio send counts once. A Gmail reply or a manual **Ответили** event on the same company and profile at or after the attempt marks that letter as answered. A reply received after the selected period still counts against its original send date. Multiple replies and overlapping sources cannot raise the rate above 100%. Auto replies, bounces, ignored messages and unresolved classifications do not qualify on their own.

Manual marks follow the current merged company, like interviews and offers. A mark can apply to multiple prior letters if companies were merged after sending. Unmerging restores the original associations. Studio reserves the event note prefix `Gmail · #` followed by a number for generated events. These rely on the actual Gmail message linkage, preventing a reply from spreading across merged letters. Avoid that prefix for manual notes.

Select **Письма за период** or **Письма с ответом** to open the corresponding history. A manual-only response is identified in the row. These operations are local reads and never query Gmail.

## History

**Отправленные** lists up to 20 operations per page in descending queue ID order. Use the previous and next buttons to browse older entries. Search across all matching company names, recipients, senders and subjects, including Cyrillic. Filter by state, human reply, missing human reply, Gmail outcome, or either calendar boundary. Dates use the attempted time, falling back to creation time before an attempt. A letter can have multiple Gmail outcomes. The missing-reply filter only covers confirmed sends. Reset filters to restart from the latest operation.

The separate approval queue remains unpaged. Unknown outcomes have their own shortcut. Check Gmail Sent before reconciling any such send. Filters do not approve, resend or modify letters.

POST /api/mail/status accepts an optional history object.

```json
{"owner":1,"history":{"query":"Example","state":"reply","start":"2026-01-01","end":"2026-01-31","timezone":"Europe/Warsaw","before":0}}
```

With history requested, the top-level items hold active and uncertain queue entries. The response adds history.items and history.next_before. Pass the latter as before to continue. Null means the end. Omit history to retain the legacy response. New pages exclude review bodies and attachment content.

## Browser pauses

The primary applicant can see **Ручные остановки на сайтах** below email analytics. Each retained needs_input event contributes one pause on its own date. The distinct vacancy count helps distinguish repeat pauses. The report groups reasons and shows up to ten hosts, omitting paths, query strings, form answers and raw messages. Reasons are inferred from known worker prompts. Unrecognized prompts are grouped under **Прочее**.

POST /api/outreach/metrics with `include_pauses: true` adds pauses.total, jobs, sites and reasons for profile 1 only. Other profiles have no website submission support. A missing event table produces zeros. Older details may have been pruned, so historical totals only describe retained events. No schema migration or new telemetry collection is required.

## Compatibility with SQLite migrations and MCP restarts

D13–D15 use the existing Outreach schema. The D6 installer checks the directory before mail and analytics reads, including the mail_owner_page and gmail_reply_message indexes and the gmail_review_details table. Restoring missing objects does not require changing the schema version for these reports.

The MCP outreach_metrics tool includes manual replies in the same totals as the UI. Its arguments and response shape are unchanged. Browser pause counts are opt-in through the HTTP endpoint. After a server restart, the next MCP call reads the current endpoint. If the tool catalog changes, list tools again before continuing. A lost POST response is ambiguous. Check the current state before repeating an operation.

## Offline verification

- `python -m unittest tests.test_mcp_restart tests.test_outreach_migration tests.test_outreach_history -v`
- `python -m tests.browser.outreach_history`
- `python -m tests.browser.gmail_review`
- `python -m benchmarks.outreach_audit`

The history browser test uses a temporary SQLite database, 65 synthetic letters and a mobile viewport. It checks cross-page search, manual replies, date drill-down and pause counts without sending mail or submitting a form.
