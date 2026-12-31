"""Local operator tool. No public admin endpoint."""
import argparse
import getpass
import hashlib
from pathlib import Path
import re
import secrets
import shutil
import subprocess


def issue(email, days):
    email = email.strip().lower()
    if not re.fullmatch(r"[!-~]{3,254}", email) or email.count("@") != 1 or not 1 <= days <= 30:
        raise ValueError("Invalid address or lifetime")
    code = secrets.token_hex(16)
    digest = hashlib.sha256((email + "\0" + code).encode()).hexdigest()
    ident = secrets.token_hex(12)
    sql = f"INSERT INTO invites VALUES('{ident}','{digest}',unixepoch()+{days * 86400})"
    return ident, "-".join(code[i:i+8] for i in range(0, 32, 8)), sql


def revoke(ident):
    if not re.fullmatch("[a-f0-9]{24}", ident):
        raise ValueError("Invalid invitation ID")
    return f"DELETE FROM invites WHERE id='{ident}'"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--revoke")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--remote", action="store_true")
    args = parser.parse_args()
    if args.revoke:
        sql = revoke(args.revoke)
    else:
        ident, code, sql = issue(getpass.getpass("Invitation email: "), args.days)
    subprocess.run([shutil.which("wrangler") or "wrangler", "d1", "execute", "careeros-beta",
                    "--remote" if args.remote else "--local", "--command", sql],
                   cwd=Path(__file__).parent, check=True)
    if not args.revoke:
        print("Save this ID for revocation:", ident)
        print("Send privately:", code)
