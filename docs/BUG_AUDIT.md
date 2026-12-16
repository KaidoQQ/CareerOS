# Аудит кода: найденные баги

Дата: 2026-12-05 · коммит `3984b62`

Подтверждено **48** проблем: high — 1, medium — 9, low — 38. Каждая находка проверена по коду отдельно; ложные срабатывания отброшены.

## Статус · №1–48 закрыты

- [x] №29–34. Проверена очистка сессии и отсутствие вывода введённого текста. Обработаны переход страницы, потеря браузера и остановка при незавершённой проверке.
- [x] №35–36. Пакетная оценка без общей блокировки, сверка профиля перед записью, наследование основных настроек.
- [x] №37–41. Отложенная загрузка CV, пустые списки eRecruiter, запуск Parse Plus, занятый DOCX и проверка порта LinkedIn.
- [x] №42–44. Отключённые источники, сохранение изменённых настроек, сохранение выбора и черновика при сборе.
- [x] №45–48. Валидация запросов, требования Node.js, проверка профиля, смена статуса с проверкой версии без передачи письма.

## Первый этап · 15 декабря 2026 года

Закрыты №1–28 из 48. Исходная таблица ниже описывает состояние до исправлений.

- [x] №11–13. Очередь, восстановление после сбоя, запись анкеты.
- [x] №14–16. Проверка цитат AI, чтение PDF и обработка пустого письма.
- [x] №17–21. Ошибки сбора, источники, вложенные пути, одновременное сохранение настроек и выбор провайдера.
- [x] №22–23. Изолированная проверка рабочего процесса и адреса JSON-LD.
- [x] №24–26. Токен локальной сессии, ошибки GET и валидация POST.
- [x] №27–28. Ожидание событий MCP и проверка запущенного экземпляра.

## Предыдущие исправления от 15 декабря 2026 года

В ветке `codex/priority-bug-fixes` исправлены пункты №1–10. Ниже сохранены исходные наблюдения и номера строк на момент аудита.

- [x] **№1. Согласия в формах.** Ответ привязан к конкретному полю и группе переключателей. Повторяющаяся подпись не переносит согласие на другой вопрос.
- [x] **№2. Настройки.** При повреждении JSON приложение загружает значения по умолчанию и позволяет сохранить настройки заново. Запись идёт через временный файл.
- [x] **№3–4. Чтение Upwork.** Проверка заголовков, ссылок и лимита предшествует открытию карточек. Чтение вынесено в дочерний процесс с остановкой по тайм-ауту и освобождением блокировки профиля. Это изменение касается сбора вакансий.
- [x] **№5–7. Сессии и прокси.** Сохранённая сессия без видимой формы входа не требует пароля. Адрес прокси проверяется до запуска. Playwright передаёт данные авторизации без временного расширения Chrome. SOCKS5 доступен без авторизации.
- [x] **№8–10. Профили.** При отсутствии выбранного профиля интерфейс возвращается к основному. При сетевой ошибке повторная загрузка сохраняет выбор. Для профиля 1 настройки текста профиля, ролей и годового минимума берутся из явно сохранённых общих настроек, путь к CV берётся из анкеты. Остальные профили независимы.

Проверки на временных данных без отправок работодателям

- `python -m unittest discover -s tests -q` проверяет в том числе остановку дочернего процесса, настройки, фильтрацию и хранение ответов.
- `python -m tests.browser.ui` проверяет выбор профиля и восстановление интерфейса.
- `python -m tests.browser.applications` проверяет формы с повторяющимися подписями и авторизацию через локальный тестовый прокси.
- `python -m benchmarks.m0` воспроизводит синтетический сценарий MCP с фиксированными ответами провайдера.

## Сводка

