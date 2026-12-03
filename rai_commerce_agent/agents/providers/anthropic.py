"""Anthropic Messages API adapter (docs/providers.md section 1)."""

from __future__ import annotations

from dataclasses import dataclass

from rai_commerce_agent.agents.llm_gateway import ProviderResult
from rai_commerce_agent.agents.providers.base import (
    Http,
    ProviderError,
    Retry,
    cost_micro,
    default_http,
    post_with_retry,
)

URL = "https://api.anthropic.com/v1/messages"
VERSION = "2026-10-21"  # the version in Anthropic's docs examples; we send no parameter it removed


def build_request(model: str, messages: list[dict], tools: list[dict] | None, max_tokens: int) -> dict:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system" and m.get("content"))
    out: list[dict] = []
    pending_results: list[dict] = []

    def flush():
        if pending_results:
            # tool_result blocks first, in one user message that directly follows the tool_use message
            out.append({"role": "user", "content": list(pending_results)})
            pending_results.clear()

    for m in messages:
        role = m["role"]
        if role == "system":
            continue
        if role == "tool":
            pending_results.append(
                {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m.get("content") or ""}
            )
            continue
        flush()
        if role == "assistant" and m.get("tool_calls"):
            blocks = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            blocks += [
                {"type": "tool_use", "id": c["id"], "name": c["name"], "input": c.get("arguments") or {}}
                for c in m["tool_calls"]
            ]
            out.append({"role": "assistant", "content": blocks})
        else:
            out.append({"role": "user" if role == "user" else "assistant", "content": m.get("content") or ""})
    flush()
    body: dict = {"model": model, "max_tokens": max_tokens, "messages": out}
    if system:
        body["system"] = system
    if tools:
        body["tools"] = [
            {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
            for t in tools
        ]
    return body


def parse_response(data: dict, model: str, input_price: float, output_price: float) -> ProviderResult:
    if not isinstance(data, dict) or data.get("type") == "error":
        raise ProviderError("The model sent an unreadable reply.")
    stop = data.get("stop_reason")
    if stop == "refusal":
        raise ProviderError("The model refused to answer.")
    texts, calls = [], []
    for block in data.get("content") or []:
        if block.get("type") == "text":
            texts.append(block.get("text") or "")
        elif block.get("type") == "tool_use":
            calls.append({"id": block["id"], "name": block["name"], "arguments": block.get("input") or {}})
    if stop == "max_tokens" and not calls:
        raise ProviderError("The model reply was cut off.")  # never draft half an answer
    usage = data.get("usage") or {}
    tokens_in = (
        int(usage.get("input_tokens") or 0)
        + int(usage.get("cache_creation_input_tokens") or 0)
        + int(usage.get("cache_read_input_tokens") or 0)
    )
    tokens_out = int(usage.get("output_tokens") or 0)
    return ProviderResult(
        "".join(texts), calls, tokens_in, tokens_out, cost_micro(tokens_in, tokens_out, input_price, output_price),
        data.get("model") or model,
    )  # fmt: skip


@dataclass
class AnthropicProvider:
    api_key: str
    prices: dict  # model -> (input price, output price) per million tokens, in ledger units
    http: Http = default_http
    retry: Retry | None = None

    def complete(self, *, model, messages, tools, max_tokens):
        if model not in self.prices:
            raise ProviderError(f"No price is set for model {model}.")
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": VERSION,
            "content-type": "application/json",
        }
        body = build_request(model, messages, tools, max_tokens)
        result = post_with_retry(self.http, URL, headers, body, retry=self.retry, require_hint_on_429=True)
        return parse_response(result.body, model, *self.prices[model])
