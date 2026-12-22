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
        expect(page.locator("#panel")).to_contain_text("Kraków")
        page.locator("#search").fill("copperline")
        expect(page.locator("#rows button")).to_have_count(1)
        page.get_by_role("button", name="Letter", exact=True).click()
        page.locator("textarea").fill("Offline draft")
        page.locator("#search").fill("")
        page.locator("#rows button").first.click()
        page.get_by_role("button", name="Reply", exact=True).click()
        expect(page.locator(".content")).to_contain_text("technical interview")
        page.locator(".filters button").nth(1).click()
        expect(page.locator("#rows button")).to_have_count(2)
        page.get_by_role("button", name="Letter", exact=True).click()
        expect(page.locator("textarea")).to_have_value("Offline draft")
        page.locator("#search").fill("absent")
        expect(page.locator("#panel")).to_be_hidden()
        page.locator("#search").fill("")
        page.locator("#tour summary").nth(1).focus()
        page.keyboard.press("Enter")
        expect(page.locator("#tour details").nth(1)).to_have_attribute("open", "")
        for link in page.locator("a").all():
            target = link.get_attribute("href")
            if target.startswith("#"):
                expect(page.locator(target)).to_have_count(1)
            else:
                assert target.startswith(build.BASE)
        page.emulate_media(reduced_motion="no-preference")
        page.evaluate("window.scrollTo({top:300,behavior:'instant'})")
        page.wait_for_function("parseFloat(document.querySelector('#scene').style.getPropertyValue('--p')) > 0.3")
        page.locator("#tour").scroll_into_view_if_needed()
        expect(page.locator("#workspace")).to_be_visible()
        page.emulate_media(reduced_motion="reduce")
        # Run the guided demo end to end using only fictional data.
        def advance(label):
            page.locator('#sample, #panel').get_by_role("button", name=label, exact=True).click(timeout=5000)

        page.set_viewport_size({"width":375,"height":812})
        page.locator("#paths button").nth(1).click()
        advance("Scan vacancies")
        advance("Check best match")
        expect(page.locator("#sample")).to_contain_text("Kafka")
        advance("Preview vacancy")
        advance("Save to workspace")
        advance("Draft a letter")
        page.locator("input[name=tone]").last.check()
        advance("Generate letter")
        field = page.get_by_label("Generated letter")
        expect(field).to_be_visible()
        assert "Pineworks" in field.input_value() and "Kafka" not in field.input_value()
        field.fill("<b>Safe demo</b>")
        advance("Review draft")
        expect(page.locator(".copy")).to_have_text("<b>Safe demo</b>")
        expect(page.locator(".copy b")).to_have_count(0)
        advance("Edit again")
        expect(field).to_have_value("<b>Safe demo</b>")
        advance("Review draft")
        advance("Keep this version")
        advance("Save draft")
        advance("Check replies")
        advance("Sync sample inbox")
        advance("Open invitation")
        page.locator("input[name=slot]").last.check()
        advance("Prepare reply")
        advance("Simulate confirmation")
        advance("View in workspace")
        expect(page.locator("#panel")).to_contain_text("14:00 CET")
        page.locator("#rows button").filter(has_text="Pineworks").click()
        advance("Letter")
        expect(page.locator("#panel textarea")).to_have_value("<b>Safe demo</b>")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width":1440,"height":800})
        page.emulate_media(reduced_motion="no-preference")
        page.locator("#paths button").nth(2).click()
        advance("Generate letter")
        expect(page.locator("#sample progress")).to_be_visible()
        page.locator("#paths button").nth(3).click()
        advance("Sync sample inbox")
        expect(page.locator("#sample")).to_contain_text("One reply needs you")
        page.emulate_media(reduced_motion="reduce")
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
