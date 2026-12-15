"""Single-owner browser worker. No automatic retry after an uncertain submission."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import attempts, core
from .attempts import EVENTS_COMMITTED, create_attempt, interrupt_attempt, record, recover_interrupted_submissions
from .site_bots import CVUploadError, attach_cv, bot_for, diagnostics

EVENT_WINDOW = 150
CONFIRMATION_SECONDS = 10

APPLICANT = {
    "first_name": "",
    "last_name": "",
    "email": "",
    "phone": "",
    "city": "",
    "country": "Poland",
    "github": "",
    "linkedin": "",
    "notice": "1 month",
    "cv_path": "",
    "salary_expectation": "",
    "hybrid_availability": "",
    "answers": {},
}
FINAL = re.compile(
    r"^(apply|apply now|submit|submit application|send application|send|aplikuj|wyślij|wyślij aplikację|wyślij zgłoszenie)$",
    re.I,
)
NEXT = re.compile(r"^(next|continue|dalej|kontynuuj)$", re.I)
OPEN = re.compile(
    r"^(apply|apply now|apply for this job|apply for this position|submit a proposal|apply to job|aplikuj|aplikuj teraz)$",
    re.I,
)
SUCCESS = re.compile(
    r"^(application received|application submitted|thank you for applying[!.]?|your application has been sent to .+|your application has been received.*|your application has been submitted.*|dziękujemy za aplikację[!.]?|dziękujemy za przesłanie aplikacji[!.]?)$",
    re.I,
)


def applicant():
    path = core.DATA / "applicant.json"
    return {
        **APPLICANT,
        **(json.loads(path.read_text("utf-8")) if path.exists() else {}),
    }


def save_applicant(data):
    clean = {k: data[k] for k in APPLICANT if k in data}
    if not isinstance(clean.get("answers", {}), dict):
        raise ValueError("Answers must map exact field labels to confirmed answers")
    core.DATA.mkdir(exist_ok=True)
    path = core.DATA / "applicant.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps({**applicant(), **clean}, ensure_ascii=False, indent=2), "utf-8"
    )
    temp.replace(path)


def normal(text):
    return (
        re.sub(r"\s+", " ", str(text).lower().replace("*", "").replace("_", " "))
        .strip()
        .rstrip(":")
    )


def answer_for(field, person, draft):
    label = normal(field["label"])
    if field.get("type") in ("checkbox", "radio"):
        # A saved label, even an exact match, never authorizes a choice.
        return None
    custom = {normal(k): v for k, v in person.get("answers", {}).items()}
    if label in custom:
        return custom[label]
    mapping = {
        "first_name": ("first name", "firstname", "given name", "imię", "name"),
        "last_name": ("last name", "lastname", "surname", "family name", "nazwisko"),
        "email": ("email", "e-mail", "email address", "adres e-mail"),
        "phone": (
            "phone",
            "phone number",
            "phone numbers",
            "telephone",
            "telefon",
            "numer telefonu",
            "telefon kontaktowy",
            "contact phone",
        ),
        "city": ("city", "location", "miasto", "miejsce zamieszkania"),
        "country": ("country", "country of residence", "kraj"),
        "github": ("github", "github url", "github profile"),
        "linkedin": (
            "linkedin",
            "linkedin url",
            "linkedin profile",
            "link to linkedin account",
        ),
        "notice": (
            "notice period",
            "okres wypowiedzenia",
            "availability",
            "dostępność",
        ),
    }
    if label in (
        "full name",
        "first and last name",
        "enter your first and last name",
        "name and surname",
        "imię i nazwisko",
        "your name",
    ):
        return (person["first_name"] + " " + person["last_name"]).strip()
    if label == "introduce yourself (linkedin/github links)":
        links = [person[key] for key in ("github", "linkedin") if person.get(key) and person[key] not in draft]
        return "\n".join([draft, *links]).strip()
    if label in ("i want to attach my cv", "attach my cv"):
        return True
    if label in (
        "cover letter",
        "message",
        "yourmessage",
        "your message",
        "enter your message",
        "your message to the employer",
        "message to the employer",
        "list motywacyjny",
        "wiadomość",
    ):
        return draft
    if "okres wypowiedzenia" in label or "notice period" in label:
        if person.get("notice") in (
            "1 month",
            "1 miesiąc",
            "1 miesiac",
        ) and "Month" in field.get("options", []):
            return "Month"
        return person.get("notice")
    if "oczekiwania finansowe" in label or "salary expectation" in label:
        return (
            re.search(r"\d+", person.get("salary_expectation", "")).group()
            if field.get("type") == "number"
            and re.search(r"\d+", person.get("salary_expectation", ""))
            else person.get("salary_expectation")
        )
    if "modelu hybrydowym" in label or "hybrid work" in label:
        return person.get("hybrid_availability")
    for key, labels in mapping.items():
        if label in labels:
            return person.get(key)
    return None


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


FIELDS = """() => [...(document.querySelector('[data-job-studio-scope]')||document).querySelectorAll('input,textarea,select,[contenteditable="true"],[role="combobox"],button[data-job-studio-select]')]
.filter(e => (e.type==='file' || e.getClientRects().length) && !e.disabled && (!['hidden','submit','button','reset'].includes(e.type)||e.hasAttribute('data-job-studio-select')))
.map((e,i)=>{
 e.setAttribute('data-job-studio-field',String(i));
 let label=e.getAttribute('data-job-studio-label')||[...(e.labels||[])].map(l=>l.innerText).join(' ');
 if(!label && e.hasAttribute('data-job-studio-select')) label=e.parentElement.querySelector('label')?.innerText||'';
 if(!label && e.getAttribute('aria-labelledby')) label=e.getAttribute('aria-labelledby').split(' ').map(id=>document.getElementById(id)?.innerText||'').join(' ');
 label=label||e.getAttribute('aria-label')||e.getAttribute('placeholder')||'';
 if(!label && e.isContentEditable) label=e.closest('.form-group,.field,.input')?.querySelector('label')?.innerText||'Cover letter';
 if(!label) label=e.name||e.id||'';
 let choiceId="", group="", groupId="";
 if (e.type==="radio" || e.type==="checkbox") {
   // A replacement node (including an identically labelled question on a later
   // page) must be confirmed again. Reordering the same nodes keeps their IDs.
   const ids=window.__studioChoiceIds ??= new WeakMap();
   const token=node=>{
     if (!ids.has(node)) ids.set(node, crypto.randomUUID());
     return ids.get(node);
   };
   const box=e.closest('fieldset,[role="radiogroup"],[role="group"]');
   group=box?.querySelector("legend")?.innerText || box?.getAttribute("aria-label") || e.name || e.id || "";
   groupId=e.type==="radio" && e.name ? JSON.stringify([token(e.form||document),e.name]) : "";
   choiceId=JSON.stringify([token(e),groupId,group,e.name,e.id,e.value,label,location.href]);
 }
 return {index:i,choiceId,group,groupId,label:label.trim(),type:e.hasAttribute('data-job-studio-select')?'portal-select':e.type||e.getAttribute('role')||e.tagName.toLowerCase(),
 required:e.required||e.getAttribute('aria-required')==='true'||label.includes('*'),value:e.tagName==='SELECT'&&!e.selectedOptions[0]?.textContent.trim()?'':e.hasAttribute('data-job-studio-select')?(['Select','Wybierz'].includes(e.innerText.trim())?'':e.innerText.trim()):('value' in e ? e.value : e.innerText)||'',checked:!!e.checked,
 groupChecked:e.type==='radio' && !!e.name && [...document.querySelectorAll('input[type=radio]')].some(r=>r.form===e.form && r.name===e.name && r.checked),
 options:e.hasAttribute('data-job-studio-options')?JSON.parse(e.getAttribute('data-job-studio-options')):e.tagName==='SELECT'?[...e.options].filter(o=>o.value).map(o=>o.textContent.trim()):[],
 invalid:e.getAttribute('aria-invalid')==='true',fileCount:e.files?.length||0};
})"""


def active_form(page):
    """Prefer the visible application dialog over background job/search controls."""
    found = page.evaluate("""() => {
        document.querySelectorAll('[data-job-studio-scope]').forEach(e=>e.removeAttribute('data-job-studio-scope'));
        const visible=e=>e.getClientRects().length && getComputedStyle(e).visibility!=='hidden';
        const dialogs=[...document.querySelectorAll('[role="dialog"],[aria-modal="true"],dialog[open]')].filter(visible);
        let root=dialogs.reverse().find(e=>e.querySelector('input,textarea'));
        if(!root) root=[...document.querySelectorAll('form')].filter(visible).find(e=>e.querySelector('input[type="file"]') || (e.querySelector('input[type="email"]') && [...e.querySelectorAll('input')].some(i=>/name|imię|nazwisko/i.test(i.name+' '+i.id+' '+i.placeholder))));
        if(!root && location.hostname==='justjoin.it') {
            const email=[...document.querySelectorAll('input[type="email"]')].find(visible);
            for(let p=email?.parentElement;p && p!==document.body;p=p.parentElement){
                if(p.innerText.includes('You apply for') && p.querySelector('button')){root=p;break;}
            }
        }
        if(root){root.setAttribute('data-job-studio-scope','true');return true;}
        return false;
    }""")
    return page.locator("[data-job-studio-scope]") if found else page


def prepare_embedded_form(page, scope, person, draft, progress):
    """Reveal optional letter and attach the CV in Just Join IT's native dialog."""
    if urlsplit(page.url).hostname != "justjoin.it":
        return
    if (
        draft
        and not scope.locator("textarea:visible,[contenteditable=true]:visible").count()
    ):
        toggle = scope.get_by_text("Attach a message for the employer", exact=True)
        if toggle.count() == 1 and toggle.is_visible():
            progress("Открываю поле сообщения работодателю")
            switch_input = (
                toggle.locator("..").locator("..").locator("input[type=checkbox]")
            )
            try:
                if switch_input.count() == 1:
                    switch_input.check(timeout=2500)
                else:
                    toggle.click(timeout=2500)
            except Exception:
                bot_for(page.url).prepare(page, progress)
                if switch_input.count() == 1:
                    switch_input.check(timeout=2500)
                else:
                    toggle.click(timeout=2500)
            try:
                scope.locator(
                    "textarea:visible,[contenteditable=true]:visible"
                ).first.wait_for(state="visible", timeout=2500)
            except Exception:
                # Some portal layouts render the text separately from the actual switch.
                bot_for(page.url).prepare(page, progress)
                switch = scope.get_by_role("switch")
                if switch.count() == 1 and not switch.is_checked():
                    switch.check()
                else:
                    nearby = toggle.locator("..").locator("input[type=checkbox]")
                    if nearby.count() == 1:
                        nearby.check()
                if not scope.locator(
                    "textarea:visible,[contenteditable=true]:visible"
                ).count():
                    progress(
                        "Поле письма не открылось; продолжаю с CV, если письмо необязательно"
                    )
            scope = active_form(page)
    # The native modal calls its CV field "Add document", without a Resume label.
    upload = scope.get_by_text("Add document", exact=True)
    if upload.count() == 1 and upload.is_visible():
        if scope.get_by_text(Path(person["cv_path"]).name, exact=False).count():
            return
        progress("Загружаю CV в окно Just Join IT")
        files = scope.locator("input[type=file]")
        if files.count() == 1:
            if not files.input_value():
                attach_cv(page, files, person["cv_path"])
        else:
            try:
                with page.expect_file_chooser(timeout=5000) as chooser:
                    upload.click()
            except Exception as exc:
                raise CVUploadError("CV upload dialog failed: " + type(exc).__name__) from exc
            attach_cv(page, chooser.value.element, person["cv_path"])
        progress("CV передано форме Just Join IT")


