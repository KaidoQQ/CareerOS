"""On-demand Career-Ops advisory. Only the local subprocess sees the profile."""

import json
import threading
from functools import lru_cache
import re
import subprocess
import sys
from pathlib import Path

from . import core
from .applicant_profile import applicant

SCRIPT = core.ROOT / "integrations" / "career-ops" / "score.mjs"


# Skills listed for a training position may be the curriculum itself.
TRAINING_TITLE = re.compile(
    r"\b(interns?|internships?|trainees?|apprentices?(?:hips?)?|staż(?:ysta|ystka|yści)?|"
    r"praktyk(?:ant(?:ka)?|i))\b", re.IGNORECASE,
)


def deferral_reason(job, inputs):
    """Return a short explanation only when the bulk draft should be deferred."""
    if TRAINING_TITLE.search(job["title"]):
        return None
    return scored_deferral(job, score_job(job, inputs), inputs)


def mismatch(job, inputs):
    """Only explicit contradictions. Do not infer relocation or level from missing data."""
    title = job["title"].casefold()
    text = (job.get("description") or "").casefold()
    profile = inputs.get("cvText", "").casefold()
    roles = inputs.get("profile", {}).get("target_roles", {}).get("primary", [])
    targets = " ".join(roles).casefold()
    senior = r"^(?:senior|staff|principal|lead|sr\.?)\b"
    if (re.match(senior, title) and re.match(r"^(?:junior|entry[- ]level|student)\b", profile.strip())
            and not any(re.match(senior, r.casefold()) for r in roles)
            and not re.search(r"\b(?:or junior|all levels|junior to senior|junior candidates welcome)\b", text)):
        return "seniority mismatch"
    if (re.search(r"\b(?:cannot relocate|unable to relocate|no relocation possible)\b", profile)
            and re.search(r"\b(?:relocation (?:is )?mandatory|must relocate|on[- ]site in another country)\b", text)
            and not re.search(r"\b(?:remote option|remote possible|fully remote|no relocation required|relocation is optional)\b", text)):
        return "relocation required"
    if (re.search(r"\b(?:developer|engineer|programmer)\b", targets)
            and re.fullmatch(r"(?:payroll|accounting|retail|sales|human resources) (?:manager|clerk|assistant)",title)
            and not any(term in targets for term in title.split())
            and not re.search(r"\b(?:python|sql|automation|software|data analysis)\b", text)):
        return "occupation outside target roles"
    return None


def design_mismatch(job, inputs):
    """Distinguish design-led roles from engineering roles that mention design."""
    roles = inputs.get("profile", {}).get("target_roles", {}).get("primary", [])
    technical = r"\b(?:developer|engineer|programmer|data scientist)\b"
    title = job["title"].casefold()
    return (bool(roles) and all(re.search(technical, r.casefold()) and "design" not in r.casefold()
                                for r in roles)
            and re.match(r"^(?:(?:junior|senior|lead|mid) )?(?:ux/ui|ui/ux|ux|ui|product|graphic) designer\b", title)
            and not re.search(technical, title))


def scored_deferral(job, result, inputs=None, *, legacy=False):
    if TRAINING_TITLE.search(job["title"]):
        return None
    if inputs:
        if not legacy and design_mismatch(job, inputs):
            return "design role outside engineering targets"
        reason = mismatch(job, inputs)
        if reason:
            return reason
    if result["verdict"] == "skip" and not result["signals"]["requirements"]["unknown"]:
        signal = result["signals"]["requirements"]
        # A weak title match alone should not veto moderate skills in a related field.
        domain = result["signals"].get("domain", {})
        transferable = re.search(
            r"\b(?:equivalent project experience|równoważne doświadczenie projektowe)\b",
            job.get("description", ""), re.I)
        negated = re.search(r"\b(?:not|no|cannot|nie|bez)\b.{0,50}(?:equivalent project|równoważne doświadczenie)|"
                            r"(?:project experience|doświadczenie projektowe).{0,30}\b(?:not|nie)\b",
                            job.get("description", ""), re.I)
        minimum = 2 if transferable and not negated else 3
        if (not legacy and signal.get("score", 0) >= minimum and not domain.get("unknown", True)
                and domain.get("score", 0) >= 4):
            return None
        return f"{result['score']}/5; {signal['evidence']}"
    return None


