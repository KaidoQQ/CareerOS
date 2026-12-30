"""Build-time evidence for the Windows payload. No network or signing privileges."""
import argparse
import ast
from collections import Counter
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tomllib

from desktop.release import inspect
from desktop.windows_runtime import system_library

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "desktop/out"
TARGET = ROOT / "desktop/target"
REPO = "https://github.com/KaidoQQ/CareerOS"
PERMISSIVE = {"MIT", "ISC", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "0BSD",
              "Unicode-3.0", "Zlib", "Unlicense", "PSF-2.0", "MIT OR Apache-2.0",
              "Apache-2.0 OR MIT", "MIT/Apache-2.0", "Apache-2.0/MIT"}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode("utf8") + b"\n"


def safe_file(path):
    if path.is_symlink() or path.absolute() != path.resolve() or not path.is_file():
        raise ValueError(f"Invalid payload file: {path.name}")
    return path


def payload(root):
    inspect(root)
    paths = [root / "CareerOS.exe", root / "WebView2Loader.dll",
             *(p for p in (root / "runtime").rglob("*") if not p.is_dir())]
    return {p.relative_to(root).as_posix(): digest(safe_file(p)) for p in sorted(paths)}


def notices(folder):
    return sorted(p for p in folder.iterdir() if p.is_file() and
                  re.match(r"^(?:LICENSE|LICENCE|COPYING|NOTICE|OFL)(?:$|[-_.])", p.name, re.I))


def pe_version(path):
    import pefile
    with pefile.PE(str(path), fast_load=True) as pe:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        info = getattr(pe, "VS_FIXEDFILEINFO", [])
        if info:
            high, low = info[0].FileVersionMS, info[0].FileVersionLS
            return ".".join(map(str, (high >> 16, high & 65535, low >> 16, low & 65535)))
    return "unknown"


class Inventory:
    def __init__(self):
        self.parts = {}
        self.texts = {}
        self.files = {}
        self.embedded = {}
        self.distributions = {}

    def add(self, name, version, license_id, source, paths=(), *, changes="packaged", review=None):
        key = f"{name}@{version}"
        if key in self.parts:
            return key
        hashes = set()
        for path in paths:
            if not path.is_file():
                continue
            data = safe_file(path).read_bytes()
            checksum = hashlib.sha256(data).hexdigest()
            hashes.add(checksum)
            self.texts[checksum] = data.decode("utf-8-sig", "replace")
        issues = []
        if not version or version == "unknown":
            issues.append("version")
        if not hashes:
            issues.append("notice")
        if not source:
            issues.append("source")
        if license_id not in PERMISSIVE:
            issues.append("license-review")
        if review:
            issues.append(review)
        self.parts[key] = dict(version=version, license=license_id, source=source,
                               changes=changes, notices=sorted(hashes), review=issues)
        return key

    def bundle(self, files):
        notices_text = ["CareerOS | Bundled software notices\n"]
        for key, part in sorted(self.parts.items()):
            notices_text.append(f"{key} | {part['license']} | {part['source']}\n" +
                                "\n".join(part["notices"]))
        for sha, text in sorted(self.texts.items()):
            notices_text.append(f"--- {sha} ---\n{text}")
        data = "\n\n".join(notices_text).encode("utf8")
        if set(self.files) != set(files):
            raise ValueError("Unattributed or missing payload files")
        report = dict(format=1, files=files, attribution=self.files, components=self.parts,
                      embedded=self.embedded, notices_sha256=hashlib.sha256(data).hexdigest(),
                      signing="CareerOS installer only; no nested signing")
        return report, data


def package_index():
    owners = {}
    for dist in metadata.distributions():
        for entry in dist.files or []:
            owners[Path(dist.locate_file(entry))] = dist
    return owners


def python_dist(inv, dist):
    if dist in inv.distributions:
        return inv.distributions[dist]
    name, version = dist.name, dist.version
    key = f"pypi:{name}@{version}"
    if key in inv.parts:
        return key
    m = dist.metadata
    license_id = m.get("License-Expression") or m.get("License") or "unknown"
    if len(license_id) > 90 or "\n" in license_id:
        license_id = "see-notice"
    paths = [Path(dist.locate_file(x)) for x in dist.files or []
             if re.match(r"^(LICENSE|LICENCE|NOTICE|COPYING|ThirdPartyNotices)(?:$|[._-])", x.name, re.I)]
    inv.distributions[dist] = inv.add(
        "pypi:" + name, version, license_id, f"https://pypi.org/project/{name}/{version}/",
        paths, changes="PyInstaller collection; Python modules compiled")
    return inv.distributions[dist]


