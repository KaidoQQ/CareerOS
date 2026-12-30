"""Explicit, read-only release discovery and verified download. Never run installers."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

import httpx

from . import update_package as package


RELEASES = "https://github.com/KaidoQQ/CareerOS/releases"
HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


@contextmanager
def asset(client, url):
    for _ in range(5):
        url = httpx.URL(url)
        if url.scheme != "https" or url.host not in HOSTS or url.port not in (443, None) or url.userinfo:
            raise ValueError("Unexpected update origin")
        with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
            if response.is_redirect:
                url = url.join(response.headers["location"])
                continue
            if response.status_code == 404:
                raise ValueError("Release asset unavailable")
            if response.status_code != 200 or response.headers.get("content-encoding", "identity") != "identity":
                raise ValueError("Unexpected release response")
            yield response
            return
    raise ValueError("Too many release redirects")


def small(client, url, limit):
    result = bytearray()
    with asset(client, url) as response:
        for chunk in response.iter_bytes():
            if len(result) + len(chunk) > limit:
                raise ValueError("Oversized release metadata")
            result.extend(chunk)
    return bytes(result)


def check_publisher(path, pin):
    if os.name != "nt" or not re.fullmatch("[0-9a-fA-F]{64}", pin):
        raise ValueError("Windows publisher identity unavailable")
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = """
    $ErrorActionPreference = 'Stop'
    $s = Get-AuthenticodeSignature -LiteralPath $env:CAREEROS_PACKAGE
    if ($s.Status -ne 'Valid' -or !$s.TimeStamperCertificate) {exit 1}
    $hash = [Security.Cryptography.SHA256]::Create().ComputeHash($s.SignerCertificate.RawData)
    if ([BitConverter]::ToString($hash).Replace('-', '') -ne $env:CAREEROS_PIN) {exit 2}
    """
    result = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", script],
                            env=dict(os.environ, CAREEROS_PACKAGE=str(path.resolve()), CAREEROS_PIN=pin),
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=60, capture_output=True)
    if result.returncode:
        raise ValueError("Invalid Windows publisher or timestamp")


def require_publisher(current, pin):
    # The installed channel determines policy, never a flag supplied by a server.
    if not package.is_beta(current) and (not pin or not re.fullmatch("[0-9a-fA-F]{64}", pin)):
        raise ValueError("Windows publisher identity unavailable")


def fetch(client, public, current, destination=None, pin=None):
    feed = RELEASES + ("/download/careeros-beta/" if package.is_beta(current) else "/latest/download/")
    raw = small(client, feed + "update.json", 4096)
    sig = small(client, feed + "update.sig", 128)
    info = package.signed_manifest(raw, sig, public)
    package.require_channel(current, info["version"])
    if package.version(info["version"]) <= package.version(current):
        return {"available": False, "version": current}
    result = {"available": True, "version": info["version"], "size": info["size"]}
    if destination is None:
        return result
    require_publisher(current, pin)
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / info["version"]
    if target.exists() or target.is_symlink():
        raise FileExistsError("Update directory already exists")
    url = f"{RELEASES}/download/careeros-v{info['version']}/{info['file']}"
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        stage = Path(tmp) / "verified"
        with asset(client, url) as response:
            chunks = response.iter_bytes(chunk_size=65536)
            deadline = time.monotonic() + 600

            class Reader:
                def read(self, size):
                    if time.monotonic() > deadline:
                        raise TimeoutError("Update download timed out")
                    return next(chunks, b"")

            installer = package.stage(Reader(), stage, raw, sig, public, current)
        if not package.is_beta(current):
            check_publisher(installer, pin)
        (stage / "update.json").write_bytes(raw)
        (stage / "update.sig").write_bytes(sig)
        stage.rename(target)
    return {**result, "folder": str(target)}
