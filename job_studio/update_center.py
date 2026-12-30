"""One desktop update session per workspace. No arbitrary URLs, paths or executable arguments."""
import base64
import json
import os
from pathlib import Path
import threading
import time
from uuid import uuid4

import httpx
from cryptography.exceptions import InvalidSignature

from . import core, desktop_updates as transport, update_package as package
from .release_notes import notes_for


def client():
    return httpx.Client(timeout=20, trust_env=False, follow_redirects=False)


def installed():
    folder = core.ROOT / "desktop"
    version = json.loads((folder / "tauri.conf.json").read_text("utf8"))["version"]
    public = (folder / "update.pub").read_text("ascii").strip()
    identity = folder / "publisher.sha256"
    pin = identity.read_text("ascii").strip() if identity.exists() else ""
    return version, public, pin


def read(path, limit=32768):
    if path.is_symlink() or path.resolve() != path or path.stat().st_size > limit:
        raise ValueError("Invalid metadata path")
    return path.read_bytes()


def storage(data):
    path = data.parent / "updates"
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("Unexpected update location")
    return path


def staged(root, info, public, current):
    folder = root / info["version"]
    if folder.resolve() != folder or folder.is_symlink():
        raise ValueError("Invalid staging directory")
    raw = read(folder / "update.json", 4096)
    sig = read(folder / "update.sig", 128)
    if package.verify(raw, sig, public, current) != info:
        raise ValueError("Package changed")
    path = folder / info["file"]
    if (path.is_symlink() or path.resolve() != path or not path.is_file()
            or path.stat().st_nlink != 1 or path.stat().st_size != info["size"]
            or {p.name for p in folder.iterdir()} != {"update.json", "update.sig", path.name}):
        raise ValueError("Unexpected installer contents")
    return path


def choose_installer():
    from .desktop_service import read_language
    from .desktop_tools import _picker
    from tkinter import Tk, filedialog
    if not _picker.acquire(blocking=False):
        raise OSError("Picker busy")
    try:
        root = Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            title = "Выберите установщик CareerOS" if read_language(core.DATA) != "en" else "Select the CareerOS installer"
            return filedialog.askopenfilename(parent=root, title=title, filetypes=[("CareerOS", "*.exe")])
        finally:
            root.destroy()
    finally:
        _picker.release()


