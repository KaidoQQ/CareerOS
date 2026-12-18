"""Portal-specific navigation. Only semantic, visible controls are clicked."""

import re
import time
from urllib.parse import urlsplit

FORM = """() => [...document.querySelectorAll('form,[role="dialog"],[aria-modal="true"],dialog[open]')].some(e => e.getClientRects().length && (e.querySelector('input[type="file"]') || (e.querySelector('input[type="email"]') && [...e.querySelectorAll('input')].some(i=>/name|imię|nazwisko/i.test(i.name+' '+i.id+' '+i.placeholder)))))"""


class CVUploadError(ValueError):
    """The browser or the site rejected the CV before submission."""


def attach_cv(page, element, path):
    from pathlib import Path

    pending, failures = set(), []
    activity = 0

    def started(request):
        nonlocal activity
        if request.method == "PUT" or (request.method in ("POST", "PATCH", "GET") and re.search(
            r"(?:presign|upload|attachment|document|resume|/files?\b|/cv\b)", urlsplit(request.url).path, re.I
        )):
            activity += 1
            pending.add(request)

    def responded(response):
        if response.request in pending and response.status >= 400:
            failures.append(f"HTTP {response.status}")

    def failed(request):
        if request in pending:
            failures.append(request.failure or "upload connection failed")
            pending.discard(request)

    def finished(request):
        pending.discard(request)

    listeners = (("request", started), ("response", responded),
                 ("requestfinished", finished), ("requestfailed", failed))
    for event, callback in listeners:
        page.on(event, callback)

    def detach():
        for event, callback in listeners:
            page.remove_listener(event, callback)

    def verify():
        if failures or pending:
            raise CVUploadError("CV upload failed: " + (failures[0] if failures else "upload still pending"))
        if hasattr(element, "count") and not element.count():
            if not activity and not page.get_by_text(Path(path).name, exact=False).count():
                raise CVUploadError("CV upload unconfirmed: input disappeared")
            return
        reason = element.evaluate("""el => el.validationMessage ||
            (el.getAttribute('aria-invalid') === 'true' &&
             (document.getElementById(el.getAttribute('aria-errormessage'))?.textContent ||
              'site marked the attachment invalid')) ||
            (el.closest('[aria-busy="true"]') && 'upload still pending') ||
            (!el.files?.length && 'file selection cleared') || ''""")
        if reason:
            raise CVUploadError("CV upload rejected: " + reason.strip()[:200])

    try:
        element.set_input_files(path)
        # Allow debounced widgets to start, then wait for a quiet interval
        # between presign and storage requests. Keep watching until the click.
        quiet = 0
        deadline = time.monotonic() + 15
        for tick in range(150):
            before = activity
            page.wait_for_timeout(100)
            quiet = 0 if pending or before != activity else quiet + 1
            if failures or (tick >= 24 and quiet >= 10) or time.monotonic() >= deadline:
                break
        if not failures and quiet < 10:
            raise CVUploadError("CV upload failed: upload timed out")
        verify()
        vars(page).setdefault("_studio_cv_checks", []).append((verify, detach))
    except CVUploadError:
        detach()
        raise
    except Exception as exc:
        detach()
        raise CVUploadError("CV upload failed: " + type(exc).__name__) from exc


def verify_cv_before_click(page):
    checks = vars(page).pop("_studio_cv_checks", [])
    try:
        for verify, _ in checks:
            verify()
    finally:
        for _, detach in checks:
            detach()


class OpeningBlocked(ValueError):
    """Stop before a second opening click if the UI cannot be identified safely."""


class PortalBot:
    name = "Generic ATS"

    def resolve_field(self, field, person, answer):
        return answer

    open_pattern = re.compile(
        r"^(apply|apply now|apply for this job|apply for this position|aplikuj|aplikuj teraz)$",
        re.I,
    )

    def ready(self, page):
        return bool(page.evaluate(FORM))

    def prepare(self, page, progress):
        banner = page.locator("#cookiescript_injected_wrapper")
        decline = banner.get_by_text("DECLINE ALL", exact=True)
        if decline.count() == 1 and decline.is_visible():
            decline.click()
        # Consent to optional tracking is not needed for recruitment.
        for label in (
            "Reject all",
            "Reject All",
            "Decline Optional Cookies",
            "Reject optional cookies",
            "Odrzuć wszystkie",
            "Tylko niezbędne",
        ):
            button = page.get_by_role("button", name=label, exact=True)
            if button.count() == 1 and button.is_visible():
                button.click()
                break

    def prepare_form(self, page, person, progress):
        pass

    def open(self, page, progress):
        controls = page.get_by_role("button", name=self.open_pattern).or_(
            page.get_by_role("link", name=self.open_pattern)
        )
        for index in range(controls.count()):
            item = controls.nth(index)
            if item.is_visible() and item.is_enabled():
                progress(self.name + ": открываю анкету")
                item.click()
                page.wait_for_timeout(1500)
                return True
        return False


