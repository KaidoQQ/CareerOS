"""Optional local workflow timings. Only vocabulary, opaque IDs and durations leave this module."""

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import Counter
from contextlib import contextmanager

# These names form the machine-readable contract consumed by M0.
STAGES = {"starting": "opening", "opening": "opening", "filling": "filling",
          "needs_input": "waiting_for_user", "submitting": "submitting",
          "awaiting_confirmation": "waiting_for_confirmation"}
OUTCOMES = {"submitted": "confirmed", "uncertain": "unknown", "cancelled": "cancelled", "failed": "failed"}
OPERATIONS = frozenset({"search", "read_detail", "prepare"})
_lock = threading.Lock()
_key = secrets.token_bytes(32)
_attempts = {}


def reference(value):
    return hmac.new(_key, str(value).encode(), hashlib.sha256).hexdigest()[:20]


def _write(path, record):
    try:
        with open(path, "a", encoding="utf-8") as file:
            file.write(json.dumps(record, separators=(",", ":")) + "\n")
    except OSError:
        # A missing/full metrics destination must never interrupt an application.
        pass


@contextmanager
def operation(stage, subject=""):
    path = os.getenv("JOB_STUDIO_METRICS_FILE")
    if not path or stage not in OPERATIONS:
        yield
        return
    start = time.monotonic_ns()
    outcome = "completed"
    try:
        yield
    except BaseException:
        outcome = "failed"
        raise
    finally:
        with _lock:
            _write(path, {"kind": "operation", "stage": stage, "subject": reference(subject),
                          "outcome": outcome, "duration_ms": (time.monotonic_ns()-start)/1e6})


def attempt_stage(job_id, attempt_id, state):
    path = os.getenv("JOB_STUDIO_METRICS_FILE")
    if not path or not attempt_id or state not in STAGES and state not in OUTCOMES:
        return
    with _lock:
        now = time.monotonic_ns()
        if attempt_id not in _attempts:
            if state != "starting":
                return
            _attempts[attempt_id] = (now, now, "opening", Counter())
        start, previous, stage, times = _attempts[attempt_id]
        times[stage] += now - previous
        if state in OUTCOMES:
            del _attempts[attempt_id]
            wait = times["waiting_for_user"]
            _write(path, {"kind": "attempt", "attempt": reference(attempt_id), "subject": reference(job_id),
                          "outcome": OUTCOMES[state], "duration_ms": (now-start)/1e6,
                          "active_ms": (now-start-wait)/1e6, "human_wait_ms": wait/1e6,
                          "stage_ms": {name: duration/1e6 for name, duration in times.items()}})
        else:
            _attempts[attempt_id] = (start, now, STAGES[state], times)

