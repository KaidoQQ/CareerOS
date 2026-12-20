"""Use an explicit test browser or fall back only when a binary is missing."""
import os

from playwright.sync_api import Error


def launch_browser(playwright):
    requested = os.getenv("STUDIO_TEST_BROWSER")
    for channel in ([requested] if requested else [None, "chromium", "chrome"]):
        try:
            return playwright.chromium.launch(channel=channel)
        except Error as exc:
            if not any(msg in str(exc).lower() for msg in ("executable doesn't exist", "is not found", "not installed")):
                raise
            missing = exc
    raise RuntimeError("Run python -m playwright install chromium or set STUDIO_TEST_BROWSER=chrome") from missing