class JustJoinBot(PortalBot):
    name = "Just Join IT"

    def prepare(self, page, progress):
        # The consent widget is injected asynchronously, often after DOMContentLoaded.
        banner = page.locator("#cookiescript_injected_wrapper")
        if not banner.is_visible():
            return super().prepare(page, progress)
        button = banner.locator("#cookiescript_reject")
        if not button.count():
            button = banner.get_by_text(re.compile(r"^(decline all|reject all|odrzuć wszystkie)$", re.I))
        if button.count() != 1 or not button.is_visible():
            raise OpeningBlocked("Just Join IT: проверь настройки cookies и нажми «Продолжить».")
        progress("Just Join IT: отклоняю необязательные cookies")
        button.click(timeout=2500)
        banner.wait_for(state="hidden", timeout=3500)

    def ready(self, page):
        return super().ready(page) or bool(page.evaluate("""() =>
            [...document.querySelectorAll('input[type=email]')].some(email => {
                if (!email.getClientRects().length) return false;
                for(let p=email.parentElement;p && p!==document.body;p=p.parentElement) {
                    if (p.innerText.includes('You apply for') && p.querySelector('button')) return true;
                }
                return false;
            })"""))

    def opening_control(self, page, progress):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        # Test actionability without clicking. Do not retry an actual click.
        for _ in range(2):
            self.prepare(page, progress)
            if self.ready(page):
                return None
            controls = page.get_by_role("button", name=self.open_pattern).or_(
                page.get_by_role("link", name=self.open_pattern))
            count = controls.count()
            for index in range(min(count, 4)):
                item = controls.nth(index)
                if not item.is_visible() or not item.is_enabled():
                    continue
                try:
                    item.click(trial=True, timeout=1500)
                except PlaywrightTimeout:
                    if page.locator("#cookiescript_injected_wrapper").is_visible():
                        break
                    continue
                if self.ready(page):
                    return None
                if item.evaluate("""e=>!!e.closest('form,dialog,[role=dialog],[aria-modal=true]')"""):
                    raise OpeningBlocked("Just Join IT: кнопка внутри формы. Проверь её вручную.")
                return item.element_handle(timeout=1500)
            if not count:
                page.wait_for_timeout(500)
        raise OpeningBlocked("Just Join IT: кнопка Apply недоступна. Убери перекрывающее окно или открой анкету вручную.")

    def open(self, page, progress):
        item = self.opening_control(page, progress)
        if item is None:
            return True
        previous = page.url
        tabs = set(page.context.pages)
        progress("Just Join IT: открываю анкету")
        item.click(timeout=5000)
        for _ in range(32):
            if page.is_closed() or set(page.context.pages) - tabs or page.url != previous or self.ready(page):
                return True
            page.wait_for_timeout(250)
        raise OpeningBlocked("Just Join IT: после Apply форма не появилась. Проверь вкладки и открой анкету вручную.")


class NoFluffBot(PortalBot):
    name = "No Fluff Jobs"
    open_pattern = re.compile(
        r"^(apply|apply now|apply with cv|apply for this job|aplikuj|aplikuj teraz|aplikuj z cv)$",
        re.I,
    )


class TraffitBot(PortalBot):
    name = "Traffit"

    def ready(self, page):
        return bool(
            page.locator("input[type=email]:visible").count()
            and page.locator("input[type=file]").count()
        )


class AshbyBot(PortalBot):
    name = "Ashby"

    def ready(self, page):
        return super().ready(page) or bool(
            "/application" in page.url
            and page.locator("input[type=email]:visible").count()
        )

    open_pattern = re.compile(
        r"^(apply|apply now|apply for this job|application)$", re.I
    )

    def open(self, page, progress):
        tab = page.get_by_role("tab", name="Application", exact=True)
        if (
            tab.count() == 1
            and tab.is_visible()
            and tab.get_attribute("aria-selected") != "true"
        ):
            progress("Ashby: открываю вкладку Application")
            tab.click()
            page.wait_for_timeout(1000)
            return True
        return super().open(page, progress)


