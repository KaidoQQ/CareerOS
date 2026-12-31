"""Opt-in preference learning, independent of application and reply history."""
import json
import secrets
import time

from .. import core, filter_review, page_format, prescore
from ..read_api import table_exists
from .model import features, fit, predict, MIN_CLASS, WINDOW


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS adaptive_profile(
        owner INTEGER PRIMARY KEY, enabled INTEGER DEFAULT 0, weight REAL DEFAULT 0.35,
        revision TEXT, dirty INTEGER DEFAULT 0, sequence INTEGER DEFAULT 0,
        current TEXT, previous TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS adaptive_feedback(
        owner INTEGER, job_id TEXT, choice TEXT, snapshot TEXT, recorded INTEGER,
        model_version INTEGER, PRIMARY KEY(owner,job_id))""")
    db.execute("""CREATE INDEX IF NOT EXISTS adaptive_recent
                  ON adaptive_feedback(owner, recorded DESC)""")


def profile(db, owner):
    return db.execute("SELECT * FROM adaptive_profile WHERE owner=?", (owner,)).fetchone()


def remember(db, owner, job, choice):
    # Same transaction as Filter Review. Opting out also stops collection.
    if not table_exists(db, "adaptive_profile"):
        return
    row = profile(db, owner)
    if not row or not row["enabled"]:
        return
    version = json.loads(row["current"])["version"] if row["current"] else 0
    db.execute("""INSERT INTO adaptive_feedback VALUES(?,?,?,?,?,?)
        ON CONFLICT(owner,job_id) DO UPDATE SET choice=excluded.choice,
        snapshot=excluded.snapshot,recorded=excluded.recorded,model_version=excluded.model_version""",
        (owner, job["id"], choice, json.dumps(features(job)), time.time_ns(), version))
    db.execute("UPDATE adaptive_profile SET dirty=1,revision=? WHERE owner=?",
               (secrets.token_hex(12), owner))


def change(body):
    owner = body.get("owner")
    action = body.get("action")
    if type(owner) is not int or not 1 <= owner < 2**63:
        raise ValueError("Invalid profile")
    with core.connect() as db:
        filter_review._schema(db)
        db.execute("BEGIN IMMEDIATE")
        filter_review._profile(db, owner)
        install(db)
        db.execute("INSERT OR IGNORE INTO adaptive_profile(owner) VALUES(?)", (owner,))
        row = profile(db, owner)
        if action == "settings":
            weight, enabled = body.get("weight"), body.get("enabled")
            if type(weight) not in (int, float) or not 0 <= weight <= 1 or type(enabled) is not bool:
                raise ValueError("Invalid scoring settings")
            db.execute("UPDATE adaptive_profile SET enabled=?,weight=? WHERE owner=?", (enabled, weight, owner))
        elif action == "reset":
            db.execute("DELETE FROM adaptive_feedback WHERE owner=?", (owner,))
            db.execute("DELETE FROM adaptive_profile WHERE owner=?", (owner,))
        elif not row["enabled"]:
            raise ValueError("Enable personalization first")
        elif action == "import":
            # Never overwrite a newer manual correction with an archived answer.
            for card in db.execute("""SELECT job,choice FROM review_cards r
                    WHERE owner=? AND choice IS NOT NULL AND NOT EXISTS
                    (SELECT 1 FROM adaptive_feedback f WHERE f.owner=r.owner AND f.job_id=r.job_id)
                    ORDER BY position DESC LIMIT ?""", (owner, WINDOW)).fetchall()[::-1]:
                remember(db, owner, json.loads(card["job"]), card["choice"])
        elif action == "label":
            if body.get("choice") not in filter_review.CHOICES or not isinstance(body.get("id"), str):
                raise ValueError("Invalid preference")
            job = db.execute("""SELECT id,title,description,location,work_mode FROM jobs WHERE id=?""",
                             (body["id"],)).fetchone()
            if not job:
                raise ValueError("Unknown job")
            remember(db, owner, dict(job), body["choice"])
        elif action == "rollback" and row["previous"]:
            db.execute("""UPDATE adaptive_profile SET current=previous,previous=NULL,dirty=0
                          WHERE owner=?""", (owner,))
        elif action == "train":
            db.execute("UPDATE adaptive_profile SET dirty=1 WHERE owner=?", (owner,))
        else:
            raise ValueError("Invalid scoring action")
        db.execute("UPDATE adaptive_profile SET revision=? WHERE owner=?", (secrets.token_hex(12), owner))
    return {"owner": owner, "ok": True}


def snapshot(db, owner):
    db.execute("BEGIN")
    try:
        row = profile(db, owner) if table_exists(db, "adaptive_profile") else None
        stats = dict(db.execute("""SELECT choice,count(*) FROM adaptive_feedback
                                WHERE owner=? GROUP BY choice""", (owner,))) if row else {}
        samples = []
        if row and row["enabled"] and row["dirty"]:
            samples = [(json.loads(r[0]), r[1]) for r in db.execute("""
                SELECT snapshot,choice FROM adaptive_feedback WHERE owner=? AND choice!='unsure'
                ORDER BY recorded DESC,job_id LIMIT ?""", (owner, WINDOW))]
    finally:
        db.commit()
    if not row:
        return None, dict(enabled=False, weight=.35, stats={}, version=0, rollback=False, minimum=MIN_CLASS)
    model = json.loads(row["current"]) if row["current"] else None
    previous = row["previous"]
    if row["dirty"] and row["enabled"]:
        # Fit outside the write transaction. Never publish over concurrent edits or a reset.
        trained = fit(samples)
        version = row["sequence"] + int(bool(trained))
        if trained:
            trained["version"] = version
        previous = row["current"] if trained else None
        changed = db.execute("""UPDATE adaptive_profile SET dirty=0, current=?, previous=?, sequence=?
            WHERE owner=? AND revision=? AND dirty=1""",
            (json.dumps(trained) if trained else None, previous, version, owner, row["revision"]))
        db.commit()
        if not changed.rowcount:
            raise ValueError("Preferences changed. Refresh the ranking.")
        model = trained
    return model if row["enabled"] else None, dict(
        enabled=bool(row["enabled"]), weight=row["weight"], stats=stats, minimum=MIN_CLASS,
        version=model["version"] if model else 0, samples=model["samples"] if model else 0,
        rollback=bool(previous))


def rank(db, owner, jobs, limit, layout):
    model, meta = snapshot(db, owner)
    items = jobs[:50]
    if items:
        cfg = filter_review._profile(db, owner)
        inputs, notes = prescore.scoring_inputs(cfg, owner=owner, cv_path=cfg["cv_path"])
        meta["notes"] = notes
        ids = [item["id"] for item in items]
        marks = ",".join("?" for _ in ids)
        descriptions = dict(db.execute(
            f"SELECT id,substr(description,1,24000) FROM jobs WHERE id IN ({marks})", ids))
        choices = dict(db.execute(
            f"SELECT job_id,choice FROM adaptive_feedback WHERE owner=? AND job_id IN ({marks})",
            [owner, *ids])) if table_exists(db, "adaptive_feedback") else {}
        for item in items:
            key = item["id"]
            item.update(title=item["title"] or "", company=item["company"] or "",
                        description=descriptions.get(key) or "", choice=choices.get(key))
        db.commit()
        scores = prescore.score_batch(items, inputs)
        for item, score in zip(items, scores, strict=True):
            item.update(predict(model, features(item), round(score["score"] * 20, 1), meta["weight"]))
            del item["description"]
        items.sort(key=lambda i: -i["final"])
    return page_format.encode(dict(owner=owner, adaptive=meta, considered=len(items),
                                   truncated=len(jobs)>50, items=items[:limit]), layout)
