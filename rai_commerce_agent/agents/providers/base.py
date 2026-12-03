"""Shared pieces of the provider adapters: the HTTP call, one retry, errors, and cost.

Nothing here knows a provider's request shape. The HTTP function is injectable so tests use recorded
JSON and never touch the network. Error messages never carry headers, URLs or keys.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

MAX_RETRY_WAIT_SECONDS = 5
TIMEOUT_SECONDS = 30
_KEYLIKE = re.compile(r"\b(sk|key)-[A-Za-z0-9_\-*]{6,}")


class ProviderError(Exception):
    """The provider call failed. The runtime turns this into a ``model_unavailable`` handover."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class TransportError(Exception):
    """Timeout or connection failure (no response)."""


@dataclass
class HttpResult:
    status: int
    headers: dict
    body: dict | None
    text: str = ""


Http = Callable[[str, dict, dict, float], HttpResult]


def default_http(url: str, headers: dict, body: dict, timeout: float) -> HttpResult:
    import requests

    try:
        response = requests.post(url, headers=headers, json=body, timeout=timeout)
    except (requests.Timeout, requests.ConnectionError) as exc:
        raise TransportError(type(exc).__name__) from None  # no URL or headers in the message
    try:
        data = response.json()
    except ValueError:
        data = None
    return HttpResult(
        response.status_code, {k.lower(): v for k, v in response.headers.items()}, data, response.text[:300]
    )


def redact(text: str, secret: str | None = None) -> str:
    """Remove the key (and anything shaped like one) from text that may be stored or shown."""
    text = text or ""
    if secret:
        text = text.replace(secret, "[key]")
    return _KEYLIKE.sub("[key]", text)[:300]


@dataclass
class Retry:
    sleep: Callable[[float], None] = time.sleep
    max_wait: float = MAX_RETRY_WAIT_SECONDS
    # Quota and spend-limit errors are not fixed by waiting.
    never_codes: frozenset = field(default_factory=frozenset)


def _retry_wait(result: HttpResult, retry: Retry, require_hint: bool) -> float | None:
    """Seconds to wait before the one retry, or None for no retry."""
    if result.headers.get("x-should-retry") == "false":
        return None
    error = (result.body or {}).get("error") if isinstance(result.body, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    if code in retry.never_codes:
        return None
    if result.status not in (408, 429) and result.status < 500:
        return None
    hint = result.headers.get("retry-after")
    wait = None
    if hint:
        try:
            wait = float(hint)
        except ValueError:
            wait = None
    if result.status == 429 and require_hint and wait is None:
        return None  # a spend cap sends no retry hint
    if wait is None:
        wait = 1.0
    return wait if wait <= retry.max_wait else None


def post_with_retry(
    http: Http, url: str, headers: dict, body: dict, *, retry: Retry | None = None, require_hint_on_429=False
) -> HttpResult:
    """POST once, and once more on a timeout, 408, 429 or 5xx that is worth retrying."""
    retry = retry or Retry()
    for attempt in (0, 1):
        try:
            result = http(url, headers, body, TIMEOUT_SECONDS)
        except TransportError as exc:
            if attempt == 0:
                retry.sleep(1.0)
                continue
            raise ProviderError(f"The model could not be reached ({exc}).") from None
        if result.status < 400:
            return result
        wait = _retry_wait(result, retry, require_hint_on_429) if attempt == 0 else None
        if wait is not None:
            retry.sleep(wait)
            continue
        raise_for_status(result)
    raise ProviderError("The model call failed.")  # unreachable; keeps the type checker honest


def raise_for_status(result: HttpResult, secret: str | None = None) -> None:
    status = result.status
    if status in (401, 403):
        raise ProviderError(f"The model refused our credentials ({status}).", status)
    if status == 402:
        raise ProviderError("The model account has a billing problem (402).", status)
    if status == 429:
        raise ProviderError("The model rate limit or spend cap was reached (429).", status)
    error = (result.body or {}).get("error") if isinstance(result.body, dict) else None
    detail = error.get("message") if isinstance(error, dict) else result.text
    raise ProviderError(f"The model returned {status}: {redact(str(detail or ''), secret)}", status)


def cost_micro(input_tokens: int, output_tokens: int, input_price: float, output_price: float) -> int:
    """Prices are per million tokens in ledger units, so one token costs ``price`` micro-units."""
    return int(round(input_tokens * input_price + output_tokens * output_price))


def parse_args(raw) -> dict:
    """Tool arguments as an object. Providers may send a JSON string, and models may send invalid JSON."""
    if isinstance(raw, dict):
        return raw
    if raw in (None, ""):
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        raise ProviderError("The model sent tool arguments that are not valid JSON.") from None
    if not isinstance(value, dict):
        raise ProviderError("The model sent tool arguments that are not an object.")
    return value
