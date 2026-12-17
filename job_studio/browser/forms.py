"""Inspect and populate a single form. No submission or attempt state transitions."""
import hashlib
import re
from pathlib import Path
from urllib.parse import urlsplit

from ..form_answers import answer_for, confirmed_answers, normal
from ..site_bots import CVUploadError, attach_cv, bot_for

SUCCESS = re.compile(
    r"^(application received|application submitted|thank you for applying[!.]?|your application has been sent to .+|your application has been received.*|your application has been submitted.*|dziękujemy za aplikację[!.]?|dziękujemy za przesłanie aplikacji[!.]?)$",
    re.I,
)


FIELDS = """() => [...(document.querySelector('[data-job-studio-scope]')||document).querySelectorAll('input,textarea,select,[contenteditable="true"],[role="combobox"],button[data-job-studio-select]')]
.filter(e => (e.type==='file' || e.getClientRects().length) && !e.disabled && (!['hidden','submit','button','reset'].includes(e.type)||e.hasAttribute('data-job-studio-select')))
.map((e,i)=>{
 e.setAttribute('data-job-studio-field',String(i));
 let label=e.getAttribute('data-job-studio-label')||[...(e.labels||[])].map(l=>l.innerText).join(' ');
 if(!label && e.hasAttribute('data-job-studio-select')) label=e.parentElement.querySelector('label')?.innerText||'';
 if(!label && e.getAttribute('aria-labelledby')) label=e.getAttribute('aria-labelledby').split(' ').map(id=>document.getElementById(id)?.innerText||'').join(' ');
 label=label||e.getAttribute('aria-label')||e.getAttribute('placeholder')||'';
 if(!label && e.isContentEditable) label=e.closest('.form-group,.field,.input')?.querySelector('label')?.innerText||'Cover letter';
 if(!label) label=e.name||e.id||'';
 let choiceId="", group="", groupId="";
 if (e.type==="radio" || e.type==="checkbox") {
   // A replacement node (including an identically labelled question on a later
   // page) must be confirmed again. Reordering the same nodes keeps their IDs.
   const ids=window.__studioChoiceIds ??= new WeakMap();
   const token=node=>{
     if (!ids.has(node)) ids.set(node, crypto.randomUUID());
     return ids.get(node);
   };
   const box=e.closest('fieldset,[role="radiogroup"],[role="group"]');
   group=box?.querySelector("legend")?.innerText || box?.getAttribute("aria-label") || e.name || e.id || "";
   groupId=e.type==="radio" && e.name ? JSON.stringify([token(e.form||document),e.name]) : "";
   choiceId=JSON.stringify([token(e),groupId,group,e.name,e.id,e.value,label,location.href]);
 }
 return {index:i,choiceId,group,groupId,label:label.trim(),type:e.hasAttribute('data-job-studio-select')?'portal-select':e.type||e.getAttribute('role')||e.tagName.toLowerCase(),
 required:e.required||e.getAttribute('aria-required')==='true'||label.includes('*'),value:e.tagName==='SELECT'&&!e.selectedOptions[0]?.textContent.trim()?'':e.hasAttribute('data-job-studio-select')?(['Select','Wybierz'].includes(e.innerText.trim())?'':e.innerText.trim()):('value' in e ? e.value : e.innerText)||'',checked:!!e.checked,
 groupChecked:e.type==='radio' && !!e.name && [...document.querySelectorAll('input[type=radio]')].some(r=>r.form===e.form && r.name===e.name && r.checked),
 options:e.hasAttribute('data-job-studio-options')?JSON.parse(e.getAttribute('data-job-studio-options')):e.tagName==='SELECT'?[...e.options].filter(o=>o.value).map(o=>o.textContent.trim()):[],
 invalid:e.getAttribute('aria-invalid')==='true',fileCount:e.files?.length||0};
})"""


