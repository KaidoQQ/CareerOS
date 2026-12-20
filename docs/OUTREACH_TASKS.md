# Outreach contributor backlog

Use one issue and one branch per task. Claim an issue before coding, link the PR, and record any API change with an example request and response. Use fixture companies, synthetic profiles and intercepted HTTP only. Keep real addresses, notes, CVs, browser state, OAuth credentials and personal reports out of Git.

## Current contract (C1–C14)

- `job_studio/outreach.py` owns the shared directory, job links and activity by profile. The numeric `owner` comes from existing review profiles. All profile API calls require it. The OAuth callback resolves the profile from one-time state. This is a trusted local installation with a profile switcher. Separate installations are necessary for access isolation.
- `job_studio/company_sites.py` suggests domains from vacancy evidence. The user checks the website before scanning. The scanner prioritizes the selected HTTPS path and known same-host posting paths, strips queries and fragments, and checks at most five pages. Only public HTML and published role addresses on that domain are eligible. No guessing, browser cookies, form submissions or mail.
- `frontend/src/Outreach.jsx` owns the view. Keep the compiled bundle in sync with `npm run build --prefix frontend`. Coordinate frontend edits to avoid bundle conflicts.
- `job_studio/mcp_server.py` keeps discovery and company details on `/api/outreach/{discover,detail}`. Extended operations use `job_studio/outreach_api.py` and POST `/api/mcp/outreach/{companies,record,scan,analysis,draft,queue,diagnostics,cv,stage,replies}`. The React routes keep their full responses.
- Example: POST /api/outreach/list with `{"owner":1,"query":"example","limit":10}`. Use the returned item ID and revision for /record, e.g. `{"owner":1,"id":2,"revision":0,"state":"saved","note":"Check internship dates"}`. Reload on a revision conflict. The shared company ID is independent of the vacancy ID.
- Verify with `python -m unittest tests.test_outreach`, `python -m tests.browser.ui` and the full CI suite. Always test owner separation and old databases.

### Ranking and draft tools

- `score_companies(owner, internships=True)` uses `/api/mcp/outreach/companies` with `ranked=true`. Summaries carry score, eligibility and source ID. Use `company_detail` for reasons and missing evidence. A score of zero can mean insufficient data. The optional `analyze_company` endpoint (/analysis) sends the selected profile and posting to the configured provider, only on explicit request. Advice never modifies the numeric score.
- `company_detail` includes up to eight domain candidates with evidence, the rating and the latest profile draft. Preserve `internships` across detail, ranking and drafting calls.
- `prepare_outreach_draft` (/draft) accepts local, ai or edit. Pass the current revision when replacing a draft. AI requires permission to transmit profile and employer context. Never use a draft as evidence of contact. The latest revision is displayed, earlier versions are retained in SQLite.
- Regression tests: `python -m unittest tests.test_outreach` and `python -m tests.browser.ui`. Include stale posting, changed profile, provider failure, revision conflict and separate owner cases for future changes.

### Domain and delivery contracts

- POST /api/outreach/search-domains with owner, id and provider (`bing` for public HTML or `brave` for the optional API, the legacy default) only after a click. Never switch providers on failure. The external query contains the employer name and fixed search terms. Keep links in transient React state only. Never persist search results, return them through MCP or copy them into company records automatically.
- POST /api/mail/connect returns the Google URL. The loopback callback consumes a short-lived PKCE state. Store refresh tokens only in the system vault. /disconnect deletes local access and /revoke also requests revocation. Never log the callback URL.
- MCP stage_outreach_email and outreach_queue_status expose review staging and queue status. No MCP send tool. The trusted local UI posts /api/mail/approve with owner, sender, confirmed=true and selected immutable queue IDs. Protect the local Studio token like a mailbox credential. Profiles are not an authentication boundary.
- Never retry an unknown send. Restart changes queued items back to review and in-flight items to unknown. Review history in Gmail before reconciliation. Test with python -m unittest tests.test_delivery and python -m tests.browser.ui. Mock HTTP, keyring and Gmail. Never use real accounts in CI.

### Identity, CV and replies