class WorkableBot(PortalBot):
    name = "Workable"
    open_pattern = re.compile(
        r"^(apply|apply now|apply for this job|apply for this position|apply to this job)$",
        re.I,
    )


class PeopleForceBot(PortalBot):
    name = "PeopleForce"
    open_pattern = re.compile(
        r"^(apply|apply now|apply for position|apply for this position|aplikuj|aplikuj teraz)$",
        re.I,
    )


class RecruitifyBot(PortalBot):
    name = "Recruitify"

    def prepare_form(self, page, person, progress):
        page.locator(".form-group").evaluate_all(
            "groups=>groups.forEach(g=>{const label=g.querySelector(':scope > label');if(label){g.querySelectorAll('input,textarea,select').forEach(e=>e.setAttribute('data-job-studio-label',label.innerText))}})"
        )


class ERecruiterBot(PortalBot):
    name = "eRecruiter"

    def resolve_field(self, field, person, answer):
        """Use only confirmed facts and a unique option on the current form."""
        from .form_answers import normal
        label = normal(field["label"])
        if label == "od kiedy możesz rozpocząć pracę?" and not answer:
            answer = person.get("notice")
        if field["type"] not in ("portal-select", "select-one") or not answer:
            return answer
        aliases = {normal(answer)}
        if label == "kraj" and aliases & {"poland", "polska"}:
            aliases.update(("poland", "polska"))
        if label == "od kiedy możesz rozpocząć pracę?" and aliases & {"1 month", "1 miesiąc", "1 miesiac"}:
            aliases.update(("1 month", "1 miesiąc", "1 miesiac", "za miesiąc"))
        matches = [option for option in field["options"] if normal(option) in aliases]
        return matches[0] if len(matches) == 1 else None

    def prepare_form(self, page, person, progress):
        files = page.locator("input[type=file]")
        if files.count() == 1:
            files.evaluate("e=>e.setAttribute('data-job-studio-label','CV')")
        buttons = page.locator('button[data-test-id^="Select-"]')
        for i in range(buttons.count()):
            button = buttons.nth(i)
            if not button.is_visible():
                continue
            button.evaluate("e=>e.setAttribute('data-job-studio-select','true')")
            if button.inner_text().strip() not in ("Select", "Wybierz"):
                continue
            button.click()
            options = page.locator("[role=option]:visible")
            from playwright.sync_api import TimeoutError as PlaywrightTimeout
            try:
                options.first.wait_for(state="visible", timeout=5000)
                labels = options.all_inner_texts()
            except PlaywrightTimeout:
                continue
            finally:
                page.keyboard.press("Escape")
            button.evaluate(
                "(e,options)=>e.setAttribute('data-job-studio-options',JSON.stringify(options.filter(x=>!['Select','Wybierz'].includes(x))))",
                labels,
            )


def bot_for(url):
    host = (urlsplit(url).hostname or "").lower()
    for domain, cls in [
        ("recruitify.ai", RecruitifyBot),
        ("erecruiter.pl", ERecruiterBot),
        ("justjoin.it", JustJoinBot),
        ("nofluffjobs.com", NoFluffBot),
        ("traffit.com", TraffitBot),
        ("ashbyhq.com", AshbyBot),
        ("workable.com", WorkableBot),
        ("peopleforce.io", PeopleForceBot),
    ]:
        if host == domain or host.endswith("." + domain):
            return cls()
    return PortalBot()


def diagnostics(page):
    """Visible controls only; excludes values, scripts, cookies and hidden tokens."""
    return page.evaluate(
        """() => ({title:document.title,controls:[...document.querySelectorAll('button,a,input,textarea,select,[role="tab"],[role="checkbox"]')].filter(e=>e.getClientRects().length).map(e=>({tag:e.tagName,role:e.getAttribute('role'),type:e.type,label:(e.innerText||e.getAttribute('aria-label')||[...(e.labels||[])].map(l=>l.innerText).join(' ')||e.getAttribute('placeholder')||e.name||'').slice(0,350),disabled:!!e.disabled})).filter(e=>e.label||['INPUT','TEXTAREA','SELECT'].includes(e.tag)).slice(-60)})"""
    )
