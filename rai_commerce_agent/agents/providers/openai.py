"""OpenAI Chat Completions adapter, also used for OpenAI-compatible providers (docs/providers.md sections 2, 3).

The OpenAI form is verified against OpenAI's docs. The compatible form sends the same shape to an
owner-given base URL and is EXPERIMENTAL: no provider's compatibility has been read from its own docs yet.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from rai_commerce_agent.agents.llm_gateway import ProviderResult
from rai_commerce_agent.agents.providers.base import (
    Http,
    ProviderError,
    Retry,
    cost_micro,
    default_http,
    parse_args,
    post_with_retry,
    redact,
)

OPENAI_BASE = "https://api.openai.com/v1"
# 429 subtypes from OpenAI's error-codes page that waiting does not fix.
NEVER_RETRY = frozenset(
    {
        "credit_balance_exhausted",
        "organization_spend_limit_exceeded",
        "project_spend_limit_exceeded",
        "api_key_spend_limit_exceeded",
        "organization_usage_limit_exceeded",
    }
)


def build_request(
    model: str,
    messages: list[dict],
    tools: list[dict] | None,
    max_tokens: int,
    *,
    system_role: str,
    token_param: str,
) -> dict:
    out: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "system":
            out.append({"role": system_role, "content": m.get("content") or ""})
        elif role == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m.get("content") or ""})
        elif role == "assistant" and m.get("tool_calls"):
            out.append(
                {
                    "role": "assistant",
                    "content": m.get("content") or None,
                    "tool_calls": [
                        {
                            "id": c["id"],
                            "type": "function",
                            "function": {
                                "name": c["name"],
                                "arguments": json.dumps(c.get("arguments") or {}, ensure_ascii=False),
                            },
                        }
                        for c in m["tool_calls"]
                    ],
                }
            )
        else:
            out.append({"role": role, "content": m.get("content") or ""})
    body: dict = {"model": model, "messages": out, token_param: max_tokens}
    if tools:
        body["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["parameters"],
                },
            }
            for t in tools
        ]
    return body


def parse_response(data: dict, model: str, input_price: float, output_price: float) -> ProviderResult:
    try:
        choice = data["choices"][0]
        message = choice["message"]
    except (KeyError, IndexError, TypeError):
        raise ProviderError("The model sent an unreadable reply.") from None
    finish = choice.get("finish_reason")
    if finish == "content_filter":
        raise ProviderError("The model reply was blocked by the provider's content filter.")
    calls = []
    for c in message.get("tool_calls") or []:
        fn = c.get("function") or {}
        calls.append(
            {"id": c.get("id"), "name": fn.get("name"), "arguments": parse_args(fn.get("arguments"))}
        )
    if finish == "length" and not calls:
        raise ProviderError("The model reply was cut off.")  # never draft half an answer
    usage = data.get("usage") or {}
    tokens_in, tokens_out = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
    return ProviderResult(
        message.get("content") or "", calls, tokens_in, tokens_out,
        cost_micro(tokens_in, tokens_out, input_price, output_price), data.get("model") or model,
    )  # fmt: skip


@dataclass
class OpenAIProvider:
    api_key: str
    prices: dict
    base_url: str = OPENAI_BASE
    compatible: bool = False  # True: another provider behind the same shape (experimental)
    http: Http = default_http
    retry: Retry | None = None

    def complete(self, *, model, messages, tools, max_tokens):
        if model not in self.prices:
            raise ProviderError(f"No price is set for model {model}.")
        body = build_request(
            model, messages, tools, max_tokens,
            system_role="system" if self.compatible else "developer",
            token_param="max_tokens" if self.compatible else "max_completion_tokens",
        )  # fmt: skip
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        retry = self.retry or Retry(never_codes=NEVER_RETRY)
        url = self.base_url.rstrip("/") + "/chat/completions"
        try:
            result = post_with_retry(self.http, url, headers, body, retry=retry)
        except ProviderError as exc:
            raise ProviderError(redact(str(exc), self.api_key), exc.status) from None
        return parse_response(result.body, model, *self.prices[model])
