"""Local applicant data independent of application sessions."""
import json

from . import core

APPLICANT = {
    "first_name": "",
    "last_name": "",
    "email": "",
    "phone": "",
    "city": "",
    "country": "Poland",
    "github": "",
    "linkedin": "",
    "notice": "1 month",
    "cv_path": "",
    "salary_expectation": "",
    "hybrid_availability": "",
    "answers": {},
}


def applicant():
    path = core.DATA / "applicant.json"
    return {
        **APPLICANT,
        "answers": {},
        **(json.loads(path.read_text("utf-8")) if path.exists() else {}),
    }


def save_applicant(data):
    clean = {k: data[k] for k in APPLICANT if k in data}
    if not isinstance(clean.get("answers", {}), dict):
        raise ValueError("Answers must map exact field labels to confirmed answers")
    with core.CONFIG_LOCK:
        core.write_config(core.DATA / "applicant.json", {**applicant(), **clean})