def is_success(page):
    # Job descriptions containing a polite closing are not a confirmation.
    if re.search(r"/(thankyou|thank-you|careers-thanks)(/|$)", urlsplit(page.url).path, re.I):
        return True
    return any(
        SUCCESS.fullmatch(line.strip())
        for line in page.locator("body").inner_text().splitlines()
    )


def choice_id(field):
    return hashlib.sha256(field["choiceId"].encode()).hexdigest()[:32]


def fill_form(page, person, draft, on_progress=None, *, choices=(), pending=None):
    progress = on_progress or (lambda message: None)
    missing = []
    marked = page.locator("[data-job-studio-scope]")
    scope = marked if marked.count() else page
    fields = page.evaluate(FIELDS)
    selected_groups = set()
    required_groups = {f["groupId"] for f in fields if f.get("groupId") and f["required"]}
    # Apply confirmed options before evaluating other required members of the group.
    fields.sort(key=lambda f: not (f.get("choiceId") and choice_id(f) in choices))
    for field in fields:
        element = scope.locator(f'[data-job-studio-field="{field["index"]}"]')
        kind = field["type"]
        if kind == "file":
            if field["fileCount"]:
                continue
            # Additional attachments/portfolios are not silently replaced by a CV.
            label = normal(field["label"])
            if any(w in label for w in ("cv", "resume", "życiorys")):
                progress("Прикрепляю CV: " + field["label"])
                attach_cv(page, element, person["cv_path"])
                progress("CV прикреплено")
            elif field["required"]:
                missing.append(field["label"] or "Additional attachment")
            continue
        if kind in ("checkbox", "radio"):
            group = field.get("groupId")
            if field["checked"] or field.get("groupChecked") or group in selected_groups:
                continue
            qid = choice_id(field) if field.get("choiceId") else None
            if qid in choices:
                try:
                    # Use an element handle so a re-render cannot redirect the click.
                    handle = element.element_handle(timeout=2500)
                    if handle and handle.evaluate(
                        "(el, id) => window.__studioChoiceIds.get(el) === JSON.parse(id)[0]", field["choiceId"]
                    ):
                        handle.check(timeout=2500)
                        if handle.is_checked():
                            if group:
                                selected_groups.add(group)
                            continue
                except Exception:
                    progress("Нужно подтвердить согласие в браузере: " + field["label"])
            elif not (field["required"] or group in required_groups or (
                urlsplit(page.url).hostname == "justjoin.it"
                and "creating an account" in normal(field["label"])
            )):
                continue
            label = field["label"] or "Проверьте поле в браузере"
            missing.append(label)
            if pending is not None and qid:
                pending.append(dict(id=qid, label=label, kind=kind, group=group,
                                    context=field.get("group", ""), options=[]))
            continue
        confirmed = {normal(k): v for k, v in person.get("answers", {}).items()}
        if field["value"].strip() and (
            normal(field["label"]) not in confirmed
            or str(confirmed[normal(field["label"])]) == field["value"].strip()
        ):
            continue
        answer = answer_for(field, person, draft)
        if normal(field["label"]) == "name" and not any(
            normal(f["label"]) in ("surname", "last name", "lastname", "nazwisko")
            for f in fields
        ):
            answer = (person["first_name"] + " " + person["last_name"]).strip()
        if answer is not None and str(answer).strip():
            try:
                progress("Заполняю: " + field["label"])
                if kind in ("select-one", "select-multiple"):
                    element.select_option(label=str(answer))
                elif kind == "portal-select":
                    element.click()
                    page.get_by_role("option", name=str(answer), exact=True).click()
                elif kind == "combobox":
                    missing.append(field["label"])
                else:
                    element.fill(str(answer))
                progress("Поле обработано: " + field["label"])
            except Exception as exc:
                progress(
                    "Не удалось заполнить: "
                    + field["label"]
                    + " ("
                    + type(exc).__name__
                    + ")"
                )
                missing.append(field["label"])
        elif field["required"]:
            missing.append(field["label"] or "Required unlabelled field")
    # Includes custom validation; does not submit or dispatch synthetic clicks.
    invalid = scope.locator(
        "input:invalid,select:invalid,textarea:invalid"
    )
    if any(invalid.nth(i).is_visible() for i in range(invalid.count())) and not missing:
        missing.append("Check required fields and formatting in the browser")
    return missing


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

    def start(self, job_id, owner=1):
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
                job = create_attempt(job_id, owner=owner)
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
                        self.state["running"] = False
                finally:
                    self.lock.release()
                raise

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

    @staticmethod
    def suggest_questions(pending):
        from .questions import profile_facts, suggest
        cfg = core.settings()
        return suggest(pending, profile_facts(cfg, applicant()), cfg)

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
            if q["id"] not in self.question_cache and q["kind"] not in ("manual", "file", "radio", "checkbox", "combobox")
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
            person = applicant()
            # Consent is per form and never carried into future applications.
            person["answers"].update(
                {k: v for k, v in confirmed.items() if not isinstance(v, bool)}
            )
            save_applicant(person)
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
            if self.resume.wait(0.25):
                break
        self.state["waiting"] = False
        self.state["questions"] = []
        if self.manual_done.is_set():
            raise ManualCompletion()
        if self.cancel.is_set():
            raise InterruptedError()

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

            from playwright.sync_api import Error as BrowserError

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
                bot.prepare(page, lambda message: self.update("opening", message, page))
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
                        if not bot.open(
                            page, lambda message: self.update("opening", message, page)
                        ):
                            self.pause(
                                "Не найдена форма отклика. Диагностика элементов доступна через MCP.",
                                page,
                            )
                            continue
                        pages = page.context.pages
                        if pages[-1] != page:
                            page = pages[-1]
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
                    choices=choices, pending=pending_choices,
                    on_progress=lambda message: self.update("filling", message, page),
                )
                if missing:
                    self.prepare_questions(missing, page, pending_choices)
                    manual_form_access = True
                    self.pause(
                        "Нужно заполнить или подтвердить в браузере: "
                        + "; ".join(dict.fromkeys(missing))
                        + ". Затем нажми «Продолжить» в Job Studio.",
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
                self.state.update(running=False, waiting=False)
                self.lock.release()
