"""Read-only, redacted component checks and a native CV chooser for Desktop."""
import importlib.util
import os
from pathlib import Path
import shutil
import sys
import threading

from . import core, credentials, backup

_picker = threading.Lock()


def checks():
    root = core.ROOT
    frozen = getattr(sys, "frozen", False)
    node = (root / "node.exe").is_file() if frozen else bool(shutil.which("node"))
    driver = ((root / "playwright/driver/package/cli.js").is_file() and
              (root / "playwright/driver/node.exe").is_file()) if frozen else bool(importlib.util.find_spec("playwright"))
    hold = (core.DATA / backup.HOLD).exists()
    providers = []
    for label, key in (("Gemini", "GEMINI_API"), ("Infercom", "INFERCOM_API_KEY")):
        if credentials.get_key(key):
            providers.append(label)
    google = all(credentials.get_key(k) for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"))
    scoring = node and (root / "integrations/career-ops/prescore.generated.mjs").is_file()
    return {"checks": [
        ("Python", True, sys.version.split()[0]),
        ("Рабочая область", True, "Открыта"),
        ("Драйвер Playwright", driver, "Установлен" if driver else "Переустановите приложение"),
        ("Career-Ops", scoring, "Файлы доступны" if scoring else "Проверьте установку"),
        ("AI · ключи", bool(providers), ", ".join(providers) or "Не настроены"),
        ("Google OAuth", google, "Клиент настроен" if google else "Нет настроек клиента"),
        ("Отправки", not hold, "Пауза после импорта" if hold else "Нет блокировки импорта"),
    ]}


def pick_pdf(language=None):
    if not _picker.acquire(blocking=False):
        raise ValueError("Окно выбора уже открыто")
    try:
        from tkinter import Tk, filedialog
        root = Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            title = "Choose your CV" if language == "en" else "Выберите резюме"
            name = filedialog.askopenfilename(parent=root, title=title, filetypes=[("PDF", "*.pdf")])
        finally:
            root.destroy()
        if not name:
            return ""
        path = Path(name)
        if path.suffix.lower() != ".pdf" or not path.is_file():
            raise ValueError("Выберите PDF-файл")
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("Некорректный PDF")
        return str(path)
    finally:
        _picker.release()