- POST /api/outreach/identity with `{"owner":1,"id":2,"operation":"merge","other":3,"name":"Example","confirmed":true}` returns `{"id":2,"other":3}`. Use unmerge with the same IDs. For split, supply a job ID from /api/outreach/sources and a new display name. Restore takes the original ID and job. The original source stays intact. A restored child becomes an alias to retain its history. Changes affect all profiles and require inactive queues.
- POST /api/mail/stage accepts an optional `cv` object with name and base64 data. Successful staging returns `{"ok":true}`. Status includes filename, size and digest. POST /api/mail/preview with owner, queue id and digest returns base64 data only for review. Include `"attachments":{"42":"<sha256>"}` in approval for queue item 42. A new file needs a fresh review. PDF bytes are cleared on terminal states. Protect SQLite and backups.
- POST /api/mail/connect with `{"owner":1,"metadata":true}` requests additional Gmail metadata consent. POST /api/mail/replies with `{"owner":1,"id":42}` checks one sent queue item and returns e.g. `{"added":1}`. Deduplicate by queue and Gmail message ID. Only a likely human response adds a replied event. No mail body, attachment or incoming instruction is processed.

### Extended MCP contract

Use the same numeric `owner` throughout. The standard list tools return 20 entries by default and accept 1–50 per page. Page size has no effect on how many items the user can approve.

- `list_companies` and `score_companies` return `items`, `total` and `next_offset`. Keep filters when passing the offset. Start over if the directory changes. `record_company_activity` returns the company ID, state and new revision. Reload details only when needed.
- `outreach_queue_status(owner=1, state="review", limit=1)` calls `/queue` with `{"owner":1,"state":"review","before_id":0,"limit":1}`. An example response is `{"address":"user@example.org","metadata":false,"items":[{"id":42,"company":2,"name":"Example","state":"review","has_cv":1,"next_action":"review_in_studio"}],"next_before_id":42}`. Pass that ID as the next exclusive upper bound until the cursor is null. Newer inserts cannot move into the next page. Refresh page one to see them. State changes can affect filtering.
- Previous MCP clients received the entire UI queue on each status call. Use `outreach_diagnostics(owner=1, queue_id=42)` for the sender, recipient, subject, body, result, receipt IDs, attachment metadata and outcome counts for one item. Never retry an uncertain submission. Reconnect long-running clients after updating Studio. Run `python -m job_studio.mcp_client` to check a fresh tool list.
- `outreach_cv_info(owner=1)` reads the configured application PDF and returns filename, size and SHA-256 digest. To stage that exact file, pass its digest as `cv_digest` to `stage_outreach_email`. The server reads it again and rejects a mismatch. A successful response is `{"ok":true,"id":42,"state":"review"}`. Omitting the digest stages text only. Other profiles must select their own file in the UI. Never pass a path or PDF bytes through MCP.
- `find_company_contacts`, `analyze_company`, AI-mode `prepare_outreach_draft` and `check_outreach_replies` require explicit authorization for that external action. Pass `authorized=true` only after obtaining it. Missing permission fails before network access. The server checks this flag for intent. Local access still requires the Studio token. MCP has no mail approval or sending tool.
- A connected send-only profile can request `POST /api/mail/enable-replies` with `{"owner":1,"confirmed":true}` from Studio. The callback must match the linked identity and both scopes before replacing the vault entry. Google grants mailbox-wide metadata access. The app requests only selected receipted threads. For example, `check_outreach_replies(owner=1, queue_id=42, authorized=True)` might return `{"added":0,"outcomes":{"auto":1}}`. Counts include prior observations, so rechecking the same message adds nothing.

### C13 measurements

Run `python -m benchmarks.outreach`. The fixture starts a temporary loopback service, a replica of the old queue tool and the current stdio entry point. Both read the same 20 pending items with 950-byte synthetic bodies. The adapter sends one tool call per row below. HTTP counts request and response JSON bodies. MCP counts UTF-8 JSON-RPC requests and responses including envelopes. Headers, framing, initialization and tool discovery are excluded. Results are bytes. No model, personal profile or external delivery is involved.

