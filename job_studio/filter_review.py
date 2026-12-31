"""Persistent blind review cohorts and their local candidate preferences."""

import json
import threading
from weakref import WeakValueDictionary

from . import core, prescore, workplace
from .applicant_profile import applicant, save_applicant
from .list_pages import matches as matching_jobs, page as list_page
from .read_api import table_exists

START_LOCK = threading.RLock()
_SCORING = WeakValueDictionary()
SHARED_FIELDS = ("letter_style", "letter_custom", "profile", "prescore_roles", "prescore_annual_pln")


class MissingProfile(ValueError):
    def __init__(self):
        super().__init__("Профиль не найден.")


CHOICES = ("want", "skip", "unsure")
DEFAULT = dict(letter_style="concise", letter_custom="", size=30, days=14, office=True, hybrid=True, remote=True, unknown=True,
               office_cities="", hybrid_cities="", keywords="", prescore_roles="",
               profile="", prescore_annual_pln="", cv_path="")


def _schema(db):
    if table_exists(db, "review_profiles"):
        return
    db.execute("BEGIN IMMEDIATE")
    if not table_exists(db, "review_profiles"):
        db.execute("""CREATE TABLE review_profiles (
            id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, config TEXT NOT NULL)""")
        db.execute("INSERT INTO review_profiles VALUES(1, 'Основной', '{}')")
        db.execute("""CREATE TABLE review_cards (
            position INTEGER PRIMARY KEY, owner INTEGER NOT NULL, batch INTEGER NOT NULL,
            job_id TEXT NOT NULL, job TEXT NOT NULL, score REAL NOT NULL, deferred INTEGER NOT NULL,
            reason TEXT NOT NULL, choice TEXT CHECK(choice IN ('want','skip','unsure')),
            UNIQUE(owner,job_id))""")
        if table_exists(db, "filter_review"):
            db.execute("""INSERT INTO review_cards
                SELECT position,1,1,job_id,job,score,deferred,reason,choice FROM filter_review""")
    db.commit()


def _profile(db, owner):
    row = db.execute("SELECT name,config FROM review_profiles WHERE id=?", (owner,)).fetchone()
    if not row:
        raise MissingProfile()
    config = {**DEFAULT, **json.loads(row["config"]), "name": row["name"]}
    if owner == 1:
        # Legacy profile copies may fill missing settings, but cannot override
        # explicit edits (including clearing a field) or the PDF actually uploaded.
        studio = core.read_settings()
        config.update({k: studio[k] for k in SHARED_FIELDS if k in studio})
        config["cv_path"] = applicant()["cv_path"]
    return config


def save_profile(owner, value, *, create=False):
    if not isinstance(value, dict):
        raise ValueError("Проверьте настройки профиля.")
    name = value.get("name", "")
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        raise ValueError("Введите имя профиля (до 80 символов).")
    clean = {}
    for key, default in DEFAULT.items():
        field = value.get(key, default)
        if type(field) is not type(default):
            raise ValueError("Проверьте значение поля " + key)
        clean[key] = field.strip() if isinstance(field, str) else field
    core.validate_style(clean)
    if not 1 <= clean["size"] <= 100 or not 1 <= clean["days"] <= 90:
        raise ValueError("Размер подборки: 1–100. Свежесть: 1–90 дней.")
    floor = clean["prescore_annual_pln"]
    if floor and not (floor.isascii() and floor.isdigit() and len(floor) <= 9 and int(floor) > 0):
        raise ValueError("Укажите положительный годовой минимум в PLN.")
    if not any(clean[k] for k in ("office", "hybrid", "remote", "unknown")):
        raise ValueError("Выберите хотя бы один формат работы.")
    with START_LOCK, core.connect() as db:
        _schema(db)
        db.execute("BEGIN IMMEDIATE")
        name = name.strip()
        if db.execute("SELECT 1 FROM review_profiles WHERE name=? AND id!=?",
                      (name, 0 if create else owner)).fetchone():
            raise ValueError("Профиль с таким именем уже есть.")
        if owner == 1 and not create:
            _profile(db, owner)  # Check existence before touching shared files.
            with core.CONFIG_LOCK:
                shared = {k: clean.pop(k) for k in SHARED_FIELDS if k in value}
                if shared:
                    core.save_settings(shared)
                if "cv_path" in value:
                    save_applicant({"cv_path": clean["cv_path"]})
            for key in (*SHARED_FIELDS, "cv_path"):
                clean.pop(key, None)
        config = json.dumps(clean, ensure_ascii=False)
        if create:
            owner = db.execute("INSERT INTO review_profiles(name,config) VALUES(?,?)", (name, config)).lastrowid
        elif not db.execute("UPDATE review_profiles SET name=?,config=? WHERE id=?", (name, config, owner)).rowcount:
            raise MissingProfile()
    return state(owner)


def _display(job, live):
    place = workplace.extract(job["url"], job["title"], job["description"], job["location"])
    # Keep the scored description frozen, while enriching old cards with known location metadata.
    legacy = "work_mode" not in job
    job.update(description=place["description"],
               location=(live["location"] if legacy and live else "") or place["location"],
               work_mode=job.get("work_mode") or (live["work_mode"] if legacy and live else "") or place["work_mode"])
    job["location"] = workplace.city_label(job["location"])
    return job


