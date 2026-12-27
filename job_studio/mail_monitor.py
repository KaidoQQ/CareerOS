"""Opt-in Gmail metadata polling and local follow-up reminders. Never sends mail."""
import logging
import threading
import time

from . import core, mail_accounts, replies

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS gmail_sent_sync(
    owner INTEGER PRIMARY KEY, vault TEXT NOT NULL, since REAL NOT NULL,
    cursor TEXT DEFAULT '', imported INTEGER DEFAULT 0, skipped INTEGER DEFAULT 0,
    checked REAL, failed INTEGER DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS mail_monitor(
        owner INTEGER PRIMARY KEY, vault TEXT, minutes INTEGER NOT NULL, days INTEGER NOT NULL,
        next_run REAL NOT NULL, last_run REAL, failed INTEGER DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS mail_reminders(
        queue_id INTEGER PRIMARY KEY, attempt REAL, checked REAL, until REAL, dismissed INTEGER DEFAULT 0)""",
)

INTERVALS = (0, 15, 60, 360, 1440)
DAY = 86400
BATCH = 10

# Bind consent to the connected credential, not just the address.
ACCOUNT = """SELECT a.vault FROM gmail_accounts a
    JOIN gmail_metadata_access m ON m.vault=a.vault WHERE a.owner=?"""

THREADS = """FROM mail_queue q
    LEFT JOIN mail_reminders r ON r.queue_id=q.id
    WHERE q.owner=? AND q.state='sent' AND q.attempted IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM mail_replies p WHERE p.queue_id=q.id
                    AND p.kind IN ('reply','bounce'))"""

ELIGIBLE = THREADS + """
    AND NOT EXISTS (SELECT 1 FROM mail_replies p WHERE p.queue_id=q.id AND p.kind='uncertain')
    AND NOT EXISTS (SELECT 1 FROM mail_suppression s WHERE s.recipient=q.recipient COLLATE NOCASE)
    AND NOT EXISTS (SELECT 1 FROM directory_events e WHERE e.owner=q.owner AND e.company=
        coalesce((SELECT target FROM company_alias WHERE alias=q.company),q.company)
        AND e.state IN ('replied','interview','offer','rejected','skip')
        AND e.id=(SELECT max(id) FROM directory_events WHERE owner=e.owner AND company=e.company))
    AND NOT EXISTS (SELECT 1 FROM career_events c WHERE c.owner=q.owner AND c.company=q.company
        AND c.source='manual' AND c.target IN ('replied','interview','offer','rejected')
        AND c.id=(SELECT max(id) FROM career_events WHERE owner=q.owner AND company=q.company
                  AND source='manual'))"""


def handle(db, owner, body):
    now = time.time()
    op = body.get("operation", "status")
    db.execute("BEGIN IMMEDIATE" if op != "status" else "BEGIN")
    account = db.execute(ACCOUNT, (owner,)).fetchone()
    vault = account[0] if account else None
    if op == "configure":
        minutes, days = body.get("minutes"), body.get("days")
        if (type(minutes) is not int or minutes not in INTERVALS or
                type(days) is not int or not 1 <= days <= 90):
            raise ValueError("Проверьте интервал и срок напоминания.")
        if minutes and (not vault or body.get("confirmed") is not True):
            raise ValueError("Подтвердите проверку метаданных подключённого Gmail.")
        db.execute("""INSERT OR REPLACE INTO mail_monitor(owner,vault,minutes,days,next_run)
                      VALUES(?,?,?,?,?)""", (owner, vault, minutes, days, now))
        if minutes and owner == 1 and body.get("sync_sent") is True:
            db.execute("""INSERT INTO gmail_sent_sync(owner,vault,since) VALUES(?,?,?)
                ON CONFLICT(owner) DO UPDATE SET vault=excluded.vault,since=excluded.since,
                cursor='',checked=NULL,imported=0,skipped=0,failed=0 WHERE vault!=excluded.vault""",
                       (owner, vault, now))
        else:
            db.execute("DELETE FROM gmail_sent_sync WHERE owner=?", (owner,))
    elif op in ("dismiss", "snooze"):
        key = body.get("id")
        if type(key) is not int or not 0 < key < 2**63 or not db.execute(
                "SELECT 1 " + ELIGIBLE + " AND q.id=?", (owner, key)).fetchone():
            raise ValueError("Напоминание недоступно.")
        db.execute("""INSERT INTO mail_reminders(queue_id,until,dismissed) VALUES(?,?,?)
            ON CONFLICT(queue_id) DO UPDATE SET until=excluded.until,dismissed=excluded.dismissed""",
                   (key, now + 3 * DAY, op == "dismiss"))
    elif op != "status":
        raise ValueError("Неизвестная операция.")
    config = db.execute("SELECT * FROM mail_monitor WHERE owner=?", (owner,)).fetchone()
    active = config and vault and config["vault"] == vault and config["minutes"]
    days = config["days"] if config else 7
    items = db.execute("""SELECT q.id,q.recipient,q.subject,q.attempted,r.checked,
        max(q.attempted+?,coalesce(r.until,0)) AS due """ + ELIGIBLE + """
        AND coalesce(r.dismissed,0)=0 AND due<=? ORDER BY due,q.id LIMIT 50""",
                       (days * DAY, owner, now))
    sync = db.execute("""SELECT checked,imported,skipped,failed FROM gmail_sent_sync
        WHERE owner=? AND vault=?""", (owner, vault)).fetchone() if active else None
    return dict(sync_sent=bool(sync), sync=dict(sync) if sync else None, minutes=config["minutes"] if active else 0, days=days,
                next_run=config["next_run"] if active else None,
                last_run=config["last_run"] if active else None,
                failed=config["failed"] if active else 0, items=list(map(dict, items)))


def claim(now):
    with core.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='mail_monitor'").fetchone():
            return
        if not db.execute("SELECT 1 FROM mail_monitor WHERE minutes>0 AND next_run<=?", (now,)).fetchone():
            return
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT m.* FROM mail_monitor m
            JOIN gmail_accounts a ON a.owner=m.owner AND a.vault=m.vault
            JOIN gmail_metadata_access g ON g.vault=a.vault
            WHERE minutes>0 AND next_run<=? ORDER BY next_run, m.owner LIMIT 1""", (now,)).fetchone()
        if not row:
            return
        deadline = now + row["minutes"] * 60
        db.execute("UPDATE mail_monitor SET next_run=? WHERE owner=?", (deadline, row["owner"]))
        keys = db.execute("SELECT q.id " + THREADS + """
            AND EXISTS (SELECT 1 FROM gmail_receipts g WHERE g.queue_id=q.id AND g.thread_id!='')
            AND q.sender=(SELECT address FROM gmail_accounts WHERE owner=q.owner)
            ORDER BY coalesce(r.attempt,0), q.id DESC LIMIT ?""", (row["owner"], BATCH))
        return row["owner"], row["vault"], deadline, [k[0] for k in keys]


