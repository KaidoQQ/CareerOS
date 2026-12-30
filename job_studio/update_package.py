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
    """Only final or beta.N versions. Stable sorts after all betas of the same core."""
    if not isinstance(value, str) or not re.fullmatch(
            r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}(?:-beta\.[1-9][0-9]{0,4})?", value):
        raise ValueError("Invalid release version")
    core, _, beta = value.partition("-beta.")
    fields = (*map(int, core.split(".")), int(beta or 0))
    if max(fields) > 65535:
        raise ValueError("Version exceeds Windows limits")
    return (*fields[:3], not beta, fields[3])


def is_beta(value):
    return not version(value)[3]


def require_channel(current, candidate):
    if is_beta(current) != is_beta(candidate):
        raise ValueError("Different release channel")


def name(number):
    version(number)
    return f"CareerOS-{number}-windows-x64.exe"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def signed_manifest(raw, signature, public_key):
    if len(raw) > 4096 or len(signature) > 128:
        raise ValueError("Manifest too large")
    key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key, validate=True))
    key.verify(base64.b64decode(signature, validate=True), raw)
    info = json.loads(raw)
    if not isinstance(info, dict):
        raise ValueError("Invalid manifest")
    if "notes" in info:
        notes = info["notes"]
        if (not isinstance(notes, dict) or set(notes) != {"ru", "en"}
                or any(not isinstance(text, str) or not text.strip() or len(text) > 900
                       for text in notes.values())):
            raise ValueError("Invalid release notes")
    if (set(info) - {"notes"} != {"version", "file", "size", "sha256"}
            or info["file"] != name(info["version"]) or type(info["size"]) is not int
            or not 0 < info["size"] <= 2**31 or not re.fullmatch("[a-f0-9]{64}", info["sha256"])):
        raise ValueError("Invalid or outdated update")
    return info


def verify(raw, signature, public_key, current):
    info = signed_manifest(raw, signature, public_key)
    require_channel(current, info["version"])
    if version(info["version"]) <= version(current):
        raise ValueError("Invalid or outdated update")
    return info


def verify_rollback(folder, public_key, current, checkpoint, *, publisher_check=None):
    """Verify an offline installer without authorizing execution or changing update policy."""
    info = signed_manifest((folder / "update.json").read_bytes(),
                            (folder / "update.sig").read_bytes(), public_key)
    require_channel(current, info["version"])
    if (checkpoint["target"] != current or checkpoint["previous"] != info["version"]
            or version(info["version"]) >= version(current)):
        raise ValueError("Installer does not match the previous release")
    path = folder / info["file"]
    if path.is_symlink() or path.stat().st_size != info["size"] or digest(path) != info["sha256"]:
        raise ValueError("Installer content mismatch")
    if publisher_check is not None:
        publisher_check(path)
    return info["version"]


def stage(stream, folder, raw, signature, public_key, current, *, progress=None):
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
                if progress:
                    progress(info["size"] - remaining, info["size"])
        if stream.read(1) or digest(path) != info["sha256"]:
            raise ValueError("Installer content mismatch")
        target = folder / info["file"]
        path.replace(target)
        return target
