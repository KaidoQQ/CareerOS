"""Shared browser selection for local Chrome and CI Chromium."""
import os


def launch_browser(playwright):
    return playwright.chromium.launch(channel=os.getenv("STUDIO_TEST_BROWSER"))
