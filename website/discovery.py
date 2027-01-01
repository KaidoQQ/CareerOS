"""Public production metadata for the three GitHub Pages routes."""
import json
import re
from html import escape

SITE = "https://kaidoqq.github.io/CareerOS/"
PAGES = {
    "index.html": ("", "CareerOS | Open-source job application tracker for Windows",
                   "Track applications on your PC, compare job requirements with your CV and plan what to learn next. Try the interactive CareerOS demo."),
    "demo.html": ("demo.html", "Try CareerOS | Interactive job search demo",
                  "Walk through a job match, draft a cover letter and check a reply with fictional data. No installation or sign-in required."),
    "beta.html": ("beta.html", "CareerOS closed beta for Windows | Tester access",
                  "Learn how to test CareerOS on Windows 10 or 11, check the installer and share feedback. Windows beta downloads require an invitation."),
}


def metadata(page, html, verification=""):
    path, title, description = PAGES[page]
    url = SITE + path
    image = SITE + "social.png"
    alt = "CareerOS compass and the words Your job search, on your terms."
    tags = [f"<title>{escape(title)}</title>", f'<link rel="canonical" href="{url}">']
    values = {
        "description": description, "robots": "index,follow,max-image-preview:large",
        "og:type": "website", "og:site_name": "CareerOS", "og:title": title,
        "og:description": description, "og:url": url, "og:image": image,
        "og:image:width": "1280", "og:image:height": "640", "og:image:alt": alt,
        "twitter:card": "summary_large_image", "twitter:title": title,
        "twitter:description": description, "twitter:image": image, "twitter:image:alt": alt,
    }
    if page == "index.html":
        if verification:
            if not re.fullmatch(r"[a-zA-Z0-9_-]{10,256}", verification):
                raise ValueError("Invalid Google verification value")
            values["google-site-verification"] = verification
        app = {
            "@context": "https://schema.org", "@type": "SoftwareApplication",
            "name": "CareerOS", "url": SITE, "description": description,
            "applicationCategory": "BusinessApplication", "image": image,
            "operatingSystem": "Windows 10 or 11 (x64)", "inLanguage": ["en", "ru"],
            "license": "https://github.com/KaidoQQ/CareerOS/blob/main/LICENSE",
            "sameAs": "https://github.com/KaidoQQ/CareerOS",
        }
        tags.append('<script type="application/ld+json">' + json.dumps(app) + '</script>')
    for key, value in values.items():
        attr = "property" if key.startswith("og:") else "name"
        tags.append(f'<meta {attr}="{key}" content="{escape(value)}">')
    return html.replace("@DISCOVERY@", "\n  ".join(tags))


def sitemap():
    entries = "".join(f"<url><loc>{SITE}{path}</loc></url>" for path, _, _ in PAGES.values())
    return '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + entries + '</urlset>\n'
