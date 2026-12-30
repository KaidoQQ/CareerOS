"""Packaged Windows entry point for the desktop service and stdio MCP."""
import argparse
import json
import multiprocessing
import os
from pathlib import Path
import sys


def configure():
    if not getattr(sys, "frozen", False):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    data = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True) / "CareerOS" / "workspace"
    for name in list(os.environ):
        if name.upper().startswith(("JOB_STUDIO_", "GOOGLE_", "GEMINI_", "INFERCOM_", "BRAVE_", "PYTHON_KEYRING_")):
            del os.environ[name]
    os.environ.update(JOB_STUDIO_DATA=str(data), JOB_STUDIO_DESKTOP="1", PYTHON_DOTENV_DISABLED="1")
    from job_studio import desktop_workspace
    return desktop_workspace.location()


def wizard(data):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from job_studio.desktop_workspace import provision
    from filelock import Timeout

    window = tk.Tk()
    language = tk.StringVar(value="ru")
    window.resizable(False, False)
    panel = ttk.Frame(window, padding=28)
    panel.pack()
    def label(ru, en):
        return en if language.get() == "en" else ru

    heading = ttk.Label(panel, font=("Segoe UI", 16, "bold"))
    heading.pack(anchor="w")
    instructions = ttk.Label(panel, justify="left")
    instructions.pack(pady=18)

    def start(existing=False):
        source = filedialog.askdirectory(parent=window, mustexist=True) if existing else None
        if existing and not source:
            return
        try:
            missing = provision(data, source)
            from job_studio.desktop_service import save_language
            save_language(data, language.get())
        except Timeout:
            messagebox.showerror("CareerOS", label("Закройте сервер и повторите импорт.", "Close the server and try importing again."), parent=window)
            return
        except Exception as exc:
            messagebox.showerror("CareerOS", label(f"Не удалось подготовить базу. {exc}", f"Could not prepare database. {exc}"), parent=window)
            return
        if existing:
            messagebox.showinfo("CareerOS", label(f"Копия проверена. Недоступных файлов CV: {missing}.\n"
                                "Отправки на паузе. Для сверки используйте runtime.exe --review.",
                                f"Copy verified. Unavailable CV files: {missing}. Sending is paused. Run runtime.exe --review."),
                                parent=window)
        window.destroy()

    create = ttk.Button(panel, command=start)
    migrate = ttk.Button(panel, command=lambda: start(True))

    def refresh():
        window.title(label("CareerOS · Первый запуск", "CareerOS · First launch"))
        heading.config(text=label("Рабочая область CareerOS", "CareerOS workspace"))
        instructions.config(text=label(
            "Данные хранятся на этом компьютере. Для переноса закройте старый сервис.\n"
            "Импортируйте только собственную папку job_studio_data. Исходные данные сохранятся.\n"
            "После импорта проверьте CV и историю. Gmail нужно подключить заново.",
            "Data stays on this computer. Close the previous service before importing.\n"
            "Import only your own job_studio_data folder. Original data is preserved.\n"
            "After import, check your CV and history and reconnect Gmail."))
        create.config(text=label("Создать пустую базу", "Create empty database"))
        migrate.config(text=label("Импортировать папку", "Import folder"))

    for code, name in (("ru", "Русский"), ("en", "English")):
        ttk.Radiobutton(panel, text=name, value=code, variable=language, command=refresh).pack(anchor="w")
    create.pack(side="left")
    migrate.pack(side="right")
    refresh()
    window.mainloop()


def credentials():
    import keyring
    import getpass
    from job_studio.credentials import vault
    for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "INFERCOM_API_KEY", "GEMINI_API", "BRAVE_SEARCH_API_KEY"):
        secret = getpass.getpass(f"{name} (Enter to keep, - to remove): ").strip()
        if secret == "-":
            if keyring.get_password(vault(), name):
                keyring.delete_password(vault(), name)
        elif secret:
            keyring.set_password(vault(), name, secret)


