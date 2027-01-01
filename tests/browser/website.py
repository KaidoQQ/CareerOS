"""Public page keyboard, responsive and download checks on synthetic data."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright, expect
from tests.browser.support import launch_browser
from tests.test_website import sample
from website import build


def check_fonts(page):
    loaded = page.evaluate("""async () => {
        await document.fonts.ready;
        return Array.from(document.fonts, font => [font.family, font.status]);
    }""")
    assert dict(loaded) == {name: "loaded" for name in ("Manrope", "Bricolage Grotesque", "Unbounded")}, loaded


def run():
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = launch_browser(pw)
        page = browser.new_page(reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        out = Path(tmp)
        build.build(out)
        url = (out / "index.html").as_uri()
        # Capture the source and aspect ratio of the actual texture upload.
        page.add_init_script("""
            const paint = CanvasRenderingContext2D.prototype.drawImage;
            CanvasRenderingContext2D.prototype.drawImage = function(image, ...args) {
                if (image === document.getElementById("brand") && args.length === 4) {
                    window.brandRatio = args[2] / args[3];
                }
                return paint.call(this, image, ...args);
            };
        """)
        page.goto(url)
        for view in ("pay", "trends", "roadmap", "skills"):
            option = page.locator(f'[data-view="{view}"]')
            option.press("Enter")
            expect(option).to_have_attribute("aria-pressed", "true")
            expect(page.locator(".insights a")).to_have_attribute("href", re.compile(f".*{view}[.]png$"))
            page.locator(".insights img").evaluate("img => img.decode()")
        page.goto("about:blank")
        page.goto(url)
        check_fonts(page)
        tour = page.locator("#film video")
        expect(tour).to_have_attribute("preload", "none")
        expect(tour.locator("track")).to_have_attribute("srclang", "en")
        assert tour.evaluate("v => v.controls && !v.autoplay")
        assert page.evaluate("""() => {
            const logo = document.getElementById("brand");
            if (!logo.naturalWidth) return false;
            if (!document.createElement("canvas").getContext("webgl")) {
                return document.querySelector(".fallback img").src === logo.src;
            }
            return document.getElementById("dial").classList.contains("ready") &&
                window.brandRatio === logo.naturalWidth / logo.naturalHeight;
        }""")
        expect(page.get_by_text("Windows release in preparation")).to_be_visible()
        expect(page.locator('#download a[href="beta.html"]')).to_contain_text("Downloads not open yet")
        expect(page.locator("a[href$='.exe']")).to_have_count(0)
        page.keyboard.press("Tab")
        expect(page.locator(".skip")).to_be_focused()
        requirement = page.locator('#download a[href="#requirements"]')
        requirement.focus()
        page.keyboard.press("Enter")
        expect(page.locator("#requirements p").first).to_be_visible()
        expect(page.locator("#requirements")).to_contain_text("14.38.33126")
        feedback = page.locator("#feedback")
        expect(feedback.get_by_role("link")).to_have_count(4)
        expect(feedback).to_contain_text("Posts are public")
        for link in feedback.get_by_role("link").all():
            assert link.get_attribute("href").startswith(build.BASE + "/")
        feedback.get_by_role("link", name="Share feedback").focus()
        page.keyboard.press("Tab")
        expect(feedback.get_by_role("link", name="Read feedback")).to_be_focused()
        notice = page.locator("#privacy-notice summary")
        notice.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_text("Retention and deletion", exact=True)).to_be_visible()
        for width in (320,375,480,768,900,1440):
            page.set_viewport_size({"width":width,"height":800})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        notice.click()
        stage = page.locator(".stages button").last
        stage.focus()
        page.keyboard.press("Enter")
        expect(page.locator("#role-preview article:visible")).to_contain_text("Thursday")
        page.emulate_media(reduced_motion="reduce")
        page.locator(".stages button").first.click()
        expect(page.locator("#role-preview article:visible")).to_contain_text("Remote")
        page.emulate_media(reduced_motion="no-preference")
        for link in page.locator("a").all():
            target = link.get_attribute("href")
            if target.startswith("#"):
                expect(page.locator(target)).to_have_count(1)
            elif target == "beta.html":
                beta = browser.new_page(reduced_motion="reduce")
                beta.goto((out / target).as_uri())
                expect(beta.locator("main")).to_contain_text("no public beta download")
                assert set(beta.locator("a").evaluate_all("links => links.map(a => a.getAttribute('href'))")) == {"index.html", "demo.html"}
                assert beta.locator("script,form,[download]").count() == 0
                expect(beta.get_by_role("button", name="Download for Windows")).to_be_disabled()
                expect(beta.locator("#beta-wait")).to_be_visible()
                for width in (320, 360, 860, 900, 1280, 1860):
                    beta.set_viewport_size({"width": width, "height": 800})
                    assert beta.evaluate("document.documentElement.scrollWidth <= innerWidth")
                beta.close()
            elif target in build.SHOTS:
                assert (out / target).is_file()
            elif target.startswith("demo.html"):
                assert link.get_attribute("target") is None
            else:
                assert target.startswith(build.BASE + "/") or target == build.BASE or target in {
                    "https://developer.microsoft.com/microsoft-edge/webview2/",
                    "https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist",
                }
        page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
        page.emulate_media(reduced_motion="no-preference")
        page.wait_for_function("() => angle > 0")
        page.evaluate("window.scrollTo({top:300,behavior:'instant'})")
        page.wait_for_function("() => boost > 0.05")
        page.wait_for_function("() => angle > 0.3")
        expect(page.locator("#scene")).to_have_attribute("style", re.compile(r"--p:\s*0\.[3-9]"))
        page.locator("#tour").scroll_into_view_if_needed()
        expect(page.locator("#workspace")).to_have_count(0)
        page.evaluate("window.scrollTo({top:document.body.scrollHeight,behavior:'instant'})")
        page.wait_for_function("() => !visible && !frame")
        page.emulate_media(reduced_motion="reduce")
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_function("() => angle === 0 && boost === 0 && !frame")
        # Exercise the same motion and original brand artwork without a WebGL context.
        fallback = browser.new_page(viewport={"width":390, "height":844}, device_scale_factor=2)
        fallback.add_init_script("HTMLCanvasElement.prototype.getContext = () => null")
        fallback.goto(url)
        fallback.wait_for_function("() => document.querySelector('.fallback').style.transform.startsWith('rotate(-')")
        assert fallback.locator(".fallback img").evaluate("img => img.src === document.querySelector('#brand').src")
        fallback.emulate_media(reduced_motion="reduce")
        fallback.wait_for_function("() => !frame && angle === 0")
        fallback.close()
        # Check all entry points and both return paths in a single tab.
        assert not re.search("[↗→↓←↻]", page.locator("body").inner_text())
        page.locator('nav a[href="demo.html"]').click()
        expect(page.locator("#paths")).to_be_visible()
        assert page.context.pages == [page]
        page.go_back()
        expect(page.locator("#scene")).to_be_visible()
        page.locator('#tour a[href^="demo.html"]').click()
        page.get_by_role("link", name="Back to site").click()
        expect(page.locator("#scene")).to_be_visible()
        assert page.context.pages == [page]
        page.locator(".actions .button").click()
        assert page.context.pages == [page]
        expect(page.locator("#sample h3")).to_have_text("What are you looking for?")
        assert page.evaluate("window.opener === null")
        check_fonts(page)
        page.locator("#paths button").first.click()
        for width in (320,375,480,768,900,1440):
            page.set_viewport_size({"width":width,"height":800})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(page.locator("#panel")).to_contain_text("Toronto")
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
        page.locator("#studio summary").nth(1).focus()
        page.keyboard.press("Enter")
        expect(page.locator("#studio details").nth(1)).to_have_attribute("open", "")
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
        expect(page.locator("#panel")).to_contain_text("14:00 ET")
        page.locator("#rows button").filter(has_text="Pineworks").click()
        advance("Letter")
        expect(page.locator("#panel textarea")).to_have_value("<b>Safe demo</b>")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width":1440,"height":800})
        page.emulate_media(reduced_motion="no-preference")
        page.locator("#paths button").nth(2).click()
        advance("Generate letter")
        expect(page.get_by_role("progressbar")).to_be_visible()
        expect(page.get_by_role("progressbar")).to_have_attribute(
            "aria-valuenow", re.compile(r"^(?:[1-9]|[12][0-9]|3[012])$"), timeout=3500
        )
        page.locator("#paths button").nth(3).click()
        advance("Sync sample inbox")
        expect(page.locator("#sample")).to_contain_text("One reply needs you")
        page.emulate_media(reduced_motion="reduce")
        assert not re.search("[↗→↓←↻]", page.locator("body").inner_text())
        page.locator(".back").click()
        expect(page.locator("#scene")).to_be_visible()
        assert page.context.pages == [page]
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
        from tests.test_beta_delivery import fixture
        from unittest.mock import patch
        with TemporaryDirectory() as tmp_beta:
            public, version, _, record, pin = fixture(Path(tmp_beta))
            render = build.beta_access
            with patch.object(build, "beta_access", wraps=lambda data, key, digest, **kw: render(data, public, digest, **kw)):
                build.build(out, beta_record=record, beta_pin=pin)
            feed = (out / "beta-update.json").read_text()
            assert "manifest" in feed and "signature" in feed and "folder" not in feed
            page.goto((out / "index.html").as_uri())
            page.get_by_role("link", name="Download the beta by invitation").click()
            expect(page.locator("main")).to_contain_text(version)
            expect(page.get_by_role("link", name="Open private download")).to_have_attribute(
                "href", "https://drive.google.com/drive/folders/syntheticFolder1234567890")
            for width in (360, 1280):
                page.set_viewport_size({"width": width, "height": 800})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            from website import invite
            import io
            origin = "https://beta.example.workers.dev"
            prepare = invite.prepare
            with patch("urllib.request.build_opener") as opener, patch.object(
                    invite, "prepare", lambda url, key, feed: prepare(url, public, feed)):
                opener.return_value.open.return_value = io.BytesIO(record.encode())
                build.build(out, worker=origin)
                assert 'id="request-open"' not in (out / "beta.html").read_text("utf8")
                ready = io.BytesIO(record.encode())
                ready.headers = {"X-CareerOS-Applications":"1"}
                opener.return_value.open.return_value = ready
                build.build(out, worker=origin)
            site = "https://test.example"
            page.route(site + "/**", lambda route: route.fulfill(path=out / route.request.url.split("/")[-1].split("?")[0]))

            counts = []

            def serve(route):
                req = route.request
                assert req.headers["origin"] == site
                assert "?" not in req.url
                headers = {"Access-Control-Allow-Origin": site}
                if req.url.endswith("/counts"):
                    assert "referer" not in req.headers and "cookie" not in req.headers
                    counts.append(req.post_data)
                    route.fulfill(status=204, headers=headers)
                elif req.url.endswith("/applications"):
                    assert req.post_data_json["source"] == "other"
                    assert req.post_data_json["name"] == "Taylor"
                    assert req.post_data_json["consent"] is True
                    route.fulfill(status=202, headers=headers)
                elif req.url.endswith("/exchange"):
                    route.fulfill(json={"ticket": "a" * 64}, headers=headers)
                else:
                    assert req.post_data == "ticket=" + "a" * 64
                    route.fulfill(body=b"demo", headers={"Content-Disposition":"attachment; filename=demo.exe"})

            page.route(origin + "/**", serve)
            assert "counts.js" not in (out / "demo.html").read_text("utf8")
            page.goto(site + "/index.html?utm_source=linkedin&private=discard", wait_until="networkidle")
            expect(page.locator('#download a[href*="beta.html"]')).to_have_attribute(
                "href", re.compile(r".*beta.html[?]utm_source=linkedin$"))
            page.locator("nav a[href='demo.html']").click()
            page.wait_for_load_state("networkidle")
            assert counts == ["home:linkedin", "demo_click:linkedin"], counts
            page.goto(site + "/beta.html?metrics=off", wait_until="networkidle")
            assert len(counts) == 2
            assert page.locator("#request-beta").get_attribute("data-source") is None
            page.goto(site + "/beta.html?utm_source=private-text", wait_until="networkidle")
            assert counts[-1] == "beta:other"
            page.goto(site + "/beta.html")
            for width in (360, 1280):
                page.set_viewport_size({"width":width,"height":800})
                page.get_by_text("Private Download", exact=True).first.click()
                expect(page.locator("#invite").get_by_label("Email")).to_be_focused()
                assert page.evaluate("document.querySelector('dialog').scrollWidth <= innerWidth")
                page.keyboard.press("Escape")
            page.set_viewport_size({"width":360,"height":700})
            page.locator("#request-open").click()
            page.get_by_label("Name or nickname").fill("Taylor")
            page.get_by_label("Contact email").fill("demo@example.org")
            page.locator("#request-beta textarea").fill("Testing job filters")
            page.locator("#request-beta input[type=checkbox]").check()
            assert page.locator("#request-beta").evaluate("el=>el.scrollWidth<=el.clientWidth")
            page.get_by_role("button", name="Request invitation").click()
            expect(page.locator("#request-beta [role=status]")).to_contain_text("Request received")
            page.keyboard.press("Escape")
            page.locator("#invite-open").click()
            page.locator("#invite").get_by_label("Email").fill("demo@example.org")
            page.get_by_label("Invitation code").fill("a"*32)
            with page.expect_download(timeout=6000) as pending:
                page.get_by_role("button", name="Download for Windows").click()
            assert pending.value.path().read_bytes() == b"demo"
            assert page.url == site + "/beta.html"
        browser.close()


if __name__ == "__main__":
    run()