def javascript(inv):
    meta = json.loads((TARGET / "frontend-inputs.json").read_text("utf8"))
    output, = (v for k, v in meta["outputs"].items() if k.endswith("/studio.js"))
    entries = {}
    for key, info in output["inputs"].items():
        if not key.startswith("node_modules/"):
            if not key.startswith("src/") and key not in {"../desktop/icons/icon.png", "../desktop/tauri.conf.json"}:
                raise ValueError("Unrecognized frontend input")
            continue
        path = (ROOT / "frontend" / key).parent
        while not (path / "package.json").is_file() and path != ROOT / "frontend":
            path = path.parent
            if ROOT not in path.parents:
                raise ValueError("Invalid esbuild input")
        data = json.loads((path / "package.json").read_text("utf8"))
        name, version = data["name"], data["version"]
        component = inv.add("npm:" + name, version, data.get("license"),
                            f"https://www.npmjs.com/package/{name}/v/{version}", notices(path),
                            changes="bundled and minified by esbuild")
        entries[key] = dict(component=component, bytes=info["bytesInOutput"])
    if not entries or output["bytes"] != (OUT / "runtime/_internal/job_studio/static/studio.js").stat().st_size:
        raise ValueError("Missing frontend inputs")
    inv.embedded["runtime/_internal/job_studio/static/studio.js"] = entries


def webview_loader():
    """Resolve the locked x64 loader even when MSVC links the shell statically."""
    outputs = set()
    for line in (TARGET / "components.jsonl").read_text("utf-8-sig").splitlines():
        event = json.loads(line)
        if (event["reason"] == "build-script-executed" and
                "#webview2-com-sys@" in event["package_id"]):
            outputs.add(Path(event["out_dir"]).resolve())
    if len(outputs) != 1:
        raise ValueError("Expected exactly one WebView2 build output")
    loader = (outputs.pop() / "x64/WebView2Loader.dll").resolve(strict=True)
    if not loader.is_relative_to((TARGET / "release/build").resolve()):
        raise ValueError("WebView2 loader outside the Cargo release build")
    return loader


def source_tree(folder):
    files = {path.relative_to(folder).as_posix(): digest(safe_file(path))
             for path in folder.rglob("*") if path.is_file() and path != folder / ".cargo-ok"}
    return hashlib.sha256(encode(files)).hexdigest()


def rust(inv):
    entries = {}
    finished = False
    shell = None
    for line in (TARGET / "components.jsonl").read_text("utf-8-sig").splitlines():
        obj = json.loads(line)
        if obj["reason"] == "build-finished":
            finished = obj["success"]
        if obj["reason"] != "compiler-artifact":
            continue
        manifest = Path(obj["manifest_path"])
        if manifest == ROOT / "desktop/Cargo.toml":
            if obj.get("executable"):
                shell = Path(obj["executable"])
            continue
        if set(obj["target"]["kind"]) <= {"custom-build", "proc-macro", "bin"}:
            continue
        info = tomllib.loads(manifest.read_text("utf8"))["package"]
        name, version = info["name"], info["version"]
        component = inv.add("cargo:" + name, version, info.get("license", "unknown"),
                            f"https://crates.io/crates/{name}/{version}", notices(manifest.parent),
                            changes="Cargo library artifact; link candidate, may include build dependencies")
        if info.get("license") == "MPL-2.0":
            inv.parts[component]["source_tree_sha256"] = source_tree(manifest.parent)
        entries[component] = obj["target"]["kind"]
    if not entries or not finished or not shell or digest(shell) != digest(OUT / "CareerOS.exe"):
        raise ValueError("Shell does not match Cargo build")
    inv.embedded["CareerOS.exe"] = entries


def toc(name):
    value = ast.literal_eval((TARGET / f"full/runtime/{name}-00.toc").read_text("utf8"))
    entries, = (part for part in value if isinstance(part, list) and part)
    return entries


