"""Local salary observations and one replaceable generated letter per vacancy."""
import re

from . import operations


def install(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='letter_cache'").fetchone():
            return
        db.execute("""CREATE TABLE letter_cache(
            job_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, letter TEXT NOT NULL)""")
        db.execute("""CREATE TABLE job_salary(
            job_id TEXT PRIMARY KEY, amount TEXT NOT NULL, checked_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE salary_history(
            id INTEGER PRIMARY KEY, job_id TEXT NOT NULL, amount TEXT NOT NULL, observed_at TEXT NOT NULL)""")
        db.execute("CREATE INDEX salary_by_job ON salary_history(job_id,id)")
        for op, condition in (("INSERT", ""), ("UPDATE OF amount", "WHEN NEW.amount IS NOT OLD.amount")):
            db.execute(f"""CREATE TRIGGER salary_{op.split()[0]} AFTER {op} ON job_salary
                {condition} BEGIN
                INSERT INTO salary_history(job_id,amount,observed_at)
                    VALUES(NEW.job_id,NEW.amount,NEW.checked_at);
                DELETE FROM letter_cache WHERE job_id=NEW.job_id;
                UPDATE jobs SET revision=revision+1 WHERE id=NEW.job_id;
                UPDATE studio_revisions SET jobs=jobs+1 WHERE id=1;
                END""")
        fields = ("title", "company", "description", "location", "work_mode", "url")
        changed = " OR ".join(f"NEW.{k} IS NOT OLD.{k}" for k in fields)
        db.execute(f"""CREATE TRIGGER invalidate_letter AFTER UPDATE OF {','.join(fields)} ON jobs
            WHEN {changed} BEGIN DELETE FROM letter_cache WHERE job_id=OLD.id; END""")
        db.execute("""CREATE TRIGGER remove_job_data AFTER DELETE ON jobs BEGIN
            DELETE FROM letter_cache WHERE job_id=OLD.id;
            DELETE FROM job_salary WHERE job_id=OLD.id;
            DELETE FROM salary_history WHERE job_id=OLD.id;
            END""")


def install_availability(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS salary_unlisted(job_id TEXT PRIMARY KEY)")
        db.execute("""CREATE TRIGGER IF NOT EXISTS clear_unlisted AFTER DELETE ON job_salary
            BEGIN DELETE FROM salary_unlisted WHERE job_id=OLD.job_id; END""")
        for event, ref in (("INSERT","NEW"), ("DELETE","OLD")):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS salary_visibility_{event}
                AFTER {event} ON salary_unlisted BEGIN
                DELETE FROM letter_cache WHERE job_id={ref}.job_id;
                UPDATE jobs SET revision=revision+1 WHERE id={ref}.job_id;
                UPDATE studio_revisions SET jobs=jobs+1 WHERE id=1;
                END""")


def salary(value):
    if isinstance(value, dict):
        data = value.get("value", value)
        if not isinstance(data, dict):
            data = {"value": data}
        low, high = data.get("minValue"), data.get("maxValue")
        if low is not None and high is not None:
            number = f"{low}–{high}"
        elif low is not None or high is not None:
            number = f"≥{low}" if low is not None else f"≤{high}"
        else:
            number = data.get("value")
        if number is None or not re.fullmatch(r"[≥≤]?\d+(?:\.\d+)?(?:–\d+(?:\.\d+)?)?", str(number)):
            return ""
        currency = value.get("currency") or data.get("currency") or ""
        unit = data.get("unitText") or value.get("unitText") or ""
        value = f"{number} {currency} {unit}".upper()
    if not isinstance(value, str) or len(value) > 300 or not re.search(r"\d", value):
        return ""
    return re.sub(r"\s*[-–—]\s*", "–", " ".join(value.split()))


def observe(db, key, job):
    amount = salary(job.get("salary"))
    if amount:
        db.execute("DELETE FROM salary_unlisted WHERE job_id=?", (key,))
        db.execute("""INSERT INTO job_salary VALUES(?,?,datetime('now'))
            ON CONFLICT(job_id) DO UPDATE SET amount=excluded.amount,checked_at=excluded.checked_at""",
                   (key, amount))
    elif "salary" in job:
        db.execute("""INSERT OR IGNORE INTO salary_unlisted
                    SELECT job_id FROM job_salary WHERE job_id=?""", (key,))
        db.execute("UPDATE job_salary SET checked_at=datetime('now') WHERE job_id=?", (key,))


def letter(job, prompt, models, *, connect, generate, owner=1):
    """Reuse a matching letter, without keeping SQLite open during generation."""
    key = job.get("id")
    if not key:
        return generate()
    with connect() as db:
        salary = db.execute("SELECT amount FROM job_salary WHERE job_id=? AND job_id NOT IN (SELECT job_id FROM salary_unlisted)", (key,)).fetchone()
    fingerprint = operations.digest("letter-v2", owner, key, prompt, models, salary[0] if salary else "",
                                    [job.get(k) for k in ("company","location","work_mode","url")])
    revision = None

    def lookup(db):
        nonlocal revision
        row = db.execute("""SELECT j.revision,c.letter FROM jobs j LEFT JOIN letter_cache c
            ON c.job_id=j.id AND c.fingerprint=? WHERE j.id=? AND j.title=? AND j.description=?""",
                         (fingerprint, key, job["title"], job["description"])).fetchone()
        if row:
            revision = row["revision"]
            return row["letter"]

    def publish(db, result):
        if revision is not None and result and result.strip():
            db.execute("""INSERT OR REPLACE INTO letter_cache
                SELECT id,?,? FROM jobs WHERE id=? AND revision=?""",
                       (fingerprint, result, key, revision))

    return operations.run(connect, "letter", key, fingerprint, generate, lookup=lookup, publish=publish)