class Center:
    def __init__(self, data, identity, *, headless=False, busy=lambda: False):
        self.data = data
        self.root = storage(data)
        self.current, self.public, self.pin = identity
        self.beta = package.is_beta(self.current)
        self.headless, self.busy = headless, busy
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.task = None
        self.job = self.error = self.result = ""
        self.offer = self.raw = self.sig = None
        self.ready = self.queued = False
        self.progress = 0
        self.path = self.root / "preferences.json"
        try:
            saved = json.loads(read(self.path))
            if not isinstance(saved, dict):
                saved = {}
        except (OSError, ValueError):
            saved = {}
        self.auto = saved.get("auto") is True
        self.days = 7 if saved.get("days") == 7 else 1
        self.checked = saved.get("checked", 0)
        if type(self.checked) is not int or not 0 <= self.checked <= time.time():
            self.checked = 0
        self.skip = saved.get("skip") if isinstance(saved.get("skip"), str) else ""
        self.history = []
        previous = saved.get("history", [])
        for number in [self.current] + (previous if isinstance(previous, list) else []):
            try:
                package.version(number)
            except ValueError:
                continue
            if number not in self.history and len(self.history) < 10:
                self.history.append(number)
        self.attempt = saved.get("attempt") if isinstance(saved.get("attempt"), str) else ""
        if self.attempt:
            self.result = "installed" if self.current == self.attempt else "interrupted"
        try:
            raw = base64.b64decode(saved["manifest"], validate=True)
            sig = saved["signature"].encode("ascii")
            info = package.verify(raw, sig, self.public, self.current)
            self.offer, self.raw, self.sig = info, raw, sig
            staged(self.root, info, self.public, self.current)
            self.ready = True  # Full hash and publisher checked again before launch.
        except (OSError, KeyError, AttributeError, TypeError, ValueError, InvalidSignature):
            pass

    def save(self):
        storage(self.data)
        values = dict(auto=self.auto, days=self.days, checked=self.checked, skip=self.skip, history=self.history, attempt=self.attempt)
        if self.offer:
            values.update(manifest=base64.b64encode(self.raw).decode("ascii"), signature=self.sig.decode("ascii"))
        core.write_config(self.path, values)

    def status(self):
        with self.lock:
            return dict(version=self.current, beta=self.beta, auto=self.auto, days=self.days, checked=self.checked,
                        offer=self.offer, hidden=bool(self.offer and self.skip == self.offer["version"]),
                        progress=self.progress, job=self.job, error=self.error, ready=self.ready,
                        queued=self.queued, result=self.result, headless=self.headless,
                        history=[dict(version=n, notes=notes_for(n)) for n in self.history])

    def check_due(self):
        with self.lock:
            if (self.auto and not self.headless and not self.stop.is_set()
                    and not self.job and not self.queued and not self.ready
                    and time.time() - self.checked >= self.days * 86400):
                self._start("check")

    def schedule(self):
        if self.headless:
            return
        if self.attempt:
            self.attempt = ""
            try:
                self.save()
            except (OSError, ValueError):
                self.error = "local"

        def loop():
            while not self.stop.wait(30):
                self.check_due()
        threading.Thread(target=loop, daemon=True).start()

    def action(self, value):
        with self.lock:
            if not isinstance(value, dict) or self.stop.is_set():
                raise ValueError()
            action = value.get("action")
            allowed = {"action", "version"}
            if action == "auto":
                allowed.update(("enabled", "days"))
            if set(value) - allowed or action not in ("auto", "check", "cancel", "skip", "download", "install"):
                raise ValueError("Invalid update action")
            if self.job:
                if action == "cancel" and self.job == "download":
                    self.cancel.set()
                return self.status()
            if action == "auto" and type(value.get("enabled")) is bool:
                days = value.get("days", self.days)
                if type(days) is not int or days not in (1, 7):
                    raise ValueError("Invalid check interval")
                previous = self.auto, self.days
                self.auto, self.days = value["enabled"], days
                try:
                    self.save()
                except (OSError, ValueError):
                    self.auto, self.days = previous
                    raise
            elif action == "check" and not self.queued:
                self.skip = ""
                self._start(action)
            elif not self.offer or value.get("version") != self.offer["version"]:
                raise ValueError("Refresh before acting")
            elif action == "cancel":
                self.queued = False
            elif self.queued:
                raise ValueError()
            elif action == "skip":
                self.skip = self.offer["version"]
                self.save()
            elif action == "download":
                self._start(action)
            elif action == "install" and self.ready and not self.headless:
                if self.busy():
                    self.error = "busy"
                else:
                    self._start("verify")
            else:
                raise ValueError()
            return self.status()

    def _start(self, job):
        self.job, self.error, self.progress = job, "", 0
        self.cancel = threading.Event()
        self.task = threading.Thread(target=self._work, args=(job,), daemon=True)
        self.task.start()

    def _work(self, job):
        error = ""
        try:
            if job == "check":
                with client() as http:
                    info, raw, sig = transport.discover(http, self.public, self.current)
                with self.lock:
                    self.result = "current"
                    if package.version(info["version"]) > package.version(self.current):
                        if self.offer != info:
                            self.ready = False
                        self.offer, self.raw, self.sig = info, raw, sig
                        self.result = "available"
                    else:
                        self.offer, self.ready = None, False
            elif job == "download":
                self._download()
            else:
                path = staged(self.root, self.offer, self.public, self.current)
                verify_file(path, self.offer, self.current, self.pin)
                with self.lock:
                    if self.busy():
                        error = "busy"
                    elif not self.stop.is_set():
                        self.queued = True
        except transport.Unpublished:
            with self.lock:
                self.result = "unpublished"
                self.offer, self.ready = None, False
        except InterruptedError:
            error = "cancelled"
        except (httpx.HTTPError, TimeoutError):
            error = "network"
        except (InvalidSignature, ValueError, TypeError, KeyError):
            error = "verification"
        except Exception:
            error = "local"
        finally:
            with self.lock:
                if job == "check":
                    self.checked = int(time.time())
                elif job == "verify" and error and error != "busy":
                    self.ready = False
                self.error, self.job = error, ""
                try:
                    self.save()
                except (OSError, ValueError):
                    self.error = "local"

    def _download(self):
        def progress(done, total):
            if self.cancel.is_set() or self.stop.is_set():
                raise InterruptedError()
            self.progress = done * 100 // total

        root = storage(self.data)
        target = root / self.offer["version"]
        if target.exists() or target.is_symlink():
            try:
                path = staged(root, self.offer, self.public, self.current)
                verify_file(path, self.offer, self.current, self.pin)
                self.ready = True
                return
            except (OSError, ValueError, InvalidSignature):
                if not target.is_dir() or target.is_symlink() or target.resolve() != target:
                    raise ValueError("Unexpected cache location")
                target.rename(root / ("invalid-" + uuid4().hex))
        if self.beta:
            chosen = choose_installer()
            if not chosen or self.cancel.is_set():
                raise InterruptedError()
            path = Path(chosen)
            if path.suffix.lower() != ".exe" or path.is_symlink() or not path.is_file():
                raise ValueError()
            with path.open("rb") as stream:
                transport.stage_verified(stream, root, self.raw, self.sig, self.public, self.current, self.pin, progress)
        else:
            with client() as http:
                transport.fetch(http, self.public, self.current, root, self.pin, progress=progress, expected=self.offer)
        self.ready = True

    def finish(self):
        """Only an orderly, explicitly requested GUI exit may authorize the native handoff."""
        with self.lock:
            self.stop.set()
            if not self.queued or self.headless or self.busy():
                return False
            self.queued = False
            self.attempt = self.offer["version"]
            self.save()
            core.write_config(self.root / "handoff.json", {
                "created": time.time(), "current": self.current, "target": self.attempt,
                "sha256": self.offer["sha256"],
            })
            return True