def state(owner=1, batch=None):
    with core.connect() as db:
        _schema(db)
        config = _profile(db, owner)
        profiles = [dict(r) for r in db.execute("SELECT id,name FROM review_profiles ORDER BY id")]
        batches = [r[0] for r in db.execute("SELECT DISTINCT batch FROM review_cards WHERE owner=? ORDER BY batch DESC", (owner,))]
        if batch is None:
            batch = batches[0] if batches else 0
        elif batch not in batches:
            raise ValueError("Подборка не найдена.")
        rows = db.execute("""SELECT r.*,j.location,j.work_mode FROM review_cards r LEFT JOIN jobs j
            ON j.id=r.job_id WHERE owner=? AND batch=? ORDER BY position""", (owner, batch)).fetchall()
    current = None
    answered = []
    for row in rows:
        if row["choice"] is None and current is not None:
            continue
        job = _display(json.loads(row["job"]), row)
        if row["choice"] is None:
            current = job
            continue
        answered.append({**{k: job.get(k) for k in ("id","title","company","url","location","work_mode")},
                         "choice": row["choice"], "score": row["score"],
                         "deferred": bool(row["deferred"]), "reason": row["reason"]})
    return {"owner": owner, "config": config, "profiles": profiles, "batch": batch, "batches": batches,
            "total": len(rows), "current": current, "answered": answered,
            "potential_savings": sum(r["deferred"] for r in answered),
            "missed": sum(r["choice"] == "want" and r["deferred"] for r in answered)}


def profile(owner=1):
    with core.connect() as db:
        _schema(db)
        return _profile(db, owner)


def search(owner=1, offset=0, limit=20, cursor=''):
    if not isinstance(offset, int) or offset < 0 or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("Use offset >= 0 and limit 1..100")
    with core.connect() as db:
        _schema(db)
        db.execute("BEGIN")
        cfg = _profile(db, owner)
        result = list_page(db, cfg, owner, "matches", "", "", "", offset, limit, cursor)
        result.pop("matched_total")
        result.pop("page_cursor")
    criteria = {key: cfg[key] for key in ("days","keywords","office","office_cities","hybrid","hybrid_cities","remote","unknown")}
    return {"criteria": criteria, "owner": owner, **result}


def start(owner=1, next_after=None):
    if type(owner) is not int or owner < 1:
        raise ValueError("Проверьте номер профиля.")
    with START_LOCK:
        # Concurrent callers for one profile share the completed batch.
        owner_lock = _SCORING.setdefault(owner, threading.Lock())
    with owner_lock:
        return _build_batch(owner, next_after)


def _build_batch(owner, next_after):
    with START_LOCK:
        existing = state(owner)
        if existing["total"] and (next_after != existing["batch"] or existing["current"]):
            return existing
        cfg = existing["config"]
        with core.connect() as db:
            candidates = matching_jobs(db, cfg, owner=owner, limit=cfg["size"])
            for job in candidates:
                job["description"] = db.execute("SELECT description FROM jobs WHERE id=?", (job["id"],)).fetchone()[0]
        if not candidates:
            raise ValueError("Нет новых вакансий по этим настройкам. Измените условия или соберите вакансии в настройках источников.")
    inputs, notes = prescore.scoring_inputs(cfg, enable_gate=True, owner=owner, cv_path=cfg["cv_path"])
    if notes:
        raise ValueError("Для сравнения проверьте целевые должности, опыт и доступность CV в настройках профиля.")
    items = []
    batch = existing["batch"] + 1
    results = prescore.score_batch(candidates, inputs)
    for job, result in zip(candidates, results, strict=True):
        reason = prescore.scored_deferral(job, result, inputs)
        evidence = reason or result["signals"]["requirements"]["evidence"]
        items.append((owner,batch,job["id"],json.dumps(job, ensure_ascii=False), result["score"],bool(reason),evidence))
    with START_LOCK:
        latest = state(owner)
        if latest["config"] != cfg or latest["batch"] != existing["batch"]:
            raise ValueError("Профиль или подборка изменились. Запустите оценку ещё раз.")
        with core.connect() as db:
            db.executemany("INSERT INTO review_cards(owner,batch,job_id,job,score,deferred,reason) VALUES(?,?,?,?,?,?,?)", items)
        return state(owner)


def label(job_id, choice, owner=1):
    if not isinstance(job_id, str) or choice not in CHOICES:
        raise ValueError("Некорректный ответ для проверки.")
    with core.connect() as db:
        _schema(db)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT choice,job FROM review_cards WHERE owner=? AND job_id=?", (owner,job_id)).fetchone()
        if row is None:
            raise ValueError("Вакансия отсутствует в подборке.")
        if row["choice"] != choice:
            changed = db.execute("""UPDATE review_cards SET choice=? WHERE owner=? AND job_id=? AND position=(
                SELECT min(position) FROM review_cards WHERE owner=? AND choice IS NULL)""", (choice,owner,job_id,owner))
            if not changed.rowcount:
                raise ValueError("Карточка уже изменилась. Обновите вкладку проверки.")
            from .adaptive_scoring import remember
            remember(db, owner, json.loads(row["job"]), choice)
    return state(owner)