def tick(stop):
    batch = claim(time.time())
    if not batch:
        return
    owner, vault, deadline, keys = batch
    failed = 0
    args = (owner, vault, deadline)
    if owner == 1 and not stop.is_set():
        from . import gmail_sync
        try:
            gmail_sync.run(stop, vault)
        except Exception:
            with core.connect() as db:
                db.execute("UPDATE gmail_sent_sync SET failed=1 WHERE owner=1 AND vault=?", (vault,))
    for key in keys:
        with mail_accounts.LOCK:
            if stop.is_set():
                return
            with core.connect() as db:
                if not db.execute("""SELECT 1 FROM mail_monitor WHERE owner=? AND vault=? AND next_run=?
                        AND minutes>0 AND vault=(""" + ACCOUNT + ")", (*args, owner)).fetchone():
                    return
            try:
                replies.check(owner, key)
                checked = time.time()
            except Exception:
                # A provider exception may contain credentials. Expose only a count.
                failed += 1
                checked = None
            with core.connect() as db:
                db.execute("""INSERT INTO mail_reminders(queue_id,attempt,checked) VALUES(?,?,?)
                    ON CONFLICT(queue_id) DO UPDATE SET attempt=excluded.attempt,
                    checked=coalesce(excluded.checked,checked)""", (key, time.time(), checked))
    with core.connect() as db:
        db.execute("""UPDATE mail_monitor SET last_run=?, failed=?
                   WHERE owner=? AND vault=? AND next_run=?""", (time.time(), failed, *args))


def start(stop):
    def loop():
        while not stop.wait(30):
            try:
                tick(stop)
            except Exception:
                logging.warning("Gmail monitor unavailable")

    threading.Thread(target=loop, name="gmail-monitor", daemon=True).start()