def webview_component(inv, version, checksum):
    # Documents from the exact NuGet package, verified against its native/x64 DLL.
    source = "https://www.nuget.org/packages/Microsoft.Web.WebView2"
    if (version == "1.0.3800.47" and
            checksum == "86545b66cdb0603bc26b626fb9ad610cb6e71f28d468f5ea66df23b03dda96d5"):
        folder = ROOT / "desktop/notices/webview2-1.0.3800.47"
        notices = {
            "LICENSE.txt": "0af8f1b807512aae39c2ac1aa4d0cae65cabecb6fd554b8439a5162a0d6eca55",
            "NOTICE.txt": "106423785c5b7eba0a8e61d1837f2132e9c828e20ad530f565d981c1df60dd90",
        }
        for name, expected in notices.items():
            if digest(safe_file(folder / name)) != expected:
                raise ValueError(f"WebView2 notice differs from NuGet: {name}")
        return inv.add("Microsoft.Web.WebView2", version, "BSD-3-Clause", source + "/" + version,
                       [folder / name for name in notices], changes="Unmodified x64 WebView2Loader.dll only")
    return inv.add("Microsoft.Web.WebView2", version, "LicenseRef-Microsoft-WebView2",
                   source, review="verify-redistribution")


def windows_origin(path):
    """Classify without publishing local paths or account identifiers."""
    path = path.resolve()
    if path.parent == Path(sys.base_prefix).resolve():
        return "python-installation"
    if "windowsapps" in {p.lower() for p in path.parts}:
        return "unrelated-app-package"
    if "redist" in {p.lower() for p in path.parts}:
        return "redistributable-directory"
    return "unverified"


