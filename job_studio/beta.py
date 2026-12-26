"""Voluntary beta feedback. No telemetry, identifiers or free-form strings."""

from .update_package import version


STEPS = ("install", "launch", "navigation", "search", "draft", "restart", "recovery", "uninstall")
ANSWERS = {"0": "skipped", "1": "passed", "2": "failed", "3": "blocked"}


def feedback(release, ask=input):
    version(release)
    results = {}
    for step in STEPS:
        answer = ask(f"{step} [0 skip, 1 pass, 2 fail, 3 blocked]: ").strip()
        if answer not in ANSWERS:
            raise ValueError("Invalid answer, expected 0 through 3")
        results[step] = ANSWERS[answer]
    return {"format": 1, "version": release, "checks": results}
