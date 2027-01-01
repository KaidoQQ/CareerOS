"""Owner-only beta review. No HTTP listener or bundled dashboard credentials."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
LIMIT = 25


def execute(sql):
    # Only numbers, fixed SQL and generated identifiers enter the command.
    wrangler = shutil.which("wrangler")
    cmd = [wrangler] if wrangler else [shutil.which("npx") or "npx", "--offline", "wrangler"]
    result = subprocess.run(
        [*cmd, "d1", "execute", "careeros-beta", "--remote", "--json", "--command", sql],
        cwd=ROOT, capture_output=True, timeout=60, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)
    data = json.loads(result.stdout)
    if len(data) != 1 or not data[0]["success"]:
        raise RuntimeError("D1 error")
    return data[0]["results"]


def pending(offset):
    return ("SELECT rowid AS request_id,consented,email,name,github,intro FROM applications "
            "WHERE expires>unixepoch() AND consented<unixepoch() ORDER BY consented,rowid "
            f"LIMIT {LIMIT+1} OFFSET {int(offset)}")


def decision(row, approve):
    ident = code = None
    values = "NULL,NULL"
    if approve:
        ident = secrets.token_hex(12)
        raw = secrets.token_hex(16)
        digest = hashlib.sha256((row["email"] + "\0" + raw).encode()).hexdigest()
        code = "-".join(raw[i:i+8] for i in range(0, 32, 8))
        values = f"'{ident}','{digest}'"
    sql = ("INSERT INTO beta_decisions(request_id,consented,invite_id,digest) "
           f"VALUES({int(row['request_id'])},{int(row['consented'])},{values})")
    return sql, ident, code


def report_query(days):
    if days not in (7, 30, 90):
        raise ValueError("Unsupported reporting period")
    return ("SELECT source, "
            "SUM(CASE WHEN event='home' THEN total ELSE 0 END) AS home, "
            "SUM(CASE WHEN event='demo_click' THEN total ELSE 0 END) AS demo, "
            "SUM(CASE WHEN event='beta' THEN total ELSE 0 END) AS beta, "
            "SUM(CASE WHEN event='application' THEN total ELSE 0 END) AS requests "
            f"FROM daily_counts WHERE day BETWEEN date('now','-{days-1} days') AND date('now') "
            "GROUP BY source ORDER BY home DESC, source")


def main():
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title("CareerOS · Закрытая бета")
    root.geometry("920x540")
    root.minsize(720, 440)
    pool = ThreadPoolExecutor(max_workers=1)
    rows = []
    offset = 0
    busy = False
    status = tk.StringVar()
    area = ttk.Frame(root, padding=18)
    area.pack(fill="both", expand=True)
    ttk.Label(area, text="Заявки на тестирование", font=("Segoe UI", 18, "bold")).pack(anchor="w")
    ttk.Label(area, textvariable=status).pack(anchor="w", pady=8)
    body = ttk.Panedwindow(area, orient="horizontal")
    body.pack(fill="both", expand=True)
    queue = tk.Listbox(body, exportselection=False, font=("Segoe UI", 11))
    details = tk.Text(body, wrap="word", state="disabled", font=("Segoe UI", 11), padx=14, pady=10)
    body.add(queue, weight=2)
    body.add(details, weight=3)
    bar = ttk.Frame(area)
    bar.pack(fill="x", pady=12)

    def show(event=None):
        details.configure(state="normal")
        details.delete("1.0", "end")
        if queue.curselection():
            row = rows[queue.curselection()[0]]
            date = datetime.fromtimestamp(row["consented"]).strftime("%d.%m.%Y %H:%M")
            details.insert("end", f"{row['name']}\n{row['email']}\nGitHub: {row['github'] or '—'}"
                           f"\n{date}\n\n{row['intro']}")
        details.configure(state="disabled")

    def refresh(start=0):
        def display(entries):
            nonlocal offset
            offset = start
            rows[:] = entries[:LIMIT]
            queue.delete(0, "end")
            for row in rows:
                queue.insert("end", row["name"].replace("\n", " "))
            if rows:
                queue.selection_set(0)
            show()
            prev.configure(state="normal" if start else "disabled")
            nxt.configure(state="normal" if len(entries) > LIMIT else "disabled")
            status.set(f"Заявки {start+1}–{start+len(rows)}" if rows else "Нет заявок на этой странице")
        run(pending(start), display)

    def run(sql, done, invite_id=None):
        nonlocal busy
        if busy:
            return
        busy = True
        status.set("Подключение к D1…")
        task = pool.submit(execute, sql)

        def finish():
            nonlocal busy
            if not task.done():
                root.after(100, finish)
                return
            busy = False
            if task.exception():
                status.set("Нет подтверждения. Обновите список и проверьте доступ Wrangler.")
                if invite_id:
                    messagebox.showwarning("Проверьте результат",
                        f"Перед повторной выдачей проверьте ID в D1 и отзовите его, если он создан.\n{invite_id}")
                return
            done(task.result())
        finish()

    def decide(approve):
        if busy or not queue.curselection():
            return
        row = rows[queue.curselection()[0]]
        action = "Создать код на 7 дней" if approve else "Отклонить и удалить заявку"
        if not messagebox.askyesno(action, f"{row['email']}\n\n{action}? Письмо не отправляется."):
            return
        sql, ident, code = decision(row, approve)

        def completed(_):
            if code:
                win = tk.Toplevel(root)
                win.title("Сохраните код до закрытия окна")
                win.transient(root)
                win.grab_set()
                for label, value in [("Адрес", row["email"]), ("Код на 7 дней", code), ("ID для отзыва", ident)]:
                    ttk.Label(win, text=label).pack(anchor="w", padx=12, pady=4)
                    field = ttk.Entry(win, width=48)
                    field.insert(0, value)
                    field.configure(state="readonly")
                    field.pack(padx=12)
                ttk.Button(win, text="Сохранено", command=win.destroy).pack(pady=12)
                root.wait_window(win)
            refresh(max(0, offset-LIMIT) if len(rows) == 1 else offset)
        run(sql, completed, ident)

    def report():
        if busy:
            return

        def display(entries):
            status.set("Статистика загружена")
            win = tk.Toplevel(root)
            win.title("CareerOS · За последние 30 дней, UTC")
            headings = ("Источник", "Главная", "Клики демо", "Страница беты", "Заявки", "Заявок / бета")
            table = ttk.Treeview(win, columns=headings, show="headings", height=9)
            for column in headings:
                table.heading(column, text=column)
                table.column(column, width=124, anchor="center")
            for row in entries:
                rate = f"{100 * row['requests'] / row['beta']:.1f}%" if row['beta'] else "—"
                table.insert("", "end", values=(row["source"], row["home"], row["demo"],
                                               row["beta"], row["requests"], rate))
            table.pack(fill="both", expand=True, padx=14, pady=14)
            info = ("Считаются события, а не уникальные люди. Доля заявок приблизительная."
                    if entries else "За этот период событий пока нет.")
            ttk.Label(win, text=info).pack(pady=10)
        run(report_query(30), display)

    def button(text, fn):
        item = ttk.Button(bar, text=text, command=fn)
        item.pack(side="left", padx=4)
        return item

    queue.bind("<<ListboxSelect>>", show)
    button("Статистика", report)
    button("Обновить", lambda: refresh(offset))
    prev = button("Назад", lambda: refresh(max(0, offset-LIMIT)))
    nxt = button("Далее", lambda: refresh(offset+LIMIT))
    button("Отклонить", lambda: decide(False))
    button("Выдать приглашение", lambda: decide(True))
    root.protocol("WM_DELETE_WINDOW", lambda: None if busy else root.destroy())
    refresh()
    root.mainloop()
    pool.shutdown()


if __name__ == "__main__":
    main()