| Operation | HTTP JSON bytes | MCP JSON bytes |
|---|---:|---:|
| Full queue, previous adapter | 24,051 | 27,120 |
| Queue summary, same 20 items | 2,436 | 4,053 |
| One letter diagnostic | 1,280 | 1,572 |
| Ten company summaries | 1,325 | 2,369 |

CI checks matching queue IDs, omitted private fields, all registered Outreach CLI tools and the schedule tool and more than 50% fewer bytes at each boundary for this fixture. Actual savings depend on draft length and how many diagnostics are opened. C11 adds a separate aggregate call.

## Analytics and imports

- C11 uses `POST /api/outreach/metrics` and MCP `outreach_metrics`. Example arguments are `{"owner":1,"start":"2026-03-01","end":"2026-03-31","timezone":"Europe/Warsaw"}`. The response contains `totals`, `rates` (percentages or null), `days` (active send dates) and `timezone`. The interval is inclusive in local dates, converted to a half-open range between local midnights. The maximum is 366 days. MCP defaults to Europe/Warsaw.
- One confirmed Studio email is one observation. Uncertain attempts appear separately and never enter a rate denominator. Header-based outcomes are counted once per kind per queue ID, including later checks. Manual interview, offer and rejection events on that company after sending count once per stage. Stages may overlap. No provider calls, Gmail polling, full message reads or vacancy submissions occur. Other channels and messages without a Studio send record are outside this cohort.
- C12 uses `POST /api/outreach/csv`. Send `{"owner":1,"operation":"preview","csv":"name,website\nExample,https://example.org/jobs"}`. The response includes normalized items and a digest. For `commit`, repeat the input with that digest and `confirmed:true`. A successful import returns e.g. `{"batch":1,"added":1}`. The batch key uses normalized company names and sanitized sites, independent of order. Conflicting sites for a single name fail validation. No raw file is retained.
- Use `history` for batch IDs and `undo` with `batch` and `confirmed:true` to remove links. Only the importing profile can undo its batches. Preserve cards that predate import or have other sources, checked contacts, drafts, identity changes, events or mail. A site suggestion carries no trust. Explicit contact scans remain necessary. With no source jobs, an imported card supports a general inquiry. Removing the last CSV link makes an unsent general draft stale.

## Delivery tracker

| Task | Owner | Depends on | Files or suggested boundary | Acceptance |
|---|---|---|---|---|
| C4.1 Domain evidence | done | C4 | company_sites.py, tests | Rank multiple candidate domains with evidence and source job ID. Handle redirects, IDNs, same names, and stale links. No automatic trust. |
| C6 Company scoring | done | C2 | company_score.py | Deterministic 0–100 per profile with reasons, missing facts, internship preferences and reproducible fixtures. Keep AI optional. |
| C4.2 External domain discovery | done | C4.1 | domain_search.py, Outreach.jsx | Bing without credentials and optional Brave. Deduplicate HTTPS sites, flag brand matches and keep results in the current card. Use manual search on throttling or markup changes. |
| C12 Import adapters | done | C2 | company_sources/ | Start with CSV preview and reversible source links. Reimport twice without duplicate rows. Reject malformed or oversized inputs. |
| C3.1 Identity reconciliation | done (fixtures) | C3 | outreach.py, UI | Split namesakes and merge aliases reversibly. Preserve all source links and each profile's event history. |
| C7 Drafts | done | C6 | outreach_drafts.py | Draft per profile and employer using verified facts. Include evidence and version key. Editing one profile must not invalidate another. No sending. |
| C8 Gmail connection | done (fixtures) | C1 | mail_accounts.py | OAuth per profile, minimum permissions, OS credential store, disconnect and revoke. Mock expired tokens and account mismatch. |
| C9 Delivery queue | done (fixtures) | C7, C8 | delivery.py | Explicit selection without a local count cap, suppression list, durable idempotency, ambiguous outcomes and restart tests. Never replay unknown sends. |
| C9.1 Reviewed attachments | done (fixtures) | C9 | delivery.py, MailQueue.jsx | Pin attachment owner, CV revision, filename, content hash and size. Show a preview before approval. Invalidate approval if bytes change. |
| C10 Replies | done (fixtures) | C8, C9 | replies.py | Match mailbox and thread per profile. Separate replies, bounces and auto-replies. Treat incoming text as data. |
| C11 Analytics | done | C9, C10 | outreach_metrics.py | Per-profile rates and date range. Cover duplicate notifications, zero denominators and timezone boundaries. |
| C13 Extended MCP | done | C7–C10 | mcp_server.py, outreach_api.py, mcp_client.py, benchmarks/outreach.py | Paged company and queue summaries, separate diagnostics, pinned PDF, opt-in external calls and byte regression tests. |
| C14 Audit | done | C9–C13 | benchmarks/, tests/ | Offline 10k directory, parallel profiles, restart and network failure. Report median, p95, SQL count, HTTP/MCP bytes and duplicate sends. |
| C19 Scheduled collection | done (API, MCP, CLI) | Profiles, Runner | schedule.py | Persist local slots and share the manual runner lock. Never draft or apply. |
| C22 Company sources | done (API, MCP, CLI) | C12 | company_sources/imports.py | Preview, confirm and undo typed batches from Arbeitnow, JSON, JSON-LD and CSV. |