def verify_bundle():
    from job_studio import core
    if not getattr(sys, "frozen", False):
        return
    import hashlib
    manifest = json.loads((core.ROOT / "resources.json").read_text("utf-8-sig"))
    for name in ("desktop/update.pub", "desktop/tauri.conf.json", "node.exe", "integrations/career-ops/score.mjs",
                 "integrations/career-ops/prescore.generated.mjs", "job_studio/mcp_server.py",
                 "playwright/driver/node.exe", "playwright/driver/package/cli.js",
                 "job_studio/static/index.html", "job_studio/static/studio.js",
                 "job_studio/static/studio.css", "job_studio/static/launch.js", "job_studio/static/recovery.js",
                 *(["desktop/publisher.sha256"] if "desktop/publisher.sha256" in manifest else [])):
        resource = core.ROOT / name
        if not resource.is_file() or not resource.stat().st_size or (
                name in manifest and hashlib.sha256(resource.read_bytes()).hexdigest() != manifest[name]):
            raise RuntimeError("Missing or damaged resource: " + name)


def main():
    # A redirected Windows console may default to cp1250, including for a
    # successful recovery whose archived path contains non-Latin characters.
    if sys.stdout is not None and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    actions = parser.add_mutually_exclusive_group()
    for arg in ("new", "mcp", "credentials", "review", "retire", "doctor", "check-forms", "erase-local-data"):
        actions.add_argument("--" + arg, action="store_true")
    actions.add_argument("--mcp-read-only", action="store_true")
    actions.add_argument("--import-from", type=Path)
    actions.add_argument("--reinstate", type=Path)
    actions.add_argument("--prepare-upgrade")
    actions.add_argument("--install-approved", action="store_true")
    actions.add_argument("--restore-upgrade", action="store_true")
    actions.add_argument("--verify-update", type=Path)
    actions.add_argument("--check-update", action="store_true")
    actions.add_argument("--download-update", action="store_true")
    actions.add_argument("--rollback-package", type=Path)
    actions.add_argument("--snapshot", action="store_true")
    actions.add_argument("--beta-feedback", action="store_true")
    actions.add_argument("--export-recovery-key", type=Path)
    actions.add_argument("--recover", type=Path, nargs=2, metavar=("SNAPSHOT", "KEY_FILE"))
    args = parser.parse_args()
    data = configure()
    from job_studio import desktop_workspace as workspace
    if args.install_approved:
        verify_bundle()
        from job_studio.update_center import install_approved
        install_approved(data)
        return
    if args.erase_local_data:
        from tkinter import Tk, messagebox
        root = Tk()
        root.withdraw()
        from job_studio.desktop_service import read_language
        english = read_language(data) == "en"
        try:
            workspace.erase_local(lambda folder: messagebox.askyesno(
                "CareerOS", (f"Delete workspaces and backups in {folder} and desktop keys?\n"
                "This cannot be undone. External CVs, the shared backup key and Google permissions will remain."
                if english else f"Удалить рабочие области и резервные копии в {folder}, а также ключи Desktop?\n"
                "Это действие необратимо. Внешние CV, общий ключ резервных копий и разрешения Google останутся."),
                default="no", icon="warning", parent=root))
        finally:
            root.destroy()
        return
    verify_bundle()
    if args.beta_feedback:
        from job_studio import beta, core
        config = json.loads((core.ROOT / "desktop/tauri.conf.json").read_text("utf8"))

        def ask(prompt):
            print(prompt, file=sys.stderr, end="", flush=True)
            return input()

        print(json.dumps(beta.feedback(config["version"], ask)))
        return
    if args.snapshot or args.export_recovery_key or args.recover:
        from job_studio import backup, upgrade
        if args.recover:
            print(json.dumps(upgrade.recover_portable(data, *args.recover)))
        else:
            with upgrade.inactive(data):
                if args.snapshot:
                    print(backup.snapshot(data))
                else:
                    if args.export_recovery_key.resolve().is_relative_to(data.parent):
                        raise ValueError("Keep the key outside CareerOS on protected offline storage")
                    backup.export_key(args.export_recovery_key)
        return
    if args.verify_update or args.rollback_package or args.check_update or args.download_update:
        from job_studio import core, update_package, desktop_updates
        folder = args.verify_update
        trust = core.ROOT / "desktop" / "update.pub"
        if not trust.is_file():
            raise ValueError("Update key unavailable. Automatic updates are disabled.")
        current = json.loads((trust.parent / "tauri.conf.json").read_text("utf8"))["version"]
        public = trust.read_text("ascii").strip()
        identity = trust.parent / "publisher.sha256"
        pin = identity.read_text("ascii").strip() if identity.is_file() else ""
        if args.check_update or args.download_update:
            import httpx
            destination = data.parent / "updates" if args.download_update else None
            with httpx.Client(timeout=20, trust_env=False, follow_redirects=False) as client:
                print(json.dumps(desktop_updates.fetch(client, public, current, destination, pin)))
            return
        desktop_updates.require_publisher(current, pin)
        publisher = None if update_package.is_beta(current) else lambda path: desktop_updates.check_publisher(path, pin)
        if args.rollback_package:
            from job_studio import upgrade
            if input("Verify previous installer and restore data only? Type RESTORE: ") != "RESTORE":
                raise ValueError("Cancelled")
            print(upgrade.rollback(data, signed_package=(args.rollback_package, public, current),
                                   publisher_check=publisher))
            return
        raw = (folder / "update.json").read_bytes()
        signature = (folder / "update.sig").read_bytes()
        info = update_package.verify(raw, signature, public, current)
        path = folder / info["file"]
        if path.is_symlink() or path.stat().st_size != info["size"] or update_package.digest(path) != info["sha256"]:
            raise ValueError("Installer content mismatch")
        if publisher:
            publisher(path)
        print("Verified package", info["version"])
        return
    if args.prepare_upgrade or args.restore_upgrade:
        from job_studio import upgrade, core
        if args.restore_upgrade:
            if input("Restore last checkpoint and archive current data? Type RESTORE: ") == "RESTORE":
                print(upgrade.rollback(data))
        else:
            config = core.ROOT / "desktop" / "tauri.conf.json"
            upgrade.prepare(data, json.loads(config.read_text("utf8"))["version"], args.prepare_upgrade)
        return
    if args.mcp or args.mcp_read_only:
        from job_studio.desktop_service import mcp
        return mcp(read_only=args.mcp_read_only)
    if args.credentials:
        return credentials()
    if args.check_forms:
        from playwright.sync_api import sync_playwright
        from job_studio.browser.forms import fill_form
        from job_studio.resume_pdf import local_browser
        with sync_playwright() as pw:
            browser = local_browser(pw)
            try:
                page = browser.new_page(offline=True)
                page.set_content('<form><label>Name<input required></label></form>')
                fill_form(page, {"first_name": "Local", "last_name": "Fixture", "answers": {}}, "")
                if page.locator("input").input_value() != "Local Fixture":
                    raise RuntimeError("Local form check failed")
                print("Offline form OK")
            finally:
                browser.close()
        return
    if args.doctor:
        import google.genai, seleniumbase, mcp.server, docx, pypdf, keyring
        if getattr(sys, "frozen", False):
            import nose
            if Path(nose.__file__).resolve() != Path(sys._MEIPASS).resolve() / "nose/__init__.py":
                raise RuntimeError("PyNose must load from replaceable Python source")
        from playwright.sync_api import sync_playwright
        from job_studio import prescore
        from job_studio.browser.worker import _session
        parent, child = multiprocessing.Pipe()
        worker = multiprocessing.get_context("spawn").Process(target=_session, args=(child, {}, data, None))
        worker.start()
        child.close()
        parent.send("cancel")
        worker.join(timeout=20)
        parent.close()
        if worker.exitcode != 0:
            if worker.is_alive():
                worker.kill()
                worker.join()
            raise RuntimeError("Application worker failed to start")
        with sync_playwright() as pw:
            if not pw.chromium.name:
                raise RuntimeError("Browser driver unavailable")
        print(json.dumps({"driver": "ok", "score": prescore.score_job(
            {"title": "Python Engineer", "company": "Fixture", "description": "Requirements: Python"},
            {"cvText": "Python", "profile": {}})["score"]}))
        return
    if args.new or args.import_from:
        print(json.dumps({"missing_cv": workspace.provision(data, args.import_from)}))
        return
    if args.retire:
        print(workspace.retire(data))
        return
    if args.reinstate:
        return workspace.reinstate(data, args.reinstate)
    if args.review:
        from job_studio.backup import HOLD
        if input("Type REVIEWED after verifying imports, CV and unknown sends: ") == "REVIEWED":
            (data / HOLD).unlink(missing_ok=True)
        return
    if sys.stdin.buffer.readline(16).strip() != b"START":
        return
    if not (data / "desktop.json").exists():
        print("SETUP", flush=True)
        wizard(data)
        if not (data / "desktop.json").exists():
            return
    from job_studio.desktop_service import run
    if run():
        raise SystemExit(42)  # Normal GUI exit with a one-shot, verified update request.


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        main()
    except Exception as exc:
        if (len(sys.argv) == 1 or sys.argv[1:] == ["--install-approved"]) and getattr(sys, "frozen", False):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"CareerOS: {exc}", "CareerOS", 16)
        raise
