# CareerOS history and funnel API · C21 / C16

This is the integration contract for the dashboard, timeline and stage editor. Use the existing authenticated Studio POST helper. All four routes take JSON and require an integer `owner` identifying an existing local profile. Clear the previous view and cancel outstanding requests when the profile changes. Never reuse a revision or a page from a different profile.

## Designer handoff

| Screen or action | POST route | Data |
|---|---|---|
| Pipeline and stage cards | /api/outreach/career-opportunities | One row per vacancy or general company conversation |
| Activity timeline | /api/outreach/career-history | Newest facts first, including activity that did not change the stage |
| Funnel chart | /api/outreach/career-funnel | Current counts, stages ever reached and conversion denominators |
| Manual stage selector | /api/outreach/career-stage | Acknowledge one intentional change, then refresh all three reads |

Use the returned `opportunity` as an opaque selection key. A job key is `job:<job_id>`. A company key is `company:<company_id>` for activity without an identified vacancy. Different jobs at the same employer remain separate. Use the pair (owner, opportunity) for client caches. Display an employer name and optional title. A missing title or company ID is valid for older records.

| Stage | Suggested Russian label |
|---|---|
| found | Найдено |
| saved | Сохранено |
| applied | Отклик отправлен |
| replied | Получен ответ |
| interview | Собеседование |
| offer | Оффер |
| rejected | Отказ |

A null stage means there is no verified funnel milestone. Show unknown deliveries as requiring verification. Never turn a failed, uncertain, cancelled or blocked operation into a confirmed application.

## 1. Opportunity list

```json
{"owner":1,"limit":25,"offset":0,"stage":"interview"}
```

```json
{
  "total":1,
  "next_offset":null,
  "items":[{
    "opportunity":"job:abc", "job_id":"abc", "company_id":7,
    "company_name":"Example", "title":"Engineer", "job_source":"Example Board", "stage":"interview",
    "revision":43, "channels":["catalog","email","manual","site"],
    "first_at":1735689600, "last_at":1735689900,
    "reached":{"found":1735689600,"applied":1735689700,"interview":1735689900}
  }]
}
```

Both list routes use limit 1–100 (default 25), offset from zero, total and nullable next_offset. Reset pagination on data changes. The optional filters `stage`, `company_id` and `opportunity` apply to both lists and the funnel. Stage filters select opportunities by their **current** stage. The history still returns every event for each selected opportunity. The list sorts by last known activity then revision, descending.

Times are Unix seconds in UTC. Multiply by 1000 for JavaScript Date. Missing historical times are null. In reached, an absent key means no observed evidence. A present key with a null timestamp denotes evidence without reliable timing.

## 2. Timeline

```json
{"owner":1,"opportunity":"job:abc","limit":25,"offset":0}
```

Example event inside `items`:

```json
{
  "id":44,"version":1,"owner":1,"opportunity":"job:abc","job_id":"abc",
  "company_id":7,"original_company_id":7,"queue_id":18,"job_source":"Example Board",
  "channel":"email","kind":"reply","source":"gmail","source_key":"18:example-digest",
  "occurred":1735690000,"recorded":1735690100,
  "target":"replied","previous":"interview","stage":"interview"
}
```

Use event ID as the list key. Show a transition only if previous and stage differ. Here a reply arrived during an interview process. Its target is replied but the visible stage stays interview. Distinguish the event time from the recording time. For Gmail, occurred is the time the metadata check observed the message. It is not necessarily the delivery time. An event with no known timestamp sorts by recording time.

| Channel | Source | Kinds |
|---|---|---|
| catalog | catalog | found |
| site | attempt, legacy | submitted, failed, uncertain, cancelled |
| email | mail | sent, unknown, blocked, cancelled |
| email | gmail | reply, auto, bounce |
| manual | directory | new, saved, contacted, replied, interview, offer, rejected, skip |
| manual | job_status | applied |
| manual | manual | stage |

