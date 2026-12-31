import json
import re
import urllib.request
from pathlib import Path

from private_download.publish import verify


def prepare(origin, key, feed):
    if not re.fullmatch(r"https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev", origin):
        raise ValueError("Invalid beta worker origin")
    opener = urllib.request.build_opener(NoRedirect)
    request = urllib.request.Request(origin + "/release", headers={
        "User-Agent": "CareerOS-Site/1.0", "Accept": "application/json",
    })
    with opener.open(request, timeout=15) as response:
        raw = response.read(8193)
    if len(raw) > 8192:
        raise ValueError("Oversized feed")
    data = json.loads(raw)
    info = verify(data, key)
    feed.update({name: data[name] for name in ("manifest", "signature")})
    return (Path(__file__).parent / "src/invite.html").read_text("utf8").replace(
        "@ORIGIN@", origin).replace("@HASH@", info["sha256"]).replace("@VERSION@", info["version"])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None
