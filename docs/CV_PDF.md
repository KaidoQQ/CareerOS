# Vacancy CV export (C18)

The existing CV editor can start from the profile or a saved base document.
For a vacancy, open its CV, use the optional AI preview or edit the text manually,
verify all candidate facts and save the vacancy-specific copy. Generating an AI preview
uses the configured model provider. Export is local.

Proposed authenticated POST `/api/cv/pdf` request:

```json
{"owner":1,"job_id":"vacancy-id","revision":2}
```

Use the saved revision returned by `cv/read` or `cv/save`. The empty job ID selects the base CV.
Disable export for unsaved text. Stale revisions and unsaved vacancy copies are rejected.
The response contains `filename`, `revision` and `base64` (PDF bytes). Decode as
`application/pdf`. The existing DOCX export is independent.

Install the Playwright browser with `python -m playwright install chromium`.
Chromium prints A4 pages offline with JavaScript disabled. The first non-empty line is
the title, short uppercase lines are section headings. Embedded markup is printed as text.
Export does not update the profile, replace attachments or submit applications.
