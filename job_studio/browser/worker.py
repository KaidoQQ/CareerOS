"""One contained browser session. Only the supervisor commits application states."""
import logging
import multiprocessing
import os
import time

from .. import attempts, core
from ..applications import ApplicationRunner
from .containment import WindowsJob, guarded_entry

STALL_SECONDS = 210  # Covers two sequential 75-second provider calls.
BOOT_SECONDS = 30
PAUSE_STALL_SECONDS = 15
CANCEL_GRACE = 2


class Session(ApplicationRunner):
    def __init__(self, pipe, job, setup):
        super().__init__(setup)
        self.pipe = pipe
        self.lock.acquire()
        self.state.update(running=True, job_id=job["id"], url=job["url"])

    def update(self, status, message, page=None):
        url = page.url if page else self.state["url"]
        self.state.update(message=message, url=url)
        pause = status == "needs_input"
        self.pipe.send(("stage", status, message, url, self.state["questions"] if pause else [],
                        self.state.get("diagnostics", {}) if pause else {}))
        # Never allow click until the parent has committed the submission boundary.
        if self.pipe.recv() != "ack":
            self.cancel.set()
            raise InterruptedError()

    def wait_for_input(self):
        time.sleep(0.25)
        self.pipe.send(("heartbeat",))
        command, answers, choices = self.pipe.recv()
        if command == "wait":
            return False
        if command == "finish":
            self.manual_done.set()
        if command == "cancel":
            self.cancel.set()
        self.session_answers.update(answers)
        self.choices = choices
        return True


def _session(pipe, job, data, setup):
    if pipe.recv() != "start":
        return
    core.DATA = data
    session = Session(pipe, job, setup)
    session.run(job)
    pipe.send(("done", session.state.get("diagnostics", {}), session.state["message"]))


def _command(runner):
    with runner.lifecycle:
        if runner.cancel.is_set():
            return "cancel", {}, set()
        if not runner.resume.is_set():
            return "wait", {}, set()
        runner.resume.clear()
        runner.state.update(waiting=False, questions=[])
        choices, runner.choices = runner.choices, set()
        return ("finish" if runner.manual_done.is_set() else "resume",
                runner.session_answers.copy(), choices)


def _monitor(pipe, runner, job):
    last = time.monotonic()
    stopping = None
    while True:
        now = time.monotonic()
        if runner.cancel.is_set():
            stopping = stopping or now
            if now - stopping > CANCEL_GRACE:
                raise InterruptedError()
        if now - last > (PAUSE_STALL_SECONDS if runner.state["waiting"] else STALL_SECONDS):
            raise TimeoutError()
        if not pipe.poll(0.1):
            continue
        event, *args = pipe.recv()
        last = time.monotonic()
        if event == "done":
            runner.state.update(diagnostics=args[0], message=args[1])
            return
        if event == "heartbeat":
            pipe.send(_command(runner))
            continue
        if event != "stage":
            raise ValueError("Unknown browser event")
        status, message, url, questions, diagnostics = args
        if status == "submitting" and runner.cancel.is_set():
            pipe.send("cancel")
            continue
        attempts.record(job["id"], status, message, url, attempt_id=job["attempt_id"])
        with runner.lifecycle:
            runner.state.update(message=message, url=url, waiting=status == "needs_input",
                                questions=questions, diagnostics=diagnostics)
        pipe.send("ack")


def _boot(pipe, target, data, setup):
    # Keep vacancy text and letters out of Windows' synchronous spawn pipe.
    # The child must be contained and ready before it can receive any job.
    pipe.send(("ready",))
    job = pipe.recv()
    target(pipe, job, data, setup)


def _start_session(pipe, runner, job):
    deadline = time.monotonic() + BOOT_SECONDS
    while not pipe.poll(.1):
        if runner.cancel.is_set():
            raise InterruptedError()
        if time.monotonic() >= deadline:
            raise TimeoutError("Browser process did not initialise")
    if pipe.recv() != ("ready",):
        raise ValueError("Invalid browser handshake")
    if runner.cancel.is_set():
        raise InterruptedError()
    pipe.send(job)
    pipe.send("start")


def _run(runner, job, target):
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=guarded_entry,
                       args=(_boot, child, (target, core.DATA, runner.browser_setup), os.getpid()))
    group = None
    try:
        proc.start()
        child.close()
        if os.name == "nt":
            group = WindowsJob(proc)
        _start_session(parent, runner, job)
        _monitor(parent, runner, job)
    finally:
        parent.close()
        child.close()
        if group:
            group.close()
        if proc.pid is not None:
            proc.join(0.3)
            if proc.is_alive():
                proc.terminate()
                proc.join(5)
            if proc.is_alive():
                proc.kill()
                proc.join()
        proc.close()


def supervise(runner, job, target=_session):
    try:
        _run(runner, job, target)
    except Exception as exc:
        reason = "Browser worker stopped: " + type(exc).__name__
        if runner.cancel.is_set():
            reason = "Browser worker cancelled"
        elif isinstance(exc, TimeoutError) and exc.args:
            reason = "Browser process did not initialise in time"
        try:
            state = attempts.interrupt_attempt(job["id"], job["attempt_id"], reason,
                                               cancelled=runner.cancel.is_set())
            runner.state["message"] = f"{reason} ({state})"
        except Exception:
            logging.exception("Could not reconcile browser attempt")
            runner.state["message"] = "Restart CareerOS to verify this application"
    finally:
        runner._finished()
