
"""Small client for the project's OpenAI-compatible Qwen endpoint."""
import json
import logging
import os
import re
from dataclasses import dataclass

import httpx

LOG = logging.getLogger(__name__)
DEFAULT_BASE_URL = "https://maas.qianwenaiapi.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen4-max"


@dataclass(frozen=True)
class ModelConfig:
    key: str
    url: str
    model: str


def model_config() -> ModelConfig | None:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    base = os.getenv("OPENAI_BASE_URL", "").strip().rstrip("/") or DEFAULT_BASE_URL
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    model = os.getenv("OPENAI_MODEL", "").strip() or DEFAULT_MODEL
    return ModelConfig(key, url, model)


class ModelResponseError(RuntimeError):
    """Only stable, non-sensitive error categories reach callers."""


def _reject_invalid_endpoint(config: ModelConfig) -> None:
    try:
        url = httpx.URL(config.url)
    except (httpx.InvalidURL, ValueError):
        raise ModelResponseError("invalid_url") from None
    https = url.scheme == "https" and bool(url.host)
    loopback = url.scheme == "http" and url.host in {"localhost", "127.0.0.1", "::1"}
    if not (https or loopback) or url.userinfo or url.fragment or url.query:
        raise ModelResponseError("invalid_url")


def request_json(config: ModelConfig, system: str, data: dict, *, timeout: float) -> dict:
    _reject_invalid_endpoint(config)
    payload = {
        "model": config.model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        response = httpx.post(
            config.url, headers={"Authorization": f"Bearer {config.key}"},
            json=payload, timeout=httpx.Timeout(timeout, connect=min(4.0, timeout)),
        )
        # Some compatible gateways implement chat, but not the JSON-mode parameter.
        if response.status_code in (400, 422) and "response_format" in response.text.lower():
            payload = {k: v for k, v in payload.items() if k != "response_format"}
            response = httpx.post(
                config.url, headers={"Authorization": f"Bearer {config.key}"},
                json=payload, timeout=httpx.Timeout(timeout, connect=min(4.0, timeout)),
            )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        if not isinstance(content, str) or len(content) > 35_000:
            raise ValueError
        content = content.strip()
        fenced = re.fullmatch(r"\x60{3}(?:json)?\s*(.*?)\s*\x60{3}", content, re.S | re.I)
        value = json.loads(fenced[1] if fenced else content)
        if not isinstance(value, dict):
            raise ValueError
        return value
    except httpx.TimeoutException:
        reason = "timeout"
    except httpx.HTTPStatusError as exc:
        reason = f"upstream_{exc.response.status_code}"
    except (httpx.HTTPError, httpx.InvalidURL):
        reason = "connection_error"
    except (ValueError, KeyError, IndexError, TypeError):
        reason = "invalid_response"
    # Do not log URLs, upstream error bodies, inputs, or Authorization headers.
    LOG.warning("Qwen request unavailable (%s)", reason)
    raise ModelResponseError(reason)