| # | Важность | Файл | Проблема |
|---|---|---|---|
| 1 | high | `job_studio/applications.py:599` | Consent for one radio/checkbox is applied to every field with the same label |
| 2 | medium | `job_studio/core.py:118` | A corrupt settings.json breaks every run and every settings save, and the UI cannot fix it |
| 3 | medium | `job_studio/core.py:346` | The UpWork feed opens a visible browser for every listing before any keyword filter |
| 4 | medium | `job_studio/browser/timeout.py:157` | Watchdog timer calls close_driver from another thread: Playwright race and the profile lock can stay held |
| 5 | medium | `job_studio/browser/session.py:312` | login_from_keyring requires credentials even when the cached profile is already logged in |
| 6 | medium | `job_studio/browser/session.py:158` | PROXY_URL parsing produces 'host:None' or 'None:None' and does not URL-decode credentials |
| 7 | medium | `job_studio/browser/proxy.py:74` | Proxy auth extension is Manifest V2 with webRequestBlocking and does not load in current Chrome |
| 8 | medium | `frontend/src/main.jsx:443` | A deleted or invalid saved profile id leaves the UI stuck on 'offline' with no way to recover |
| 9 | medium | `job_studio/filter_review.py:45` | Main Settings 'profile'/'prescore_roles' edits silently stop working once profile 1 is saved in ReviewSettings |
| 10 | medium | `frontend/src/FilterReview.jsx:23` | FilterReview uses owner 1 instead of the selected profile when the first load failed |
| 11 | low | `job_studio/applications.py:852` | Queue skips jobs due to running=False being published before the lock is released |
| 12 | low | `job_studio/applications.py:220` | Crash recovery ignores non-submission states, which leaves jobs permanently blocked |
| 13 | low | `job_studio/applications.py:64` | Concurrent applicant.json writes share one temp file (lost updates / PermissionError on Windows) |
| 14 | low | `job_studio/questions.py:133` | Grounding check accepts any substring of the facts blob, including JSON keys |
| 15 | low | `job_studio/questions.py:82` | Encrypted or broken CV PDF disables all AI suggestions |
| 16 | low | `job_studio/applications.py:182` | create_attempt crashes if draft is NULL |
| 17 | low | `job_studio/core.py:752` | An exception in Runner.run is silently lost and the UI keeps showing an old status |
| 18 | low | `job_studio/core.py:742` | A source without a 'name' key escapes the per-source handler and aborts the whole run |
| 19 | low | `job_studio/core.py:78` | DATA.mkdir is called without parents=True, so a nested JOB_STUDIO_DATA path crashes |
| 20 | low | `job_studio/core.py:142` | The fixed temp file name in save_settings races between concurrent saves and fails on Windows |
| 21 | low | `job_studio/core.py:541` | An unknown provider is silently routed to Gemini |
| 22 | low | `job_studio/check_workflow.py:13` | check_workflow.py writes to the real user database and may draft an unrelated job |
| 23 | low | `job_studio/workplace.py:29` | city_label crashes when the JSON-LD address is a list or another non-dict value |
| 24 | low | `job_studio/server.py:57` | Anyone who can send a GET gets the session token (served in index.html), so the token does not protect against local processes |
| 25 | low | `job_studio/server.py:136` | Unhandled exceptions in do_GET drop the connection with no HTTP response |
| 26 | low | `job_studio/server.py:167` | A non-object JSON body causes 500 instead of 400 |
| 27 | low | `job_studio/read_api.py:457` | Long-poll events holds the global Condition lock while running SQLite queries |
| 28 | low | `job_studio/server.py:332` | The stale-instance path reads endpoint.json without error handling and may point at a dead or old instance |
| 29 | low | `job_studio/browser/session.py:120` | Global asyncio.current_task monkeypatch is not restored on errors and races between threads |
| 30 | low | `job_studio/browser/session.py:245` | Proxy auth extension containing the plaintext proxy password is left in %TEMP% when Chrome fails to launch |
| 31 | low | `job_studio/browser/session.py:439` | Upwork password prefix is written to logs |
| 32 | low | `job_studio/browser/session.py:279` | Unguarded captcha_pending() crashes the parse while the page is navigating, right after login |
| 33 | low | `job_studio/browser/upwork_feed.py:86` | Retry logic matches on 'session' in the message: almost no real crashes are retried |
| 34 | low | `job_studio/browser/upwork_job.py:386` | _handle_captcha result is ignored: the parse goes on into login and timeouts while a captcha is unsolved |
| 35 | low | `job_studio/filter_review.py:185` | filter_review.start can block for up to size*5s while holding START_LOCK, and one slow Node run fails the whole batch |
| 36 | low | `job_studio/filter_review.py:45` | A saved main profile (owner 1) stops picking up Studio settings and the applicant CV |
| 37 | low | `job_studio/site_bots.py:42` | attach_cv only tracks upload requests that start within 200 ms |
| 38 | low | `job_studio/site_bots.py:203` | ERecruiterBot.prepare_form aborts the whole form if a dropdown has no visible options within 5 s |
| 39 | low | `job_studio/parse_plus.py:389` | The ParsePlus lock is never released if starting the thread fails, and state is changed without synchronisation |
| 40 | low | `job_studio/resume.py:466` | resume.export fails on Windows when the target DOCX is open, and the error is not user-friendly |
| 41 | low | `job_studio/linkedin.py:21` | LinkedIn public_url raises an untranslated ValueError for malformed ports |
| 42 | low | `frontend/src/Settings.jsx:27` | Saving Settings deletes every disabled source |
| 43 | low | `frontend/src/Settings.jsx:24` | Settings form is a stale snapshot taken at mount, and saving overwrites newer values |
| 44 | low | `frontend/src/main.jsx:468` | Starting a collection clears the selection but keeps the unsaved edit |
| 45 | low | `job_studio/server.py:216` | Missing required keys give a generic 500 instead of a validation error |
| 46 | low | `README.md:7` | README lists Python and Chrome as requirements but not Node.js, which prescore and the CI tests need |
| 47 | low | `job_studio/server.py:121` | GET /api/state with an owner parameter crashes the handler on any non-ValueError exception |
| 48 | low | `job_studio/server.py:272` | /api/job UPDATE does not check that the job exists and requires 'draft' in every request |

## Приоритеты

1. #1 — бот может отправить неверные ответы и согласия в анкетах.
2. Утечки секретов: пароль Upwork в логах, расширение с паролем прокси в %TEMP%.
3. Состояния, из которых пользователь не может выйти через UI (повреждённый settings.json, неверный id профиля, рассинхрон профиля 1).
4. Мелкие правки: README (Node.js 24), mkdir(parents=True), обработка ошибок в do_GET.

## Подробности

### 1. Consent for one radio/checkbox is applied to every field with the same label

- **Важность:** high · **Категория:** correctness
- **Где:** `job_studio/applications.py:599`

accept_answers stores checkbox/radio consent as session_answers[label]=True, using the visible label as the key. On later passes answer_for (line 81-83) matches any field whose normalized label equals that key, and fill_form (line 395-399) checks it. Radio labels are usually option texts like 'Yes'/'No' or 'Tak'/'Nie', so one confirmation is reused across unrelated questions. prepare_questions also builds the qid from the label alone (line 546), so duplicate labels collapse into one question.

**Сценарий:** A form asks 'Do you need visa sponsorship?' [Yes/No] and 'Do you agree to marketing?' [Yes/No]. The user confirms 'Yes' for the first one. On resume, fill_form checks every unchecked radio labelled 'Yes', which opts the user into marketing (or gives other wrong answers) before the bot clicks Submit.

**Исправление:** Key confirmations by a stable per-field identity (name/id plus group plus option) rather than the label, and use the same key for the question id. Never reuse a bool confirmation for a different element.

### 2. A corrupt settings.json breaks every run and every settings save, and the UI cannot fix it

- **Важность:** medium · **Категория:** crash
- **Где:** `job_studio/core.py:118`

settings() calls json.loads on settings.json without catching errors and never checks that the result is a dict. save_settings() also calls settings() at line 144 to merge the old values in. So when the file is invalid, the user cannot repair it through /api/settings either.

**Сценарий:** The app is killed partway through writing the file, or the user edits settings.json by hand and leaves a trailing comma. After that, /api/state, Runner.run and save_settings all raise JSONDecodeError. A file containing a JSON list instead raises TypeError at `**`. The only fix is deleting the file by hand.

**Исправление:** Wrap the read in try/except (ValueError, OSError). Check isinstance(dict). If either fails, fall back to DEFAULT and log the problem, or move the bad file aside.

### 3. The UpWork feed opens a visible browser for every listing before any keyword filter

- **Важность:** medium · **Категория:** logic
- **Где:** `job_studio/core.py:346`

public_feed() for upwork.com calls detail() on up to settings()['limit'] listings (up to 200). detail() starts a new UpWorkPW(headless=False) for each one. The keyword and exclude filters in run() are applied only after all of this. The global settings() limit is used even when a search profile overrides cfg. One detail() exception aborts the whole feed and loses the listings already fetched. The stop flag is not checked inside this loop.

