# Gmail reply checks and reminders (C15, C17)

Proposed studio API: authenticated POST `/api/mail/monitor`. Always pass the active numeric profile ID as `owner`.

| operation | Extra fields | Effect |
| --- | --- | --- |
| status (default) | — | Read settings and up to 50 oldest due reminders |
| configure | minutes, days, confirmed | Set the polling interval and reminder delay |
| snooze | id | Defer this queue item by three days |
| dismiss | id | Hide the reminder permanently |

Example request after explicit consent:

```json
{"owner":1,"operation":"configure","minutes":60,"days":7,"confirmed":true}
```

All operations return `minutes`, `days`, `next_run`, `last_run`, `failed` (last cycle error count) and
`items` with `id`, `recipient`, `subject`, `attempted`, `checked` (last successful automatic check) and `due`.
Times are Unix seconds or null. Refresh status after reviewing ambiguous messages or changing profiles.

Polling defaults to off (0). Options are 15, 60, 360 or 1440 minutes. Enabling requires
Gmail metadata access and explicit confirmation for the current connection. Reconnecting with a
new credential requires opting in again. The local worker checks one due profile every 30 seconds
while the server runs. It checks up to ten sent threads per cycle, least recently attempted first.
Large queues take multiple cycles. A missed deadline triggers a single cycle after restart.
An in-flight check can finish after disabling. Errors count toward the batch and retry on future cycles.
Only Gmail metadata for receipted messages is requested. No automatic follow-up email is composed or sent.

Local reminders default to seven elapsed days since sending (1–90 days configurable).
They depend on recorded outcomes. Check Gmail before following up, especially with polling off.
Human replies, bounces, ambiguous messages awaiting review, suppression and advanced CRM outcomes
hide reminders. Auto-replies alone do not close them. Snoozing and dismissing leave monitoring enabled.
