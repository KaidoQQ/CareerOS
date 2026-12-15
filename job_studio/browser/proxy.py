"""Parse the local proxy setting for Playwright without writing credentials to disk."""

import re
from urllib.parse import unquote, urlsplit


def proxy_options(value):
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid PROXY_URL host or port") from None
    if (parsed.scheme not in ("http", "https", "socks5") or not host or not port
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or any(c.isspace() for c in value) or re.search(r"%(?![0-9a-fA-F]{2})", value)):
        raise ValueError("PROXY_URL requires http, https or socks5 and an explicit host:port")
    if ":" in host:
        host = f"[{host}]"
    options = {"server": f"{parsed.scheme}://{host}:{port}"}
    if parsed.username is not None or parsed.password is not None:
        if not parsed.username or not parsed.password:
            raise ValueError("Provide both proxy username and password")
        if parsed.scheme == "socks5":
            raise ValueError("Chromium does not support authenticated SOCKS5 proxies")
        options.update(username=unquote(parsed.username), password=unquote(parsed.password))
    return options