**Сценарий:** Add an UpWork source with limit=200. The run opens up to 200 headed browser windows one after another, including for titles that 'exclude' would drop. Pressing Stop does nothing until all of them finish. One captcha or timeout error throws away all the earlier results.

**Исправление:** Return the listing stubs from public_feed and let run() filter them, then fetch details one by one. Wrap each detail() in try/except, check stop, and use the effective cfg limit.

### 4. Watchdog timer calls close_driver from another thread: Playwright race and the profile lock can stay held

- **Важность:** medium · **Категория:** race-condition
- **Где:** `job_studio/browser/timeout.py:157`

with_timeout starts a threading.Timer whose callback calls self.close_driver() on the timer thread while the worker thread is still inside Playwright sync calls. The Playwright sync API is greenlet/thread-bound, so browser.close() and playwright.stop() from a foreign thread raise or misbehave, and those errors are swallowed. close_driver then calls profile_lock.release() from the timer thread and sets self.profile_lock = None. filelock's FileLock is thread-local by default (filelock 3.x), so a release from a different thread does not drop the OS lock the worker took. Because profile_lock is now None, the worker's own finally: close_driver() never releases it either.

**Сценарий:** An Upwork page hangs for more than 600 s and the timer fires. The worker thread gets a Playwright error or keeps hanging. The .lock file stays held by the server process, so every later run on the same profile, for example 'job_studio_applications' (10 s timeout), fails with 'Could not acquire a Chrome profile lock' until the server restarts.