_pdf_lock = threading.Lock()


def read_pdf_text(cv_path, owner=1):
    path = Path(cv_path).resolve()
    with _pdf_lock:
        meta = path.stat()
        return _extract(owner, path, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)


@lru_cache(maxsize=12)
def _extract(owner, cv_path, inode, size, modified, created):
    from pypdf import PdfReader
    if Path(cv_path).suffix.lower() != ".pdf":
        raise ValueError("Unsupported CV type")
    with open(cv_path, "rb") as stream:
        return "\n".join(page.extract_text() or "" for page in PdfReader(stream).pages[:10])


def score_vacancy(job_id, cfg=None, saved_cv="", *, owner=1, revision=0, include_skills=False):
    with core.connect() as db:
        job = db.execute(
            "SELECT title, company, description FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
    if job is None:
        raise ValueError("Vacancy not found")

    cv_path = "" if saved_cv else cfg["cv_path"] if cfg else None
    cfg = cfg or core.settings()
    inputs, notes = scoring_inputs(cfg, owner=owner, cv_path=cv_path)
    if saved_cv:
        inputs["cvText"] = (inputs["cvText"] + "\n" + saved_cv)[:56000]
        notes = [note for note in notes if note != "missing_experience"]
    if include_skills:
        inputs["compareSkills"] = True
        inputs["profileLength"] = len(cfg["profile"][:16000].encode("utf-16-le")) // 2
    result = _advisory(owner, revision, job_id, json.dumps(_vacancy(job)), json.dumps(inputs, sort_keys=True))
    return {"job_id": job_id, "mode": "advisory", "score": result["score"],
            "signals": result["signals"], "notes": notes,
            **({"skills": result["skills"]} if include_skills else {})}


@lru_cache(maxsize=64)
def _advisory(owner, revision, job_id, vacancy, inputs):
    return _score({**json.loads(inputs), **json.loads(vacancy)})


def scoring_inputs(cfg, *, enable_gate=False, cv_path=None, owner=1):
    """Read one profile snapshot, including at most one PDF read per bulk run."""
    roles = [role.strip() for role in cfg["prescore_roles"].split(",") if role.strip()]
    profile = {"target_roles": {"primary": roles}}
    if enable_gate:
        profile["pipeline"] = {"prescore": {"enabled": True}}
    if cfg["prescore_annual_pln"]:
        profile["compensation"] = {"minimum": cfg["prescore_annual_pln"], "currency": "PLN"}

    cv_text = cfg["profile"][:16000]
    if cv_path is None:
        cv_path = applicant().get("cv_path")
    notes = []
    if cv_path:
        try:
            extracted = read_pdf_text(cv_path, owner)
            if extracted.strip():
                cv_text += "\n" + extracted[:16000]
            else:
                notes.append("cv_unreadable")
        except Exception:
            notes.append("cv_unreadable")
    if not cv_text.strip():
        notes.append("missing_experience")
    if not roles:
        notes.append("missing_target_roles")
    return {"cvText": cv_text, "profile": profile}, notes


def _vacancy(job):
    return {
        "title": job["title"],
        "company": job["company"],
        "jdText": (job["description"] or "")[:24000],
    }


def score_job(job, inputs):
    return _score({**inputs, **_vacancy(job)})


def score_batch(jobs, inputs):
    results = _score({"profile": inputs, "jobs": [_vacancy(job) for job in jobs]})
    if not isinstance(results, list) or len(results) != len(jobs):
        raise ValueError("Неполный ответ Career-Ops. Повторите оценку.")
    return results


def _score(payload):
    try:
        process = subprocess.run(
            [str(core.ROOT / "node.exe") if getattr(sys, "frozen", False) else "node",
             str(SCRIPT)], input=json.dumps(payload), capture_output=True,
            encoding="utf-8", timeout=5, check=True,
        )
    except FileNotFoundError:
        raise ValueError("Для оценки Career-Ops установите Node.js 24 LTS.") from None
    except (subprocess.SubprocessError, OSError):
        raise ValueError("Не удалось выполнить локальную оценку Career-Ops.") from None
    return json.loads(process.stdout)