def collect(inv, hashes):
    version = json.loads((ROOT / "desktop/tauri.conf.json").read_text("utf8"))["version"]
    if digest(ROOT / "job_studio/static/studio.js") != hashes["runtime/_internal/job_studio/static/studio.js"]:
        raise ValueError("Frontend was changed after packaging")
    own = inv.add("CareerOS", version, "MIT", REPO, [ROOT / "LICENSE"], changes="project build")
    inv.files["CareerOS.exe"] = own
    loader = "WebView2Loader.dll"
    if digest(webview_loader()) != hashes[loader]:
        raise ValueError("WebView2 loader differs from the Rust build")
    inv.files[loader] = webview_component(inv, pe_version(OUT / loader), hashes[loader])
    career = inv.add("Career-Ops", digest(ROOT / "integrations/career-ops/prescore.generated.mjs"),
                     "MIT", "https://github.com/career-ops-hq/career-ops",
                     [ROOT / "integrations/career-ops/LICENSE"], changes="adapted scorer and local adapter")
    owners = package_index()
    py = inv.add("CPython", platform.python_version(), "PSF-2.0", "https://github.com/python/cpython",
                 [Path(sys.base_prefix) / "LICENSE.txt"], changes="frozen standard library and interpreter")
    freezer = python_dist(inv, metadata.distribution("pyinstaller"))
    modules = {}
    for name, source, kind in toc("PYZ") + toc("PKG"):
        if not kind.startswith(("PYMODULE", "PYSOURCE")):
            continue
        path = Path(source)
        if path in owners:
            key = python_dist(inv, owners[path])
        elif name.startswith(("pyi_", "pyimod", "pyiboot")):
            key = freezer
        elif path.is_relative_to(ROOT / "job_studio") or path == ROOT / "desktop/runtime.py":
            key = own
        elif source == "-":
            continue  # synthetic namespace
        elif (path.is_relative_to(Path(sys.base_prefix) / "Lib") and
              "site-packages" not in path.parts) or name == "struct":
            key = py
        else:
            key = inv.add("module:" + name, "unknown", "unknown", "")
        modules[name] = key
    inv.embedded["runtime/runtime.exe"] = dict(bootloader=freezer, modules=modules)
    for name, source, kind in toc("COLLECT"):
        path = Path(source)
        rel = Path(name).as_posix()
        file = "runtime/" + ("" if kind == "EXECUTABLE" else "_internal/") + rel
        if file not in hashes or file in inv.files:
            raise ValueError(f"Invalid PyInstaller entry: {rel}")
        target = OUT / file
        base = target.name.lower()
        if file == "runtime/runtime.exe":
            key = own
        elif base == "node.exe":
            ver = pe_version(target).removesuffix(".0")
            key = inv.add("Node.js:" + rel, ver, "MIT", f"https://github.com/nodejs/node/tree/v{ver}",
                          [target.parent / "LICENSE", path.parent / "LICENSE"], review="bundled-notices")
        elif base.startswith(("api-ms-win-", "ucrtbase", "vcruntime")):
            family = "api-set" if base.startswith("api-ms-win-") else base
            key = inv.add("Windows:" + family, pe_version(target), "LicenseRef-Microsoft",
                          "https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files",
                          review="system-exception-unconfirmed")
            part = inv.parts[key]
            origin = windows_origin(path)
            part.setdefault("origins", {})[rel] = origin
            if origin == "unrelated-app-package" and "unrelated-app-package" not in part["review"]:
                part["review"].append("unrelated-app-package")
        elif base in ("libssl-3.dll", "libcrypto-3.dll"):
            key = inv.add("OpenSSL", pe_version(target), "Apache-2.0",
                          "https://github.com/openssl/openssl", review="verify-native-build")
        elif base == "sqlite3.dll":
            key = inv.add("SQLite", pe_version(target), "LicenseRef-Public-Domain",
                          "https://sqlite.org/src/", review="verify-native-build")
        elif base == "libffi-8.dll":
            key = inv.add("libffi", pe_version(target), "MIT", "https://github.com/libffi/libffi",
                          [Path(sys.base_prefix) / "LICENSE.txt"], review="verify-native-build")
        elif base.startswith("codicon") and base.endswith(".ttf"):
            key = inv.add("Codicons", hashes[file], "unknown", "https://github.com/microsoft/vscode-codicons",
                          review="font-provenance")
        elif target.suffix.lower() in (".woff", ".woff2", ".ttf", ".otf"):
            key = inv.add("font:" + base, "unknown", "unknown", "", review="font-provenance")
        elif base == "selenium-manager.exe":
            key = inv.add("Selenium Manager", pe_version(target), "Apache-2.0",
                          "https://github.com/SeleniumHQ/selenium/tree/trunk/rust",
                          review="nested-binary")
        elif base.endswith(".exe"):
            key = inv.add("nested:" + rel, pe_version(target), "unknown", "", review="nested-binary")
        elif path in owners:
            key = python_dist(inv, owners[path])
            if key.startswith("pypi:pynose@") and rel.startswith("nose/"):
                inv.parts[key]["changes"] = "Unmodified replaceable Python source in runtime/_internal/nose"
        elif rel.startswith("integrations/career-ops/"):
            key = career
        elif rel.startswith(("desktop/", "job_studio/")) or rel == "resources.json":
            allowed = {"desktop/tauri.conf.json", "desktop/update.pub", "desktop/publisher.sha256",
                       "job_studio/mcp_server.py", "resources.json", "job_studio/static/index.html",
                       "job_studio/static/studio.css", "job_studio/static/studio.js",
                       "job_studio/static/launch.js", "job_studio/static/recovery.js"}
            if rel not in allowed:
                raise ValueError(f"Unreviewed project resource: {rel}")
            key = own
        elif (base == "base_library.zip" or base.startswith("python") and base.endswith(".dll")
              or path.is_relative_to(Path(sys.base_prefix) / "DLLs") and base.endswith(".pyd")):
            key = py
        elif rel.startswith(("_tcl_data/", "_tk_data/", "tcl8/")) or base in ("tcl86t.dll", "tk86t.dll"):
            stem = "tk" if "tk" in rel.split("/")[0] else "tcl"
            key = inv.add(stem, "8.6", "TCL", "https://www.tcl.tk/",
                          [OUT / f"runtime/_internal/_{stem}_data/license.terms"], review="verify-patch-version")
        else:
            key = inv.add("unresolved:" + rel, pe_version(target) if base.endswith(".dll") else "unknown",
                          "unknown", "")
        inv.files[file] = key