def active_form(page):
    """Prefer the visible application dialog over background job/search controls."""
    found = page.evaluate("""() => {
        document.querySelectorAll('[data-job-studio-scope]').forEach(e=>e.removeAttribute('data-job-studio-scope'));
        const visible=e=>e.getClientRects().length && getComputedStyle(e).visibility!=='hidden';
        const dialogs=[...document.querySelectorAll('[role="dialog"],[aria-modal="true"],dialog[open]')].filter(visible);
        let root=dialogs.reverse().find(e=>e.querySelector('input,textarea'));
        if(!root) root=[...document.querySelectorAll('form')].filter(visible).find(e=>e.querySelector('input[type="file"]') || (e.querySelector('input[type="email"]') && [...e.querySelectorAll('input')].some(i=>/name|imię|nazwisko/i.test(i.name+' '+i.id+' '+i.placeholder))));
        if(!root && location.hostname==='justjoin.it') {
            const email=[...document.querySelectorAll('input[type="email"]')].find(visible);
            for(let p=email?.parentElement;p && p!==document.body;p=p.parentElement){
                if(p.innerText.includes('You apply for') && p.querySelector('button')){root=p;break;}
            }
        }
        if(root){root.setAttribute('data-job-studio-scope','true');return true;}
        return false;
    }""")
    return page.locator("[data-job-studio-scope]") if found else page


def prepare_embedded_form(page, scope, person, draft, progress):
    """Reveal optional letter and attach the CV in Just Join IT's native dialog."""
    if urlsplit(page.url).hostname != "justjoin.it":
        return
    if (
        draft
        and not scope.locator("textarea:visible,[contenteditable=true]:visible").count()
    ):
        toggle = scope.get_by_text("Attach a message for the employer", exact=True)
        if toggle.count() == 1 and toggle.is_visible():
            progress("Открываю поле сообщения работодателю")
            switch_input = (
                toggle.locator("..").locator("..").locator("input[type=checkbox]")
            )
            try:
                if switch_input.count() == 1:
                    switch_input.check(timeout=2500)
                else:
                    toggle.click(timeout=2500)
            except Exception:
                bot_for(page.url).prepare(page, progress)
                if switch_input.count() == 1:
                    switch_input.check(timeout=2500)
                else:
                    toggle.click(timeout=2500)
            try:
                scope.locator(
                    "textarea:visible,[contenteditable=true]:visible"
                ).first.wait_for(state="visible", timeout=2500)
            except Exception:
                # Some portal layouts render the text separately from the actual switch.
                bot_for(page.url).prepare(page, progress)
                switch = scope.get_by_role("switch")
                if switch.count() == 1 and not switch.is_checked():
                    switch.check()
                else:
                    nearby = toggle.locator("..").locator("input[type=checkbox]")
                    if nearby.count() == 1:
                        nearby.check()
                if not scope.locator(
                    "textarea:visible,[contenteditable=true]:visible"
                ).count():
                    progress(
                        "Поле письма не открылось; продолжаю с CV, если письмо необязательно"
                    )
            scope = active_form(page)
    # The native modal calls its CV field "Add document", without a Resume label.
    upload = scope.get_by_text("Add document", exact=True)
    if upload.count() == 1 and upload.is_visible():
        if scope.get_by_text(Path(person["cv_path"]).name, exact=False).count():
            return
        progress("Загружаю CV в окно Just Join IT")
        files = scope.locator("input[type=file]")
        if files.count() == 1:
            if not files.input_value():
                attach_cv(page, files, person["cv_path"])
        else:
            try:
                with page.expect_file_chooser(timeout=5000) as chooser:
                    upload.click()
            except Exception as exc:
                raise CVUploadError("CV upload dialog failed: " + type(exc).__name__) from exc
            attach_cv(page, chooser.value.element, person["cv_path"])
        progress("CV передано форме Just Join IT")


def is_success(page):
    # Job descriptions containing a polite closing are not a confirmation.
    if re.search(r"/(thankyou|thank-you|careers-thanks)(/|$)", urlsplit(page.url).path, re.I):
        return True
    return any(
        SUCCESS.fullmatch(line.strip())
        for line in page.locator("body").inner_text().splitlines()
    )


def choice_id(field):
    return hashlib.sha256(field["choiceId"].encode()).hexdigest()[:32]


