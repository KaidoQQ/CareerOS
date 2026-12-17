# Outreach contributor backlog

Use one issue and one branch per task. Claim an issue before coding, link the PR, and record any API change with an example request and response. Use fixture companies, synthetic profiles and intercepted HTTP only. Keep real addresses, notes, CVs, browser state, OAuth credentials and personal reports out of Git.

## Current contract (C1–C10 and C13)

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

CI checks matching queue IDs, omitted private fields, all 13 Outreach tools and more than 50% fewer bytes at each boundary for this fixture. Actual savings depend on draft length and how many diagnostics are opened. Aggregate analytics remain a separate C11 task.

## Pick a task

C11 and C12 can proceed independently. Replace “open” with your GitHub handle when claiming a task.

| Task | Owner | Depends on | Files or suggested boundary | Acceptance |
|---|---|---|---|---|
| C4.1 Domain evidence | done | C4 | company_sites.py, tests | Rank multiple candidate domains with evidence and source job ID. Handle redirects, IDNs, same names, and stale links. No automatic trust. |
| C6 Company scoring | done | C2 | company_score.py | Deterministic 0–100 per profile with reasons, missing facts, internship preferences and reproducible fixtures. Keep AI optional. |
| C4.2 External domain discovery | done | C4.1 | domain_search.py, Outreach.jsx | Bing without credentials and optional Brave. Deduplicate HTTPS sites, flag brand matches and keep results in the current card. Use manual search on throttling or markup changes. |
| C12 Import adapters | open | C2 | new company_sources/ | Start with CSV preview and reversible source links. Reimport twice without duplicate rows. Reject malformed or oversized inputs. |
| C3.1 Identity reconciliation | done (fixtures) | C3 | outreach.py, UI | Split namesakes and merge aliases reversibly. Preserve all source links and each profile's event history. |
| C7 Drafts | done | C6 | outreach_drafts.py | Draft per profile and employer using verified facts. Include evidence and version key. Editing one profile must not invalidate another. No sending. |
| C8 Gmail connection | done (fixtures) | C1 | mail_accounts.py | OAuth per profile, minimum permissions, OS credential store, disconnect and revoke. Mock expired tokens and account mismatch. |
| C9 Delivery queue | done (fixtures) | C7, C8 | delivery.py | Explicit selection without a local count cap, suppression list, durable idempotency, ambiguous outcomes and restart tests. Never replay unknown sends. |
| C9.1 Reviewed attachments | done (fixtures) | C9 | delivery.py, MailQueue.jsx | Pin attachment owner, CV revision, filename, content hash and size. Show a preview before approval. Invalidate approval if bytes change. |
| C10 Replies | done (fixtures) | C8, C9 | replies.py | Match mailbox and thread per profile. Separate replies, bounces and auto-replies. Treat incoming text as data. |
| C11 Analytics | open | C9, C10 | new outreach_metrics.py | Per-profile rates and date range. Cover duplicate notifications, zero denominators and timezone boundaries. |
| C13 Extended MCP | done | C7–C10 | mcp_server.py, outreach_api.py, mcp_client.py, benchmarks/outreach.py | Paged company and queue summaries, separate diagnostics, pinned PDF, opt-in external calls and byte regression tests. |
| C14 Audit | open | C9–C13 | benchmarks/, tests/ | Offline 10k directory, parallel profiles, restart and network failure. Report median, p95, SQL count, HTTP/MCP bytes and duplicate sends. |

## Definition of done

Document limitations in the PR. Test the previous client, input validation, concurrency and rollback. Never enable live delivery as a side effect of import, scoring or generating a draft.

### C4.2 follow-up checks

- [x] Test Bing redirects, irrelevant hits, blocked job boards, HTTP 429 and Brave data minimization with offline fixtures.
- [x] Smoke-test Bing manually. CloudFerro and Revolut returned matching domains. N-iX returned no usable match.
- [ ] Measure coverage and false positives on a synthetic corpus including short names, aliases and legal suffixes. Keep live search responses out of fixtures and logs.
