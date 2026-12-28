import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from desktop import inventory as inv


class DistributionTests(unittest.TestCase):
    def test_inno_zero_resource_requires_versioned_banner(self):
        with patch.object(inv, "pe_version", return_value="0.0.0.0"), patch.object(inv.subprocess, "run") as run:
            run.return_value.stdout = b"Compiler engine version: Inno Setup 6.7.1"
            run.return_value.stderr = b""
            self.assertEqual(inv.compiler_version(self.notice), "6.7.1")
            run.return_value.returncode = 0
            run.return_value.stdout = b"6.7.1\r\n"
            self.assertEqual(inv.compiler_version(self.notice), "6.7.1")
            run.return_value.stdout = b"Unrelated program 6.7.1"
            self.assertEqual(inv.compiler_version(self.notice), "unknown")

    def test_variants_reject_a_third_payload(self):
        primary = inv.fingerprint(self.report, self.key)
        self.report["files"]["runtime/example.dll"] = "b" * 64
        entry = dict(fingerprint=primary, verified_variants={"ci": inv.fingerprint(self.report, self.key)})
        self.assertTrue(inv.pinned(self.report, self.key, entry))
        self.report["files"]["runtime/example.dll"] = "c" * 64
        self.assertFalse(inv.pinned(self.report, self.key, entry))

    def test_inventory_comparison_groups_files_without_paths(self):
        from copy import deepcopy
        from desktop.compare_inventory import compare
        self.report["review_keys"] = {}
        ci = deepcopy(self.report)
        ci["files"]["runtime/example.dll"] = "b" * 64
        ci["files"]["another.dll"] = "c" * 64
        ci["attribution"]["another.dll"] = self.key
        ci["review_keys"][self.key] = "d" * 64
        diff = compare(self.report, ci)
        self.assertEqual(diff["changed_files_by_owner"], {self.key: 1})
        self.assertEqual(diff["only_ci_files_by_owner"], {self.key: 1})
        self.assertEqual(diff["pending"]["ci_only"], [self.key])
        self.assertNotIn("another.dll", json.dumps(diff))

    def test_changed_sidecar_reopens_identity_review(self):
        from copy import deepcopy
        doc = self.root / "source.txt"
        doc.write_bytes(b"fixture")
        key = self.key
        report = self.report
        report["files"]["sbom"] = "b" * 64
        entry = dict(origin="https://example.org", documents={doc.name: inv.digest(doc)},
                     related={"sbom": "b" * 64}, provenance="Example 1.0",
                     fingerprint=inv.fingerprint(report, key))
        (self.root / "supplements.json").write_text(json.dumps({key: entry}))
        changed = deepcopy(report)
        changed["files"]["sbom"] = "c" * 64
        self.assertEqual(inv.supplement(changed, b"", self.root), b"")
        self.assertIn(b"Example 1.0", inv.supplement(report, b"", self.root))
        self.assertIn("signpath-eligibility", report["components"][key]["review"])
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            inv.audit(report, strict=True)

    def test_windows_dependencies_are_filtered_before_collect(self):
        from desktop.windows_runtime import prepare_spec
        from types import SimpleNamespace
        spec = self.root / "sample.spec"
        spec.write_text("pyz = PYZ(a.pure)", encoding="utf8")
        prepare_spec(spec)
        keep = [("WebView2Loader.dll",), ("python311.dll",), ("custom.dll",)]
        analysis = SimpleNamespace(pure=[], binaries=keep + [("VCRUNTIME140.dll",),
                                   ("nested/VCRUNTIME140_1.dll",)],
                                   datas=[("ucrtbase.dll",), ("api-ms-win-crt-time-l1-1-0.dll",)])
        exec(spec.read_text("utf8"), dict(a=analysis, PYZ=list, SPECPATH=inv.TARGET))
        self.assertEqual(analysis.binaries, keep)
        self.assertEqual(analysis.datas, [])
        with self.assertRaises(ValueError):
            prepare_spec(spec)

    def test_inventory_rejects_reintroduced_runtime(self):
        with patch.object(inv, "payload", return_value={"runtime/_internal/UCRTBASE.DLL": "abc"}):
            with self.assertRaisesRegex(ValueError, "Windows prerequisite"):
                inv.generate()

    def test_unrelated_windows_app_cannot_be_approved(self):
        source = self.root / "WindowsApps" / "private-name" / "ucrtbase.dll"
        origin = inv.windows_origin(source)
        self.assertEqual(origin, "unrelated-app-package")
        self.report["components"][self.key]["review"].append(origin)
        decision = dict(fingerprint=inv.fingerprint(self.report, self.key),
                        basis="system-library", evidence="https://example.org",
                        no_commercial_dual_license=True)
        self.assertFalse(inv.reviewed(self.report, self.key, decision))

    def test_native_input_pin_checks_content_and_membership(self):
        from unittest.mock import Mock
        path = self.root / "run.exe"
        path.write_bytes(b"fixture")
        dist = Mock(files=[Path(path.name)])
        dist.locate_file.return_value = path
        decision = dict(native_inputs={path.name: inv.digest(path)})
        self.assertTrue(inv.native_inputs_match(dist, decision))
        path.write_bytes(b"changed")
        self.assertFalse(inv.native_inputs_match(dist, decision))
        dist.files = []
        self.assertFalse(inv.native_inputs_match(dist, decision))

    def test_hook_review_does_not_cover_new_modules(self):
        key = "pypi:pyinstaller-hooks-contrib@1"
        modules = {"hook": key}
        report = dict(components={key: dict(review=["license-review"], notices=["abc"],
                                            source="https://example.org", license="unknown")},
                      files={}, attribution={}, embedded={"runtime/runtime.exe": dict(modules=modules)})
        decision = dict(fingerprint=inv.fingerprint(report, key), basis="open-source",
                        no_commercial_dual_license=True, evidence="https://example.org",
                        runtime_modules=["hook"], license="Apache-2.0", sha256="a"*64)
        with patch.object(inv, "matches_package", return_value=True):
            self.assertTrue(inv.reviewed(report, key, decision))
            modules["other"] = key
            self.assertFalse(inv.reviewed(report, key, decision))

    def test_source_tree_covers_changes_and_extra_files(self):
        before = inv.source_tree(self.root)
        (self.root / ".cargo-ok").write_bytes(b"cache")
        self.assertEqual(before, inv.source_tree(self.root))
        self.notice.write_bytes(b"other")
        changed = inv.source_tree(self.root)
        self.assertNotEqual(before, changed)
        (self.root / "extra.rs").write_text("fn main() {}")
        self.assertNotEqual(changed, inv.source_tree(self.root))

    def test_pynose_requires_complete_external_source_and_no_shadow_copy(self):
        key = "pypi:pynose@1.5.6"
        name = "nose/__init__.py"
        path = "runtime/_internal/" + name
        url = "https://files.pythonhosted.org/packages/example.tar.gz"
        sha = "a" * 64
        decision = dict(source_archive=url, source_sha256=sha,
                        modules_sha256=hashlib.sha256(inv.encode({name: sha})).hexdigest())
        part = dict(license="LGPL-2.1-or-later", supplement=f"{url} SHA256 {sha}")
        modules = {}
        report = dict(embedded={"runtime/runtime.exe": dict(modules=modules)},
                      files={path: sha}, attribution={path: key})
        self.assertTrue(inv.source_available(report, key, part, decision))
        modules["nose.case"] = key
        self.assertFalse(inv.source_available(report, key, part, decision))
        modules.clear()
        report["files"][path] = "b" * 64
        self.assertFalse(inv.source_available(report, key, part, decision))
        report["files"][path] = sha
        part.pop("supplement")
        self.assertFalse(inv.source_available(report, key, part, decision))

    def test_supplement_is_pinned_and_does_not_grant_approval(self):
        part = self.report["components"][self.key]
        part.update(notices=[], review=["notice"])
        doc = self.root / "license.txt"
        doc.write_bytes(b"fixture")
        entry = dict(origin="https://example.org", documents={doc.name: inv.digest(doc)},
                     fingerprint=inv.fingerprint(self.report, self.key))
        (self.root / "supplements.json").write_text(json.dumps({self.key: entry}))
        doc.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Invalid notice"):
            inv.supplement(self.report, b"", self.root)
        doc.write_bytes(b"fixture")
        self.report["files"]["runtime/example.dll"] = "b" * 64
        self.assertEqual(inv.supplement(self.report, b"", self.root), b"")
        self.assertEqual(part["review"], ["notice"])
        self.report["files"]["runtime/example.dll"] = "a" * 64
        self.assertIn(b"fixture", inv.supplement(self.report, b"", self.root))
        self.assertEqual(part["review"], ["license-review"])
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            inv.audit(self.report, strict=True)

    def test_all_supplement_documents_match_manifest(self):
        folder = inv.ROOT / "desktop/notices"
        entries = json.loads((folder / "supplements.json").read_bytes())
        for key, entry in entries.items():
            self.assertTrue(entry["documents"], key)
            for name, checksum in entry["documents"].items():
                self.assertEqual(inv.digest(folder / name), checksum, key)

    def test_webview_notices_only_apply_to_exact_nuget_loader(self):
        sha = "86545b66cdb0603bc26b626fb9ad610cb6e71f28d468f5ea66df23b03dda96d5"
        def part(version, checksum):
            inventory = inv.Inventory()
            return inventory.parts[inv.webview_component(inventory, version, checksum)]
        known = part("1.0.3800.47", sha)
        self.assertEqual(len(known["notices"]), 2)
        self.assertEqual(known["review"], [])
        self.assertIn("verify-redistribution", part("1.0.3800.47", "f"*64)["review"])
        self.assertIn("verify-redistribution", part("1.0.3800.48", sha)["review"])
        with patch.object(inv, "digest", return_value="invalid"), self.assertRaises(ValueError):
            part("1.0.3800.47", sha)

    def test_runtime_version_resource(self):
        from desktop.runtime_version import resource
        data = resource("1.2.3")
        self.assertIn("filevers=(1, 2, 3, 0)", data)
        self.assertIn("prodvers=(1, 2, 3, 0)", data)
        self.assertIn("StringStruct('ProductName', 'CareerOS')", data)
        self.assertIn("StringStruct('ProductVersion', '1.2.3')", data)
        for invalid in ("0.1.0-rc", "1.2", "65536.0.1", "1.2.3'"):
            with self.assertRaises(ValueError):
                resource(invalid)

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.notice = self.root / "LICENSE"
        self.notice.write_bytes(b"fixture license")
        self.inventory = inv.Inventory()
        self.key = self.inventory.add("Example", "1.0", "unknown", "https://example.org", [self.notice])
        self.inventory.files["runtime/example.dll"] = self.key
        self.report, self.text = self.inventory.bundle({"runtime/example.dll": "a" * 64})

    def test_notice_content_and_privacy(self):
        self.assertIn(b"fixture license", self.text)
        self.assertNotIn(str(self.root), json.dumps(self.report))
        self.assertEqual(self.report["notices_sha256"], hashlib.sha256(self.text).hexdigest())
        self.assertEqual(inv.encode(self.report), inv.encode(self.inventory.bundle(self.report["files"])[0]))

    def test_unattributed_files_fail(self):
        with self.assertRaises(ValueError):
            self.inventory.bundle({"runtime/new.dll": "abc"})
        with self.assertRaises(ValueError):
            self.inventory.bundle({})

    def test_review_bound_to_component_and_actual_file(self):
        with self.assertRaises(ValueError):
            inv.audit(self.report, True)
        decision = {self.key: dict(fingerprint=inv.fingerprint(self.report, self.key), basis="open-source",
                                   no_commercial_dual_license=True, evidence="https://example.org/license")}
        inv.audit(self.report, True, decision)
        self.report["files"]["runtime/example.dll"] = "b" * 64
        with self.assertRaises(ValueError):
            inv.audit(self.report, True, decision)

    def test_no_implicit_system_exemption(self):
        key = self.inventory.add("Windows", "10", "LicenseRef-Microsoft", "",
                                 review="system-exception-unconfirmed")
        self.assertIn("system-exception-unconfirmed", self.inventory.parts[key]["review"])
        self.assertIn("notice", self.inventory.parts[key]["review"])

    def test_exact_package_decision_preserves_notices_and_reopens_on_change(self):
        manifest = self.root / "desktop"
        manifest.mkdir()
        lock = manifest / "Cargo.lock"
        checksum = "c" * 64
        lock.write_text(f'[[package]]\nname="sample"\nversion="1"\nchecksum="{checksum}"')
        inventory = inv.Inventory()
        key = inventory.add("cargo:sample", "1", "Unlicense OR MIT",
                            "https://crates.io/crates/sample/1", [self.notice])
        report, original = inventory.bundle({})
        decision = dict(fingerprint=inv.fingerprint(report, key), basis="open-source",
                        no_commercial_dual_license=True, evidence=report["components"][key]["source"],
                        license="MIT", archive="https://static.crates.io/crates/sample/sample-1.crate",
                        sha256=checksum)
        with patch.object(inv, "ROOT", self.root):
            output = inv.apply_reviews(report, original, {key: decision}, strict=True)
            self.assertIn(original, output)
            self.assertIn(b"cargo:sample@1 | MIT", output)
            self.assertEqual(report["notices_sha256"], hashlib.sha256(output).hexdigest())
            self.assertFalse(report["review_keys"])
            for change in (dict(sha256="b"*64), dict(no_commercial_dual_license=False),
                           dict(archive="https://example.org/other"), dict(license="")):
                with self.assertRaises(ValueError):
                    inv.apply_reviews(report, original, {key: dict(decision, **change)}, strict=True)
            report["components"][key]["notices"] = ["0"*64]
            inv.apply_reviews(report, original, {key: decision})
            self.assertIn(key, report["review_keys"])
            self.assertFalse(report["reviewed"])
            report["components"][key]["review"].append("notice")
            decision["fingerprint"] = inv.fingerprint(report, key)
            with self.assertRaises(ValueError):
                inv.audit(report, True, {key: decision})

    def test_wheel_module_change_invalidates_review(self):
        from unittest.mock import Mock
        dist = Mock(version="1", files=[Path("sample.py"), Path("sample.pyd")])
        dist.locate_file.side_effect = lambda name: self.root / name
        for path in dist.files:
            (self.root / path).write_bytes(b"fixture")
        modules = {path.name: inv.digest(self.root / path) for path in dist.files}
        decision = dict(archive="https://files.pythonhosted.org/packages/aa/sample.whl",
                        modules_sha256=hashlib.sha256(inv.encode(modules)).hexdigest())
        with patch.object(inv.metadata, "distribution", return_value=dist):
            self.assertTrue(inv.matches_package("pypi:sample@1", decision))
            self.assertFalse(inv.matches_package("pypi:sample@2", decision))
            (self.root / "sample.pyd").write_bytes(b"changed")
            self.assertFalse(inv.matches_package("pypi:sample@1", decision))

    def test_reviewed_crates_match_lock_and_wheel_evidence_is_present(self):
        records = json.loads((inv.ROOT / "desktop/distribution-review.json").read_text("utf8"))
        for key, decision in records.items():
            if key.startswith("cargo:"):
                self.assertTrue(inv.matches_package(key, decision), key)
            if key.startswith("pypi:"):
                self.assertRegex(decision["modules_sha256"], r"^[a-f0-9]{64}$")

    def test_payload_filters_unrelated_build_outputs(self):
        for name in ("CareerOS.exe", "WebView2Loader.dll", "runtime/runtime.exe", "runtime/_internal/node.exe",
                     "runtime/_internal/job_studio/static/studio.js", "runtime/_internal/resources.json",
                     "old-installer.exe"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"test")
        files = inv.payload(self.root)
        self.assertNotIn("old-installer.exe", files)
        self.assertEqual(len(files), 6)
        loader = self.root / "WebView2Loader.dll"
        loader.unlink()
        with self.assertRaisesRegex(ValueError, "WebView2Loader"):
            inv.payload(self.root)
        loader.write_bytes(b"test")
        (self.root / "runtime/.env").write_bytes(b"fixture")
        with self.assertRaises(ValueError):
            inv.payload(self.root)

    def test_tampering_with_inventory_or_notices_is_rejected(self):
        with patch.object(inv, "OUT", self.root), patch.object(inv, "ROOT", self.root), \
                patch.object(inv, "generate", return_value=(self.report, self.text)):
            for name in ("components.json", "THIRD_PARTY_NOTICES.txt"):
                with patch("sys.argv", ["inventory", "build"]):
                    inv.main()
                with patch("sys.argv", ["inventory", "verify"]):
                    inv.main()
                    (self.root / "compliance" / name).write_bytes(b"changed")
                    with self.assertRaises(ValueError):
                        inv.main()

    def test_loader_uses_active_x64_output_not_stale_sibling(self):
        import json
        with patch.object(inv, "TARGET", self.root):
            folder = self.root / "release/build/webview2-com-sys/out"
            loader = folder / "x64/WebView2Loader.dll"
            loader.parent.mkdir(parents=True)
            loader.write_bytes(b"fixture")
            event = dict(reason="build-script-executed", package_id="registry#webview2-com-sys@1",
                         out_dir=str(folder))
            log = self.root / "components.jsonl"
            log.write_text(json.dumps(event))
            self.assertEqual(inv.webview_loader(), loader.resolve())
            (self.root / "release/WebView2Loader.dll").write_bytes(b"stale")
            self.assertEqual(inv.webview_loader(), loader.resolve())
            log.write_text(json.dumps(event) + "\n" + json.dumps(dict(event, out_dir=str(self.root))))
            with self.assertRaises(ValueError):
                inv.webview_loader()

    def test_incomplete_cargo_evidence(self):
        with patch.object(inv, "TARGET", self.root):
            (self.root / "components.jsonl").write_text('{"reason":"build-finished","success":false}')
            with self.assertRaises(ValueError):
                inv.rust(self.inventory)

    def test_signing_requires_exact_name_and_package_digest(self):
        script = (inv.ROOT / "desktop/sign.ps1").read_text("utf8")
        self.assertIn('Name -cne "CareerOS-$version-windows-x64.exe"', script)
        self.assertIn("-ne $env:INSTALLER_SHA256", script)
        self.assertEqual(script.count("Set-AuthenticodeSignature"), 1)
        workflow = (inv.ROOT / ".github/workflows/release.yml").read_text("utf8")
        self.assertIn("desktop.inventory verify --strict", workflow)
        self.assertIn("needs.package.outputs.installer_sha256", workflow)
