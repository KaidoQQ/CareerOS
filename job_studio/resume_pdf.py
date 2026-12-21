"""Print a saved CV snapshot locally, without loading external resources."""
import base64
import hashlib
import os
from html import escape

from playwright.sync_api import Error, sync_playwright

from . import resume


def document(text):
    blocks = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        tag = "h1" if not blocks else "h2" if line.isupper() and len(line) <= 56 else "p"
        blocks.append(f"<{tag}>{escape(line)}</{tag}>")
    return """<!doctype html><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <style>
    @page {size:A4; margin:18mm}
    body {margin:0; color:#192838; font:11pt/1.45 Arial,sans-serif; overflow-wrap:anywhere}
    h1,h2 {break-after:avoid; margin:0 0 6pt; font-size:21pt}
    h2 {margin-top:14pt; font-size:12pt; color:#13565d; border-bottom:1px solid #bccece}
    p {margin:0 0 5pt; white-space:pre-wrap; orphans:2; widows:2}
    </style>""" + "".join(blocks)


def render(text):
    try:
        with sync_playwright() as pw:
            desktop = os.getenv("JOB_STUDIO_DESKTOP") == "1"
            channels = ("chromium", "msedge", "chrome") if desktop else ("chromium",)
            for channel in channels:
                try:
                    browser = pw.chromium.launch(channel=channel)
                    break
                except Error:
                    if channel == channels[-1]:
                        raise
            try:
                page = browser.new_page(offline=True, java_script_enabled=False)
                page.set_content(document(text))
                return page.pdf(prefer_css_page_size=True)
            finally:
                browser.close()
    except Error as exc:
        if os.getenv("JOB_STUDIO_DESKTOP") == "1":
            raise ValueError("Для создания PDF проверьте доступность Edge, Chrome или Chromium.") from exc
        raise ValueError("Не удалось создать PDF. Проверьте Chromium (python -m playwright install chromium).") from exc


def export(owner, job_id, revision):
    cv = resume.read(owner, job_id)
    if type(revision) is not int or not revision or revision != cv["revision"]:
        raise ValueError("Откройте актуальную сохранённую версию CV.")
    suffix = "-" + hashlib.sha256(job_id.encode()).hexdigest()[:10] if job_id else ""
    return {"filename": f"CV{suffix}-v{revision}.pdf", "revision": revision,
            "base64": base64.b64encode(render(cv["text"])).decode("ascii")}