## D16 and C24 · Account mode

- [x] Add an opt-in loopback gateway, password login, expiry, logout and operator revocation.
- [x] Bind workspace membership to the authenticated session. Separate worker processes and storage, including records that use identical numeric profile IDs.
- [x] Enforce editor and viewer permissions on the server. Disallow access to desktop keys, mail, submission automation and arbitrary CV paths.
- [x] Verify with `tests.test_accounts` and `tests.browser.accounts`. See [operator setup and access matrix](ACCOUNTS.md).
- [x] C25 · [Docker Compose for account mode](DOCKER.md). Run `python -m tests.container_smoke` to check restricted runtime, persistence and recovery into a separate volume. Use `python -m unittest tests.test_space_backup` for integrity and lock checks.
- [ ] Before remote access, review TLS, network isolation, operator credentials and backup storage. Desktop-only integrations stay disabled.

## Related work in main

- [x] C21 and C16 · [Profile history and funnel API](CAREER_API.md), PR #50.
- [x] C15 and C17 · [Opt-in Gmail checks and reminders](MAIL_MONITOR.md), PR #53.
- [x] C18 · [Vacancy CV PDF export](CV_PDF.md), PR #53.

## C20 · Profile recommendations (done)

Open the suggestions panel in Vacancies or call `recommend_vacancies(owner=1, limit=10, layout="rows")`. The CLI accepts the same JSON arguments. HTTP uses authenticated POST `/api/outreach/career-recommendations` with required owner, optional limit (1–50) and layout (objects by default). No external service or send action is invoked.

CRM reconciliation runs on demand. Only dated outcomes linked to a job in the selected profile supply evidence. Each job counts once at its current stage. A reply adds one point per shared title term, an interview two, an offer three. Manual corrections override earlier stages. Only the three strongest terms count per candidate. Evidence counts describe usable job titles. Points are a similarity heuristic and do not estimate hiring probability.

The pool takes at most 500 eligible jobs in profile order, independently of temporary Inbox filters. Applied, ambiguous, skipped and expired jobs are excluded. Review skips only apply to that profile. Equal points preserve profile order. With no matches the same order serves as fallback. The response includes `considered`, `truncated`, `evidence` and items with `points` and `reasons`. Test with `python -m unittest tests.test_recommendations` and `python -m tests.browser.careeros`.

## Schedule and company imports

