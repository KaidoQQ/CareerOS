"""AI provider order, transports and error sanitization."""
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def provider_order(cfg):
    primary = cfg["provider"]
    if primary not in ("infercom", "gemini"):
        raise ValueError("Unsupported AI provider")
    if not cfg.get("fallback"):
        return (primary,)
    return (primary, "gemini" if primary == "infercom" else "infercom")


def complete_prompt(prompt, cfg, *, get_key, model_name):
    errors = []
    for provider in provider_order(cfg):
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
                with urlopen(request, timeout=75) as response:
                    text = json.load(response)["choices"][0]["message"]["content"]
            else:
                from google import genai

                key = get_key("GEMINI_API")
                if not key:
                    raise ValueError("Gemini key missing")
                client = genai.Client(api_key=key)
                text = client.models.generate_content(
                    model=model_name("gemini"),
                    contents=prompt,
                ).text
            if not text or not text.strip():
                raise ValueError("Empty AI response")
            return text.strip()
        except Exception as exc:
            # Never persist raw request/response errors, which may contain credentials.
            errors.append(
                provider
                + ": "
                + (str(exc.code) if isinstance(exc, HTTPError) else type(exc).__name__)
            )
    raise RuntimeError(" / ".join(errors))
