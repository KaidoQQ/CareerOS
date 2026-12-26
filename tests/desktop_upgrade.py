"""Run an offline legacy import and verified rollback under a Unicode directory."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

from filelock import FileLock

from job_studio import desktop_workspace, backup


def test_runtime(exe, base):
    base.mkdir()
    old = base / "old/job_studio_data"
    desktop_workspace.provision(old)
    env = dict(os.environ, LOCALAPPDATA=str(base), CAREEROS_BACKUP_KEY_FILE=str(base/"key"),
               PATH=os.environ["SystemRoot"] + "/System32", PYTHONIOENCODING="cp1250")

    def call(*args, ok=True, answer=None):
        result = subprocess.run([exe, *args], input=answer, env=env, cwd=base, capture_output=True, timeout=60)
        if (result.returncode == 0) != ok:
            raise RuntimeError(result.stderr[-400:])
        return result.stdout.decode("utf8").strip() if ok else None

    workspace = base / "CareerOS/workspace"
    with FileLock(old/"server.lock"):
        call("--import-from", old, ok=False)
    call("--import-from", old.parent)
    assert (workspace/backup.HOLD).exists()
    snapshot = Path(call("--snapshot"))
    assert (snapshot / backup.PAYLOAD).is_file()
    key_path = base / "portable.key"
    call("--export-recovery-key", key_path)
    call("--export-recovery-key", key_path, ok=False)
    call("--recover", snapshot, key_path, ok=False)
    feedback = call("--beta-feedback", answer=b"1\n" * 8)
    assert feedback.count('"passed"') == 8
    call("--prepare-upgrade", "0.0.1", ok=False)
    with FileLock(workspace/"server.lock"):
        call("--prepare-upgrade", "65535.0.0", ok=False)
    call("--prepare-upgrade", "65535.0.0")
    with closing(sqlite3.connect(workspace/backup.DB)) as db:
        db.execute("CREATE TABLE fixture_version(foo TEXT)")
        db.commit()
    output = call("--restore-upgrade", answer=b"RESTORE\n")
    previous = next(workspace.parent.glob("previous-*"))
    # Windows TEMP can spell the same directory using an 8.3 alias.
    reported = Path(output.rsplit("RESTORE: ", 1)[-1].strip())
    assert reported.is_absolute() and reported.samefile(previous), (reported, previous)
    assert "fixture_version" not in backup.inspect(workspace/backup.DB)["rows"]
    assert (workspace/backup.HOLD).exists()
    assert "fixture_version" in backup.inspect(previous/backup.DB)["rows"]
    print("Legacy import, Unicode, lock, downgrade and rollback passed without developer PATH")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test_runtime(Path(sys.argv[1]).resolve(), Path(tmp) / "Проверка обновления")
