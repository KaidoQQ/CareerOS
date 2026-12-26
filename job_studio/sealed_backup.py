"""Authenticated local snapshots. Only extract after authentication."""
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory, TemporaryFile
from zipfile import ZipFile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from filelock import FileLock

PAYLOAD = "snapshot.enc"
MAGIC = b"CareerOS-backup-v1\0"
CHUNK = 1024 * 1024


def export_key(target):
    """Explicit operator action. Use a protected, offline destination."""
    data = key().hex()
    with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def key(create=False):
    """Use a separate operator key, never the application's data volume."""
    configured = os.environ.get("CAREEROS_BACKUP_KEY_FILE")
    directory = Path.home() / ".careeros"
    if configured:
        path = Path(configured)
    else:
        directory.mkdir(mode=0o700, exist_ok=True)
        path = directory / "backup.key"
    with FileLock(str(path) + ".lock", timeout=10):
        if not configured and os.name == "nt":
            from keyring.backends.Windows import WinVaultKeyring
            vault = WinVaultKeyring()
            value = vault.get_password("CareerOS.Backup", "v1")
            if value is None and create:
                vault.set_password("CareerOS.Backup", "v1", secrets.token_hex(32))
                value = vault.get_password("CareerOS.Backup", "v1")
        else:
            if path.is_symlink():
                raise ValueError("Invalid backup key file")
            if not path.exists() and create:
                with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as out:
                    out.write(secrets.token_hex(32))
                    out.flush()
                    os.fsync(out.fileno())
            if os.name != "nt" and path.stat().st_mode & 0o077:
                raise ValueError("Restrict backup key permissions to its owner")
            value = path.read_text("ascii").strip()
        if not value or len(value) != 64:
            raise ValueError("Missing or invalid backup key")
        return bytes.fromhex(value)


def seal(source, destination, kind):
    """Write ciphertext only in the archive directory and publish atomically."""
    secret = key(create=True)
    with TemporaryDirectory(dir=destination.parent) as tmp, TemporaryFile(dir=source.parent) as archive:
        with ZipFile(archive, "w") as bundle:
            for path in source.rglob("*"):
                if path.is_symlink():
                    raise ValueError("Unexpected symlink")
                if path.is_file():
                    bundle.write(path, path.relative_to(source).as_posix())
        archive.seek(0)
        nonce = secrets.token_bytes(12)
        enc = Cipher(algorithms.AES(secret), modes.GCM(nonce)).encryptor()
        enc.authenticate_additional_data(MAGIC + kind)
        with (Path(tmp) / PAYLOAD).open("xb") as out:
            out.write(MAGIC + nonce)
            while chunk := archive.read(CHUNK):
                out.write(enc.update(chunk))
            out.write(enc.finalize() + enc.tag)
            out.flush()
            os.fsync(out.fileno())
        with unpack(Path(tmp), kind, source.parent) as check:
            if not (check / "manifest.json").is_file():
                raise ValueError("Backup verification failed")
        Path(tmp).rename(destination)


@contextmanager
def unpack(folder, kind, scratch=None, *, recovery_key=None):
    if folder.is_symlink():
        raise ValueError("Invalid backup folder")
    payload = folder / PAYLOAD
    if not payload.exists() and not payload.is_symlink():
        if recovery_key is not None:
            raise ValueError("An encrypted snapshot is required")
        yield folder  # legacy manifests still require their original checks
        return
    if payload.is_symlink() or set(folder.iterdir()) != {payload}:
        raise ValueError("Snapshot checksum mismatch")
    with TemporaryDirectory(dir=scratch) as tmp:
        with TemporaryFile(dir=tmp) as archive, payload.open("rb") as src:
            if src.read(len(MAGIC)) != MAGIC:
                raise ValueError("Invalid backup format")
            nonce = src.read(12)
            remaining = os.fstat(src.fileno()).st_size - src.tell() - 16
            if remaining <= 0:
                raise ValueError("Truncated backup")
            src.seek(-16, 2)
            secret = key() if recovery_key is None else recovery_key
            dec = Cipher(algorithms.AES(secret), modes.GCM(nonce, src.read(16))).decryptor()
            dec.authenticate_additional_data(MAGIC + kind)
            src.seek(len(MAGIC) + 12)
            while remaining:
                chunk = src.read(min(CHUNK, remaining))
                if not chunk:
                    raise ValueError("Truncated backup")
                archive.write(dec.update(chunk))
                remaining -= len(chunk)
            try:
                archive.write(dec.finalize())
            except InvalidTag as exc:
                raise ValueError("Wrong backup key or damaged snapshot") from exc
            with ZipFile(archive) as bundle:
                bundle.extractall(tmp)
        yield Path(tmp)