def compiler_version(compiler):
    version = pe_version(compiler)
    if version not in {"unknown", "0.0.0.0"}:
        return version
    # Some ISCC builds set the PE version to zero. Read the compiler banner.
    # ISCC 6.7.1 only prints the engine version after reading a script.
    # Pass a fixed, output-free probe rather than an application script.
    result = subprocess.run([str(safe_file(compiler)), "-"], timeout=15,
                            capture_output=True, input=(
                                b"[Setup]\r\nAppName=VersionProbe\r\nAppVersion=1\r\n"
                                b"CreateAppDir=no\r\nUninstallable=no\r\nOutput=no\r\n"))
    banner = (result.stdout + result.stderr).decode("ascii", "ignore")
    match = re.search(r"(?im)^Compiler engine version:[^\r\n]*?\b(\d+\.\d+\.\d+(?:\.\d+)?)\b", banner)
    return match.group(1) if match else "unknown"


def generate():
    hashes = payload(OUT)
    forbidden = sorted(name for name in hashes if system_library(name))
    if forbidden:
        raise ValueError(f"Application-local Windows prerequisite: {forbidden[0]}")
    inv = Inventory()
    collect(inv, hashes)
    javascript(inv)
    rust(inv)
    compiler = Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6/ISCC.exe"
    if compiler.is_file():
        key = inv.add("Inno Setup", compiler_version(compiler), "LicenseRef-Inno-Setup",
                      "https://jrsoftware.org/files/is/license.txt", notices(compiler.parent),
                      changes="installer engine; outside the application tree", review="installer-engine")
        inv.parts[key]["engine_files"] = {
            p.name: digest(safe_file(p)) for p in compiler.parent.iterdir()
            if p.is_file() and re.fullmatch(
                r"ISCC\.exe|ISCmplr\.dll|ISSetup\.dll|Setup(?:Ldr)?\.e(?:32|64)", p.name, re.I)}
    else:
        inv.add("Inno Setup", "unknown", "LicenseRef-Inno-Setup",
                "https://jrsoftware.org/isinfo.php", review="installer-engine")
    if not set(inv.embedded).issubset(hashes):
        raise ValueError("Missing embedded component carrier")
    return inv.bundle(hashes)


def native_inputs_match(dist, decision):
    expected = decision.get("native_inputs", {})
    if not expected:
        return True
    inputs = {f.as_posix(): Path(dist.locate_file(f)) for f in dist.files or []
              if f.as_posix() in expected and ".." not in f.parts and not f.is_absolute()}
    return (inputs.keys() == expected.keys() and
            all(path.is_file() and digest(safe_file(path)) == expected[name]
                for name, path in inputs.items()))


def package_module(dist, entry):
    path = Path(dist.locate_file(entry))
    # pip records these two wheel scripts relative to Lib/site-packages.
    if dist.name == "pywin32" and entry.as_posix() in {
        "../../Scripts/pywin32_postinstall.py", "../../Scripts/pywin32_testall.py"
    }:
        expected = Path(sys.prefix) / "Scripts" / entry.name
        if path.resolve() != expected.absolute():
            raise ValueError("Unexpected pywin32 script location")
        path = expected
    return digest(safe_file(path))


def matches_package(key, decision):
    kind, _, package = key.partition(":")
    name, version = package.rsplit("@", 1)
    if kind == "cargo":
        if decision.get("archive") != f"https://static.crates.io/crates/{name}/{name}-{version}.crate":
            return False
        lock = tomllib.loads((ROOT / "desktop/Cargo.lock").read_text("utf8"))
        return any(p["name"] == name and p["version"] == version
                   and p.get("checksum") == decision["sha256"] for p in lock["package"])
    if kind == "pypi":
        if not re.fullmatch(r"https://files\.pythonhosted\.org/packages/[\w./+-]+\.whl",
                            decision.get("archive", "")):
            return False
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            return False
        modules = {f.as_posix(): package_module(dist, f)
                   for f in dist.files or [] if f.suffix in {".py", ".pyd"}}
        return bool(modules) and dist.version == version and native_inputs_match(dist, decision) and (
            hashlib.sha256(encode(modules)).hexdigest() == decision.get("modules_sha256"))
    return False


