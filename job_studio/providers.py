"""AI provider order, transports and error sanitization."""
import json
import time

from . import network
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def provider_order(cfg):
    primary = cfg["provider"]
    if primary not in ("infercom", "gemini"):
        raise ValueError("Unsupported AI provider")
    if not cfg.get("fallback"):
        return (primary,)
    return (primary, "gemini" if primary == "infercom" else "infercom")


def complete_prompt(prompt, cfg, *, get_key, model_name, with_usage=False):
    end = time.monotonic() + 75
    errors = []
    for provider in provider_order(cfg):
        key_id = "provider:" + provider
        if network.remaining(key_id):
            errors.append(provider + ": cooling down")
            continue
        if end <= time.monotonic():
            errors.append("AI budget exhausted")
            break
        deadline = min(end, time.monotonic() + (40 if cfg.get("fallback") else 75))
        try:
            if provider == "infercom":
                key = get_key("INFERCOM_API_KEY")
                if not key:
                    raise ValueError("Infercom key missing")
                payload = {
                    "model": model_name("infercom"),
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": 1800,
                }
                request = Request(
                    "https://api.infercom.ai/v1/chat/completions",
                    data=json.dumps(payload).encode(),
                    headers={
                        "Authorization": "Bearer " + key,
                        "Content-Type": "application/json",
                    },
                )
                with urlopen(request, timeout=max(.1, min(10, deadline-time.monotonic()))) as response:
                    data = json.loads(network.read(response, deadline, 4_000_000))
                    text = data["choices"][0]["message"]["content"]
                    usage = data.get("usage") or {}
                    total = usage.get("total_tokens") if isinstance(usage, dict) else None
            else:
                from google import genai

                key = get_key("GEMINI_API")
                if not key:
                    raise ValueError("Gemini key missing")
                from google.genai import types
                options = types.HttpOptions(
                    timeout=max(1, int((deadline - time.monotonic()) * 1000)),
                    retry_options=types.HttpRetryOptions(attempts=1),
                )
                with genai.Client(api_key=key, http_options=options) as client:
                    response = client.models.generate_content(
                        model=model_name("gemini"),
                        contents=prompt,
                    )
                    text = response.text
                    total = getattr(getattr(response, "usage_metadata", None), "total_token_count", None)
            if not text or not text.strip():
                raise ValueError("Empty AI response")
            if with_usage:
                return text.strip(), total if type(total) is int and total > 0 else None
            return text.strip()
        except Exception as exc:
            if isinstance(exc, OSError) or getattr(exc, "code", None) in (429, 502, 503, 504):
                network.pause(key_id, max(30, network.retry_after(exc)))
            # Never persist raw request/response errors, which may contain credentials.
            errors.append(
                provider
                + ": "
                + (str(exc.code) if isinstance(exc, HTTPError) else type(exc).__name__)
            )
    raise RuntimeError(" / ".join(errors))
