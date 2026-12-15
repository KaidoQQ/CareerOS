"""Bound the lifetime of a read-only Upwork parser and its own browser tree."""

import multiprocessing
import os
import time

from .containment import WindowsJob, guarded_entry


def _parse(pipe, url, data):
    from .. import core
    from .upwork_feed import BestMatchesParserPW
    from .upwork_job import UpWorkPW

    core.DATA = data
    parser = UpWorkPW(headless=False, url=url) if url else BestMatchesParserPW(headless=False)
    parser.on_step = lambda message: pipe.send(("progress", message))
    try:
        return parser.parser()
    finally:
        parser.close_driver()


def _child(pipe, target, args):
    # On Windows the parent must assign the Job before Chrome can spawn.
    if pipe.recv() != "start":
        return
    try:
        result = target(pipe, *args)
    except Exception as exc:
        # Browser errors can contain credentials and request details.
        pipe.send(("error", type(exc).__name__))
    else:
        pipe.send(("result", result))
    finally:
        pipe.close()


def run_reader(target, args, *, timeout=600, stop=None, on_progress=None):
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    process = ctx.Process(target=guarded_entry, args=(_child, child, (target, args), os.getpid()))
    job = None
    deadline = time.monotonic() + timeout
    try:
        if stop and stop.is_set():
            raise InterruptedError("Collection stopped")
        process.start()
        child.close()
        if os.name == "nt":
            job = WindowsJob(process)
        parent.send("start")
        while True:
            if stop and stop.is_set():
                raise InterruptedError("Collection stopped")
            if time.monotonic() >= deadline:
                raise TimeoutError("Upwork reader timed out")
            if not parent.poll(0.1):
                if not process.is_alive():
                    raise RuntimeError("Upwork reader exited")
                continue
            kind, value = parent.recv()
            if kind == "result":
                return value
            if kind == "error":
                raise RuntimeError("Upwork reader failed: " + value)
            if kind == "progress" and on_progress:
                on_progress(value)
    except EOFError as exc:
        raise RuntimeError("Upwork reader disconnected") from exc
    finally:
        parent.close()
        child.close()
        if job:
            job.close()
        if process.pid is not None:
            process.join(0.3)
            if process.is_alive():
                process.terminate()
                process.join(5)
            if process.is_alive():
                process.kill()
                process.join()
        process.close()


def read_upwork(url=None, *, on_progress=None, stop=None):
    from ..core import DATA

    return run_reader(_parse, (url, DATA), stop=stop, on_progress=on_progress)