def source_available(report, key, part, decision):
    license_id = part["license"]
    if license_id not in {"MPL-2.0", "LGPL-2.1-or-later"}:
        return True
    url = decision.get("source_archive", "")
    checksum = decision.get("source_sha256", "")
    if not (re.fullmatch(r"[a-f0-9]{64}", checksum)
            and f"{url} SHA256 {checksum}" in part.get("supplement", "")):
        return False
    if key.startswith("cargo:"):
        return (url == decision["archive"] and checksum == decision["sha256"]
                and bool(part.get("source_tree_sha256")))
    if not re.fullmatch(r"https://files\.pythonhosted\.org/packages/[\w./+-]+\.tar\.gz", url):
        return False
    if license_id == "MPL-2.0":
        return True
    modules = report["embedded"]["runtime/runtime.exe"]["modules"]
    prefix = "runtime/_internal/"
    sources = {path[len(prefix):]: report["files"][path]
               for path, owner in report["attribution"].items()
               if owner == key and path.startswith(prefix + "nose/") and path.endswith(".py")}
    return (key.startswith("pypi:pynose@") and "nose/__init__.py" in sources
            and not any(m == "nose" or m.startswith("nose.") for m in modules)
            and hashlib.sha256(encode(sources)).hexdigest() == decision.get("modules_sha256"))


def pinned(report, key, entry):
    current = fingerprint(report, key)
    return current == entry.get("fingerprint") or current in entry.get("verified_variants", {}).values()


def reviewed(report, key, decision):
    if "unrelated-app-package" in report["components"][key]["review"]:
        return False
    if not (pinned(report, key, decision)
            and decision.get("basis") in ("open-source", "system-library")
            and decision.get("no_commercial_dual_license") is True
            and re.fullmatch(r"https://[^\s]+", decision.get("evidence", ""))):
        return False
    if not key.startswith(("cargo:", "pypi:")):
        return True
    if key.partition("@")[0] in {"pypi:pyinstaller", "pypi:pyinstaller-hooks-contrib", "pypi:pywin32"}:
        modules = report["embedded"]["runtime/runtime.exe"]["modules"]
        actual = sorted(name for name, owner in modules.items() if owner == key)
        if not actual or actual != decision.get("runtime_modules"):
            return False
        if key.startswith(("pypi:pyinstaller@", "pypi:pywin32@")) and not decision.get("native_inputs"):
            return False
    part = report["components"][key]
    return bool(part["review"] == ["license-review"] and part["notices"]
                and decision.get("basis") == "open-source" and decision.get("license")
                and decision["evidence"] == part["source"]
                and re.fullmatch(r"[a-f0-9]{64}", decision.get("sha256", ""))
                and matches_package(key, decision)
                and source_available(report, key, part, decision))


def audit(report, strict=False, approvals=None):
    issues = {}
    accepted = {}
    for key, part in report["components"].items():
        if not part["review"]:
            continue
        decision = (approvals or {}).get(key, {})
        if reviewed(report, key, decision):
            accepted[key] = dict(decision, fingerprint=fingerprint(report, key))
        else:
            issues[key] = part["review"]
    totals = Counter(issue for group in issues.values() for issue in group)
    print(f"{len(report['files'])} payload files, {len(report['components'])} components, "
          f"{len(accepted)} reviewed, {len(issues)} need review: {dict(sorted(totals.items()))}")
    if strict and issues:
        print(f"{len(issues)} unresolved, including {sorted(issues)[:5]}")
        raise ValueError("Unresolved distribution rights. Review the build inventory before signing.")
    return accepted


