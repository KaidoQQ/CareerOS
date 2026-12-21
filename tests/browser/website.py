"""Public page keyboard, responsive and download checks on synthetic data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright, expect
from tests.browser.support import launch_browser
from tests.test_website import sample
from website import build


def run():
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = launch_browser(pw)
        page = browser.new_page(reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        out = Path(tmp)
        build.build(out)
        url = (out / "index.html").as_uri()
        page.goto(url)
        expect(page.get_by_text("Windows release in preparation")).to_be_visible()
        expect(page.locator("a[href$='.exe']")).to_have_count(0)
        page.keyboard.press("Tab")
        expect(page.locator(".skip")).to_be_focused()
        for width in (320,375,480,768,900,1440):
            page.set_viewport_size({"width":width,"height":800})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#tour summary").nth(1).focus()
        page.keyboard.press("Enter")
        expect(page.locator("#tour details").nth(1)).to_have_attribute("open", "")
        for link in page.locator("a").all():
            target = link.get_attribute("href")
            if target.startswith("#"):
                expect(page.locator(target)).to_have_count(1)
            else:
                assert target.startswith(build.BASE)
        release, data, key = sample()
        info = build.stable(release, lambda asset: data[asset["name"]], key)
        build.build(out, info)
        page.reload()
        link = page.get_by_role("link", name="Download for Windows")
        expect(link).to_have_attribute("href", info[1])
        page.route(info[1], lambda route: route.fulfill(body=b"demo", headers={"Content-Disposition":"attachment; filename=demo.exe"}))
        with page.expect_download(timeout=6000) as pending:
            link.click()
        assert pending.value.path().read_bytes() == b"demo"
        browser.close()


if __name__ == "__main__":
    run()
