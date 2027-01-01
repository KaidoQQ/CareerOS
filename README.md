![CareerOS — copper compass and animated waves](docs/careeros-banner.svg)

# CareerOS

CareerOS is a local-first job search and application tracker for Windows. Collect openings, compare requirements with your CV, prepare a letter, and follow each application through employer replies and interview scheduling. The interface supports English and Russian.

[Windows desktop](#windows-desktop) · [Run from source](#windows-setup) · [First search](#first-search) · [AI providers](#configure-ai-providers) · [MCP tools](#mcp-tool-reference) · [Development](#development)

[Try the live demo](https://kaidoqq.github.io/CareerOS/demo.html) · [Watch the walkthrough](https://kaidoqq.github.io/CareerOS/#film) · [Windows closed beta](https://kaidoqq.github.io/CareerOS/beta.html)

![CareerOS overview with saved jobs, profile matches and draft counts](docs/screenshots/overview.png)

## Inside CareerOS

These are screenshots of the English application UI with fictional Canadian job listings. They show the current source build. The private installer may be an earlier version.

| From a saved role to an application | From a search to a market sample |
| --- | --- |
| [![Applications grouped by status](docs/screenshots/pipeline.png)](docs/screenshots/pipeline.png) | [![Technology, location and work-mode distributions](docs/screenshots/inbox.png)](docs/screenshots/inbox.png) |
| Track new roles, drafts, reviewed letters and sent applications on the job board. | Filter your saved vacancies by role, location, source, seniority and time period. |

[Public roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Discussions](https://github.com/KaidoQQ/CareerOS/discussions) · [Contributing](CONTRIBUTING.md)

## Career Intelligence

Open **Jobs → Career Intelligence**. The report uses up to 500 matches from your local collection. Its results depend on which sources you searched and when.

| Question | View |
| --- | --- |
| **Which skills should I check?** Compare verified experience with required and preferred skills. Open the example listings behind a gap. A CV mention is a prompt to review your experience. | [![Skills to review and matching job examples](docs/screenshots/skills.png)](docs/screenshots/skills.png) |
| **What changed?** Compare two equal periods by first collection date. See percentage-point changes and technologies that occur together. Collecting the same listing twice does not double its impact. | [![Technology demand by period](docs/screenshots/trends.png)](docs/screenshots/trends.png) |
| **What do employers offer?** Compare medians, quartiles and ranges by level or employer. Currency, contract, pay period and gross or net basis stay separate. Complete ranges contribute their midpoint. | [![Canadian dollar pay ranges by seniority](docs/screenshots/pay.png)](docs/screenshots/pay.png) |
| **What could I learn next?** Choose a goal, a first skill and weekly study hours. Get up to five practice projects with examples. Checking off an exercise leaves your CV and verified experience unchanged. | [![Career Roadmap with a weekly time budget and practice tasks](docs/screenshots/roadmap.png)](docs/screenshots/roadmap.png) |

**Personal ranking** is optional. Rate at least four jobs positively and four negatively in the same profile. When the examples have distinguishing features, CareerOS trains locally. You can adjust its influence, roll back or reset it. Rankings and roadmap projections do not predict hiring decisions.

## Windows requirements

Use Windows 10 or 11 (x64), [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)
and [Microsoft Visual C++ v14 Redistributable for x64](https://aka.ms/vc14/vc_redist.x64.exe)
version 14.38.33126 or later. If setup reports a missing or outdated runtime,
install or repair the Microsoft x64 package, restart Windows if prompted, then
run CareerOS setup again. The installer checks both DLLs before changing your workspace.
The desktop package includes Python and Node. Browser automation and PDF export
also require Edge, Chrome or a compatible Chromium browser.

## Community

[Share feedback](https://github.com/KaidoQQ/CareerOS/discussions/new?category=general),
[suggest a feature](https://github.com/KaidoQQ/CareerOS/discussions/new?category=ideas)
or [report a bug](https://github.com/KaidoQQ/CareerOS/issues/new/choose).
Posts are public. Use fictional examples and omit CVs, private messages, contact information and credentials.

## Choose a workflow

| Goal | Where to start |
| --- | --- |
| Try the interface with fictional data | [Open the interactive demo](https://kaidoqq.github.io/CareerOS/demo.html) |
| Use the full Windows app | [Build and launch CareerOS](#windows-desktop) |
| Run locally with Docker Compose | [Build, create an account, operate and restore](docs/DOCKER.md) |
| Give collaborators separate sign-ins | [Account mode and roles](docs/ACCOUNTS.md) |
| Find relevant roles | [Job sources](#job-sources) and [match scoring](#career-ops-scoring) |
| Prepare an application | [Tailor your CV](#create-and-tailor-a-cv) and [draft outreach](#outreach) |
| Submit and review | [Apply in a visible browser](#apply-for-a-job) and [recover an interrupted submission](#application-recovery) |
| Review employer responses | [Connect Gmail](#optional-external-discovery-and-gmail-setup) and [correct reply categories](docs/GMAIL_REPLIES.md) |
| Schedule an interview | [Check availability](#optional-google-calendar-integration) and [prepare a confirmation](#interview-confirmation) |
| Work with an agent | [Connect Codex or another MCP client](#connect-codex-or-another-mcp-client) and [explore the tools](#mcp-tool-reference) |
| Understand data storage | [Local data and external services](#local-data-and-external-services) |

> [!IMPORTANT]
> Clicking **Apply** or calling `start_application` can send your CV and personal details to an employer. If a submission has no confirmation, [verify the outcome](#application-recovery) before trying again.

## Windows desktop

The [desktop build guide](desktop/README.md) covers the full Windows x64 app. It packages the React interface in a Tauri window with a local Python service. Keep `CareerOS.exe` beside its `runtime` directory. The [developer preview](#windows-desktop-preview) uses a separate workspace with sample vacancies.

On first launch, create a workspace or import a trusted single-user installation. Stop the old service and back up your data before importing. Check that CV files are still accessible, review any uncertain submissions, reconnect Gmail and set up schedules again. Desktop data lives in `%LOCALAPPDATA%\CareerOS\workspace`.

Use **EN** or **RU** to switch languages. Job descriptions, saved letters and employer messages keep their original language.

### Desktop quick setup

Select **Try CareerOS** on the welcome screen or in Overview for a temporary demo. Search four sample roles, compare them with Alex’s resume, edit a sample letter and simulate a reply. The demo uses local templates and fictional records. It never calls an AI provider or sends an application. Reset or exit to discard your demo changes. Existing background jobs in the regular workspace keep running.

A new desktop workspace offers a five-step tour. Skip it at any time or use **Overview → Replay tour**. Progress is stored locally with the desktop view. Navigation alone never starts a search, spends AI credits or submits an application.

Open **Settings → Connections**. All three services are optional.

- **AI** — Choose Gemini or Infercom, save a key in Windows credentials and select the default provider. A saved key indicates presence only. Setup does not make a paid test request.
- **Gmail** — Enable Gmail API, create a Desktop app OAuth client in Google Cloud and select its downloaded JSON. CareerOS reads the client ID and secret locally. Choose **Open Gmail setup** and authorize the current profile in Google. Reply checks require additional metadata access.
- **MCP** — Select a client, copy its configuration, run the local check and restart the client. Start with read-only access. The check does not verify that the external client has loaded its configuration.

Provider keys and Google client credentials are shared across local profiles under the same Windows account. Gmail authorizations are profile-specific. Never share OAuth files, keys or your local MCP configuration.

## Windows setup

For the browser-based app, run the local service from source. The Python package and launcher still use the project's former name, Job Studio.

| Requirement | Used for |
|---|---|
| Python 3.11 | Web server, browser automation, and MCP |
| Google Chrome | Visible browser sessions for applications |
| Node.js 24 | Local Career-Ops scoring and frontend development |
| npm | Rebuilding the React frontend. The repository includes a ready-to-use build. |
| Infercom or Gemini API key | AI-generated letters, suggestions, and CV drafts. Manual editing and DOCX export work without a key. |

Run these commands in PowerShell from the repository root.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start_job_studio.bat
```

The launcher starts the server on an available port on `127.0.0.1` and opens an authenticated tab. Some examples below use the Russian control labels.

To run the server without opening a browser, use `.\.venv\Scripts\python.exe -m job_studio.server --no-browser`. Run `.\start_job_studio.bat` again to open the interface. The launcher verifies the running instance before opening a new tab.

**Keep launch links, recovery codes, `recovery-key.json` and `endpoint.json` private.** The launcher tries the last port first and opens a tab with a single-use ticket valid for 60 seconds. If the port is occupied, run the launcher to find the current address. See [browser recovery](docs/SESSION_RECOVERY.md) for the transfer protocol.

## Docker Compose

For local account mode with persistent Docker volumes, install Docker Compose and run these commands from the repository root.

```sh
docker compose build careeros
docker compose run --rm maintenance accounts add alice
docker compose up -d --wait careeros
```

Open [CareerOS](http://127.0.0.1:8080). The container starts with separate storage. Keep your existing desktop data and credentials outside the image. See [Docker operations](docs/DOCKER.md) for the port setting, health check, backup, restore and deployment limits.

## Optional account mode

Create a local editor with `python -m job_studio.accounts add alice`, then run `python -m job_studio.accounts serve` or `.\start_job_studio.bat --accounts`. Open the printed address. Each new user starts with an empty private workspace unless the operator explicitly shares one. The normal launcher still uses your existing workspace.

Account mode is loopback-only. Desktop secrets, mailbox delivery, application automation and MCP remain in the trusted desktop service. Read the [access matrix and deployment limits](docs/ACCOUNTS.md) before sharing.

## First search

1. Open **Settings → Sources and filters**. Choose sources, include and exclude keywords, and set a collection limit.
2. Open **Jobs** and choose a profile. Use **Search settings** to edit it or **Create profile** to add another one.
3. Select **Find opportunities**. To review jobs before spending AI quota, run collection without letter generation from Settings.
4. Choose **By profile** to filter by city, work arrangement, posting age, and keywords. Choose **All saved** to search the archive. Filter by text or status. Jobs with known publication dates appear newest first.
5. Open a job to review the original posting and its local Career-Ops score. For a single URL, use **Parse Plus** and choose whether to prepare a letter or also start an application.

CareerOS stores listings in SQLite and identifies repeat postings by publisher ID or canonical URL. Separate openings can share a title and employer.

## Configure AI providers

CareerOS calls hosted models through their APIs. Each contributor should use their own keys. After installing the Python dependencies, create a local configuration in the repository root. Skip the copy step if you already have an `.env` file.

```powershell
Copy-Item .env.example .env
notepad .env
```

Add the key for at least one provider to enable AI features. The [example configuration](.env.example) contains variable names and default model IDs.

| Provider | API key variable | Default model setting | Get a key |
|---|---|---|---|
| Infercom | `INFERCOM_API_KEY` | `INFERCOM_MODEL=gpt-oss-120b` | [Infercom Dashboard](https://cloud.infercom.ai/dashboard) |
| Gemini | `GEMINI_API` | `GEMINI_MODEL=gemini-2.5-flash-lite` | [Google AI Studio](https://aistudio.google.com/apikey) |

To switch models, enter a text model ID available to your account. Restart the web server after editing the file. To test a provider, run the corresponding command below. Each check uses a small amount of account quota and sends neither your profile nor your CV.

```powershell
.\.venv\Scripts\python.exe -m job_studio.check_ai infercom
.\.venv\Scripts\python.exe -m job_studio.check_ai gemini
```

In **Settings → Letter generation**, select the provider and save. Disable fallback if you have only one key. With both keys configured and fallback enabled, CareerOS tries the second provider if the first request fails. Add verified experience and the path to your PDF in the profile settings.

CareerOS reads `.env` next to this README regardless of the working directory. Process environment variables take precedence. Keys can also come from the system keyring under `UpWorkAITool`. The interface can save your Infercom key there. Git ignores the local `.env` file. MCP clients use the running server's provider configuration.

## Job sources

New installations include six sources. Enter keywords and title exclusions under Settings. Use **Advanced · search sources** for custom links or to disable a board. Automatic category selection applies to the built-in Just Join IT entry. Existing custom URLs are preserved.


CareerOS reads public employer feeds from Ashby and Workable. For HTML listings, it extracts links and available `JobPosting` fields such as employer, description, city, publication date, and closing date. The default configuration includes Just Join IT, No Fluff Jobs, and several employer career pages. Coverage depends on what each source exposes.

### Upwork

CareerOS has separate adapters for individual jobs and [Best Matches](https://www.upwork.com/nx/find-work/best-matches). Add the Best Matches URL to your sources to collect listings. The collector filters titles and known links before opening individual jobs. Use **Parse Plus** for a single link. A known URL reopens its saved job. Parsing and applying are separate actions.

### LinkedIn Jobs

In **Settings → LinkedIn Jobs**, paste a filtered search URL such as `https://www.linkedin.com/jobs/search/…` and select **Collect from LinkedIn**. Save the settings to include this search in future collection runs. With no URL, the one-time search looks for backend internships and entry-level roles in Poland posted in the last seven days.

The collector reads one public results page sorted by date. It extracts the title, employer, location, link, and publication date when available. Numeric LinkedIn job IDs prevent duplicates across tracking URLs. CareerOS loads the full description when preparing a letter and reports access restrictions or sign-in pages.

For an individual MCP search, call `collect_linkedin_jobs(url, limit)` with a limit of up to 100 results from one page. Use `list_vacancies(query="LinkedIn")` to browse and `parse_vacancy(url)` to prepare a letter. General collection through `collect_vacancies` includes the saved search.

Start an application separately with `start_application`. Complete LinkedIn Easy Apply yourself. For an external application form, open the employer's form from the listing and select **Continue** in CareerOS.

## Scheduled collection and company imports

Use the MCP tools or the commands below with a running Studio server. The examples use PowerShell and profile 1. The redesign will add dedicated controls later.

**Scheduled search** is off by default. Each profile can have one schedule. The server checks every 30 seconds, using that profile's keywords and the workspace's enabled sources, exclusion terms and limits. Results go into the shared vacancy archive. Scheduled runs never generate letters, send email or submit applications.

```powershell
# Check the schedule without changing it
'{"owner":1}' | python -m job_studio.mcp_client collection_schedule -
# Set 09:00 Warsaw time, Monday through Friday
'{"owner":1,"operation":"set","at":"09:00","zone":"Europe/Warsaw","days":[1,2,3,4,5],"confirmed":true}' | python -m job_studio.mcp_client collection_schedule -
# Disable future runs
'{"owner":1,"operation":"disable","confirmed":true}' | python -m job_studio.mcp_client collection_schedule -
```

The server must be running. It catches up within one hour of the planned time. It skips nonexistent local times during spring clock changes and runs once at the first occurrence of repeated times in autumn. Disabling a schedule leaves a running job alone. Use the existing stop action to cancel it.

**Company discovery** accepts CSV with a `name,website` header, a JSON array of companies with a name and optional HTTPS website, or JSON-LD Organization, Corporation and JobPosting records (including an `@graph`). Use up to 500 records and 64 KiB of input and normalized CSV. The [Arbeitnow public feed](https://www.arbeitnow.com/blog/job-board-api) provides employer names without an API key. Only the page number is sent to Arbeitnow. Filters run locally on that page. A remote flag does not establish eligibility to work from a specific country.

```powershell
# Local JSON preview
'{"owner":1,"operation":"preview","source":"json","text":"[{\"name\":\"Example Labs\"}]"}' | python -m job_studio.mcp_client company_import -
# Separate external preview, only when authorized
'{"owner":1,"operation":"preview","source":"arbeitnow","page":1,"query":"python","remote":true,"authorized":true}' | python -m job_studio.mcp_client company_import -
```

Review all pages before confirming. A preview token is scoped to one profile and valid for up to ten minutes, until server restart or eviction from the last 32 previews. Commit uses the frozen preview and makes no network call. The same source and normalized records reuse the existing batch. Use the [operation reference](docs/OUTREACH_TASKS.md#schedule-and-company-imports) for paging, confirmation, history and undo.

## Writing styles

In the local app, generate a preview beside your draft. Infercom and Gemini can show partial text as it arrives. Providers without streaming can return a complete preview instead. Stop or discard to keep your original. **Use this text** moves the completed preview into the editor. Save separately. If the editor or vacancy changes during generation, generate a fresh preview.

Open the vacancy history or call the read-only MCP tool `job_card(job_id, owner)` for the selected profile's current CV revision, up to 20 recent application attempts and 20 mail records with receipt and reply metadata. Mail requires an exact vacancy ID on the original outreach draft. Company-only messages are omitted. The current CV may differ from the actual attachment identified by its file name and digest. Verify unknown outcomes manually before taking further action.

Set **Writing style** in your profile to Concise (default), Professional, Conversational or Custom. Custom accepts up to 400 characters about tone and formatting. Keep personal details out of it. Your configured AI provider receives the preference when drafting a letter.

On a new main-profile job, choose a one-time override before generating. This does not change the stored preference. Existing letters stay intact. The MCP tool `generate_letter(job_id, revision, letter_style="profile", letter_custom="")` uses provider quota and saves a draft without submitting. Use the current revision from `get_vacancy`.

## Career-Ops scoring

Expand a skill in **CV comparison** to inspect the posting and evidence from the selected profile or base CV. Up to 40 recognized skills are shown. Mentions are heuristic and may need verification, especially for alternative requirements, negation and learning goals. The comparison does not edit your CV or change automatic filtering. MCP callers can request `prescore_vacancy(job_id, owner, include_skills=True)` for names and classifications without CV excerpts.

Enter target roles and verified experience in Settings. You can attach a PDF with selectable text and specify a minimum annual salary in PLN. Enter the annual amount directly. CareerOS does not convert hourly or monthly figures.

Each job shows a score from 0 to 5 with explanations for role fit, required skills, professional domain, and salary. **An unknown signal counts as 4 out of 5.** Read the explanations alongside the score, especially when a posting has limited information. Decide for yourself whether the work arrangement suits you.

Scoring runs locally on demand using Node.js 24. It requires no model key or npm install. The repository includes a module built from a [pinned MIT-licensed Career-Ops revision](https://github.com/career-ops-hq/career-ops/blob/045deb0d3c454bd22e09d11140cea0bb30e523af/prescore.mjs) and [rebuild instructions](integrations/career-ops/README.md).

### Skip weak matches during bulk drafting

By default, the score is advisory. In **Settings → Letter generation**, you can enable filtering for bulk drafts. This requires target roles and verified experience.

- When Career-Ops returns `skip` and identifies mandatory requirements, the job normally stays **New**. A strong domain match can keep a partial skills match eligible, especially when equivalent project experience is accepted. The run log explains why drafting was deferred.
- Recognized internship and trainee titles remain eligible. Additional English-language rules defer explicit conflicts involving seniority, relocation or a small set of unrelated occupations.
- If the profile is incomplete or scoring fails, choose **Continue without filtering** (default), **Stop generation** or **Ask me** in Settings. Ask mode pauses the current run for up to five minutes. A timeout stops drafting and keeps collected jobs.
- To draft a deferred job immediately, paste its link into **Parse Plus**.

Run `python -m benchmarks.prescore_filter` to compare two runs with the same profile, test provider, and [24 synthetic jobs](benchmarks/prescore_cases.json). In the recorded comparison, filtering reduced provider calls from 24 to 14. All 14 jobs labeled suitable received letters. The fixture includes labels and reasons for review. These counts do not measure actual token costs. To compare the D9 and D9.1 rules on locally rated cards, run `python -m benchmarks.review_replay --owner 1` with your profile ID. This uses the current profile, reads the database in read-only mode and prints aggregate counts without generating letters.

### Check the filter against your own results

Use **Settings → Filter review** to start a review or revisit one from the **Batch** list. Each profile has its own roles, experience, PDF path, salary floor, title filter, work arrangements, and preferred cities for office and hybrid jobs. Source settings apply to the entire local installation.

- The default batch includes up to 30 jobs from the last 14 days. Choose 1–100 jobs and a lookback of 1–90 days. Changes apply to the next batch.
- Publication date takes precedence over discovery date. Expired listings and jobs with application attempts are excluded. If the batch is empty, collect jobs without generating letters.
- The review prioritizes office jobs in preferred cities, followed by remote and eligible hybrid roles. Unknown work arrangements have a separate toggle and label.
- Choose **Apply**, **Skip**, or **Unsure** on each review card. This records a preference only. The score and the bulk filter's decision appear after your choice.
- The savings counter counts drafts the filter would have deferred among reviewed cards. A separate list shows jobs you wanted that the filter would have skipped. Unsure responses are tracked separately.

Review requires verified experience and target roles. SQLite stores each batch, posting snapshots, scores, and responses so you can resume on the same card after a restart. Reviews make no model calls and send no applications. Profiles share a selector on the same installation. Use separate installations for private workspaces.

## Create and tailor a CV

**My CV** opens the selected profile's editable base CV. On first use, CareerOS loads text from the PDF or verified experience. You can write it yourself or choose **Draft with AI**. Review the text, then select **Save CV** and **Download DOCX**.

**CV for this job** opens a separate version. **Tailor with AI** sends the CV text, profile, and job description to the configured provider and returns an editable draft. You can edit and export manually without an API key.

**Applications attach the PDF selected in application settings.** Exporting a tailored DOCX leaves the attachment unchanged.

For agents, start with `list_search_profiles` and `search_vacancies(owner)`. To refresh sources, pass `refresh=true`, wait for collection to finish using `studio_status`, and fetch a page of results. For stable pagination, pass the returned `next_cursor` as `cursor` to the next `search_vacancies` call. Keep the same profile. Restart from the first page after changing search settings. Use `cv_guidance` for the score, reasons, and a requirements excerpt. When the applicant requests an edit, read `get_cv`, use verified facts, and call `save_cv` with the current revision and job ID. `export_cv` returns the saved DOCX path. An empty job ID selects the base CV.

## Outreach

Open **Outreach** and select **Собрать из вакансий** to import saved employers. Repeat after new searches or applications. Spacing and case differences are normalized. Employers with identical names initially share a card. Open **Объединить или разделить компании** to group aliases or move a job to its own card. Changes apply across profiles and survive reimport. Undo from the original card. Each profile keeps its history. The primary card supplies contacts and drafts while grouped. Check the linked jobs before using the card. Only the primary profile has historical vacancy application flags. Gmail sends only explicitly approved messages. Reply checks are optional and limited to known threads.

Select the local profile, search by name or status and open a company. Review candidate domains from job descriptions or use the external search link. Confirm the employer site before updating shared contacts. You can paste an exact HTTPS job URL. Studio checks that path first, prioritizes known posting paths on the same host and follows relevant links within a five-page budget. It removes query parameters and fragments and keeps published same-domain role addresses with source links. Dynamic sites and external recruiting domains can return no results. A successful scan replaces the shared results, even if empty.

The directory and public contacts are shared. Profile notes and statuses are filtered by owner. The selector is for trusted users of one local installation. Anyone with workspace access can switch profiles. Use separate installations for confidentiality. Local snapshots also contain outreach data.

Choose **По соответствию профилю** or **Приоритет стажировкам** to rank employers. The local score uses the strongest unexpired posting per company. Unknown expiry is allowed. Target role terms contribute up to 30 points, shared profile terms 30, level 20, work arrangement 15 and multiple listings 5. Confirmed location or work-mode mismatches score zero. Internship mode removes the junior-level bonus for non-internships. This heuristic does not predict hiring probability.

The company card shows domain evidence from saved postings. Review brand matches, shared domains and expired evidence before scanning. Internationalized hostnames use ASCII IDNA form. Redirects beyond the chosen host and its www variant require separate review. No external search API runs automatically.

**Локальный черновик** builds an English inquiry locally. **Написать с AI** sends profile text and employer context to the configured provider. **Разобрать с AI** also shares posting text for optional advice. Review the result and add your signature. Editing creates a separate revision. The current draft is flagged when its input version changes. Generating a draft never sends it.

### Analytics and CSV

Select **Аналитика** for a profile's sent email cohort. Dates are inclusive in the browser time zone (up to 366 days). The chart groups by send date. Reply counts come from Gmail thread checks. Record interviews, offers and rejections in the company history. Multiple stages can apply to one email. The dashboard excludes direct Gmail sends outside Studio and website forms.

Select **Импорт CSV** to preview a UTF-8 file (64 KiB, up to 500 records). Use comma separators, quote names containing commas and include the header.

```csv
name,website
Example Labs,https://example.org/careers
"Example, Ltd",
```

Confirm to add companies to the shared directory. Sites are suggestions for manual verification. Importing never fetches a URL or sends mail. Use the profile's import history to undo a batch. Existing companies and cards with activity are retained. For imported companies without linked jobs, prepare a general inquiry from the letter tab.

### Optional Google Calendar integration

In the local app open **Outreach → Calendar**. Enable Google Calendar API for the Google Cloud project containing your Desktop OAuth client. Use the same client configuration described below for Gmail. Calendar has its own consent flow and OS credential entry. Gmail is optional. Click **Connect Calendar**, finish Google sign-in, then **Refresh Calendar**.

CareerOS requests identity, email, [calendar.freebusy and calendar.app.created](https://developers.google.com/workspace/calendar/api/auth). It checks availability in the primary calendar and the dedicated CareerOS calendar. It does not check other calendars or read the titles of primary-calendar events. Enter a date, an IANA zone such as Europe/Warsaw and a duration. Repeated hours require explicit selection. Skipped times are rejected. Availability is checked again on confirmation, but concurrent edits in Google are still possible.

The first confirmed booking creates a dedicated secondary calendar. Meetings are private reminders without guests, emails or video links. Cancelling removes only the CareerOS event. No employer invitation is changed. **Verify with Google** checks event status, not edits to the event time. Unknown writes are not replayed. If calendar creation itself is unconfirmed, check Google manually. Further setup is blocked to avoid duplicates.

Disconnect removes the local credential. Existing events and local references remain for the same profile and Google account. [Revoking access at Google](https://developers.google.com/identity/protocols/oauth2/native-app#tokenrevoke) affects the entire OAuth project for that account and may require reconnecting Gmail.

### Interview confirmation

Open **Outreach → Calendar → Interview confirmation** after connecting Calendar. Paste only the proposed times. Use one explicit date per line, for example `2035-05-01 09:00–09:30, 14:00–14:45 Europe/Warsaw` or `01.05.2035 2:00 PM to 3:00 PM America/New_York`. If a line has no zone, check the organizer's IANA zone field. Numeric offsets, ambiguous abbreviations and relative dates are not supported. Check the original invitation against both time displays. Select an interval to check availability and edit the English draft.

**Load Gmail replies** shows up to 100 linked human replies for this profile, with uncertain sends first. Gmail metadata and send access are required. The reply uses the selected message's From address, subject and thread. Check the recipient, time and edited text before confirming. The parser does not fetch message bodies or call an AI provider.

Sending and booking require separate confirmations. Send first if you need both, since a booking makes the time busy. Booking alone never sends mail. A reply is limited to one send per source message. After a lost receipt use **Verify receipt** to check Sent metadata in that thread. An unmatched receipt remains unresolved. Check Gmail manually and do not resend.

### Optional external discovery and Gmail setup

1. Install the current requirements. Copy missing variables from [.env.example](.env.example) into your local ignored .env file. Keep existing keys. Never commit credentials or OAuth downloads.
2. **Искать по названию через Bing** sends only the company name and fixed career keywords to Bing on click. No account, payment card or API key is needed. This reads public HTML, so layout changes or throttling can interrupt searches. Use the manual search link if unavailable. Domain matches are hints only. For [Brave Web Search](https://api-dashboard.search.brave.com/documentation/services/web-search), set BRAVE_SEARCH_API_KEY. Click **Искать сайты через Brave** on a company card. This consumes API quota. Results appear only in the open card. Closing it clears the links. Verify the employer independently before entering its website. A search does not approve contacts or trigger a scan.
3. For Gmail, enable Gmail API in your Google Cloud project, configure the OAuth consent screen and add your account as a test user if applicable. Create a [Desktop app OAuth client](https://developers.google.com/identity/protocols/oauth2/native-app). Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET. Restart Studio. The browser callback uses the running Studio loopback port, one-time state and PKCE. Use a secure OS keyring. The requested scopes are openid, email and [gmail.send](https://developers.google.com/workspace/gmail/api/auth/scopes).
4. Select the correct profile, click **Подключить Gmail**, complete Google consent and click **Обновить Gmail**. Allow the Google tab if the browser blocks it. One Google address can belong to one local profile. Disconnect removes the local refresh token. Revoke additionally requests Google revocation. Protect the entire local session. Anyone with access to the Studio token can operate its API. Use separate installations for untrusted users.
5. Scan the verified company site, save a signed draft, choose a published recipient and enter a subject. Add the saved version to review. Check the exact sender, recipient and body for each item. Only checked items enter the final confirmation. Optionally choose a PDF up to 2 MiB before staging. Preview or download the queued copy to check its contents. Approval pins the SHA-256 digest. Cancel and stage again to change it. SQLite holds the selected bytes until a terminal state, so protect backups. Check prior correspondence manually.
6. Choose the exact messages to approve. Studio imposes no daily, batch or review count cap. All pending and uncertain items remain visible alongside the last 50 completed items. Gmail provider limits still apply. Cancellation is available before the send starts. Suppression excludes an address across profiles. Sent means Gmail returned a message ID. It does not prove delivery. If uncertain, inspect Sent manually. Studio never replays an unknown send. After restart pending authorizations revert to review. Reconcile Gmail history as well as application history after restoring a backup.

7. For optional reply checks, select **Подключить с проверкой ответов** during connection. For an existing send-only account, use **Включить проверку ответов** and then **Обновить Gmail**. Google grants `gmail.metadata` across the mailbox. The existing connection stays in place if confirmation fails or Google returns a different account. In the sent history, click **Проверить ответы**. Studio requests headers for that Gmail thread only. Header-based classification can miss automated messages or bounces in separate threads. Review uncertain results in Gmail. No background inbox polling. New replies remain visible in mail history without replacing an interview, offer, rejection or skip decision.

Company IDs survive the automatic database upgrade and are never reassigned after CSV undo. Reload a card if Studio rejects an outdated scan or edit. Analytics uses the current merged identity for hiring stages. Undoing a merge restores the original attribution. Each sent email remains a separate observation.

The OS vault is not backed up with SQLite. Drafts, addresses, review decisions and message IDs are local data. The optional integrations are covered by offline tests with simulated responses.

Restart Studio and reconnect MCP after updating. See the [tool contracts and contributor tasks](docs/OUTREACH_TASKS.md).

### Record an application sent directly from Gmail

Open the saved vacancy in the primary profile, save any edits and expand **Already applied via Gmail?**. Enter the individual Gmail API message ID from the send result and the exact recipient. Confirm only if the message belongs to this vacancy. If you have no API ID, use the existing manual status selector instead.

The connected account needs Gmail metadata access. CareerOS checks the sender, recipient and Sent label of that one message. It records the timestamp, recipient, subject and thread in Outreach and vacancy history. Sent does not confirm delivery. No new mail is sent.

For automatic import, enable periodic checks in Outreach on the primary profile and select **Import new applications from Gmail Sent**. This reads new sent message metadata (including non-application headers) while CareerOS runs. Use the subject `[CareerOS] Company | Role` for a new thread. CareerOS also recognizes `Application: Role — First Last` with the configured full name at common hiring addresses such as jobs@ and careers@. Unmatched jobs link to Gmail. Ambiguous matches and existing active contacts are skipped. The monitor rotates through up to ten eligible threads per cycle. Switching to manual checks stops automatic import. Re-enabling starts from that moment.

Do not link bounced messages. Resolve any uncertain browser submission separately first.

## Submit an approved selection over MCP

Only start a batch when the user has authorized every employer. The primary profile and prepared letters are used. Each submission can send personal data.

1. Call `start_application_batch(ids=["id-a", "id-b"])` with a nonempty selection of distinct saved IDs. Studio has no application count cap. The local API still enforces a 200,000-byte request size limit. Keep the returned `operation`. The first request fixes the order. The same set in any order retrieves the original operation, including after a restart.
2. Use `application_batch_status(operation)` for counts and ordered outcomes. Set `details=True` for attempt IDs and messages. Handle questions through the current single-application tools. A blocked position never started. Verify uncertain outcomes separately.
3. Use `control_application_batch(operation, "pause")` to stop after the current form. Use `"resume"` only for authorized pending positions when `resume_required` is true. Only one batch runs at once. A different selection created while busy stays paused. A restart does not resume automatically. Previously claimed positions are never replayed.

`manual_stop_ranking()` counts retained manual interventions by platform. Repeated stops on one application count separately. The response omits answers and URL paths. The eRecruiter adapter uses verified country and availability only when a dropdown has a unique matching option.

## Apply for a job

1. Open the saved job and review the original listing and letter. Edit, save, or copy the draft. Letter generation uses the facts in your profile.
2. Choose **Apply** to open a visible browser. The browser worker fills supported forms, including embedded dialogs, attaches the configured CV, and attempts submission. Unfamiliar layouts or redirects may require manual input.
3. If a required answer is missing, CareerOS may suggest one using your profile and PDF text. Check the evidence and either confirm the suggestion or enter your own answer. You can save confirmed text answers for reuse. Consent choices apply only to the current form.
4. After a manual step, resume automation, cancel the attempt, or mark it as submitted manually once the site confirms receipt. The activity log records stages, errors, and outcomes.

### Application recovery

Studio watches for delayed CV uploads and checks the attachment again before advancing or submitting. A failed transfer, a cleared selection or a busy upload can stop the attempt. Check the attachment in the employer's form before continuing manually. Sites with custom or unusually late uploads may require manual verification.

The browser runs in a separate process. Before the final click, it waits for the server to record the submission attempt in SQLite. An interrupted attempt can require verification even if the click never happened.

- `retry_application` means you can explicitly start a new attempt.
- `verify_submission` means the form may have been sent. **Check the site's receipt or your email before retrying.** Record the verified outcome for that exact attempt.
- A confirmed submission stays recorded across restarts.

## Connect Codex or another MCP client

Open **Settings → Connect an agent · MCP** in the local app. Choose Codex, Claude Desktop or VS Code, select access, then click **Check MCP locally**. CareerOS starts a temporary stdio session, lists its tools and calls `studio_status`. This checks the local server, not the configuration of an external client.

**Read only** exposes `studio_status`, `list_search_profiles`, `list_vacancies`, `get_vacancy` and `job_card`. These can reveal profile names, letters and application history. **All tools** also allows actions that can spend AI quota, change data or submit applications. The setting applies to the generated launcher only. Existing clients retain their original access until you replace their configuration and restart them.

Copy the snippet into the client configuration shown in Settings. Replace the existing `job_studio` entry if present and preserve the other servers. Keep local paths private. Restart the client and ask it to call `studio_status`. CareerOS does not write to the client's configuration.

The installed app uses `runtime.exe --mcp-read-only` or `runtime.exe --mcp`. For the browser-based app keep the local service running. A manual read-only Codex example for the default workspace follows.

```toml
[mcp_servers.job_studio]
command = 'C:\Projects\job-studio-web\.venv\Scripts\python.exe'
args = ['C:\Projects\job-studio-web\job_studio\mcp_entry.py', '--read-only']
```

MCP uses stdio and finds the active web server through the local `endpoint.json` file. Both processes must use the same data directory and checkout.

After an HTTP restart, the next MCP call reads the new address and token. An interrupted GET can retry once against a changed endpoint after a challenge check. A POST is never replayed automatically. Check the original operation's status before retrying. When tool definitions change, the next call signals a catalog change and stops before dispatch. Refresh `tools/list` or restart the MCP client if it caches tools. After updating the stdio transport itself, restart the client once.

If tools are missing after an update, restart Studio and reconnect your MCP client. From the project root, run `python -m job_studio.mcp_client` to check the tools advertised by a fresh copy. This checks discovery only. To exercise the running server from a shell, pipe UTF-8 JSON with your profile ID to one of the 15 Outreach tools or the schedule tool. For example, in PowerShell run the following command.

```powershell
'{"owner":1,"limit":5}' | python -m job_studio.mcp_client outreach_queue_status -
```

The client opens a fresh stdio session per command. Use a persistent MCP connection for repeated calls. Keep diagnostic output private because it can include a message body or contact details.

## Recommendations from past outcomes

In Vacancies, expand **Подборка по успешным откликам** for five suggestions. The list compares title terms with jobs that reached a reply, interview or offer for the selected profile. It uses profile order when there is no relevant history. Opening a suggestion never submits an application. Agents can call `recommend_vacancies(owner=1, limit=5, layout="rows")`. See [ranking and limits](docs/OUTREACH_TASKS.md#c20--profile-recommendations-done).

## Compact MCP pages

Use `layout="rows"` on `list_companies`, `score_companies`, `outreach_queue_status`, `list_vacancies` or `search_vacancies` when reading a page. Refresh operations are unchanged. Existing clients keep the default `layout="objects"`.

```python
result = list_companies(owner=1, layout="rows")
items = [dict(zip(result["columns"], row)) for row in result["rows"]]
```

Read the column names from each response. Short rows omit optional trailing fields. Pagination metadata stays at the top level. Compare JSON bytes with `python -m benchmarks.outreach_audit` and `python -m benchmarks.outreach_audit --rows`.

## MCP tool reference

Start with a compact list. Fetch details only for selected IDs. Save the job ID and event cursor so another agent can resume without rereading the entire history.

| Tool | When to use it |
|---|---|
| `studio_status` | Check collection, Parse Plus, the current application, and pending questions. |
| `application_diagnostics` | Read the full message and form diagnostics during a manual pause. |
| `list_search_profiles` | Find a profile and its owner ID. |
| `search_vacancies` | View profile criteria and matches or refresh sources. |
| `collection_schedule` | Check, set or disable recurring collection by profile. |
| `collect_vacancies` | Start collection. Pass `generate_letters=false` to shortlist jobs first. |
| `collect_linkedin_jobs` | Run an individual LinkedIn search. |
| `stop_collection` | Stop collection while leaving the separate application workflow running. |
| `list_vacancies` | Request up to 50 compact job cards filtered by text or status. |
| `get_vacancy` | Load one job's description, letter, revision, and application history. |
| `job_card` | Read profile-specific CV, application, receipt and reply metadata for one vacancy. |
| `recommend_vacancies` | Rank vacancies using the selected profile's past outcomes. |
| `generate_letter` | Generate and save a main-profile draft using the current vacancy revision. Uses provider quota and does not submit. |
| `parse_vacancy` | Import a single URL and prepare a letter through Parse Plus without submitting. |
| `prescore_vacancy` | Get a job ID, score, four brief reasons, and profile completeness notes. |
| `cv_guidance` | Get a fit assessment, requirements excerpt, and instructions for tailoring a CV. |
| `get_cv` | Read the base CV or a job-specific version. |
| `save_cv` | Save an edit using the current CV revision. |
| `export_cv` | Export a DOCX for a profile and optional job ID. |
| `save_letter` | Save reviewed text using `job.revision` from `get_vacancy`. Reload on conflict. |
| `link_sent_gmail` | After a direct Gmail send, link its exact `message_id`, `recipient` and `job_id` with `confirmed=true` only for a verified match. Repeating the same link creates no duplicate. |
| `start_application` | Start filling and submitting an authorized application. A successful call confirms only that the process started. |
| `answer_questions` | Supply verified answers keyed by the current question IDs and resume. |
| `application_action` | Use `resume`, `cancel`, or `finish_manual`. The last action records a confirmed manual submission without sending anything. |
| `pending_application_recovery` | List interrupted attempts and those awaiting verification. |
| `resolve_application` | Record a verified `submitted` or `not_sent` result for a job ID and attempt ID without resubmitting. |
| `recent_events` | Read up to 50 events after a cursor. Set `wait_seconds` to 0–30 seconds. The default is 0. |
| `start_application_batch` | Start an explicitly authorized set of individual vacancy IDs. |
| `application_batch_status` | Check the operation and ordered outcomes. |
| `control_application_batch` | Pause or resume pending positions. |
| `manual_stop_ranking` | See which platforms required the most manual steps. |

### Outreach tools

Pass the numeric profile `owner` on every call. Supply `authorized=true` only with the user's permission for the specific external request. Staging a message leaves it in review. Only the Studio interface offers final approval.

| Tool | When to use it |
|---|---|
| `company_import` | Preview local files or Arbeitnow, confirm a batch, list history or undo. |
| `discover_companies` | Import employers from saved vacancies locally. |
| `list_companies` | Check contact history and application flags. Continue with `next_offset` as `offset`. |
| `score_companies` | Rank locally with the same filters and optional internship preference. |
| `company_detail` | Inspect an employer's domain evidence, contacts, score reasons, latest draft and activity. |
| `find_company_contacts` | With permission, scan a verified public site and replace shared contacts. |
| `analyze_company` | With permission, request AI advice for the selected posting and profile. |
| `prepare_outreach_draft` | Create or edit a versioned draft. AI mode requires permission. |
| `record_company_activity` | Record verified activity with the current revision. |
| `outreach_cv_info` | Read filename, size and digest of profile 1's configured PDF. Other profiles select files in Studio. |
| `stage_outreach_email` | Queue an exact saved revision for review. Pass `cv_digest` to include that PDF. A changed file is rejected. |
| `outreach_metrics` | Get a profile’s sent counts and rates by inclusive local date range and IANA time zone. |
| `outreach_queue_status` | Read status and next action for up to 50 items. Pass `next_before_id` as `before_id` for older entries. |
| `outreach_diagnostics` | Inspect a single letter, receipt and reply counts without attachment bytes. |
| `check_outreach_replies` | With permission, check headers of one known Gmail conversation. Repeated checks deduplicate messages. |

### Wait for events

`recent_events(after_id=42, limit=20, wait_seconds=30)` returns available events immediately or waits for the next entry. On timeout it returns `events: []`, `next_cursor: 42`, and `gap: false`. Save `next_cursor` after processing a page and pass it as `after_id` on the next call, including after reconnecting.

The read window covers the latest 150 entries. If the cursor falls outside the window, the service immediately returns `gap: true`, the oldest available page, and a `recovery` checkpoint. Starting from zero also reports a gap if the earliest entries have expired.

The checkpoint contains the reason, window boundaries, and the job ID and status of the latest event. A `history_gap` indicates missing earlier entries. A `cursor_ahead` can occur after switching or resetting the database. Call `studio_status` and, if necessary, `get_vacancy` to restore context. Continue with `next_cursor`. Use `recovery.latest_id` only if you intend to skip the remaining events in the window.

## Local data and external services

Read the [CareerOS privacy notice](PRIVACY.md) for provider access, background checks, retention and deletion instructions.

See the [code signing policy](CODE_SIGNING.md) for release roles, approval checks and incident reporting.

By default, CareerOS stores jobs, letters, and history in `job_studio_data/jobs.sqlite3`. The data directory also holds settings, applicant details, server connection information, submission evidence, and browser profiles. The application CV is selected by its local file path.

To reuse an existing workspace, set `JOB_STUDIO_DATA` to its absolute directory path before starting both the web server and MCP. Only one web server can manage a data directory at a time. Each contributor should use their own profile, credentials, and database.

| Action | Data sent outside the local workspace |
|---|---|
| Generate a cover letter | The configured AI provider receives the profile, job title, and description. |
| Suggest an answer | The provider may receive the employer's question, applicant facts, and CV text. |
| Tailor a CV with AI | The provider receives CV text, profile information, and the job description. |
| Submit an application | The browser sends applicant details and the attached file to the selected platform. |

### Salary history and letter cache

The server creates the SQLite tables and triggers when it first opens the database. A job card shows up to 20 recent salary observations. UTC timestamps show when CareerOS detected a change. The employer may have changed the posting earlier.

- CareerOS reads structured JSON-LD `baseSalary` data and public feeds, including Ashby. It ignores arbitrary amounts in description text. HTML listings with a known salary become eligible for another check after 24 hours during collection. Feed values are compared whenever a record reaches the database.
- Triggers record the first known amount and subsequent changes. A missing amount preserves the last observation. Currencies and pay periods stay in their original units. History starts with the first observation. Deleting a job removes its salary history and cached letter.
- `letter_cache` stores the latest successfully generated letter per job and a hash of the prompt and model settings. Treat cached letters as personal data. Changes to relevant job fields or salary clear the cache. Changing the profile text or model changes the hash on the next request. Saved letters remain intact. The letter cache excludes consent choices and form answers.

## Development

### Windows desktop preview

This developer build opens the existing React UI in Tauri 2 and WebView2. It creates three synthetic vacancies in `%LOCALAPPDATA%\CareerOS-Preview\demo-v1`. You can search, inspect a vacancy, edit a draft and reload it. Avoid entering personal information. The demo database persists between launches. Live dispatch, imports, AI, Gmail, the MCP endpoint and the browser automation worker are unavailable in this mode. Other screens may show unavailable actions. The regular web launcher and Docker entry points are unchanged.

Use a clean Python 3.11 x64 environment with the repository requirements, PyInstaller and psutil. The shell build uses the Rust MSVC toolchain, Visual Studio C++ Build Tools, Windows SDK, Node 24 and npm. Windows needs WebView2 Runtime to open the result.

```powershell
python -m pip install -r requirements.txt pyinstaller psutil
./desktop/build.ps1
cargo test --locked --manifest-path desktop/Cargo.toml
python -m tests.desktop_smoke desktop/out/CareerOS-Preview.exe
./desktop/out/CareerOS-Preview.exe
```

Keep the executable and adjacent `preview-server` directory together. This is an unsigned developer preview. Do not distribute the test build as an installer. To update React without recompiling Rust, close the preview, run `./desktop/build.ps1 -BackendOnly` and reopen it. The standalone shell artifact from Windows CI needs the corresponding backend folder.

**Launch contract.** The desktop supervisor starts its adjacent executable in a Windows job, signals readiness to start over stdin and waits up to 30 seconds for a protocol 1 response on stdout. The child binds a random loopback port and returns a single-use launch URL over the pipe. Never log the handshake. The native window accepts only the child origin and the launch and root paths. HTTPS links in new windows open externally. The preview grants no privileged Tauri commands to page content.

**Lifecycle.** A second launch focuses the first window. Closing stdin asks the child to shut down. The job terminates remaining children if the host exits. A failed startup aborts the launch. After losing a running backend, close and reopen the preview. Only saved drafts survive. Requests are never automatically resubmitted by the shell.

**Measurements.** Run `python -m benchmarks.desktop_preview frozen source` with a Playwright browser installed. For a separate local comparison, run `python desktop/compare_runtime.py` from a disposable Windows venv and include `isolated` in the benchmark. This copies a complete environment for measurement only. Never publish that directory.


### Repository layout

| Path | Purpose |
|---|---|
| `frontend/src` | React source, including Inbox, ParsePlus, Settings, and Application |
| `job_studio/static` | HTML, styles, and the compiled JavaScript bundle |
| `job_studio/browser` | Chrome sessions, profiles, worker supervision, and Upwork adapters |
| `job_studio/core.py` | Configuration, collection orchestration and draft preparation |
| `job_studio/vacancy_sources.py`, `vacancy_identity.py` | Source readers, canonical links and UTC dates |
| `job_studio/vacancy_store.py` | SQLite schema, migration, transaction and draft eligibility rules |
| `job_studio/providers.py` | AI provider selection, fallback and response handling |
| `job_studio/job_history.py` | Salary observations and letter cache |
| `job_studio/applications.py`, `site_bots.py`, `questions.py` | Application workflow, site adapters and applicant questions |
| `job_studio/applicant_profile.py`, `form_answers.py`, `browser/forms.py` | Local profiles, answer rules and browser field handling |
| `job_studio/attempts.py` | Application state, submission history, and recovery |
| `job_studio/server.py`, `mcp_server.py` | HTTP API and MCP tools using shared local discovery in `endpoint.py` |
| `tests` | Tests for collection, freshness, Parse Plus, applications, and MCP |

See [PLAN.md](PLAN.md) for priorities, acceptance criteria, and how contributors can split the work.

### Backup and recovery

The running server checks hourly and creates a snapshot when the newest copy is at least 23 hours old. It keeps seven scheduled copies. Manual copies and snapshots taken before core SQLite migrations are retained separately. The default destination is `job_studio_data/backups/`. Protect it like the original database. New snapshots publish one authenticated AES-256-GCM file (`snapshot.enc`). Legacy copies remain unencrypted. Keep a second copy on a separate protected device. The scheduler cannot run while Studio is closed.

```powershell
python -m job_studio.backup status
python -m job_studio.backup create
python -m job_studio.backup restore "<trusted-snapshot-folder>" "$HOME/StudioRestored"
$env:JOB_STUDIO_DATA = "$HOME/StudioRestored"
python -m job_studio.server
```

Windows uses Credential Manager. Other local systems use `~/.careeros/backup.key` (0600). Set `CAREEROS_BACKUP_KEY_FILE` to an absolute path outside the workspace for a dedicated file. Backup creates a missing key on first use. Losing the key makes existing archives unrecoverable.

- For migration, run `python -m job_studio.backup export-key "<protected-path>/backup.key"` on the original machine. This creates a **plaintext secret**. Use encrypted offline media separate from backups. On the destination, set `CAREEROS_BACKUP_KEY_FILE` to that file before restore.
- Run `python -m job_studio.backup encrypt-legacy "<folder>"` to convert a trusted legacy snapshot. Verify the new copy by restoring it to a fresh directory. Originals remain untouched and excluded from automatic deletion.
- Only completed archives are encrypted. Protect working data and private temporary files with disk encryption. Allow at least five times the database size and check for abandoned temporary directories after forced shutdown.

Restore only your own trusted snapshots. The destination must be new. The manifest checks SQLite integrity, table counts, schema, aliases and SHA-256 hashes of the database and settings. Hashes detect corruption but do not authenticate the sender. The snapshot includes saved CV revisions and application history. Exported DOCX files and screenshots are listed only.

1. Stop other instances and point both Studio and the MCP client at the restored data directory. Keep the original until reconciliation is complete.
2. Restore the original PDF separately, check the configured path and re-export documents as needed. Re-enter API credentials using your local key store or private environment. Sign into browser accounts again and verify the active account. Browser profiles, cookies, endpoint tokens and environment files are excluded.
3. Check employer portals and email for every submission since the snapshot. Mark confirmed applications appropriately and resolve uncertain outcomes. Restart clients with fresh cursors. The restore marker blocks new application attempts.
4. Only after reconciliation, run `python -m job_studio.backup confirm-reconciled` with the restored `JOB_STUDIO_DATA` set. Previous submission guards still apply.

Scheduled maintenance trims event details older than 30 days outside the latest 150 events. Durable outcomes and proof screenshots remain. The event API accepts up to 32 simultaneous waiting requests. After HTTP 429, back off and resume from the same cursor. Run `python -m benchmarks.event_wait` to test loopback subscribers.

### Isolated browser experiments

Run `python -m playwright install chromium` and install the optional `psutil` dependency in a test environment. Use `python -m benchmarks.browser_modes --mode shell`, `--mode chromium` or `--mode warm` for local synthetic forms only. The default run compares all three. No real login, upload or employer submission is involved. Keep visible sessions for workflows requiring manual intervention.

### Build the React frontend

The React components use the existing HTTP API. With Node.js 24 and npm installed, run the following from the repository root.

```sh
npm ci --prefix frontend
npm run build --prefix frontend
```

Use `npm run watch --prefix frontend` to rebuild on save. Commit the source changes, the lockfile when dependencies change, and the compiled `job_studio/static/studio.js`. The web server uses the committed bundle during normal startup.

### Run tests

Activate the virtual environment or use its Python executable for the commands below. Run them from the repository root.

```sh
python -m unittest discover -s tests
python -m job_studio.check_workflow
python -m playwright install chromium
python -m tests.browser.ui
python -m tests.browser.applications
python -m tests.browser.worker
python -m tests.browser.careeros
python -m tests.browser.gmail_review
python -m tests.browser.outreach_history
python -m tests.browser.accounts
python -m tests.browser.recovery
python -m tests.browser.react_recovery
python -m tests.browser.website
python -m benchmarks.m0
python -m benchmarks.outreach
python -m benchmarks.outreach_audit
python -m benchmarks.domain_coverage
python -m benchmarks.list_pages
```

The offline workflow check uses a temporary database and a fixed provider. The UI test covers navigation, profile settings, and letter editing. The browser suites exercise local application forms, process cleanup, and recovery after interruptions. M0 runs a synthetic MCP workload with fixed provider responses. The [Outreach audit](docs/OUTREACH_TASKS.md#database-and-analytics-d6d7) counts SQL during connection setup and normal requests, then checks analytics against 10,000 synthetic sent messages, replies and interviews.

On pushes and pull requests, GitHub Actions runs Python and MCP tests, rebuilds React, checks that the bundle matches the committed version, and runs the browser suites, M0 and the [Outreach JSON size checks](docs/OUTREACH_TASKS.md#c13-measurements). Open the failed step in the **Actions** tab for details.

### Local browser checks

Run `python -m playwright install chromium` to prepare browser tests. If an executable is missing the test runner tries bundled full Chromium and then system Chrome. Set `$env:STUDIO_TEST_BROWSER="chrome"` or `"chromium"` in PowerShell to require that exact channel. Other errors surface immediately. Visible application forms still need Google Chrome. Saved vacancies remain accessible without it.

## License

CareerOS source code is available under the [MIT License](LICENSE). The bundled Career-Ops code retains its [original MIT license and attribution](integrations/career-ops/LICENSE). Third-party libraries, runtimes and assets retain their respective licenses.
