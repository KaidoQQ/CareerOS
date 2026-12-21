"""Exercise only our disposable Windows preview. No user browser profile or external sites."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import psutil
from playwright.sync_api import sync_playwright, expect


def window_handle(pid, dialog=False):
    found = []
    user = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
        if owner.value == pid:
            name = ctypes.create_unicode_buffer(256)
            user.GetWindowTextW(wintypes.HWND(hwnd), name, len(name))
            if name.value.startswith("CareerOS") and (name.value == "CareerOS · Выход") == dialog:
                found.append(wintypes.HWND(hwnd))
        return True
    user.EnumWindows(visit, 0)
    return found[0] if found else None


def close_window(pid, choice=None):
    user = ctypes.windll.user32
    handle = window_handle(pid)
    if handle:
        user.PostMessageW(handle, 0x10, 0, 0)
    if choice:
        for _ in range(60):
            dialog = window_handle(pid, True)
            if dialog:
                user.PostMessageW(dialog, 0x111, choice, 0)
                time.sleep(.35)
                return
            time.sleep(.05)
        raise AssertionError("Exit dialog did not appear")


def exercise(exe, folder, measure=None):
    profile = folder.resolve() / "WebView"
    profile.mkdir()
    env = dict(os.environ, LOCALAPPDATA=str(folder), WEBVIEW2_USER_DATA_FOLDER=str(folder / "WebView"),
               WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS="--remote-debugging-port=0",
               PATH=str(Path(os.environ["SystemRoot"]) / "System32"))
    full = exe.name.lower() == "careeros.exe"
    if full:
        from unittest.mock import patch
        from job_studio import core
        env["CAREEROS_BACKUP_KEY_FILE"] = str(folder / "key")
        subprocess.run([exe.parent / "runtime/runtime.exe", "--new"], env=env, check=True)
        with patch.object(core, "DATA", folder / "CareerOS/workspace"):
            core.put(dict(title="Python Engineer", company="CompanyE8" if measure else "Fixture", location="Remote",
                          url="https://example.org/job", source="Fixture", description="Offline"))
    with sync_playwright() as pw:
        started = time.monotonic()
        proc = subprocess.Popen([exe], cwd=folder, env=env)
        process = psutil.Process(proc.pid)
        try:
            while time.monotonic() - started < 45:
                if proc.poll() is not None:
                    raise RuntimeError(f"Shell exited during startup ({proc.returncode})")
                # The runtime may be launched by a Windows broker outside the
                # shell's process tree. Match the private, fresh profile instead.
                active = profile / "EBWebView" / "DevToolsActivePort"
                if active.exists():
                    lines = active.read_text("ascii").splitlines()
                    if len(lines) == 2 and lines[0].isdigit() and lines[1].startswith("/devtools/browser/"):
                        endpoint = f"ws://127.0.0.1:{int(lines[0])}{lines[1]}"
                        break
                time.sleep(0.25)
            else:
                raise TimeoutError("Preview WebView2 not ready")
            browser = pw.chromium.connect_over_cdp(endpoint, timeout=10000)
            while not browser.contexts[0].pages and time.monotonic() - started < 45:
                browser.contexts[0].wait_for_event("page", timeout=10000)
            page = browser.contexts[0].pages[0]
            card = page.get_by_role("button", name="CompanyE8" if measure else "Python Engineer", exact=False).first
            expect(card).to_be_visible(timeout=15000)
            print("First card (s)", round(time.monotonic() - started, 2), flush=True)
            first_card = time.monotonic() - started
            card.click()
            draft = page.get_by_label("Черновик письма")
            draft.fill("Test draft in WebView2")
            page.get_by_role("button", name="Сохранить", exact=True).click()
            expect(page.get_by_text("Сохранено", exact=True)).to_be_visible()
            page.reload()
            card.click()
            expect(draft).to_have_value("Test draft in WebView2")
            if measure:
                measure(page, process, folder)
            if full:
                page.locator('[data-page="diagnostics"]').click()
                expect(page.locator(".desktop-checks")).to_contain_text("Playwright")
                page.keyboard.press("Alt+ArrowLeft")
                expect(card).to_be_visible()
                page.keyboard.press("Alt+ArrowRight")
                expect(page.locator(".desktop-checks")).to_be_visible()
                page.keyboard.press("Control+k")
                expect(page.locator("#inbox .toolbar input")).to_be_focused()
                page.locator('[data-page="settings"]').click()
                expect(page.get_by_text("Выбрать PDF…", exact=True)).to_be_visible()
                close_window(proc.pid, 2)
                assert ctypes.windll.user32.IsWindowVisible(window_handle(proc.pid))
                close_window(proc.pid, 7)
                assert not ctypes.windll.user32.IsWindowVisible(window_handle(proc.pid))
            subprocess.run([exe], cwd=folder, env=env, timeout=12, check=True)
            assert ctypes.windll.user32.IsWindowVisible(window_handle(proc.pid))
            children = process.children(recursive=True)
            assert len([p for p in children if p.name() == ("runtime.exe" if full else "preview-server.exe")]) == 1
            assert proc.poll() is None
            print("Reload and single instance OK, RSS MiB", round(sum(
                p.memory_info().rss for p in [process, *children] if p.is_running()) / 1048576, 1))
            stop = time.monotonic()
            close_window(proc.pid, 6 if full else None)
            assert proc.wait(timeout=18) == 0
            _, alive = psutil.wait_procs(children, timeout=10)
            assert not alive, [p.name() for p in alive]
            print("Exit OK, no surviving child processes")
            return first_card, time.monotonic() - stop
        finally:
            if proc.poll() is None:
                close_window(proc.pid)
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    time.sleep(1)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="CareerOS-") as tmp:
        try:
            exercise(Path(sys.argv[1]).resolve(), Path(tmp))
        finally:
            # The WebView2 broker releases the user data directory asynchronously.
            time.sleep(2)