No CV, letter body, recipient, form answers or private note text is needed in this response. The queue ID links mail and its replies. Pending and ignored Gmail classifications do not create human replies. The browser worker's individual field edits and pauses remain in the D15 report.

## 3. Funnel

```json
{"owner":1,"start":"2025-01-01","end":"2025-01-31","timezone":"Europe/Warsaw"}
```

Omit both dates for all history. Otherwise provide both inclusive local calendar dates, up to 366 days. The default zone is Europe/Warsaw. The cohort is based on the earliest dated milestone, including later outcomes. Undated-only opportunities cannot enter a dated cohort. Pagination is not applied to aggregates.

Example with one application that went straight to an interview (conversions excerpt):

```json
{
  "total":1,
  "current":{"found":0,"saved":0,"applied":0,"replied":0,"interview":1,"offer":0,"rejected":0},
  "reached":{"found":1,"saved":0,"applied":1,"replied":0,"interview":1,"offer":0,"rejected":0},
  "conversions":[
    {"from":"applied","to":"interview","eligible":1,"converted":1,"percent":100.0},
    {"from":"replied","to":"interview","eligible":0,"converted":0,"percent":null}
  ]
}
```

Use current for mutually exclusive counts. Reached counts unique opportunities with actual evidence for that stage, even after a later manual change. Do not sum reached columns. Each conversion uses opportunities with a dated source milestone as its denominator and a dated destination at or after the source as its numerator. Percent is already on a 0–100 scale. Render null as an em dash. The reported pairs are found→saved, found→applied, saved→applied, applied→replied, applied→interview, replied→interview, interview→offer, applied→offer and applied→rejected.

## 4. Manual stage update

```json
{"owner":1,"opportunity":"job:abc","revision":43,"stage":"offer","request_id":"a1234567-0000-4000-8000-0123456789ab"}
```

Send the latest revision. Use revision 0 only for an untracked shared job or company. Generate a fresh UUID per deliberate change. Reuse it for retries of that change only. On success the response has `event_id`, `replay` and `item` (the updated opportunity object). A repeated identical request returns the same event ID and replay true. Refresh after success. No stage update sends mail, clicks Apply, edits a CV or overrides an uncertain delivery receipt. Existing dispatch safeguards are independent.

Studio returns HTTP 400 with `{"error":"..."}` for invalid input, stale revisions, reused IDs with a different intent or unchanged stages. Reload on conflict and let the user choose again. A session failure returns HTTP 403. Do not silently submit a new request ID following an ambiguous failure.

## Storage, migration and attribution

D6 installs career_events and the career_time, career_job and career_company indexes using additive IF NOT EXISTS statements. Existing records stay in place. Each career request reconciles durable records for its profile under one SQLite transaction. The unique key is (owner, source, source_key). Source keys are opaque. Gmail keys include a queue ID and a digest of the Gmail message ID. Intended stage, previous stage and resulting stage are distinct. Historical projections can be recomputed after a late import or a directory identity change.

The primary profile includes the shared vacancy catalog and legacy website activity. Additional profiles use their own review cards, linked mail and explicit tracking. The catalog does not identify which historical scheduler discovered a vacancy. A discovery timestamp is the catalog creation time. It does not establish a profile's original search intent.

Mail uses the saved draft evidence job ID. A company outcome can be attributed to one unambiguous prior contact. With multiple plausible jobs it stays at company level and must not be used as evidence for each vacancy. Company aliases resolve to the current directory identity. Historical records retain their original company IDs. Explicit manual transitions can move backwards. Subsequent email activity alone cannot demote an interview, offer or rejection.

For C20 and Adaptive Scoring, use job-linked records within the selected owner. Keep reported stage, channel, outcome and timestamps separate. Missing outcomes, unknown attempts and company-only observations are not negative labels. Avoid using later outcomes as inputs to a historical prediction.

## Offline verification

Run `python -m unittest tests.test_career tests.test_outreach_migration tests.test_mcp_restart tests.test_schedule_imports`. Tests use temporary SQLite databases and a loopback HTTP server. No Gmail account, real application or React change is required.
