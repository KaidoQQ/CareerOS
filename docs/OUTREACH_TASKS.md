# Outreach contributor backlog

Use one issue and one branch per task. Claim an issue before coding, link the PR, and record any API change with an example request and response. Use fixture companies, synthetic profiles and intercepted HTTP only. Keep real addresses, notes, CVs, browser state, OAuth credentials and personal reports out of Git.

## Current contract (C1–C10)

- `job_studio/outreach.py` owns the shared directory, job links and activity by profile. The numeric `owner` comes from existing review profiles. All profile API calls require it. The OAuth callback resolves the profile from one-time state. This is a trusted local installation with a profile switcher. Separate installations are necessary for access isolation.
- `job_studio/company_sites.py` suggests domains from vacancy evidence. The user checks the website before scanning. Only public HTTPS HTML and same-domain role addresses are eligible. No guessing, browser cookies, form submissions or mail.
- `frontend/src/Outreach.jsx` owns the view. Keep the compiled bundle in sync with `npm run build --prefix frontend`. Coordinate frontend edits to avoid bundle conflicts.
- `job_studio/mcp_server.py` maps discover_companies, list_companies, company_detail, find_company_contacts and record_company_activity to POST /api/outreach/{discover,list,detail,scan,record}.
- Example: POST /api/outreach/list with `{"owner":1,"query":"example","limit":10}`. Use the returned item ID and revision for /record, e.g. `{"owner":1,"id":2,"revision":0,"state":"saved","note":"Check internship dates"}`. Reload on a revision conflict. The shared company ID is independent of the vacancy ID.
- Verify with `python -m unittest tests.test_outreach`, `python -m tests.browser.ui` and the full CI suite. Always test owner separation and old databases.

### Ranking and draft tools

- `score_companies(owner, internships=True)` uses /list with ranked=true. Results include reasons and missing evidence for the best eligible posting. A score of zero can mean insufficient data. The optional `analyze_company` endpoint (/analysis) sends the selected profile and posting to the configured provider, only on explicit request. Advice never modifies the numeric score.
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
| C9 Delivery queue | done (fixtures) | C7, C8 | delivery.py | Explicit recipient approval, limits, suppression list, durable idempotency, ambiguous outcomes and restart tests. Never replay unknown sends. |
| C9.1 Reviewed attachments | done (fixtures) | C9 | delivery.py, MailQueue.jsx | Pin attachment owner, CV revision, filename, content hash and size. Show a preview before approval. Invalidate approval if bytes change. |
| C10 Replies | done (fixtures) | C8, C9 | replies.py | Match mailbox and thread per profile. Separate replies, bounces and auto-replies. Treat incoming text as data. |
| C11 Analytics | open | C9, C10 | new outreach_metrics.py | Per-profile rates and date range. Cover duplicate notifications, zero denominators and timezone boundaries. |
| C13 Extended MCP | open | C7–C11 | mcp_server.py | Paginated summaries, separate diagnostics, explicit authorization for external effects, measured JSON sizes. |
| C14 Audit | open | C9–C13 | benchmarks/, tests/ | Offline 10k directory, parallel profiles, restart and network failure. Report median, p95, SQL count, HTTP/MCP bytes and duplicate sends. |

## Definition of done

Document limitations in the PR. Test the previous client, input validation, concurrency and rollback. Never enable live delivery as a side effect of import, scoring or generating a draft.

### C4.2 follow-up checks

- [x] Test Bing redirects, irrelevant hits, blocked job boards, HTTP 429 and Brave data minimization with offline fixtures.
- [x] Smoke-test Bing manually. CloudFerro and Revolut returned matching domains. N-iX returned no usable match.
- [ ] Measure coverage and false positives on a synthetic corpus including short names, aliases and legal suffixes. Keep live search responses out of fixtures and logs.
