"""Build only static, public assets. A verified release is optional."""
import argparse
import base64
from html import escape
import json
import os
import hashlib
from desktop import beta_delivery
from pathlib import Path
import shutil
import subprocess

from cryptography.exceptions import InvalidSignature

from job_studio import update_package as package


ROOT = Path(__file__).resolve().parent
REPO = "KaidoQQ/CareerOS"
BASE = "https://github.com/" + REPO


def asset(release, filename):
    tag = release["tag_name"]
    expected = f"{BASE}/releases/download/{tag}/{filename}"
    items = [item for item in release["assets"] if item["name"] == filename]
    if len(items) != 1 or items[0]["browser_download_url"] != expected or items[0]["state"] != "uploaded":
        raise ValueError("Unexpected release asset")
    return items[0]


def stable(release, fetch, public_key):
    if release["draft"] is not False or release["prerelease"] is not False:
        raise ValueError("Not a stable release")
    tag = release["tag_name"]
    number = tag.removeprefix("careeros-v")
    if package.is_beta(number):
        raise ValueError("Beta assets cannot be public stable downloads")
    if tag != "careeros-v" + number:
        raise ValueError("Unexpected tag")
    manifest = asset(release, "update.json")
    signature = asset(release, "update.sig")
    if manifest["size"] > 4096 or signature["size"] > 256:
        raise ValueError("Metadata too large")
    info = package.verify(fetch(manifest), fetch(signature), public_key, "0.0.0")
    exe = asset(release, package.name(number))
    if (number != info["version"] or exe["size"] != info["size"]
            or exe["digest"] != "sha256:" + info["sha256"]):
        raise ValueError("Release metadata mismatch")
    return number, exe["browser_download_url"], info["sha256"]


def latest(key):
    def api(path, kind):
        return subprocess.run(["gh", "api", f"repos/{REPO}/releases/{path}", "-H", f"Accept: {kind}"],
                              capture_output=True, check=True, timeout=25).stdout

    def fetch(item):
        return api(f"assets/{int(item['id'])}", "application/octet-stream")

    return stable(json.loads(api("latest", "application/vnd.github+json")), fetch, key)


PUBLIC = {
    "index.html", "style.css", "compass.js", "site.js", "beta.html", "demo.html", "demo.js", "beta-update.json", "tour.mp4", "tour.jpg", "tour.en.vtt",
    "bricolage-grotesque.woff2", "bricolage-grotesque-OFL.txt",
    "manrope.woff2", "manrope-OFL.txt",
    "unbounded.woff2", "unbounded-OFL.txt",
}


def beta_access(record, key, pin, *, feed=None):
    if record:
        try:
            info, url = beta_delivery.validate(record, key)
            if hashlib.sha256(url.rsplit("/", 1)[1].encode("ascii")).hexdigest() != pin:
                raise ValueError("Unexpected beta destination")
            if feed is not None:
                data = json.loads(record)
                feed.update({field: data[field] for field in ("manifest", "signature")})
            return (f'<p>Windows x64 · {info["version"]} · {info["size"] / 1048576:.1f} MiB</p>'
                    f'<a class="button" rel="noreferrer" href="{url}">Open private download ↗</a>'
                    f'<p>Choose {info["file"]}. Compare its SHA-256 with this value before opening.</p>'
                    f'<code>{info["sha256"]}</code>')
        except (InvalidSignature, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            print("Beta metadata rejected. Private link disabled.")
    return '<p class="beta-wait">The next Windows build is being prepared.</p>'


def build(out, release=None, *, beta_record="", beta_pin=""):

    out.mkdir(exist_ok=True, parents=True)
    if set(p.name for p in out.iterdir()) - PUBLIC:
        raise ValueError("Build directory must contain public assets only")
    if release:
        version, url, checksum = release
        if url != f"{BASE}/releases/download/careeros-v{version}/{package.name(version)}":
            raise ValueError("Unexpected installer URL")
        action = f'<a class="button" href="{url}">Download for Windows <span aria-hidden="true">↓</span></a>'
        status = f'Version {version} · <a href="#verify">Verify download</a>'
        verification = f'<details id="verify"><summary>How can I verify the download?</summary><p>Run Get-FileHash on the installer in PowerShell. Its SHA-256 should match</p><code>{checksum}</code></details>'
    else:
        action = '<span class="waiting"><i></i> Windows release in preparation</span>'
        status = 'No stable download available yet'
        verification = ''
    html = (ROOT / "src/index.html").read_text("utf8")
    # Render only headings and plain paragraphs from the repository notice.
    notice = (ROOT.parent / "PRIVACY.md").read_text("utf8").strip().split("\n\n")
    html = html.replace("@PRIVACY@", "\n".join(
        f"<h3>{escape(block[3:])}</h3>" if block.startswith("## ") else f"<p>{escape(block)}</p>"
        for block in notice if not block.startswith("# ")
    ))
    logo = (ROOT / "src/compass.png").read_bytes()
    html = html.replace("@LOGO@", "data:image/png;base64," + base64.b64encode(logo).decode("ascii"))
    (out / "index.html").write_text(html.replace("@ACTION@", action).replace("@VERSION@", status)
                                    .replace("@VERIFY@", verification), "utf8")
    for page in ("demo.html", "beta.html"):
        source = (ROOT / "src" / page).read_text("utf8")
        if page == "beta.html":
            key = ROOT.parent / "desktop/update.pub"
            feed = {}
            source = source.replace("@BETA_ACCESS@", beta_access(
                beta_record, key.read_text("ascii").strip() if key.is_file() else "", beta_pin, feed=feed))
            (out / "beta-update.json").write_text(json.dumps(feed), "ascii")
        (out / page).write_text(source.replace("@LOGO@", "data:image/png;base64," +
                                            base64.b64encode(logo).decode("ascii")), "utf8")
    for name in PUBLIC - {"index.html", "demo.html", "beta.html", "beta-update.json"}:
        shutil.copyfile(ROOT / "src" / name, out / name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--latest", action="store_true")
    args = cli.parse_args()
    release = None
    if args.latest:
        key = ROOT.parent / "desktop/update.pub"
        if key.is_file():
            try:
                release = latest(key.read_text("ascii").strip())
            except (InvalidSignature, ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
                print("Stable release unavailable or unverified. Download disabled.")
    build(ROOT / "dist", release,
          beta_record=os.environ.get("BETA_HANDOFF", "") if args.latest else "",
          beta_pin=os.environ.get("BETA_FOLDER_SHA256", ""))
