"""Single-owner browser worker. No automatic retry after an uncertain submission."""

from __future__ import annotations

import hashlib
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import attempts, core
from .applicant_profile import APPLICANT, applicant, save_applicant
from .attempts import EVENTS_COMMITTED, EVENT_WINDOW, create_attempt, interrupt_attempt, record, recover_interrupted_submissions

from .browser.forms import (
    FIELDS, SUCCESS, active_form, choice_id, fill_form, is_success, prepare_embedded_form,
)
from .form_answers import answer_for, normal
from .site_bots import CVUploadError, OpeningBlocked, bot_for, diagnostics, verify_cv_before_click

CONFIRMATION_SECONDS = 10

FINAL = re.compile(
    r"^(apply|apply now|submit|submit application|send application|send|aplikuj|wyślij|wyślij aplikację|wyślij zgłoszenie)$",
    re.I,
)
NEXT = re.compile(r"^(next|continue|dalej|kontynuuj)$", re.I)
OPEN = re.compile(
    r"^(apply|apply now|apply for this job|apply for this position|submit a proposal|apply to job|aplikuj|aplikuj teraz)$",
    re.I,
)


def application_events():
    with core.connect() as db:
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='application_events'"
        ).fetchone()
        return (
            [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM application_events ORDER BY id DESC LIMIT ?",
                    (EVENT_WINDOW,),
                )
            ][::-1]
            if exists
            else []
        )


def application_history():
    with core.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='applications'").fetchone():
            return []
        rows = [dict(row) for row in db.execute("SELECT * FROM applications")]
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='application_attempts'").fetchone():
            return rows
        details = {r["job_id"]: attempts.describe(r) for r in db.execute(
            "SELECT * FROM application_attempts WHERE current=1")}
        return [{**r, **details.get(r["job_id"], {})} for r in rows]


class ManualCompletion(Exception):
    pass


