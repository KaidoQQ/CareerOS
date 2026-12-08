"""Bounded supervisor for one application run. Browser cleanup always runs in ApplicationRunner.run."""


def supervise(runner, job):
    # The current Playwright session must remain in the owning Python process because
    # its visible window and manual pause are controlled through the local UI.
    # The process containment helper is attached to the Chrome child itself.
    runner.run(job)