Both POST routes use the existing Studio token and require a positive integer `owner`. Use the selected profile ID. The local installation still trusts its operator. See [examples](../README.md#scheduled-collection-and-company-imports).

**C19** — `/api/schedule` and MCP `collection_schedule`. Read with `operation=status`. Set with `operation=set`, `at` (HH:MM), `days` (unique ISO weekdays), `zone` (IANA) and `confirmed=true`. Disable with `operation=disable` and explicit confirmation. Display `due` and `last_slot` as Unix seconds, `outcome` (running, done, partial, stopped, failed, interrupted or missed), `added` and `hold`. Missing outcome means no previous run. A restore hold suppresses scheduled collection. The slot is advanced before any source reads. An interrupted slot is never replayed. A busy runner leaves the next slot pending for up to one hour.

**C22** — `/api/outreach/import` and MCP `company_import`. Use `operation=preview` and the selected source. For local inputs send UTF-8 `text`. For Arbeitnow send `authorized=true`, optional `page` (1–100), `query` (local title substring) and `remote` (true restricts to remote jobs). No external requests for local imports. Show `total`, `items` and `next_offset`. Request more with `operation=page`, `preview` and `offset`. A zero-result preview has no token. Confirm with `operation=commit`, `preview` and `confirmed=true`. Use `operation=history` with `offset` for batches and `operation=undo` with `batch` and `confirmed=true` to remove source links. Keep existing company activity and verified contacts.

- [x] Run `python -m unittest tests.test_schedule_imports` for isolated HTTP, schedule, DST, failure and import fixtures.
- [x] Both contracts are connected to the redesigned interface. Keep schedule changes, live feed access and import confirmation explicit. Render employer data as untrusted text.

## Definition of done

Document limitations in the PR. Test the previous client, input validation, concurrency and rollback. Never enable live delivery as a side effect of import, scoring or generating a draft.

### C4.2 follow-up checks

- [x] Test Bing redirects, irrelevant hits, blocked job boards, HTTP 429 and Brave data minimization with offline fixtures.
- [x] Smoke-test Bing manually. CloudFerro and Revolut returned matching domains. N-iX returned no usable match.
- [x] Measure coverage and false positives on a synthetic corpus including short names, aliases and legal suffixes. Keep live search responses out of fixtures and logs.

## Audit follow-up D8–D10

- [x] D8. Search hints use the current alias group, checked sites and active vacancy evidence. Unmerging drops the alias hint. Search results still require review. Run `python -m benchmarks.domain_coverage`. The expanded synthetic fixture supplies hints for 75 of 100 short names and 75 of 100 aliases. Matching rises from 200 to 350 out of 400 with zero false positives among 1,200 distractors. This measures recognition of supplied candidates only.
- [x] D9. Test explicit role, relocation and seniority conflicts in both review and bulk drafting. Run `python -m benchmarks.prescore_filter` for fixture calls and `python -m benchmarks.review_replay --owner 1` for local decisions with the current profile. Replace 1 with the intended profile ID. The replay reads labelled snapshots locally and prints counts only. Uncertain votes are excluded.
- [x] D9.1. Compare D9 with localized headings and the updated bulk rules on the same snapshots. Replay reports missing requirements, missed matches, unwanted drafts and total projected drafts. Review labels are evaluation data only.
- [x] D9 independent screening check with new preferences based on title and work mode. For later blind cohorts run `python -m benchmarks.review_replay --owner 1 --after-batch 2` with the last previously evaluated batch number. Compare both missed matches and unwanted drafts. The command only projects draft counts.
- [x] D9 usage and quality evaluation. Only with explicit quota approval, run `python -m benchmarks.letter_quality --live infercom --show-letters` for eight fixed synthetic jobs and the fixture profile. At most ten attempts including provider fallback. Compare reported totals for successful drafts with the retained subset of the same run. Missing usage or incomplete coverage yields null totals. Review language, grounding, relevance, relocation and placeholders. CI uses mocks. Keep personal samples and results out of Git.
- [x] D10. Verify incomplete profiles and scorer errors, saved policy, duplicate and expired decisions, and timeout. The default continues without filtering. Ask mode requires an explicit yes within five minutes.

## Server restart D17

- [x] D17.1. Run `python -m unittest tests.test_mcp_restart` and `python -m job_studio.mcp_client`. Verify two endpoints on one stdio connection, a token rotation during a GET, loss of a POST response without replay, and tool catalog invalidation. The endpoint publishes a fingerprint of the installed adapter. Only the local package supplies code.
- [x] D17.2. [Signed session recovery](SESSION_RECOVERY.md) and React state transfer merged in #51. Run both browser recovery tests.

## Verification

Run `python -m unittest tests.test_outreach_cycle` for cohort boundaries across the Warsaw DST transition, deduplication, profile separation, import rollback, repeated imports, undo and domain hints. The UI suite covers CSV preview, commit, undo and empty analytics.

**C4.2** Run `python -m benchmarks.domain_coverage`. Twelve synthetic companies each have one expected domain and three distractors. Before the change the brand hint matched 4/12 and flagged 4/36 distractors. After suffix handling and rejecting misleading subdomain matches, it matched 7/12 and flagged 0/36 distractors. Matches by group are 3/3 plain names, 3/3 legal suffixes, 1/3 aliases and 0/3 short names. These are deterministic examples of the local brand hint. Search engine ranking, domain ownership and production precision remain unmeasured.

**C14** Run `python -m benchmarks.outreach_audit` from the repository root. CI uses a temporary SQLite directory with 10,000 employers, 20,000 distinct profile events and two simultaneous stdio clients. Each client reads 20 pages at different offsets and one analytics summary. The fixture checks every returned status. Timings cover tool round trips, excluding startup. HTTP and MCP metrics follow C13. D6 separates statements issued during connection setup (`sql_on_open`) from subsequent work (`sql_after_open`). The counters cover Python's SQLite trace callbacks, excluding SQLite internals. No statement text is logged.

The historical C14 run before D1–D7 (42 calls) measured 30.69 ms median and 42.24 ms p95 (nearest rank), 1,666 traced SQL statements, 110,679 HTTP JSON bytes and 188,703 MCP JSON bytes. Re-measure on the target machine. The separate fault scenario runs startup recovery against persisted queue states, then two delivery workers compete for one approved item. A simulated timeout after one mock POST leaves the state unknown. Recovery never replays it. Duplicate POSTs were zero. This exercises the recovery routine, not an actual operating-system crash or live Gmail.

## Database and analytics D6–D7

- [x] D6. Run `python -m unittest tests.test_outreach_migration tests.test_outreach_cycle`. Outreach reserves SQLite `user_version` 1. Each schema declaration must name one object using `IF NOT EXISTS`. Add explicit migration code and bump the version for changes to existing definitions. Check the version and object inventory again under the write lock. Never lower a newer version.
- [x] D7. The C14 command also times seven direct calls to `outreach_metrics.report` per scenario, separately from MCP. The temporary fixture adds 10,000 sent messages, replies and interview events, checks the daily counts, totals and reply rate, then rolls back. The previous day and second profile must remain empty. With seven samples nearest-rank p95 is the slowest sample. Timings are diagnostic and vary by machine.

On the same 42-call fixture, D6 reduced traced statements after setup from 1,708 to 490. Both runs also used 42 setup statements. D6 still created 40 temporary tables for paging. The partial index `mail_sent_period` covers sent and unknown attempts by owner and time.

**C23 · Done** Directory reads select a page before aggregating activity and job links. Ranking still scores eligible jobs across the directory. Run `python -m benchmarks.outreach_audit` with and without `--rows` on 10,000 employers. The audit rejects CREATE statements including temporary tables. Run `python -m benchmarks.outreach` to check lossless reconstruction and at least 25% fewer HTTP and MCP JSON bytes on the 10-company and 20-message samples. See the README for client usage.

## Stabilization D1–D5

- D1 and D3. On first directory access, SQLite upgrades the company table under a write lock, retaining existing IDs and card fields. CSV undo retires IDs. A scan must still match the original identity and check timestamp. Record operations lock before reading the card.
- D2. Run `python -m tests.browser.applications` with intercepted requests. A delayed upload rejection or cleared file must prevent the final POST. The upload monitor allows 2.5 seconds for deferred starts and checks the field again before Next or Submit. This cannot guarantee detection of an arbitrary future upload.
- D4. Each sent letter uses the current company and its aliases for subsequent hiring events in the same profile. Unmerge restores attribution by original ID. No event or receipt is rewritten.
- D5. A new human reply still contributes to mail outcomes. When the current directory state is interview, offer, rejected or skip, the check leaves that state intact and omits the automatic replied transition.

Run `python -m unittest tests.test_outreach_cycle tests.test_delivery` for migration, stale scans and edits, reversible reporting and Gmail deduplication.