class ApplicationRunner:
    def __init__(self, browser_setup=None):
        self.browser_setup = browser_setup
        self.lifecycle = threading.RLock()
        self.lock = threading.Lock()
        self.resume = threading.Event()
        self.cancel = threading.Event()
        self.manual_done = threading.Event()
        self.state = {
            "running": False,
            "waiting": False,
            "job_id": None,
            "message": "",
            "url": "",
            "questions": [],
        }
        self.question_cache = {}
        self.session_answers = {}
        self.choices = set()

    def start(self, job_id, owner=1, *, operation=None):
        from .browser.worker import supervise
        with self.lifecycle:
            if not self.lock.acquire(False):
                raise ValueError("Finish the current application first")
            job = None
            try:
                person = applicant()
                for key in ("first_name", "last_name", "email", "cv_path"):
                    if not person[key]:
                        raise ValueError("Complete applicant setting: " + key)
                if not Path(person["cv_path"]).is_file():
                    raise ValueError("CV upload preparation failed: file not found")
                job = create_attempt(job_id, owner=owner, operation=operation)
                self.cancel.clear()
                self.manual_done.clear()
                self.resume.clear()
                self.question_cache = {}
                self.session_answers = {}
                self.choices.clear()
                self.state = dict(
                    running=True, waiting=False, job_id=job_id, attempt_id=job["attempt_id"],
                    owner=job["owner"], message="Opening browser", url=job["url"], questions=[],
                )
                threading.Thread(target=supervise, args=(self, job), daemon=True).start()
            except Exception:
                try:
                    if job:
                        interrupt_attempt(job_id, job["attempt_id"], "Browser supervisor could not start")
                finally:
                    self._finished()
                raise

    def _finished(self):
        # start() holds lifecycle too. Publish idle only once the queue can acquire.
        with self.lifecycle:
            self.lock.release()
            self.state.update(running=False, waiting=False, questions=[])

    def _active(self, job_id, attempt_id):
        if (job_id != self.state["job_id"] or not self.state["running"]
                or (attempt_id is not None and attempt_id != self.state.get("attempt_id"))):
            raise ValueError("Это не текущая попытка отклика")

    def control(self, action, job_id, attempt_id=None):
        with self.lifecycle:
            self._active(job_id, attempt_id)
            if action == "resume" and self.state["waiting"]:
                self.resume.set()
            elif action == "cancel":
                self.cancel.set()
            else:
                raise ValueError("Отклик не ожидает продолжения")

    def shutdown(self):
        with self.lifecycle:
            self.cancel.set()
        if self.lock.acquire(timeout=12):
            self.lock.release()

    def update(self, status, message, page=None):
        url = page.url if page else self.state["url"]
        self.state.update(message=message, url=url)
        record(self.state["job_id"], status, message, url, attempt_id=self.state.get("attempt_id"))

    def confirm(self, page, job_id):
        self.update("submitted", "Application confirmed by employer", page)
        try:
            proof = core.DATA / "application_proofs"
            proof.mkdir(exist_ok=True)
            page.screenshot(path=str(proof / (job_id + ".png")), full_page=True)
        except Exception:
            self.state["message"] += " (screenshot unavailable)"

    def finish_manual(self, job_id, attempt_id=None):
        with self.lifecycle:
            if self.state.get("job_id") != job_id:
                raise ValueError("Это не текущий отклик")
            if not self.state.get("running"):
                if attempt_id is None:
                    with core.connect() as db:
                        current = attempts.current_for_job(db, job_id)
                    attempt_id = current["attempt_id"] if current else None
                if not attempt_id:
                    raise ValueError("Не найдена активная попытка")
                attempts.record(job_id, "submitted", "Отклик завершён пользователем: отправлено вручную",
                                attempt_id=attempt_id)
                self.state["message"] = "Отклик завершён пользователем: отправлено вручную"
                self.state["questions"] = []
                return
            self._active(job_id, attempt_id)
            if not self.state["waiting"]:
                raise ValueError("Дождись остановки бота для ручного завершения")
            self.manual_done.set()
            self.resume.set()

    def suggest_questions(self, pending):
        from .questions import profile_facts, suggest
        cfg = core.settings()
        owner = self.state.get("owner", 1)
        cfg.update(owner=owner, job_id=self.state.get("job_id"))
        return suggest(pending, profile_facts(cfg, applicant(), owner), cfg)

    def prepare_questions(self, missing, page, pending_choices=()):
        fields = page.evaluate(FIELDS)
        questions = list(pending_choices)
        choice_labels = {q["label"] for q in questions}
        for label in dict.fromkeys(missing):
            if label in choice_labels:
                continue
            field = next((f for f in fields if f["label"] == label), {})
            qid = hashlib.sha256(label.encode()).hexdigest()[:16]
            questions.append(
                dict(
                    id=qid,
                    label=label,
                    kind=field.get("type", "manual"),
                    options=field.get("options", []),
                    suggestion="",
                    evidence="",
                )
            )
        pending = [
            q
            for q in questions
            if q["kind"] not in ("manual", "file", "radio", "checkbox", "combobox")
        ]
        if pending:
            self.update(
                "answering",
                "AI проверяет неизвестные вопросы по подтверждённому профилю",
                page,
            )
            try:
                result = self.suggest_questions(pending)
                for q in pending:
                    self.question_cache[q["id"]] = result.get(q["id"], {})
            except Exception as exc:
                self.update(
                    "answering",
                    "AI не смог подготовить ответы ("
                    + type(exc).__name__
                    + "). Вопросы доступны для ручного ответа.",
                    page,
                )
                for q in pending:
                    self.question_cache[q["id"]] = {}
        for q in questions:
            q.update(self.question_cache.get(q["id"], {}))
        self.state["questions"] = questions

    def accept_answers(self, job_id, answers, remember=False, attempt_id=None):
        with self.lifecycle:
            if attempt_id is not None and attempt_id != self.state.get("attempt_id"):
                raise ValueError("Это не текущая попытка отклика")
            return self._accept_answers(job_id, answers, remember)

    def _accept_answers(self, job_id, answers, remember):
        if not self.state["waiting"] or job_id != self.state["job_id"]:
            raise ValueError("Эта анкета уже не ожидает ответов")
        confirmed = {}
        choices = set()
        groups = set()
        for q in self.state["questions"]:
            if q["id"] not in answers or q["kind"] in ("file", "manual", "combobox"):
                continue
            value = answers[q["id"]]
            if q["kind"] in ("checkbox", "radio"):
                if value is True:
                    if q.get("group"):
                        if q["group"] in groups:
                            raise ValueError("Выбери один вариант для каждого вопроса")
                        groups.add(q["group"])
                    choices.add(q["id"])
                continue
            if not isinstance(value, str) or not value.strip():
                continue
            if q["options"] and value not in q["options"]:
                raise ValueError("Выбери один из предложенных вариантов")
            confirmed[q["label"]] = value.strip()
        self.choices = choices
        self.session_answers.update(confirmed)
        if remember:
            with core.CONFIG_LOCK:
                # Persist only confirmed text answers, never a stale copy of the profile.
                save_applicant({"answers": {**applicant()["answers"], **confirmed}})
        self.resume.set()

    def pause(self, message, page):
        self.resume.clear()
        try:
            self.state["diagnostics"] = {} if core.linkedin.is_linkedin(page.url) else diagnostics(page)
        except Exception:
            self.state["diagnostics"] = {}
        self.update("needs_input", message, page)
        self.state["waiting"] = True
        while not self.cancel.is_set():
            # Pump Playwright events so URL changes/manual completion are visible on resume.
            page.wait_for_timeout(100)
            if page.is_closed():
                raise RuntimeError("Application browser was closed while waiting")
            if self.wait_for_input():
                break
        self.state["waiting"] = False
        self.state["questions"] = []
        if self.manual_done.is_set():
            raise ManualCompletion()
        if self.cancel.is_set():
            raise InterruptedError()

    def wait_for_input(self):
        return self.resume.wait(0.25)

    def current_applicant(self):
        return applicant()

    def run(self, job):
        """Drive one browser. Production calls this only in the isolated child."""
        driver = None
        clicked_submit = False
        manual_form_access = False
        try:
            from job_studio.browser.captcha_status import captcha_pending
            from job_studio.browser.session import BaseParserPW

            class ApplicationBrowser(BaseParserPW):
                def parser(self):
                    raise NotImplementedError("Browser is driven by ApplicationRunner")

            driver = ApplicationBrowser(
                headless=False, profile_name="job_studio_applications"
            )
            driver.stop_event = self.cancel
            driver.on_step = lambda message: self.update("starting", message)
            if self.browser_setup is None:
                driver._setup_driver()
            else:
                self.browser_setup(driver)
            page = driver.page
            navigation_ok = True

            from playwright.sync_api import Error as BrowserError, TimeoutError as PlaywrightTimeout

            def check_navigation(response):
                nonlocal navigation_ok
                if response.request.is_navigation_request():
                    try:
                        frame = response.frame
                    except BrowserError:
                        # Chromium can report the first popup response before creating its frame.
                        return
                    if frame == page.main_frame:
                        navigation_ok = response.status < 400

            page.context.on("response", check_navigation)
            page.set_default_timeout(5000)
            page.goto(job["url"], wait_until="domcontentloaded", timeout=45000)
            for step in range(30):
                if self.manual_done.is_set():
                    raise ManualCompletion()
                if self.cancel.is_set():
                    raise InterruptedError()
                if core.linkedin.is_linkedin(page.url):
                    manual_form_access = True
                    self.pause(
                        "Открой отклик в LinkedIn. После Easy Apply нажми «Закончить отклик — отправил сам». "
                        "Если открылся сайт работодателя, нажми «Продолжить» для заполнения формы.", page)
                    pages = [tab for tab in page.context.pages if not tab.is_closed()]
                    if pages and pages[-1] != page:
                        page = pages[-1]
                        navigation_ok = True
                    if not core.linkedin.is_linkedin(page.url):
                        manual_form_access = False
                    continue
                if manual_form_access and navigation_ok and is_success(page):
                    self.confirm(page, job["id"])
                    return
                try:
                    core.validate_url(page.url)
                except ValueError:
                    self.pause(
                        "Unsupported destination. Complete this application manually; no data filled here.",
                        page,
                    )
                    continue
                if captcha_pending(page) and not driver._handle_captcha(max_rounds=2):
                    self.pause(
                        "Complete CAPTCHA in the browser, then press Continue.", page
                    )
                    continue
                if page.locator("input[type=password]:visible").count():
                    self.pause("Sign in in the browser, then press Continue.", page)
                    continue
                bot = bot_for(page.url)
                try:
                    bot.prepare(page, lambda message: self.update("opening", message, page))
                except (OpeningBlocked, PlaywrightTimeout) as exc:
                    self.pause(str(exc) if isinstance(exc, OpeningBlocked) else
                               f"{bot.name}: окно cookies не закрылось. Проверь страницу.", page)
                    continue
                fields = page.locator(
                    "input[type=email]:visible,input[type=file],textarea:visible,[contenteditable=true]:visible"
                )
                # Listing -> application form, including external ATS links and popup windows.
                if not bot.ready(page):
                    # SPAs can render the application controls after DOMContentLoaded.
                    try:
                        page.wait_for_load_state("networkidle", timeout=6000)
                    except Exception:
                        pass
                    if not bot.ready(page):
                        try:
                            opened = bot.open(page, lambda message: self.update("opening", message, page))
                        except (OpeningBlocked, PlaywrightTimeout) as exc:
                            self.pause(str(exc) if isinstance(exc, OpeningBlocked) else
                                       f"{bot.name}: превышено время открытия. Проверь форму и вкладки.", page)
                            opened = True
                        if not opened:
                            self.pause(
                                "Не найдена форма отклика. Диагностика элементов доступна через MCP.",
                                page,
                            )
                            continue
                        pages = [p for p in page.context.pages if not p.is_closed()]
                        if pages and pages[-1] != page:
                            page = pages[-1]
                            page.set_default_timeout(5000)
                            page.wait_for_load_state("domcontentloaded", timeout=30000)
                        continue
                self.update(
                    "filling", "Filling confirmed profile data and attaching CV", page
                )
                person = self.current_applicant()
                person["answers"] = {**person["answers"], **self.session_answers}
                bot.prepare_form(
                    page, person, lambda message: self.update("filling", message, page)
                )
                scope = active_form(page)
                prepare_embedded_form(
                    page,
                    scope,
                    person,
                    job["draft"],
                    lambda message: self.update("filling", message, page),
                )
                scope = active_form(page)
                pending_choices = []
                choices, self.choices = self.choices, set()
                missing = fill_form(
                    page,
                    person,
                    job["draft"],
                    choices=choices, pending=pending_choices, portal=bot,
                    on_progress=lambda message: self.update("filling", message, page),
                )
                if missing:
                    self.prepare_questions(missing, page, pending_choices)
                    manual_form_access = True
                    self.pause(
                        "Нужно заполнить или подтвердить в браузере: "
                        + "; ".join(dict.fromkeys(missing))
                        + ". Затем нажми «Продолжить» в CareerOS.",
                        page,
                    )
                    continue
                next_buttons = scope.get_by_role("button", name=NEXT)
                next_visible = [
                    next_buttons.nth(i)
                    for i in range(next_buttons.count())
                    if next_buttons.nth(i).is_visible()
                ]
                if len(next_visible) == 1:
                    verify_cv_before_click(page)
                    if captcha_pending(page):
                        self.pause("Complete CAPTCHA in the browser, then press Continue.", page)
                        continue
                    next_visible[0].click()
                    page.wait_for_timeout(1000)
                    continue
                if (urlsplit(page.url).hostname or "").endswith("upwork.com"):
                    manual_form_access = True
                    self.pause(
                        "Форма Upwork подготовлена. Проверь ставку, условия и расход Connects, затем отправь вручную и нажми «Закончить отклик — отправил сам».",
                        page,
                    )
                    continue
                submit = scope.get_by_role("button", name=FINAL)
                visible = [
                    submit.nth(i)
                    for i in range(submit.count())
                    if submit.nth(i).is_visible() and submit.nth(i).is_enabled()
                ]
                if len(visible) != 1 or not fields.count():
                    manual_form_access = True
                    self.pause(
                        "Cannot identify one enabled submit button. Check the form and continue.",
                        page,
                    )
                    continue
                if is_success(page):
                    self.pause(
                        "This page already looks like a confirmation; verify the application manually.",
                        page,
                    )
                    continue
                verify_cv_before_click(page)
                if captcha_pending(page):
                    self.pause("Complete CAPTCHA in the browser, then press Continue.", page)
                    continue
                # Persist uncertainty BEFORE click: a crash cannot lead to duplicate automatic submissions.
                clicked_submit = True
                self.update(
                    "submitting", "Submitting application; awaiting confirmation", page
                )
                visible[0].click()
                self.update("awaiting_confirmation", "Apply clicked. Waiting for site confirmation.", page)
                deadline = time.monotonic() + CONFIRMATION_SECONDS
                while True:
                    if navigation_ok and is_success(page):
                        self.confirm(page, job["id"])
                        return
                    if self.cancel.is_set() or time.monotonic() >= deadline:
                        self.update("uncertain", "No site confirmation after Apply. Verify receipt before retrying.", page)
                        return
                    page.wait_for_timeout(500)
            self.update(
                "uncertain" if manual_form_access else "failed",
                "Step limit reached; check the browser manually",
                page,
            )
        except ManualCompletion:
            self.update(
                "submitted", "Отклик завершён пользователем: отправлено вручную"
            )
        except InterruptedError:
            self.update(
                "uncertain" if clicked_submit or manual_form_access else "cancelled",
                "Stopped; verify any manually submitted application",
            )
        except Exception as exc:
            uncertain = clicked_submit or manual_form_access
            stage = "Submission unconfirmed" if uncertain else "Before submission"
            reason = str(exc) if isinstance(exc, CVUploadError) else type(exc).__name__
            self.update(
                "uncertain" if uncertain else "failed",
                stage + ": " + reason,
            )
            try:
                self.state["diagnostics"] = diagnostics(page)
            except Exception:
                pass
        finally:
            try:
                if driver:
                    driver.close_driver()
            finally:
                self._finished()
