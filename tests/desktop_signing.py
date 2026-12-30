"""Rehearse release metadata on the actual installer, without production secrets."""
import base64
from pathlib import Path
import shutil
import sys
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from desktop.release import sign
from job_studio import update_package as package


def rehearse(installer, number):
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        shutil.copyfile(installer, folder / package.name(number))
        key = Ed25519PrivateKey.generate()
        public = base64.b64encode(key.public_key().public_bytes_raw())
        sign(folder, number, base64.b64encode(key.private_bytes_raw()), public)
        info = package.verify((folder / "update.json").read_bytes(),
                              (folder / "update.sig").read_bytes(), public, "0.0.0-beta.1" if package.is_beta(number) else "0.0.0")
        if info["sha256"] != package.digest(installer) or info["size"] != installer.stat().st_size:
            raise ValueError("Rehearsal package changed")
        for line in (folder / "SHA256SUMS").read_text("ascii").splitlines():
            checksum, name = line.split("  ", 1)
            if package.digest(folder / name) != checksum:
                raise ValueError("Rehearsal checksum failed")


if __name__ == "__main__":
    number = sys.argv[1]
    rehearse(Path("desktop/out") / package.name(number), number)
