"""Release tooling, never distributed with the desktop runtime."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shutil

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from job_studio import update_package as package


def inspect(root):
    required = ("CareerOS.exe", "WebView2Loader.dll", "runtime/runtime.exe", "runtime/_internal/node.exe",
                "runtime/_internal/job_studio/static/studio.js", "runtime/_internal/resources.json")
    for item in required:
        if not (root / item).is_file() or not (root / item).stat().st_size:
            raise ValueError(f"Missing component {item}")
    for path in (root / "runtime").rglob("*"):
        if (path.is_symlink() or path.resolve() != path.absolute()
                or re.search(r"^(?:\.env.*|\.git|workspace|job_studio_data|desktop-view.json|applicant.json|"
                             r"endpoint.json|credentials.json|.*\.(?:sqlite3?|db|pdf|key|pfx|p12|log))$",
                             path.name, re.I)):
            raise ValueError(f"Unexpected runtime entry {path.name}")


def sign(root, number, secret, public):
    installer = root / package.name(number)
    if set(root.iterdir()) != {installer} or installer.is_symlink():
        raise ValueError("Only one regular installer is expected")
    from job_studio.release_notes import notes_for
    info = dict(version=number, file=installer.name, size=installer.stat().st_size,
                sha256=package.digest(installer))
    notes = notes_for(number)
    if notes:
        info["notes"] = notes
    raw = json.dumps(info, ensure_ascii=False, sort_keys=True).encode()
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(secret, validate=True))
    signature = base64.b64encode(key.sign(raw))
    package.verify(raw, signature, public, "0.0.0-beta.1" if package.is_beta(number) else "0.0.0")
    (root / "update.json").write_bytes(raw)
    (root / "update.sig").write_bytes(signature)
    shutil.copyfile(Path(__file__).with_name("CHANGELOG.md"), root / "CHANGELOG.md")
    sums = "".join(f"{package.digest(p)}  {p.name}\n" for p in sorted(root.iterdir()))
    (root / "SHA256SUMS").write_bytes(sums.encode())


def configure_beta(config, number):
    """Stamp the disposable CI checkout before bundling the UI and runtime."""
    data = json.loads(config.read_text("utf8"))
    if not package.is_beta(number) or number.partition("-beta.")[0] != data["version"]:
        raise ValueError("Beta must match the configured release base")
    data["version"] = number
    config.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("command", choices=["inspect", "sign", "configure-beta"])
    cli.add_argument("root", type=Path)
    args = cli.parse_args()
    if args.command == "configure-beta":
        configure_beta(args.root, os.environ["VERSION"])
    elif args.command == "inspect":
        inspect(args.root)
    else:
        folder = Path(__file__).parent
        number = json.loads((folder / "tauri.conf.json").read_text())["version"]
        sign(args.root, number, os.environ["UPDATE_SIGNING_KEY"], (folder / "update.pub").read_text().strip())
