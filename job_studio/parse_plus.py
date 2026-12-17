"""Single-link workflow, independent of the daily source collection."""

import threading
from urllib.parse import urlsplit

from . import core


class ParsePlus:
    def __init__(self, applications):
        self.applications = applications
        self.lock = threading.Lock()
        self._guard = threading.Lock()
        self._state = dict(
            running=False,
            message="Вставь ссылку на конкретную вакансию",
            job_id=None,
            events=[],
        )

    @property
    def state(self):
        with self._guard:
            return {**self._state, "events": list(self._state["events"])}

    def log(self, message):
        with self._guard:
            self._state.update(message=message, events=(self._state["events"] + [message])[-50:])

    def start(self, url, title="", apply=False):
        core.validate_url(url)
        if not self.lock.acquire(False):
            raise ValueError("Parse plus уже работает")
        with self._guard:
            self._state = dict(running=True, message="Открываю вакансию", job_id=None, events=[])
        try:
            threading.Thread(target=self.run, args=(url, title, apply), daemon=True).start()
        except BaseException:
            with self._guard:
                self._state.update(running=False, message="Не удалось запустить Parse plus")
            self.lock.release()
            raise

    def run(self, url, title, apply):
        try:
            with core.telemetry.operation("read_detail", url):
                with core.connect() as db:
                    row = core.job_at_url(db, url)
                if row:
                    job = dict(row)
                    self.log("Вакансия уже есть — использую сохранённую карточку")
                else:
                    self.log("Читаю вакансию: " + urlsplit(url).netloc)
                    parsed = core.detail(
                        url,
                        title.strip() or "Вакансия · " + urlsplit(url).netloc,
                        "Parse plus",
                        on_progress=self.log,
                    )
                    core.put(parsed)
                    with core.connect() as db:
                        row = core.job_at_url(db, parsed["url"])
                    if not row:
                        raise ValueError("Не удалось сохранить вакансию")
                    job = dict(row)
            with self._guard:
                self._state["job_id"] = job["id"]
            if job["status"] == "applied":
                self.log("Этот отклик уже отмечен отправленным. Повторно не отправляю.")
                return
            with core.connect() as db:
                current = db.execute(f"SELECT * FROM jobs WHERE id=? AND {core.OPEN_DEADLINE}", (job["id"],)).fetchone()
                if not current:
                    self.log("Срок подачи истёк. Подготовка отклика завершена.")
                    return
                job = dict(current)
            if job["status"] in ("applied", "archived"):
                self.log("Вакансия в архиве.")
                return
            if not (job["draft"] or "").strip():
                with core.connect() as db:
                    if not core.vacancy_store.draft_candidate(db, job["id"]):
                        self.log("Уже обработано или генерация временно отложена.")
                        return
                self.log("Готовлю письмо через выбранного AI-провайдера")
                try:
                    draft = core.generate(job, core.settings())
                except Exception as exc:
                    with core.connect() as db:
                        core.vacancy_store.save_draft_error(db, job["id"], type(exc).__name__)
                    raise
                with core.connect() as db:
                    if not core.vacancy_store.save_generated_draft(db, job["id"], draft, job["revision"]):
                        self.log("Карточка изменилась или срок подачи истёк.")
                        return
            else:
                self.log("Сохранённое письмо оставлено без изменений")
            if apply:
                self.log("Запускаю заполнение формы")
                self.applications.start(job["id"])
                self.log("Вакансия готова. Ход заполнения — в блоке «Отклик».")
            else:
                self.log(
                    "Вакансия и письмо готовы. Открой карточку для просмотра или отклика."
                )
        except Exception as exc:
            self.log(
                "Не удалось завершить: "
                + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
                + ". Сохранённая карточка доступна ниже, если сбор завершился."
            )
        finally:
            with self._guard:
                self._state["running"] = False
            self.lock.release()
