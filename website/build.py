"""Build only static, public assets. A verified release is optional."""
import argparse
import base64
from html import escape
import json
import os
import hashlib
from website.discovery import metadata, sitemap
from desktop import beta_delivery
from job_studio import release_notes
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


SHOTS = {"skills.png", "pay.png", "trends.png", "roadmap.png"}
PUBLIC = {
    "social.png", "sitemap.xml",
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
            return (f'<p>Version {info["version"]} · {info["size"] / 1048576:.1f} MiB</p>'
                    f'<a class="button" rel="noreferrer" href="{url}">Open private download</a>'
                    f'<p>Choose {info["file"]}. The Windows publisher may be unknown. Before opening, check the file with Get-FileHash in PowerShell. Stop if the SHA-256 differs.</p>'
                    f'<code>{info["sha256"]}</code>')
        except (InvalidSignature, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            print("Beta metadata rejected. Private link disabled.")
    return ('<button class="button" type="button" disabled aria-describedby="beta-wait">'
            'Download for Windows · Coming soon</button>'
            '<p id="beta-wait">We’re preparing the installer. Once it’s ready, invited testers can download it here.</p>')


def changelog(feed):
    # The feed is populated only after signature verification.
    current = json.loads(base64.b64decode(feed["manifest"]))["version"] if feed else None
    entries = []
    for version, notes in release_notes.HISTORY.items():
        if not package.is_beta(version):
            continue
        if version == release_notes.NEXT_BETA and (not current or package.version(current) < package.version(version)):
            label = f"Coming up · {version}"
        elif current and package.version(version) <= package.version(current):
            label = f"Windows · {version}"
        else:
            continue
        lines = "".join(f"<p>{escape(line)}</p>" for line in notes["en"].splitlines())
        entries.append(f"<h3>{escape(label)}</h3>{lines}")
    return "".join(entries)


def with_counts(html, worker, page):
    tag = f'<script defer src="counts.js" data-page="{page}" data-endpoint="{worker}/counts"></script>'
    return html.replace("</head>", tag + "\n</head>")


def build(out, release=None, *, beta_record="", beta_pin="", worker="", google_verification=""):

    out.mkdir(exist_ok=True, parents=True)
    if set(p.name for p in out.iterdir()) - SHOTS - PUBLIC - {"invite.js", "counts.js"}:
        raise ValueError("Build directory must contain public assets only")
    if not worker:
        (out / "counts.js").unlink(missing_ok=True)
        (out / "invite.js").unlink(missing_ok=True)
    if release:
        version, url, checksum = release
        if url != f"{BASE}/releases/download/careeros-v{version}/{package.name(version)}":
            raise ValueError("Unexpected installer URL")
        action = f'<a class="button" href="{url}">Download for Windows</a>'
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
    key = ROOT.parent / "desktop/update.pub"
    feed = {}
    if worker:
        from website.invite import prepare
        access = prepare(worker, key.read_text("ascii").strip(), feed)
        shutil.copyfile(ROOT / "src/counts.js", out / "counts.js")
        html = html.replace("form-action 'none'", f"connect-src {worker}; form-action 'none'")
        html = with_counts(html, worker, "home")
        shutil.copyfile(ROOT / "src/invite.js", out / "invite.js")
    else:
        access = beta_access(beta_record, key.read_text("ascii").strip() if key.is_file() else "", beta_pin, feed=feed)
    beta_link = "Download the beta by invitation" if feed else "Closed beta · Downloads not open yet"
    if worker and 'id="request-open"' in access:
        beta_link = "Apply for the closed beta or use your invitation"
    (out / "sitemap.xml").write_text(sitemap(), "utf8")
    html = metadata("index.html", html, google_verification)
    (out / "index.html").write_text(html.replace("@CHANGELOG@", changelog(feed)).replace("@ACTION@", action).replace("@VERSION@", status)
                                    .replace("@BETA_LINK@", beta_link).replace("@VERIFY@", verification), "utf8")
    (out / "beta-update.json").write_text(json.dumps(feed), "ascii")
    for page in ("demo.html", "beta.html"):
        source = (ROOT / "src" / page).read_text("utf8")
        if page == "beta.html":
            if worker:
                source = with_counts(source, worker, "beta")
                source = source.replace("form-action 'none'", f"connect-src {worker}; form-action {worker}")
                source = source.replace("no-referrer", "strict-origin").replace(
                    "sign in to Google Drive with the address on your invitation",
                    "enter your invitation email and private code")
            source = source.replace("@BETA_ACCESS@", access)
        (out / page).write_text(metadata(page, source).replace("@LOGO@", "data:image/png;base64," +
                                            base64.b64encode(logo).decode("ascii")), "utf8")
    for name in SHOTS:
        shutil.copyfile(ROOT.parent / "docs/screenshots" / name, out / name)
    for name in PUBLIC - {"sitemap.xml", "index.html", "demo.html", "beta.html", "beta-update.json"}:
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
          google_verification=os.environ.get("GOOGLE_SITE_VERIFICATION", "") if args.latest else "",
          beta_record=os.environ.get("BETA_HANDOFF", "") if args.latest else "",
          worker=os.environ.get("BETA_WORKER_ORIGIN", "") if args.latest else "",
          beta_pin=os.environ.get("BETA_FOLDER_SHA256", ""))
