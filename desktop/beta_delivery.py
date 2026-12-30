"""Verify the exact private draft before handing its installer to invited testers."""
import argparse
import base64
import json
from pathlib import Path
import re
import subprocess
import tempfile

from job_studio import update_package as package


def validate(record, public):
    if len(record) > 8192:
        raise ValueError("Oversized handoff")
    data = json.loads(record)
    if set(data) != {"folder", "manifest", "signature"} or not re.fullmatch(
            r"[A-Za-z0-9_-]{20,100}", data["folder"]):
        raise ValueError("Invalid Drive folder")
    info = package.signed_manifest(base64.b64decode(data["manifest"], validate=True),
                                   data["signature"], public)
    if not package.is_beta(info["version"]):
        raise ValueError("Expected a beta")
    return info, "https://drive.google.com/drive/folders/" + data["folder"]


def handoff(folder, drive_id, public, number):
    for name, limit in (("update.json", 4096), ("update.sig", 128)):
        file = folder / name
        if file.is_symlink() or file.stat().st_size > limit:
            raise ValueError("Invalid metadata")
    record = json.dumps({
        "folder": drive_id,
        "manifest": base64.b64encode((folder / "update.json").read_bytes()).decode("ascii"),
        "signature": (folder / "update.sig").read_text("ascii"),
    })
    info, _ = validate(record, public)
    path = folder / info["file"]
    if (number != info["version"] or path.is_symlink() or not path.is_file()
            or path.stat().st_size != info["size"] or package.digest(path) != info["sha256"]):
        raise ValueError("Private release mismatch")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("folder_id")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if not package.is_beta(args.version):
        raise ValueError("Expected beta version")
    tag = "careeros-v" + args.version
    repo = "KaidoQQ/CareerOS"
    release = json.loads(subprocess.check_output([
        "gh", "release", "view", tag, "-R", repo, "--json", "isDraft,isPrerelease,tagName"]))
    if release != {"isDraft": True, "isPrerelease": True, "tagName": tag}:
        raise ValueError("Expected a private prerelease draft")
    public = Path(__file__).with_name("update.pub").read_text("ascii").strip()
    if args.destination.exists():
        raise FileExistsError(args.destination)
    with tempfile.TemporaryDirectory(dir=args.destination.parent) as tmp:
        folder = Path(tmp) / "verified"
        names = [package.name(args.version), "update.json", "update.sig"]
        subprocess.run(["gh", "release", "download", tag, "-R", repo, "--dir", str(folder),
                        *[part for name in names for part in ("--pattern", name)]], check=True)
        record = handoff(folder, args.folder_id, public, args.version)
        if {path.name for path in folder.iterdir()} != set(names):
            raise ValueError("Unexpected release file")
        (folder / "site-record.json").write_text(record, encoding="ascii")
        folder.rename(args.destination)


if __name__ == "__main__":
    main()
