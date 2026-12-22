import os
from pathlib import Path

from dotenv import load_dotenv

# The MCP client can launch the server from an unrelated working directory.
if os.environ.get("JOB_STUDIO_ACCOUNT_WORKER") != "1":
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False,
                interpolate=False, encoding="utf-8-sig")


def model_name(provider):
    defaults = {"infercom": "gpt-oss-120b", "gemini": "gemini-2.5-flash-lite"}
    return os.environ.get(f"{provider.upper()}_MODEL") or defaults[provider]


def vault():
    return "CareerOS.Desktop" if os.environ.get("JOB_STUDIO_DESKTOP") == "1" else "UpWorkAITool"


def get_key(name):
    if os.environ.get("JOB_STUDIO_ACCOUNT_WORKER") == "1":
        return None
    if os.environ.get(name):
        return os.environ[name]
    import keyring

    try:
        return keyring.get_password(vault(), name)
    except keyring.errors.NoKeyringError:
        return None
