"""Read-only evidence for manual SignPath review. Never submits or signs a build."""
import argparse
import ast
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
REPO = "KaidoQQ/CareerOS"


def review_files(root):
    """Flag direct calls and attribute references for review, excluding comments."""
    for path in sorted((root / "job_studio").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        if any(isinstance(node, ast.Attribute) and node.attr in {
                "solve_captcha", "uc_gui_click_captcha", "uc_gui_handle_captcha",
                "uc_gui_click_cf", "uc_gui_click_rc"} for node in ast.walk(tree)):
            yield path.relative_to(root).as_posix()


def source_evidence(root):
    def read(name):
        return (root / name).read_text(encoding="utf-8-sig")

    pages = ("README.md", "website/src/index.html")
    workflows = (".github/workflows/release.yml", ".github/workflows/ci.yml")
    release = read(workflows[0])
    return {
        "license_header": read("LICENSE").splitlines()[0],
        "code_signing_policy_mentions": {
            page: "code signing policy" in read(page).casefold() for page in pages
        },
        "privacy_policy_mentions": {
            page: bool(re.search(r"privacy (policy|notice)", read(page), re.I)) for page in pages
        },
        "runner_labels": sorted(set(label.strip() for name in workflows
                                    for label in re.findall(r"(?m)^\s*runs-on:\s*([^\n#]+)", read(name)))),
        "artifact_upload_declared": "actions/upload-artifact@" in release,
        "signpath_action_declared": "signpath/github-action-submit-signing-request@" in release.lower(),
        "browser_review_files": list(review_files(root)),
    }


def release_evidence(releases):
    published = [r for r in releases if not r["draft"] and r.get("published_at")]
    return {"published": len(published),
            "with_exe": sum(any(a["name"].lower().endswith(".exe") for a in r["assets"])
                            for r in published)}


def public_evidence(repo, releases):
    """Public signals only. Neither CI artifacts nor stars establish eligibility."""
    if repo["private"] or repo["full_name"] != REPO:
        raise ValueError("Expected the public CareerOS repository")
    result = release_evidence(releases)
    result.update(stars=repo["stargazers_count"], forks=repo["forks_count"],
                  releases_url=f"https://github.com/{REPO}/releases",
                  windows_releases=[], review_required=True)
    for release in releases:
        if release["draft"] or not release.get("published_at"):
            continue
        assets = [a for a in release["assets"] if a.get("state") == "uploaded"
                  and a.get("size", 0) > 0 and
                  re.fullmatch(r"CareerOS-\d+\.\d+\.\d+(?:-[\w.-]+)?-windows-x64\.exe", a["name"])]
        if assets:
            result["windows_releases"].append({
                "url": release["html_url"], "published_at": release["published_at"],
                "prerelease": release["prerelease"],
                "downloads": sum(a["download_count"] for a in assets),
            })
    return result


def windows_metadata(path, version):
    # Read version resources only. Do not execute the installer.
    import os
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = """
    $ErrorActionPreference = 'Stop'
    $v = (Get-Item -LiteralPath $env:CAREEROS_INSPECT).VersionInfo
    @([string]$v.ProductName, [string]$v.ProductVersion, [string]$v.FileVersion) | ConvertTo-Json -Compress
    """
    raw = subprocess.check_output([shell, "-NoProfile", "-NonInteractive", "-Command", script],
                                  env=dict(os.environ, CAREEROS_INSPECT=str(path.resolve(strict=True))),
                                  timeout=15)
    name, product, file_version = (v.strip() for v in json.loads(raw))
    return {"product_name_matches": name == "CareerOS", "product_version_matches": product == version,
            "file_version_present": bool(file_version)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--github", action="store_true", help="Read public repository metrics and releases via gh")
    parser.add_argument("--installer", type=Path)
    parser.add_argument("--app-dir", type=Path)
    args = parser.parse_args()
    report = source_evidence(ROOT)
    if args.github:
        repo = json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}"], timeout=45))
        pages = json.loads(subprocess.check_output(
            ["gh", "api", "--paginate", "--slurp", f"repos/{REPO}/releases?per_page=100"],
            timeout=45))
        report["github"] = public_evidence(repo, [r for page in pages for r in page])
    version = json.loads((ROOT / "desktop/tauri.conf.json").read_text("utf8"))["version"]
    if args.installer:
        report["installer"] = windows_metadata(args.installer, version)
    if args.app_dir:
        for item in ("CareerOS.exe", "runtime/runtime.exe"):
            report[item] = windows_metadata(args.app_dir / item, version)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