**Исправление:** Do not tear down Playwright from the timer thread. Set a flag or stop_event, then kill the Chrome process (for example sb's process or PID) so the blocked call fails on its own thread, and release the lock only on the owning thread. Or create FileLock(thread_local=False).

### 5. login_from_keyring requires credentials even when the cached profile is already logged in

- **Важность:** medium · **Категория:** logic
- **Где:** `job_studio/browser/session.py:312`

_do_login already handles 'Already logged in (cached session)', but login_from_keyring raises ValueError before the page is even checked if UPWORK_EMAIL or UPWORK_PASSWORD is not stored. In _do_parse that ValueError is caught by the generic `except Exception` and turned into RuntimeError('Parsing error: Set UPWORK_EMAIL...'), so the parse fails.

**Сценарий:** A user signed in to Upwork by hand in the Chrome profile and does not want to store a password in the app. Every Upwork detail or feed parse fails with 'Set UPWORK_EMAIL and UPWORK_PASSWORD' even though the session is valid.

**Исправление:** Check for the login form first. Raise only when the form is present and no credentials are available.

### 6. PROXY_URL parsing produces 'host:None' or 'None:None' and does not URL-decode credentials

- **Важность:** medium · **Категория:** correctness
- **Где:** `job_studio/browser/session.py:158`

proxy_str = f"{parsed.hostname}:{parsed.port}" is not validated. A URL without a port gives 'host:None'. A value without a scheme such as '1.2.3.4:8080' parses as scheme='1.2.3.4', so hostname and port are None and the result is 'None:None'. A non-numeric port makes parsed.port raise ValueError. The scheme (socks5://) is dropped. urlparse also does not percent-decode username or password, so a password containing an encoded '@' or ':' (which must be written as %40) is sent to the proxy still encoded and authentication fails.

**Сценарий:** PROXY_URL='proxy.example.com:3128' or 'http://u:p%40ss@host:8080' is set. Chrome starts with proxy 'None:None', or the proxy rejects 'p%40ss', so every Upwork request fails with an unclear navigation error.

**Исправление:** Validate the URL: require a scheme, a hostname and a port, and raise a clear error otherwise. Apply urllib.parse.unquote() to the username and password, and keep the scheme for SOCKS proxies.

### 7. Proxy auth extension is Manifest V2 with webRequestBlocking and does not load in current Chrome

- **Важность:** medium · **Категория:** compatibility
- **Где:** `job_studio/browser/proxy.py:74`

The generated extension uses manifest_version 2, background scripts and webRequestBlocking. Chrome stable removed MV2 extension support in 2024-2025 (Chrome 127+ disables it, and newer versions refuse to load it). When the extension is used, no `proxy=` argument is passed to sb_cdp (session.py:170-174), so if Chrome ignores the extension, traffic either skips the proxy entirely or gets 407 errors.

**Сценарий:** A user with current Chrome sets an authenticated PROXY_URL. The extension is rejected, Upwork is opened directly from the user's real IP, which defeats the reason for the proxy, or requests fail with 407.

**Исправление:** Pass the credentials through sb_cdp's own proxy support (proxy='user:pass@host:port', which SeleniumBase handles), or answer auth through CDP Fetch.authRequired or Playwright's proxy option instead of an MV2 extension.

### 8. A deleted or invalid saved profile id leaves the UI stuck on 'offline' with no way to recover

- **Важность:** medium · **Категория:** correctness
- **Где:** `frontend/src/main.jsx:443`

The owner is read from localStorage('reviewOwner') and sent on every poll as /api/state?owner=N. If that profile no longer exists (DB reset, data folder swapped, profile row removed), filter_review._profile raises ValueError('Профиль не найден.'), and the server answers 400 (server.py:134-135). In studio.js:28, any non-ok response is treated as offline. The state stays null, so main.jsx:554 never renders the profile selector or any other control.

**Сценарий:** The user deletes data/ or the job_studio DB while localStorage still has reviewOwner=3. On the next start the page shows 'Нет соединения с приложением' forever. The only fix is clearing localStorage by hand in devtools.

**Исправление:** On a 400 'profile not found', fall back to owner 1 and clear localStorage. Alternatively, have the server fall back to profile 1. Also tell HTTP errors apart from network errors in useStudio.

### 9. Main Settings 'profile'/'prescore_roles' edits silently stop working once profile 1 is saved in ReviewSettings

- **Важность:** medium · **Категория:** logic
- **Где:** `job_studio/filter_review.py:45`

For owner 1, _profile takes prescore_roles, profile, prescore_annual_pln and cv_path from settings.json/applicant as defaults. These are then overridden by the stored JSON config ({**defaults, **json.loads(config)}). Once the user saves profile 1 through ReviewSettings (which always sends all fields), the stored values always win. The 'Твой профиль' fields in Settings.jsx (lines 331-339) still save to settings.json. /api/run (server.py:258-261), prescore and resume all read the profile config, so these edits have no effect. The CV path in profile 1 can also differ from applicant.cv_path, which is what the apply bot uploads.

**Сценарий:** The user saves the search profile once, then updates 'Подтверждённый опыт' in Settings and runs 'Собрать и подготовить письма'. Letters are still generated from the old experience text.

**Исправление:** Use one source of truth for owner 1: either keep these keys out of the stored config for owner 1, or write the Settings fields into review_profiles id=1.

### 10. FilterReview uses owner 1 instead of the selected profile when the first load failed

- **Важность:** medium · **Категория:** correctness
- **Где:** `frontend/src/FilterReview.jsx:23`

action() sends owner: data?.owner || 1 and ignores the owner prop. If the first review/state call fails, data is null. The 'Обновить' retry button (line 42) and 'Начать проверку' then act on profile 1, not the profile shown.

**Сценарий:** Profile 2 is selected and the first review/state request fails (for example a transient 500). The user clicks 'Обновить': profile 1's batch loads under profile 2's UI, and the labels the user gives are saved to profile 1.

**Исправление:** Use { owner, ...payload } with the prop as the source of truth.

### 11. Queue skips jobs due to running=False being published before the lock is released

- **Важность:** low · **Категория:** race-condition
- **Где:** `job_studio/applications.py:852`

In the finally block, the worker sets state running=False, and only after that does it call lock.release(), with close_driver() before both. apply_queue polls /api/state, sees running False, and immediately POSTs /api/apply. start() does a non-blocking lock.acquire(False), which can fail in that window with 'Finish the current application first'. apply_queue catches the ValueError, prints it and moves on (apply_queue.py:24-26), so the vacancy is silently dropped.

**Сценарий:** The shortlist has jobs A and B. A finishes, and apply_queue's 2s poll lands between line 852 and 853 (or the server thread runs first). /api/apply for B raises, B is printed as an error and skipped, and the queue ends without applying to B.

**Исправление:** Release the lock before (or atomically with) setting running=False, or use a blocking acquire with a short timeout in start(). apply_queue could also retry on that specific error.

### 12. Crash recovery ignores non-submission states, which leaves jobs permanently blocked

- **Важность:** low · **Категория:** correctness
- **Где:** `job_studio/applications.py:220`

recover_interrupted_submissions only converts 'submitting'/'awaiting_confirmation'. If the server dies or is killed while a row is in 'starting', 'opening', 'filling', 'answering' or 'needs_input', the row stays there. create_attempt (line 174-180) refuses any state other than failed/cancelled, so the job can never be applied to again. The UI still shows it as an in-progress state even though no worker exists. 'needs_input' with manual_form_access may also mean the user already submitted by hand, which needs 'uncertain'.

**Сценарий:** The user closes the console window while the bot waits on 'needs_input'. After restart, /api/apply for that job raises 'An application is active...' forever. The only way out is the separate /api/apply/resolve endpoint, which the user has to discover.

**Исправление:** On startup, mark every non-terminal state: 'uncertain' when a manual step or submit was possible (needs_input, answering, submitting, awaiting_confirmation), otherwise 'failed'/'cancelled'.

### 13. Concurrent applicant.json writes share one temp file (lost updates / PermissionError on Windows)

- **Важность:** low · **Категория:** race-condition
- **Где:** `job_studio/applications.py:64`

save_applicant reads applicant() and merges into a fixed 'applicant.tmp', then calls replace(). The server is threaded: accept_answers(remember=True) from the worker or UI can run at the same time as a settings save. Both write the same temp path, and the read-modify-write is not atomic. On Windows, os.replace fails with PermissionError if another handle (a concurrent reader, AV scanner) has the target or temp file open.

**Сценарий:** The user saves the applicant profile while a remembered answer is being stored. One update overwrites the other (e.g. a new phone number is lost), or the request fails with WinError 5/32.

**Исправление:** Serialize with a module-level lock, use a unique temp name (tempfile.NamedTemporaryFile in DATA), and retry replace on Windows sharing violations.

### 14. Grounding check accepts any substring of the facts blob, including JSON keys

- **Важность:** low · **Категория:** correctness
- **Где:** `job_studio/questions.py:133`

suggest() accepts an answer if `evidence in profile`. profile is the profile_facts output, which includes a JSON dump of the applicant (keys like '"country"', 'notice') and free text. A one-word quote such as 'Python' or '"salary_expectation"' passes regardless of the answer, so made-up answers such as '5 years' are accepted as grounded and pre-filled as suggestions.

**Сценарий:** Question 'Years of commercial Kotlin experience?' The model returns answer '3', evidence 'Kotlin' (present in the profile), and the made-up value is offered as a grounded suggestion.

**Исправление:** Require a minimum evidence length, check that the answer value (or its digits) appears in the evidence, and exclude JSON structure from the matched corpus.

### 15. Encrypted or broken CV PDF disables all AI suggestions

- **Важность:** low · **Категория:** error-handling
- **Где:** `job_studio/questions.py:82`

PdfReader/extract_text exceptions (encrypted PDF, malformed file) are raised from profile_facts. The caller catches them at applications.py:575 and caches {} for every pending question, so the profile facts alone are never used.

**Сценарий:** The user's CV is a password-protected or slightly corrupt PDF. Every unknown question shows 'AI could not prepare answers (PdfReadError)', even when the PROFILE text has the facts.

**Исправление:** Wrap the PDF extraction in try/except and continue without CV text.

### 16. create_attempt crashes if draft is NULL

- **Важность:** low · **Категория:** crash
- **Где:** `job_studio/applications.py:182`

job['draft'].strip() assumes a string. The column has DEFAULT '' but can be NULL if something writes NULL explicitly (e.g. an update with None). That raises AttributeError, not the intended ValueError, which the server turns into a generic 500 rather than 'Generate or write a letter first'.

**Сценарий:** A draft is cleared through a code path that stores None. Apply then returns an internal error.

**Исправление:** Use (job['draft'] or '').strip().

### 17. An exception in Runner.run is silently lost and the UI keeps showing an old status

- **Важность:** low · **Категория:** error-handling
- **Где:** `job_studio/core.py:752`

run() has only try/finally around the whole body. Several things can raise outside the per-source try: settings(), cfg['keywords'].split, cfg['exclude'].split (both fail if the value is not a string, and save_settings does not check the type), draft_new (DB errors, matching_jobs, KeyError on search_profile['cv_path']), and the source-level except handlers themselves. When that happens the thread dies with a traceback on stderr. The lock is released, but state['message'] stays at the last progress text, such as 'Collecting X'. Nothing logs an error.

**Сценарий:** Save settings with "keywords": null through the API, or an MCP client sends it. Press Run: AttributeError kills the thread at once. The UI says running=false but shows the old message, with no error.

**Исправление:** Add `except Exception as exc: self.log('Run failed: ' + type(exc).__name__)` before the finally block. Also check in save_settings that keywords, exclude, profile and provider are strings.

### 18. A source without a 'name' key escapes the per-source handler and aborts the whole run

- **Важность:** low · **Категория:** crash
- **Где:** `job_studio/core.py:742`

save_settings only checks source['url']. A source dict without 'name' gets saved. In run(), the KeyError from line 666 is caught by `except Exception`, but the handler itself reads source['name'] again at lines 739 and 742. That raises a new KeyError outside any handler. The run ends and no other source is collected (see the finding about silent run failures). save_settings also gives a raw KeyError or TypeError when a source has no 'url' or is not a dict.

**Сценарий:** POST /api/settings with sources=[{"url":"https://nofluffjobs.com/pl/python"}], then start a run. KeyError('name') is raised in the except block and the run aborts silently.

**Исправление:** In save_settings, require each source to be a dict with string name and url (and a bool enabled). In run(), use source.get('name', source.get('url')) inside the handlers.

### 19. DATA.mkdir is called without parents=True, so a nested JOB_STUDIO_DATA path crashes

- **Важность:** low · **Категория:** crash
- **Где:** `job_studio/core.py:78`

connect() and save_settings() (line 140) call DATA.mkdir(exist_ok=True). The README tells users to set JOB_STUDIO_DATA to an absolute path. If any parent folder of that path does not exist yet, mkdir raises FileNotFoundError on every DB access.

**Сценарий:** Set JOB_STUDIO_DATA=D:\jobstudio\data where D:\jobstudio does not exist. The first /api/state call raises FileNotFoundError, and the server is unusable.

**Исправление:** Use DATA.mkdir(parents=True, exist_ok=True).

### 20. The fixed temp file name in save_settings races between concurrent saves and fails on Windows

- **Важность:** low · **Категория:** race-condition
- **Где:** `job_studio/core.py:142`

save_settings always writes to settings.tmp and then calls replace(). The server handles requests concurrently, and other code (filter_review, MCP) can also save. Two saves at the same time write to the same temp file. Their contents can interleave, or the second replace() fails with FileNotFoundError because the first already moved the file. On Windows, os.replace also raises PermissionError while another thread has settings.json or the temp file open (settings() reads it constantly) or while antivirus scans it. The read-modify-write also has no lock, so one of two concurrent saves can lose the other's changes.

**Сценарий:** Two quick Save clicks, or a save from the UI and one from MCP at the same time. One request returns a 500 error (FileNotFoundError or PermissionError on settings.tmp), or one save's fields are silently lost.

**Исправление:** Hold a module-level lock around the read-merge-write. Write to a unique temp file with tempfile.NamedTemporaryFile(dir=DATA, delete=False). On Windows, retry os.replace when it raises PermissionError.

### 21. An unknown provider is silently routed to Gemini

- **Важность:** low · **Категория:** logic
- **Где:** `job_studio/core.py:541`

complete_prompt treats any provider that is not 'infercom' as Gemini, because the check is a plain else. save_settings accepts any provider value. With provider='openai', order becomes ['openai', 'infercom'], and the first attempt calls Gemini with the user's GEMINI key. That differs from the configured choice.

**Сценарий:** settings.json has provider 'Infercom' (capital I) after a manual edit. Every draft goes to Gemini first, so it is billed to a different account, without any notice.

**Исправление:** Validate provider in save_settings and raise an error for unknown providers in complete_prompt.

### 22. check_workflow.py writes to the real user database and may draft an unrelated job

- **Важность:** low · **Категория:** logic
- **Где:** `job_studio/check_workflow.py:13`

The 'smoke test' runs Runner.run(True) against the user's real DATA database. It inserts jobs and calls draft_new, which drafts the newest eligible job in the whole database (limit=1), not necessarily the PeopleForce job it just collected. So it spends AI credits and changes the status of a real job to 'draft'. If no peopleforce source is configured, cfg['sources'] is empty, but drafting still happens. It also counts drafts with `draft<>''`, which skips NULL drafts in legacy rows.

**Сценарий:** A developer runs `python -m job_studio.check_workflow`. A real vacancy from LinkedIn in the user's database is moved to status 'draft' with an AI letter the user never asked for.

**Исправление:** Point JOB_STUDIO_DATA to a temporary directory for the check. Or limit draft_new to the job IDs inserted during the check.

### 23. city_label crashes when the JSON-LD address is a list or another non-dict value

- **Важность:** low · **Категория:** crash
- **Где:** `job_studio/workplace.py:29`

city_label assumes location['address'] is either a str or a dict. In schema.org data, address can also be a list of PostalAddress objects. Then addr.get raises AttributeError, detail() fails, and the vacancy is skipped with only 'Could not read vacancy: AttributeError'. The same AttributeError reaches filter_review.matching_jobs if the stored location is a JSON string with that shape, which breaks the review list for every job.

**Сценарий:** An ATS publishes jobLocation: {"@type":"Place","address":[{"addressLocality":"Kraków"}]}. Every vacancy on that board is dropped.

**Исправление:** If addr is a list, recurse with city_label(addr). If it is neither a dict nor a str, return ''.

### 24. Anyone who can send a GET gets the session token (served in index.html), so the token does not protect against local processes

- **Важность:** low · **Категория:** security
- **Где:** `job_studio/server.py:57`

GET / needs only the Host header to match and returns index.html with __TOKEN__ replaced by the real TOKEN. Every POST and MCP route relies on that token. Any local process, or another user on the same Windows machine (127.0.0.1 is shared by all sessions), can request / with Host: 127.0.0.1:<port>, read the token from the page, and then call /api/apply, /api/key, /api/settings and the other routes. The token also sits in plain text in data/endpoint.json (line 306), which gets the default ACL inside the repo folder.

**Сценарий:** A second Windows user or any other local program scans the ports, runs `curl -H 'Host: 127.0.0.1:PORT' http://127.0.0.1:PORT/`, takes the token from the HTML, then POSTs /api/apply {id} and submits applications with the user's CV, or changes cv_path in /api/settings.

**Исправление:** Hand the token over at launch (for example a one-time URL fragment or cookie set through the webbrowser.open URL) rather than to any GET /. At least add a Sec-Fetch-Site/Origin check, and restrict the ACL on endpoint.json.

### 25. Unhandled exceptions in do_GET drop the connection with no HTTP response

- **Важность:** low · **Категория:** error-handling
- **Где:** `job_studio/server.py:136`

do_GET catches only ValueError inside the /api/mcp and owner branches. sqlite3.OperationalError (DB locked past the 20s timeout), KeyError/TypeError from filter_review.profile, OSError from reading static files, RuntimeError from json.dumps on a dict that is being changed, and BrokenPipe all escape to socketserver. It prints a traceback and closes the socket. The UI and the MCP adapter get no response; the adapter turns this into URLError and reports 'Job Studio is unavailable. Restart it.'

**Сценарий:** The collector holds a long write transaction. GET /api/state hits 'database is locked', the connection resets, and the MCP client tells the agent the service is down and to restart it.

**Исправление:** Wrap do_GET in try/except Exception and reply with 500 JSON, as do_POST does.

### 26. A non-object JSON body causes 500 instead of 400

- **Важность:** low · **Категория:** input-validation
- **Где:** `job_studio/server.py:167`

json.loads can return a list, string or number. Every branch then calls value.get or value[...], which raises AttributeError or TypeError, and the client gets a generic 500. Missing required keys (value['id'], value['draft'], value['url']) also give KeyError 500 rather than a validation message.

**Сценарий:** POST /api/job with body [] or {} returns 'AttributeError/KeyError: operation failed' with status 500.

**Исправление:** Check isinstance(value, dict) and map KeyError to 400 with the name of the missing field.

### 27. Long-poll events holds the global Condition lock while running SQLite queries

- **Важность:** low · **Категория:** concurrency
- **Где:** `job_studio/read_api.py:457`

events() holds EVENTS_COMMITTED during _event_page, which opens a DB connection and can block up to the 20s sqlite timeout. Writers in applications.py must take the same lock to notify_all after commit, and all other pollers queue behind it. The application worker thread can stall behind a slow reader, for example during a browser submission.

**Сценарий:** Several MCP clients poll recent_events while the DB is busy. The application runner's notify stays blocked on EVENTS_COMMITTED for seconds, which delays the submission workflow.

**Исправление:** Read the page outside the lock and take the lock only to check a commit counter or sequence before wait().

### 28. The stale-instance path reads endpoint.json without error handling and may point at a dead or old instance

- **Важность:** low · **Категория:** robustness
- **Где:** `job_studio/server.py:332`

When the lock is held, main() reads endpoint.json. If the file is from a crashed earlier run (no finally cleanup after a hard kill on Windows) or is half-written by the starting instance (write_text is not atomic), json.loads or ['url'] raises and main crashes with a traceback, or opens a dead URL. serve()'s finally (line 319) can also raise JSONDecodeError on a corrupt file.

**Сценарий:** The user double-clicks start_job_studio.bat twice quickly. The second instance reads a partially written endpoint.json and crashes with JSONDecodeError.

**Исправление:** Write endpoint.json atomically (temp file + os.replace) and catch (OSError, ValueError, KeyError) in the reader paths.

### 29. Global asyncio.current_task monkeypatch is not restored on errors and races between threads

- **Важность:** low · **Категория:** correctness
- **Где:** `job_studio/browser/session.py:120`

_setup_driver replaces asyncio.current_task for the whole process and puts the original back only at line 211, after a successful launch and connect. Any exception in between leaves the mock installed for good: no free profile (line 75), sb_cdp launch failure (line 197), or connect_over_cdp failure. The patch is also process-global. If two threads (application runner plus an Upwork detail parse) set up at the same time, thread B saves thread A's mock as 'original' and later restores the mock permanently. The mock also creates a new asyncio.Task(asyncio.sleep(0)) on every call, which leaks never-awaited tasks and calls get_event_loop() from threads that have no loop.

**Сценарий:** Chrome fails to start twice, for example because the profile is in use or a Chrome update is running. From then on, every asyncio.current_task() call in the server process, including in other libraries, returns a fresh fake Task. That can break asyncio timeouts and cancellation elsewhere, or raise 'There is no current event loop' in worker threads.

**Исправление:** Wrap the patch in try/finally, or better, a context manager limited to the solve_captcha call, and protect it with a module-level lock. Or drop the hack and run the sb_cdp captcha solving in its own thread or loop.

### 30. Proxy auth extension containing the plaintext proxy password is left in %TEMP% when Chrome fails to launch

- **Важность:** low · **Категория:** secret-leakage
- **Где:** `job_studio/browser/session.py:245`

_create_proxy_auth_extension writes the proxy username and password in plaintext into background.js inside a zip in the temp dir. close_driver deletes it only inside `if self.sb:`. If sb_cdp.Chrome() fails on every attempt, self.sb is None and the zip is never removed. _setup_driver also runs outside the try/finally in _do_parse, so the cleanup there does not run either. Every failed attempt leaves another proxy_auth_*.zip behind, and each retry creates a new file while overwriting proxy_ext_path.

**Сценарий:** PROXY_URL=http://user:secret@host:8080 is set and Chrome fails to start, for example because the binary is missing or the profile is locked. C:\Users\X\AppData\Local\Temp\proxy_auth_*.zip files containing 'secret' build up and are never deleted.

**Исправление:** Move the extension cleanup out of the `if self.sb` block, so it runs whenever proxy_ext_path is set, then set proxy_ext_path = None. Also wrap _setup_driver in try/except that calls close_driver() on failure.

### 31. Upwork password prefix is written to logs

- **Важность:** low · **Категория:** secret-leakage
- **Где:** `job_studio/browser/session.py:439`

_human_type is used for both the email and the password, and it logs `text[:3]`. When DEBUG logging is on, the first 3 characters of the Upwork password end up in log files or the console.

**Сценарий:** A user turns on debug logging to report a bug and attaches the log. It contains 'Typed: Pa5***', which exposes part of the password and weakens it.

**Исправление:** Remove the logging of the typed content, or log only the length and the field name.

### 32. Unguarded captcha_pending() crashes the parse while the page is navigating, right after login

- **Важность:** low · **Категория:** crash
- **Где:** `job_studio/browser/session.py:279`

The first captcha_pending(self.page) call in _handle_captcha is outside any try. captcha_pending runs page.evaluate() and frame locators, which raise 'Execution context was destroyed' or 'Frame was detached' when a navigation is in progress. _handle_captcha is called right after login submission (upwork_feed.py:138, upwork_job.py:394), exactly when the redirect is happening. The exception becomes RuntimeError('Parsing error: ...'), which has no 'session' in it, so no retry happens. Inside the round loop the same call is guarded.

**Сценарий:** First run with a fresh profile: after the password is submitted, Upwork redirects. captcha_pending's evaluate fails with 'Execution context was destroyed, most likely because of a navigation' and the whole parse aborts.

**Исправление:** Wrap the initial captcha_pending call in try/except. On error, wait_for_load_state('domcontentloaded') and check again, or treat the error as 'unknown' and go into the solve loop.

### 33. Retry logic matches on 'session' in the message: almost no real crashes are retried

- **Важность:** low · **Категория:** logic
- **Где:** `job_studio/browser/upwork_feed.py:86`

parser() retries only when the RuntimeError message contains 'session' or 'renderer'. Real Playwright crash errors ('Target page, context or browser has been closed', 'Browser has been disconnected') get wrapped as 'Parsing error: ...' without those words and are re-raised at once. The watchdog-killed case is not retried either. So MAX_RETRIES=2 hardly ever applies, except for the explicit 'Browser session crashed' check in upwork_job.

**Сценарий:** The Chrome renderer crashes mid-parse and Playwright raises TargetClosedError. It is wrapped as 'Parsing error: Target page... closed' and the user gets a failure instead of the documented retry.

**Исправление:** Use typed exceptions, for example a SessionCrashed subclass, or check isinstance against playwright TargetClosedError and Error, instead of searching the message text.

### 34. _handle_captcha result is ignored: the parse goes on into login and timeouts while a captcha is unsolved

- **Важность:** low · **Категория:** logic
- **Где:** `job_studio/browser/upwork_job.py:386`

_handle_captcha returns False and posts 'CAPTCHA needs manual completion in the browser' but does not wait. The callers (upwork_job.py:386/394, upwork_feed.py:130/138) ignore the return value and go straight to login (a 30 s wait, twice) and the content wait, which then fails with a misleading 'timeout 25 sec' before the user has a realistic chance to solve the captcha.

**Сценарий:** Upwork shows a Turnstile that sb.solve_captcha cannot pass. The user is told to solve it by hand, but the run aborts about 1-2 minutes later with 'Failed to load job content' and Chrome closes, possibly while they are still solving it.

**Исправление:** When it returns False, poll captcha_pending (checking stop_event) for a set time, for example up to 2-3 minutes, before going on, or raise a clear 'captcha unresolved' error.

### 35. filter_review.start can block for up to size*5s while holding START_LOCK, and one slow Node run fails the whole batch

- **Важность:** low · **Категория:** reliability
- **Где:** `job_studio/filter_review.py:185`

start() runs one Node subprocess per candidate (prescore.score_job with timeout=5) inside START_LOCK and inside the HTTP request. One timeout or non-zero exit raises ValueError, which aborts the whole batch and throws away every score already computed.

**Сценарий:** Profile size=100 on a slow Windows machine where antivirus scans node.exe at each launch. Each run takes 1-3 s, so the request takes minutes and every other start/save_profile call waits on START_LOCK. If any single run goes past 5 s, the user gets 'Не удалось выполнить локальную оценку' and nothing is saved.

**Исправление:** Score every job in one Node process (send a list of jobs), or catch failures per job and mark those cards as unknown. Do the work outside the lock, or in a background job with progress.

### 36. A saved main profile (owner 1) stops picking up Studio settings and the applicant CV

- **Важность:** low · **Категория:** logic
- **Где:** `job_studio/filter_review.py:45`

For owner 1, _profile fills defaults from core.settings() and applicant().cv_path, then lays the stored config over them. save_profile stores every key in DEFAULT, using '' for fields the client leaves out. After the first save, cv_path='' and the roles/profile fields stay fixed and hide the live settings.

**Сценарий:** The user saves the main review profile without a cv_path field, then sets the CV in the applicant settings. prescore.scoring_inputs gets cv_path='' and reports 'missing_experience', so start() fails or scores without the CV. resume._seed also ignores the CV.

**Исправление:** For owner 1, store only fields that differ from the defaults, or treat empty strings as 'inherit from settings'.

### 37. attach_cv only tracks upload requests that start within 200 ms

- **Важность:** low · **Категория:** correctness
- **Где:** `job_studio/site_bots.py:42`

After set_input_files the code waits 200 ms. If pending is empty at that point, it returns success right away. Widgets that debounce, or that first fetch a presigned URL and then PUT to S3 (whose path often does not match the regex, e.g. /bucket/abc123), are never tracked.

**Сценарий:** On a Workable/Ashby-style form, a presign GET is sent first and the PUT to storage starts about 500 ms later, or goes to a path with no 'upload' or 'file' in it. attach_cv reports success, the bot submits while the upload is still running or after it failed, and the application goes out without a CV.

**Исправление:** After the change event, wait for a quiet network period (no new matching requests for N ms). Also check that the widget shows the file name or a success state before going on.

### 38. ERecruiterBot.prepare_form aborts the whole form if a dropdown has no visible options within 5 s

- **Важность:** low · **Категория:** robustness
- **Где:** `job_studio/site_bots.py:203`

options.first.wait_for(timeout=5000) raises a Playwright TimeoutError for an empty or async-loaded list. Nothing catches it, so the rest of the selects are never annotated, and Escape is never pressed, which leaves the dropdown open over other fields.

**Сценарий:** An eRecruiter form has a select whose options load late or are empty. prepare_form raises and the whole autofill run fails, even though the other fields could have been filled.

**Исправление:** Wrap each dropdown in try/finally: press Escape in finally and skip that select when it times out.

### 39. The ParsePlus lock is never released if starting the thread fails, and state is changed without synchronisation

- **Важность:** low · **Категория:** concurrency
- **Где:** `job_studio/parse_plus.py:389`

start() acquires self.lock, then calls Thread(...).start(). If that raises (for example RuntimeError: can't start new thread under resource pressure), the lock stays held for good and every later call fails with 'Parse plus уже работает'. Also, log() does read-modify-write on state['events'] while the HTTP threads read state without locking (mostly harmless under the GIL).

**Сценарий:** Thread creation fails once and Parse plus stays stuck until the server restarts.

**Исправление:** Use try/except around Thread.start() and release the lock on failure.

### 40. resume.export fails on Windows when the target DOCX is open, and the error is not user-friendly

- **Важность:** low · **Категория:** windows
- **Где:** `job_studio/resume.py:466`

tmp_path.replace(target) raises PermissionError on Windows when CV-vN.docx is open in Word, because Word locks the file. The exception is not a ValueError, so the user gets a generic error. The temp file is removed, but the export does nothing.

**Сценарий:** The user exports the CV, opens it in Word, then clicks export again with no new revision. The server returns an opaque PermissionError.

**Исправление:** Catch PermissionError and raise ValueError('Закройте файл CV в Word'), or write the file under a unique name.

### 41. LinkedIn public_url raises an untranslated ValueError for malformed ports

- **Важность:** low · **Категория:** error-handling
- **Где:** `job_studio/linkedin.py:21`

urlsplit(url).port raises ValueError('Port could not be cast to integer value') for a URL like https://www.linkedin.com:abc/jobs/view/1. is_linkedin passes first, so core.validate_url/settings paths return a raw English message, and job_url() is not safe for any string.

**Сценарий:** The user pastes a mangled link into Parse plus or into settings and sees a confusing low-level error instead of 'Скопируй HTTPS-ссылку…'.

**Исправление:** Wrap the port access in try/except ValueError and return False.

### 42. Saving Settings deletes every disabled source

- **Важность:** low · **Категория:** data-loss
- **Где:** `frontend/src/Settings.jsx:27`

The sources textarea is built only from cfg.sources.filter(s => s.enabled). saveSettings then posts the parsed list (all enabled:true) as the full 'sources' value, and save_settings stores it as is. Disabled sources from settings.json are lost silently.

**Сценарий:** settings.json has a source with enabled:false. The user changes only a keyword and clicks 'Сохранить настройки'. The disabled source is removed from settings.json for good.

**Исправление:** Keep the disabled entries and merge them back on save, or show an enabled flag per line in the editor.

### 43. Settings form is a stale snapshot taken at mount, and saving overwrites newer values

- **Важность:** low · **Категория:** race-condition
- **Где:** `frontend/src/Settings.jsx:24`

cfg = useState(state.settings) and person = useState(state.applicant) are set once. Settings stays mounted, hidden, for the whole session, so later polls never update it. saveSettings posts the whole cfg object, and save_settings merges every known key. Any change made elsewhere (another tab, the MCP/API, linkedin_search_url normalised by the server) is overwritten by the old values. The form also never shows the normalised URL the server stored.

**Сценарий:** The user edits settings in tab A and saves. Tab B is still open and the user saves an unrelated field there. Tab A's changes are reverted.

**Исправление:** Re-sync the form from state.settings after a successful save or when it is not dirty, and send only changed fields.

### 44. Starting a collection clears the selection but keeps the unsaved edit

- **Важность:** low · **Категория:** correctness
- **Где:** `frontend/src/main.jsx:468`

collect() calls setSelected(null) without checking or clearing 'edit'. The unsaved letter edit is dropped from view with no confirmation. Selecting any job later triggers a 'Не сохранять изменения письма?' prompt for an edit the user can no longer see.

**Сценарий:** The user types into a draft, then clicks 'Найти вакансии'. The draft view disappears without a prompt. Clicking the next job shows a confusing discard dialog.

**Исправление:** Run the same confirm-and-clear logic as choose()/profileAction before collecting.

### 45. Missing required keys give a generic 500 instead of a validation error

- **Важность:** low · **Категория:** error-handling
- **Где:** `job_studio/server.py:216`

Handlers read value['id'], value['url'], value['draft'] and value['result'] directly (lines 201, 216, 228, 231, 281, 286). A missing key raises KeyError, which becomes 'KeyError: operation failed' with status 500. value.get('url') on a non-dict JSON body (for example a list) raises AttributeError. The UI shows these as raw toasts.

**Сценарий:** POST /api/parse-plus with {} (or a null url) returns 500 'KeyError: operation failed' / 'AttributeError: operation failed'.

**Исправление:** Check that the body is a dict and that the required fields are present, and raise ValueError so the response is 400 with a readable message.

### 46. README lists Python and Chrome as requirements but not Node.js, which prescore and the CI tests need

- **Важность:** low · **Категория:** docs
- **Где:** `README.md:7`

The 'Запуск на Windows' section says only Python 3.11 and Chrome are needed. prescore.score_job calls `node` (job_studio/prescore.py:100), and the prescore filter is used during bulk letter generation and filter review. Without Node it raises 'установите Node.js 24 LTS'. CI also has to install Node in the python job.

**Сценарий:** A fresh Windows setup without Node: opening a vacancy or starting filter review shows a Career-Ops error, and test_prescore fails locally.

**Исправление:** Add Node.js 24 to the prerequisites in the Windows quick start.

### 47. GET /api/state with an owner parameter crashes the handler on any non-ValueError exception

- **Важность:** low · **Категория:** error-handling
- **Где:** `job_studio/server.py:121`

do_POST wraps everything in `except Exception`. do_GET does not: the owner branch only catches ValueError, and the main /api/state DB read and the /api/mcp/* reads catch nothing beyond ValueError. An sqlite3.OperationalError (for example 'database is locked' after the 20s timeout while a collector holds BEGIN IMMEDIATE) or a KeyError from a malformed profile propagates. BaseHTTPRequestHandler then drops the connection with no JSON response.

**Сценарий:** A long collector write holds the DB lock for more than 20s. The UI poll of /api/state, or an MCP list_vacancies call, gets a connection reset instead of an error message, and the MCP client raises a confusing network error.

**Исправление:** Wrap the do_GET dispatch in the same try/except Exception -> 500 JSON reply that do_POST uses.

### 48. /api/job UPDATE does not check that the job exists and requires 'draft' in every request

- **Важность:** low · **Категория:** correctness
- **Где:** `job_studio/server.py:272`

The handler validates the status, then runs UPDATE with value['draft'] and value['id']. If 'draft' is missing, the KeyError becomes a generic 500 'KeyError: operation failed'. If the id does not exist, the UPDATE matches 0 rows and the server still replies {ok: true}.

**Сценарий:** A client that changes only the status (no draft field) gets an opaque 500. A stale id gets a reported success even though nothing changed.

**Исправление:** Use value.get('draft') or a separate status-only update, check db.total_changes or rowcount, and return 404 when no row matched.