def verify_file(path, info, current, pin):
    transport.require_publisher(current, pin)
    if package.digest(path) != info["sha256"]:
        raise ValueError("Installer content mismatch")
    if not package.is_beta(current):
        transport.check_publisher(path, pin)


def claim(data, identity):
    """Consume before parsing. Failed or cancelled launches require a fresh GUI approval."""
    root = storage(data)
    ticket = root / ("claimed-" + uuid4().hex)
    (root / "handoff.json").rename(ticket)
    try:
        approval = json.loads(read(ticket, 1024))
    finally:
        ticket.unlink()
    center = Center(data, identity)
    if (not center.ready or approval["current"] != center.current
            or not 0 <= time.time() - approval["created"] < 90
            or approval["target"] != center.attempt or center.attempt != center.offer["version"]
            or approval["sha256"] != center.offer["sha256"]):
        raise ValueError("Update approval expired. Reopen CareerOS to confirm again.")
    return center


def install_approved(data):
    """Run only in the fresh helper after the GUI and its backend have exited."""
    import ctypes
    from ctypes import wintypes
    from filelock import FileLock
    from . import upgrade

    center = claim(data, installed())
    with FileLock(data.parent / "provision.lock", timeout=0), upgrade.inactive(data):
        path = staged(center.root, center.offer, center.public, center.current)
        # Preserve the Internet security zone even when re-staging a browser download.
        with open(str(path) + ":Zone.Identifier", "w", encoding="ascii") as zone:
            zone.write("[ZoneTransfer]\nZoneId=3\n")
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                           wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        create.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        # Deny writes and replacement during the final digest check and ShellExecute.
        handle = create(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
        if handle == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            verify_file(path, center.offer, center.current, center.pin)
            os.startfile(str(path), "open", cwd=str(path.parent))
        finally:
            kernel.CloseHandle(handle)
