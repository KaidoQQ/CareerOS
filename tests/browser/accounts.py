"""Account-mode login and revocation without the desktop launcher or real data."""
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect
from job_studio.accounts import Accounts
from job_studio.account_server import Gateway
from .support import launch_browser


def run():
    with tempfile.TemporaryDirectory() as folder:
        accounts = Accounts(folder)
        accounts.change("add", "user01", "fixture account pass")
        with Gateway(accounts) as server, sync_playwright() as pw:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                browser = launch_browser(pw)
                page = browser.new_page(viewport={"width":390, "height":844})
                page.set_default_timeout(20000)
                page.goto(f"http://127.0.0.1:{server.server_port}/#studio=ignored")
                assert not page.evaluate("sessionStorage.studioToken")
                page.on("dialog", lambda d: d.accept())
                for action in ("logout", "revoke"):
                    page.get_by_label("Имя пользователя").fill("user01")
                    page.get_by_label("Пароль", exact=True).fill("fixture account pass")
                    page.get_by_role("button", name="Войти").click()
                    expect(page.get_by_text("user01", exact=True)).to_be_visible(timeout=20000)
                    page.locator('[data-page="inbox"]').click()
                    expect(page.locator("#inbox")).to_be_visible(timeout=20000)
                    page.reload()
                    expect(page.get_by_text("user01", exact=True)).to_be_visible(timeout=20000)
                    if action == "logout":
                        page.get_by_role("button", name="Выйти", exact=True).click()
                    else:
                        accounts.change("revoke", "user01")
                    expect(page.get_by_label("Имя пользователя")).to_be_visible(timeout=20000)
                    assert not page.evaluate("sessionStorage.studioToken")
                browser.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    run()