def supplement(report, text, folder):
    """Attach upstream texts only to the exact original payload they document."""
    manifest = folder / "supplements.json"
    if not manifest.exists():
        return text
    entries = json.loads(safe_file(manifest).read_text("utf8"))
    chunks = [text]
    emitted = set()
    for key, entry in sorted(entries.items()):
        if key not in report["components"] or not pinned(report, key, entry):
            continue
        if any(report["files"].get(name) != sha for name, sha in entry.get("related", {}).items()):
            continue
        part = report["components"][key]
        chunks.append(f"\n{key} | {entry['origin']}\n".encode())
        for name, checksum in sorted(entry["documents"].items()):
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+\.txt", name):
                raise ValueError("Invalid notice filename")
            data = safe_file(folder / name).read_bytes()
            if not data.decode("utf8").strip() or hashlib.sha256(data).hexdigest() != checksum:
                raise ValueError(f"Invalid notice: {name}")
            if checksum not in emitted:
                chunks.extend([f"--- {checksum} ---\n".encode(), data, b"\n"])
                emitted.add(checksum)
            else:
                chunks.append(f"See notice {checksum}\n".encode())
        if entry["documents"]:
            part["supplement"] = entry["origin"]
            part["notices"] = sorted(set(part["notices"]) | set(entry["documents"].values()))
            part["review"] = [r for r in part["review"] if r != "notice"] or ["license-review"]
            if "provenance" in entry:
                # Identity and notice checks do not establish eligibility for signing.
                part["provenance"] = entry["provenance"]
                part["related"] = entry.get("related", {})
                chunks.append((entry["provenance"] + "\n").encode())
                resolved = {"verify-patch-version", "verify-native-build", "font-provenance"}
                part["review"] = sorted(set(part["review"]).difference(resolved) | {"signpath-eligibility"})
    return b"".join(chunks)


def apply_reviews(report, text, decisions, *, strict=False):
    text = supplement(report, text, ROOT / "desktop/notices")
    accepted = audit(report, strict=strict, approvals=decisions)
    report["reviewed"] = accepted
    report["review_keys"] = {k: fingerprint(report, k) for k, v in report["components"].items()
                             if v["review"] and k not in accepted}
    lines = ["CareerOS distribution choices. Full upstream notices follow.",
             "Python modules are packaged by PyInstaller. Rust libraries are compiled into the shell."]
    for key, entry in sorted(accepted.items()):
        lines.append(f"{key} | {entry.get('license', entry['basis'])} | {entry['evidence']}")
    if accepted:
        text = ("\n".join(lines) + "\n\n").encode("utf8") + text
    report["notices_sha256"] = hashlib.sha256(text).hexdigest()
    return text


def fingerprint(report, key):
    files = {f: report["files"][f] for f, owner in report["attribution"].items() if owner == key}
    return hashlib.sha256(encode([key, report["components"][key], files])).hexdigest()


def verify_beta_inventory(report, version):
    """Additional decisions for this exact beta payload only. Never authorize SignPath."""
    from job_studio import update_package
    if not update_package.is_beta(version) or "CareerOS@" + version not in report["components"]:
        raise ValueError("Beta inventory version mismatch")
    policies = json.loads((ROOT / "desktop/beta-distribution.json").read_text("utf8"))
    unresolved = report["review_keys"]
    for key in unresolved:
        policy = policies.get(key, {})
        if (not report["components"][key]["notices"] or not policy.get("conditions")
                or not policy.get("evidence", "").startswith("https://")
                or policy.get("fingerprint") != fingerprint(report, key)):
            raise ValueError(f"Unreviewed beta component: {key}")
    print(f"Beta-only redistribution checks passed for {len(unresolved)} additional components")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["build", "verify"])
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--beta-version")
    parser.add_argument("--installed", type=Path)
    args = parser.parse_args()
    folder = OUT / "compliance"
    if folder.is_symlink() or folder.resolve() != folder.absolute():
        raise ValueError("Invalid inventory folder")
    report, text = generate()
    decisions = ROOT / "desktop/distribution-review.json"
    approvals = json.loads(decisions.read_text("utf8")) if decisions.exists() else {}
    text = apply_reviews(report, text, approvals, strict=args.strict)
    if args.beta_version:
        if args.command != "verify":
            raise ValueError("Beta approval is verification only")
        verify_beta_inventory(report, args.beta_version)
    if args.installed and payload(args.installed) != report["files"]:
        raise ValueError("Installed files differ from staging")
    for name, data in [("components.json", encode(report)), ("THIRD_PARTY_NOTICES.txt", text)]:
        path = folder / name
        if args.command == "build":
            folder.mkdir(exist_ok=True)
            if path.exists() or path.is_symlink():
                safe_file(path)
            path.write_bytes(data)
        elif safe_file(path).read_bytes() != data:
            raise ValueError(f"Payload or inventory changed: {name}")
        if args.installed and safe_file(args.installed / "compliance" / name).read_bytes() != data:
            raise ValueError(f"Installed evidence changed: {name}")


if __name__ == "__main__":
    main()
