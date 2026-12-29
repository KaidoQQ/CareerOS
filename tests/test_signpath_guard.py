import hashlib
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from desktop import signpath_guard as guard


def fixture(magic=0x10b):
    data = bytearray(513)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 128)
    data[128:132] = b"PE\0\0"
    struct.pack_into("<H", data, 148, 240)
    struct.pack_into("<H", data, 152, magic)
    directory = 152 + (96 if magic == 0x10b else 112)
    struct.pack_into("<I", data, directory-4, 16)
    data[-1] = 123
    signed = data + bytes(7) + struct.pack("<IHH8s", 16, 512, 2, b"fixture")
    struct.pack_into("<I", signed, 216, 99)
    struct.pack_into("<II", signed, directory+32, 520, 16)
    return data, signed


class SignPathTests(unittest.TestCase):
    def test_run_repository_archive_and_tag(self):
        env = dict(GITHUB_REPOSITORY=guard.REPO, GITHUB_EVENT_NAME="push", GITHUB_REF_PROTECTED="true",
                   GITHUB_REF="refs/tags/careeros-v1.2.3", VERSION="1.2.3", GITHUB_RUN_ID="9",
                   GITHUB_SHA="a"*40, GITHUB_REPOSITORY_ID="7", UNSIGNED_ID="11", ARCHIVE_DIGEST="b"*64)
        run = dict(id=9, head_sha="a"*40, repository_id=7, head_repository_id=7)
        meta = dict(id=11, name="unsigned-installer", expired=False, digest="sha256:"+"b"*64, workflow_run=run)
        guard.evidence(meta, env)
        for key in env:
            with self.subTest(key=key), self.assertRaises(ValueError):
                guard.evidence(meta, {**env, key: "wrong"})
        for change in (dict(expired=True), dict(name="other"), dict(workflow_run=dict(run, head_repository_id=8))):
            with self.assertRaises(ValueError):
                guard.evidence(dict(meta, **change), env)

    def test_only_certificate_and_checksum_may_change(self):
        for magic in (0x10b, 0x20b):
            original, signed = fixture(magic)
            guard.same_payload(original, signed)
            for index in (0, 60, 152, 300, 512, 514, 520, 526):
                changed = signed.copy()
                changed[index] ^= 1
                with self.subTest(index=index), self.assertRaises(ValueError):
                    guard.same_payload(original, changed)
            for changed in (original, signed[:-1], signed+b"extra"):
                with self.assertRaises(ValueError):
                    guard.same_payload(original, changed)

    def test_certificate_rotation_requires_matching_new_pin(self):
        guard.pin("a"*64, "A"*64)
        for value in ("b"*64, "", "a"*63):
            with self.assertRaises(ValueError):
                guard.pin("a"*64, value)
        guard.pin("b"*64, "b"*64)

    def test_only_verified_result_reaches_manifest(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(tmp)
        self.enterContext(patch.object(guard, "ROOT", tmp))
        (tmp/"publisher.sha256").write_text("a"*64)
        (tmp/"tauri.conf.json").write_text('{"version":"1.0.0"}')
        name = "CareerOS-1.0.0-windows-x64.exe"
        original, signed = fixture()
        for folder, body in (("unsigned", original), ("returned", signed)):
            Path(folder).mkdir()
            (Path(folder)/name).write_bytes(body)
        self.enterContext(patch.dict(os.environ, VERSION="1.0.0", CERT_SHA256="a"*64,
                                     SIGNER_SUBJECT="CN=Fixture", INSTALLER_SHA256=hashlib.sha256(original).hexdigest()))
        with patch.object(guard.subprocess, "run") as verify:
            extra = Path("returned/other.exe")
            extra.touch()
            with self.assertRaises(ValueError):
                guard.main("verify")
            extra.unlink()
            with patch.dict(os.environ, INSTALLER_SHA256="0"*64), self.assertRaises(ValueError):
                guard.main("verify")
            verify.assert_not_called()
            verify.side_effect = RuntimeError("untrusted publisher")
            with self.assertRaises(RuntimeError):
                guard.main("verify")
            self.assertFalse(Path("dist").exists())
            verify.side_effect = None
            guard.main("verify")
            self.assertEqual((Path("dist")/name).read_bytes(), signed)
            self.assertTrue(verify.call_args.kwargs["check"])
