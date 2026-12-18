"""Shared discovery and liveness checks for the local Studio service."""
import hashlib
import hmac
from pathlib import Path
import json
import re
import secrets
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit


def tool_version():
    """Fingerprint the installed tool definitions, independent of the workspace."""
    return hashlib.sha256(Path(__file__).with_name("mcp_server.py").read_text("utf-8").encode()).hexdigest()


def read_endpoint(path):
    try:
        data = json.loads(path.read_text("utf-8"))
        if (isinstance(data, dict) and isinstance(data.get("url"), str)
                and isinstance(data.get("token"), str) and re.fullmatch(r"[!-~]+", data["token"])
                and re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{0,4}", data["url"])
                and urlsplit(data["url"]).port):
            return data
    except (OSError, ValueError):
        pass
    return {}


def live_endpoint(path):
    data = read_endpoint(path)
    if not data:
        return None
    challenge = secrets.token_hex(32)
    expected = hmac.digest(data["token"].encode(), challenge.encode(), "sha256").hex()
    client = HTTPConnection("127.0.0.1", urlsplit(data["url"]).port, timeout=1)
    try:
        client.request("GET", "/api/health", headers={"X-Studio-Challenge": challenge})
        response = client.getresponse()
        if response.status == 200:
            proof = json.loads(response.read(1024))["proof"]
            if secrets.compare_digest(expected, proof):
                return data
    except (OSError, HTTPException, ValueError, TypeError, KeyError):
        pass
    finally:
        client.close()
    return None
