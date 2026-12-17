"""Bounded public GETs. No browser actions or AI POSTs are retried here."""
import random
import threading
import time
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

_lock = threading.Lock()
_paused = {}


def remaining(key):
    with _lock:
        return max(0, _paused.get(key, 0) - time.monotonic())


def pause(key, seconds):
    with _lock:
        _paused[key] = max(_paused.get(key, 0), time.monotonic() + seconds)


def retry_after(exc):
    headers = getattr(exc, "headers", None) or getattr(getattr(exc, "response", None), "headers", None) or {}
    value = headers.get("Retry-After", "")
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError):
            return 0


def read(response, end, size):
    parts = []
    while size > 0:
        left = end - time.monotonic()
        if left <= 0:
            raise TimeoutError("Response budget exceeded")
        sock = getattr(getattr(getattr(response, "fp", None), "raw", None), "_sock", None)
        if sock:
            sock.settimeout(min(12, left))
        part = response.read1(min(size, 65536))
        if not part:
            break
        parts.append(part)
        size -= len(part)
    return b"".join(parts)


def get(request, opener, size, validate=None):
    if request.get_method() != "GET":
        raise ValueError("Only GET can be retried")
    key = urlsplit(request.full_url).hostname
    end = time.monotonic() + 25
    for attempt in range(3):
        if remaining(key):
            raise TimeoutError("Source cooling down")
        try:
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError("Read budget exceeded")
            with opener(request, timeout=min(6, left)) as response:
                if validate:
                    validate(response.url)
                return read(response, end, size)
        except (URLError, TimeoutError, ConnectionError) as exc:
            if isinstance(exc, HTTPError):
                if exc.code not in (429, 502, 503, 504):
                    raise
                exc.close()
            delay = max(retry_after(exc), random.uniform(.25, .6) * 2 ** attempt)
            if getattr(exc, "code", None) == 429 or attempt == 2 or delay > 3 or time.monotonic() + delay >= end:
                pause(key, max(delay, 30))
                raise
            time.sleep(delay)