def fill_form(page, person, draft, on_progress=None, *, choices=(), pending=None, portal=None):
    progress = on_progress or (lambda message: None)
    missing = []
    marked = page.locator("[data-job-studio-scope]")
    scope = marked if marked.count() else page
    fields = page.evaluate(FIELDS)
    confirmed = confirmed_answers(person)
    has_surname = any(
        normal(f.get("label", "")) in ("surname", "last name", "lastname", "nazwisko")
        for f in fields
    )
    selected_groups = set()
    required_groups = {f["groupId"] for f in fields if f.get("groupId") and f["required"]}
    # Apply confirmed options before evaluating other required members of the group.
    fields.sort(key=lambda f: not (f.get("choiceId") and choice_id(f) in choices))
    for field in fields:
        element = scope.locator(f'[data-job-studio-field="{field["index"]}"]')
        kind = field["type"]
        if kind == "file":
            if field["fileCount"]:
                continue
            # Additional attachments/portfolios are not silently replaced by a CV.
            label = normal(field["label"])
            if any(w in label for w in ("cv", "resume", "życiorys")):
                progress("Прикрепляю CV: " + field["label"])
                attach_cv(page, element, person["cv_path"])
                progress("CV прикреплено")
            elif field["required"]:
                missing.append(field["label"] or "Additional attachment")
            continue
        if kind in ("checkbox", "radio"):
            group = field.get("groupId")
            if field["checked"] or field.get("groupChecked") or group in selected_groups:
                continue
            qid = choice_id(field) if field.get("choiceId") else None
            if qid in choices:
                try:
                    # Use an element handle so a re-render cannot redirect the click.
                    handle = element.element_handle(timeout=2500)
                    if handle and handle.evaluate(
                        "(el, id) => window.__studioChoiceIds.get(el) === JSON.parse(id)[0]", field["choiceId"]
                    ):
                        handle.check(timeout=2500)
                        if handle.is_checked():
                            if group:
                                selected_groups.add(group)
                            continue
                except Exception:
                    progress("Нужно подтвердить согласие в браузере: " + field["label"])
            elif not (field["required"] or group in required_groups or (
                urlsplit(page.url).hostname == "justjoin.it"
                and "creating an account" in normal(field["label"])
            )):
                continue
            label = field["label"] or "Проверьте поле в браузере"
            missing.append(label)
            if pending is not None and qid:
                pending.append(dict(id=qid, label=label, kind=kind, group=group,
                                    context=field.get("group", ""), options=[]))
            continue
        if field["value"].strip() and (
            normal(field["label"]) not in confirmed
            or str(confirmed[normal(field["label"])]) == field["value"].strip()
        ):
            continue
        answer = answer_for(field, person, draft, confirmed=confirmed)
        if portal is not None:
            answer = portal.resolve_field(field, person, answer)
        if normal(field["label"]) == "name" and not has_surname and "name" not in confirmed:
            answer = (person["first_name"] + " " + person["last_name"]).strip()
        if answer is not None and str(answer).strip():
            try:
                progress("Заполняю: " + field["label"])
                if kind in ("select-one", "select-multiple"):
                    element.select_option(label=str(answer))
                elif kind == "portal-select":
                    element.click()
                    page.get_by_role("option", name=str(answer), exact=True).click()
                elif kind == "combobox":
                    missing.append(field["label"])
                else:
                    element.fill(str(answer))
                progress("Поле обработано: " + field["label"])
            except Exception as exc:
                progress(
                    "Не удалось заполнить: "
                    + field["label"]
                    + " ("
                    + type(exc).__name__
                    + ")"
                )
                missing.append(field["label"])
        elif field["required"]:
            missing.append(field["label"] or "Required unlabelled field")
    # Includes custom validation; does not submit or dispatch synthetic clicks.
    invalid = scope.locator(
        "input:invalid,select:invalid,textarea:invalid"
    )
    if any(invalid.nth(i).is_visible() for i in range(invalid.count())) and not missing:
        missing.append("Check required fields and formatting in the browser")
    return missing
