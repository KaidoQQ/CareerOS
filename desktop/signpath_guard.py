"""Verify the immutable build and the returned installer on separate runners."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REPO = "KaidoQQ/CareerOS"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def evidence(meta, env):
    run = meta["workflow_run"]
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_EVENT_NAME"] == "push"
            and env["GITHUB_REF_PROTECTED"] == "true"
            and env["GITHUB_REF"] == "refs/tags/careeros-v" + env["VERSION"]
            and str(run["id"]) == env["GITHUB_RUN_ID"]
            and run["head_sha"] == env["GITHUB_SHA"]
            and str(run["repository_id"]) == str(run["head_repository_id"]) == env["GITHUB_REPOSITORY_ID"]
            and meta["name"] == "unsigned-installer" and meta["expired"] is False
            and str(meta["id"]) == env["UNSIGNED_ID"]
            and re.fullmatch("[0-9a-f]{64}", env["ARCHIVE_DIGEST"])
            and meta["digest"] == "sha256:" + env["ARCHIVE_DIGEST"], "Untrusted build provenance")


def installer(folder, version):
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), "Invalid release version")
    path = folder / f"CareerOS-{version}-windows-x64.exe"
    require(list(folder.iterdir()) == [path] and path.is_file(), "Unexpected artifact contents")
    for item in (folder, path):
        require(not item.is_symlink() and not getattr(item.lstat(), "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT, "Indirect installer")
    return path


def pin(expected, configured):
    require(re.fullmatch("[A-Fa-f0-9]{64}", expected) and expected.lower() == configured.lower(),
            "Publisher pin missing or changed")


def offsets(data):
    require(data[:2] == b"MZ", "Missing PE header")
    pe = struct.unpack_from("<I", data, 60)[0]
    opt = pe + 24
    require(pe >= 64 and data[pe:pe+4] == b"PE\0\0", "Invalid PE")
    magic = struct.unpack_from("<H", data, opt)[0]
    require(magic in (0x10b, 0x20b), "Unsupported PE")
    directory = opt + (96 if magic == 0x10b else 112)
    require(struct.unpack_from("<I", data, directory-4)[0] >= 5
            and struct.unpack_from("<H", data, opt-4)[0] >= directory-opt+40, "Missing certificate directory")
    return opt + 64, directory + 32


def same_payload(original, signed):
    # Allow only the PE checksum, security directory, alignment and one WIN_CERTIFICATE.
    checksum, entry = offsets(original)
    require(original[entry:entry+8] == bytes(8), "Input already signed")
    start, size = struct.unpack_from("<II", signed, entry)
    require(start == ((len(original)+7) & ~7) and start+size == len(signed)
            and size >= 8 and size % 8 == 0, "Invalid certificate bounds")
    length, revision, kind = struct.unpack_from("<IHH", signed, start)
    require(revision == 0x200 and kind == 2 and length > 8 and ((length+7) & ~7) == size
            and not any(signed[start+length:]), "Unexpected certificate table")
    require(original[:checksum] == signed[:checksum]
            and original[checksum+4:entry] == signed[checksum+4:entry]
            and original[entry+8:] == signed[entry+8:len(original)]
            and not any(signed[len(original):start]), "Signed payload differs from build")


def main(mode):
    env = os.environ
    require(env["VERSION"] == json.loads((ROOT / "tauri.conf.json").read_bytes())["version"],
            "Unexpected product version")
    pin((ROOT / "publisher.sha256").read_text().strip(), env["CERT_SHA256"])
    require(env["SIGNER_SUBJECT"].strip(), "Missing approved publisher subject")
    build = installer(Path("unsigned"), env["VERSION"])
    original = build.read_bytes()
    verifier = ["pwsh", "-NoProfile", "-NonInteractive", "-File", str(ROOT / "verify_signpath.ps1")]
    require(hashlib.sha256(original).hexdigest() == env["INSTALLER_SHA256"].lower(), "Wrong installer")
    if mode == "request":
        require(env["UNSIGNED_ID"].isdecimal(), "Missing artifact ID")
        meta = subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/artifacts/{env['UNSIGNED_ID']}"])
        evidence(json.loads(meta), env)
        for key in ("SIGNPATH_ORG", "SIGNPATH_PROJECT", "SIGNPATH_POLICY", "SIGNPATH_CONFIG"):
            require(env[key].strip(), "Incomplete SignPath settings")
        _, entry = offsets(original)
        require(original[entry:entry+8] == bytes(8), "Expected unsigned installer")
        subprocess.run([*verifier, str(build.resolve()), "-Unsigned"], check=True)
    elif mode == "verify":
        path = installer(Path("returned"), env["VERSION"])
        same_payload(original, path.read_bytes())
        subprocess.run([*verifier, str(path.resolve())], check=True)
        Path("dist").mkdir()
        shutil.copyfile(path, Path("dist") / path.name)
    else:
        raise ValueError("Invalid mode")


if __name__ == "__main__":
    main(sys.argv[1])
