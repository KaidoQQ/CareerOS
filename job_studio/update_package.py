"""Offline desktop release checks. No implicit downloads or installer execution."""
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", value):
        raise ValueError("Invalid stable version")
    return tuple(map(int, value.split(".")))


def name(number):
    version(number)
    return f"CareerOS-{number}-windows-x64.exe"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(raw, signature, public_key, current):
    if len(raw) > 4096:
        raise ValueError("Manifest too large")
    key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key, validate=True))
    key.verify(base64.b64decode(signature, validate=True), raw)
    info = json.loads(raw)
    if (set(info) != {"version", "file", "size", "sha256"} or version(info["version"]) <= version(current)
            or info["file"] != name(info["version"]) or type(info["size"]) is not int
            or not 0 < info["size"] <= 2**31 or not re.fullmatch("[a-f0-9]{64}", info["sha256"])):
        raise ValueError("Invalid or outdated update")
    return info


def stage(stream, folder, raw, signature, public_key, current):
    """Promote only a complete signed download in an application-owned directory."""
    info = verify(raw, signature, public_key, current)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < info["size"] * 4 + 128 * 1024**2:
        raise OSError("Insufficient space for update")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / info["file"]
        remaining = info["size"]
        with path.open("xb") as out:
            while remaining:
                chunk = stream.read(min(remaining, 1024 * 1024))
                if not chunk or len(chunk) > remaining:
                    raise ValueError("Interrupted download")
                out.write(chunk)
                remaining -= len(chunk)
        if stream.read(1) or digest(path) != info["sha256"]:
            raise ValueError("Installer content mismatch")
        target = folder / info["file"]
        path.replace(target)
        return target
