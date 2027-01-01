"""Check static output against a signed fixture, never a real installer."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from website import build


def sample():
    key = Ed25519PrivateKey.generate()
    tag = "careeros-v1.2.3"
    name = "CareerOS-1.2.3-windows-x64.exe"
    payload = b"demo"
    raw = json.dumps(dict(version="1.2.3", file=name, size=len(payload),
                          sha256=hashlib.sha256(payload).hexdigest())).encode()
    data = {"update.json": raw, "update.sig": base64.b64encode(key.sign(raw)), name: payload}
    items = [dict(name=k, size=len(v), state="uploaded", digest="sha256:" + hashlib.sha256(v).hexdigest(),
                  browser_download_url=f"{build.BASE}/releases/download/{tag}/{k}") for k, v in data.items()]
    return dict(tag_name=tag, draft=False, prerelease=False, assets=items), data, base64.b64encode(key.public_key().public_bytes_raw())


class PublicRelease(unittest.TestCase):
    def test_discovery(self):
        import struct
        from xml.etree import ElementTree
        from website.discovery import SITE
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            build.build(out, google_verification="synthetic_owner")
            root = ElementTree.parse(out / "sitemap.xml")
            self.assertEqual([e.text for e in root.findall(".//{*}loc")],
                             [SITE, SITE + "demo.html", SITE + "beta.html"])
            for name in ("index.html", "demo.html", "beta.html"):
                html = (out / name).read_text("utf8")
                url = SITE if name == "index.html" else SITE + name
                self.assertIn(f'rel="canonical" href="{url}"', html)
                self.assertIn(f'property="og:url" content="{url}"', html)
                self.assertIn(f'name="twitter:image" content="{SITE}social.png"', html)
                self.assertEqual(html.count("<title>"), 1)
                self.assertEqual("synthetic_owner" in html, name == "index.html")
                self.assertEqual("SoftwareApplication" in html, name == "index.html")
            image = (out / "social.png").read_bytes()
            self.assertEqual(struct.unpack(">II", image[16:24]), (1280, 640))
            self.assertLess(len(image), 1000000)
            with self.assertRaises(ValueError):
                build.build(out, google_verification='"><script>bad</script>')

    def test_notice_is_available_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            build.build(Path(tmp))
            page = (Path(tmp) / "index.html").read_text("utf8")
            self.assertNotIn("@PRIVACY@", page)
            self.assertIn("gmail.metadata", page)
            self.assertIn("Retention and deletion", page)

    def test_preview_and_download(self):
        release, data, key = sample()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            build.build(out)
            self.assertNotIn(".exe\"", (out / "index.html").read_text("utf8"))
            build.build(out, build.stable(release, lambda item: data[item["name"]], key))
            self.assertIn(release["assets"][-1]["browser_download_url"], (out/"index.html").read_text("utf8"))
            self.assertEqual({p.name for p in out.iterdir()}, {
                "social.png", "sitemap.xml", "skills.png", "pay.png", "trends.png", "roadmap.png",
                "index.html", "style.css", "compass.js", "site.js", "beta.html", "demo.html", "demo.js", "beta-update.json", "tour.mp4", "tour.jpg", "tour.en.vtt",
                "bricolage-grotesque.woff2", "bricolage-grotesque-OFL.txt",
                "manrope.woff2", "manrope-OFL.txt",
                "unbounded.woff2", "unbounded-OFL.txt",
            })

    def test_wrong_assets(self):
        release, data, key = sample()
        fetch = lambda item: data[item["name"]]
        for field in ("draft","prerelease"):
            with self.assertRaises(ValueError):
                build.stable({**release,field:True}, fetch, key)
        for field in ("browser_download_url","digest","size"):
            items = release["assets"][:-1] + [{**release["assets"][-1],field:"invalid"}]
            with self.assertRaises(ValueError):
                build.stable({**release,"assets":items}, fetch, key)
        data["update.json"] += b" "
        with self.assertRaises(InvalidSignature):
            build.stable(release, fetch, key)
