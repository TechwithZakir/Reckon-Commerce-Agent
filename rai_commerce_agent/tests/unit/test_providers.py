"""Provider adapters against responses shaped as the providers' docs describe (docs/providers.md).

These are hand-written from the documented field names, NOT recordings from the live APIs. They prove our
conversion, retry and error handling; they do not prove the providers accept our requests. That needs a real
key (tests/real_model/, run by the owner).
"""

from __future__ import annotations

import json

import pytest

from rai_commerce_agent.agents.providers import anthropic as an
from rai_commerce_agent.agents.providers import openai as oa
from rai_commerce_agent.agents.providers.base import (
    HttpResult,
    ProviderError,
    Retry,
    TransportError,
    cost_micro,
    parse_args,
    redact,
)

KEY = "sk-test-SECRETKEY123456"
TOOLS = [
    {
        "name": "search_products",
        "description": "Find products",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    }
]
CONVERSATION = [
    {"role": "system", "content": "You sell kurtis."},
    {"role": "user", "content": "Do you have blue?"},
    {
        "role": "assistant",
        "content": "Let me check.",
        "tool_calls": [{"id": "call_1", "name": "search_products", "arguments": {"query": "blue"}}],
    },
    {"role": "tool", "tool_call_id": "call_1", "name": "search_products", "content": '{"hits": 1}'},
]


class FakeHttp:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, body))
        item = self.results.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def ok(body, headers=None):
    return HttpResult(200, headers or {}, body)


def err(status, body=None, headers=None):
    return HttpResult(status, headers or {}, body, json.dumps(body or {}))


NO_WAIT = Retry(sleep=lambda s: None)


# -- Anthropic ---------------------------------------------------------------


def anthropic_text(text="We have it.", stop="end_turn", usage=None):
    return {
        "type": "message",
        "model": "claude-haiku-5-5",
        "stop_reason": stop,
        "content": [{"type": "text", "text": text}],
        "usage": usage or {"input_tokens": 100, "output_tokens": 20},
    }


def test_anthropic_request_shape():
    body = an.build_request("claude-haiku-5-5", CONVERSATION, TOOLS, 600)
    assert body["system"] == "You sell kurtis."
    assert body["max_tokens"] == 600
    assert "temperature" not in body and "top_p" not in body  # removed by the documented version
    assert body["tools"][0] == {
        "name": "search_products",
        "description": "Find products",
        "input_schema": TOOLS[0]["parameters"],
    }
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    assert body["messages"][1]["content"][0] == {"type": "text", "text": "Let me check."}
    assert body["messages"][1]["content"][1] == {
        "type": "tool_use",
        "id": "call_1",
        "name": "search_products",
        "input": {"query": "blue"},
    }
    assert body["messages"][2]["content"] == [
        {"type": "tool_result", "tool_use_id": "call_1", "content": '{"hits": 1}'}
    ]
    assert body["messages"][-1]["role"] == "user"  # never end on an assistant turn (prefill)


def test_anthropic_several_tool_results_go_in_one_user_message_first():
    convo = CONVERSATION[:3] + [
        {"role": "tool", "tool_call_id": "call_1", "content": "a"},
        {"role": "tool", "tool_call_id": "call_2", "content": "b"},
    ]
    convo[2] = {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {"id": "call_1", "name": "search_products", "arguments": {"query": "a"}},
            {"id": "call_2", "name": "search_products", "arguments": {"query": "b"}},
        ],
    }
    body = an.build_request("m", convo, TOOLS, 100)
    last = body["messages"][-1]
    assert last["role"] == "user"
    assert [b["tool_use_id"] for b in last["content"]] == ["call_1", "call_2"]
    assert body["messages"][1]["content"][0]["type"] == "tool_use"  # no empty text block


def test_anthropic_parses_text_usage_and_cost():
    result = an.parse_response(anthropic_text(), "claude-haiku-5-5", 0.1, 0.5)
    assert (result.text, result.tool_calls) == ("We have it.", [])
    assert (result.input_tokens, result.output_tokens) == (100, 20)
    assert result.cost_micro == cost_micro(100, 20, 0.1, 0.5) == 20


def test_anthropic_cache_tokens_count_as_input():
    data = anthropic_text(
        usage={
            "input_tokens": 10,
            "cache_creation_input_tokens": 5,
            "cache_read_input_tokens": 85,
            "output_tokens": 1,
        }
    )
    assert an.parse_response(data, "m", 1, 1).input_tokens == 100


def test_anthropic_parses_tool_calls():
    data = {
        "stop_reason": "tool_use",
        "content": [
            {"type": "text", "text": "Checking."},
            {"type": "tool_use", "id": "toolu_1", "name": "search_products", "input": {"query": "blue"}},
        ],
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    result = an.parse_response(data, "m", 1, 1)
    assert result.tool_calls == [{"id": "toolu_1", "name": "search_products", "arguments": {"query": "blue"}}]


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
def test_anthropic_truncated_or_refused_reply_is_an_error_not_a_draft(stop):
    with pytest.raises(ProviderError):
        an.parse_response(anthropic_text(stop=stop), "m", 1, 1)


def provider(http, **kw):
    return an.AnthropicProvider(KEY, {"claude-haiku-5-5": (0.1, 0.5)}, http=http, retry=NO_WAIT, **kw)


def test_anthropic_sends_key_version_and_url():
    http = FakeHttp(ok(anthropic_text()))
    provider(http).complete(model="claude-haiku-5-5", messages=CONVERSATION, tools=TOOLS, max_tokens=50)
    url, headers, _ = http.calls[0]
    assert url == "https://api.anthropic.com/v1/messages"
    assert headers["x-api-key"] == KEY and headers["anthropic-version"] == an.VERSION


def test_anthropic_retries_once_on_529_and_on_429_with_hint():
    http = FakeHttp(
        err(529, {"type": "error", "error": {"type": "overloaded_error", "message": "x"}}),
        ok(anthropic_text()),
    )
    assert (
        provider(http)
        .complete(model="claude-haiku-5-5", messages=CONVERSATION, tools=None, max_tokens=5)
        .text
    )
    assert len(http.calls) == 2
    http = FakeHttp(err(429, {}, {"retry-after": "2"}), ok(anthropic_text()))
    provider(http).complete(model="claude-haiku-5-5", messages=CONVERSATION, tools=None, max_tokens=5)
    assert len(http.calls) == 2


def test_anthropic_spend_cap_429_without_hint_is_not_retried():
    http = FakeHttp(err(429, {"type": "error", "error": {"type": "rate_limit_error", "message": "cap"}}))
    with pytest.raises(ProviderError, match="429"):
        provider(http).complete(model="claude-haiku-5-5", messages=CONVERSATION, tools=None, max_tokens=5)
    assert len(http.calls) == 1


def test_should_retry_false_and_long_waits_are_not_retried():
    for result in (err(500, {}, {"x-should-retry": "false"}), err(529, {}, {"retry-after": "60"})):
        http = FakeHttp(result)
        with pytest.raises(ProviderError):
            provider(http).complete(model="claude-haiku-5-5", messages=CONVERSATION, tools=None, max_tokens=5)
        assert len(http.calls) == 1


def test_timeout_is_retried_once_then_fails_without_url_or_key():
    http = FakeHttp(TransportError("ReadTimeout"), TransportError("ReadTimeout"))
    with pytest.raises(ProviderError) as exc:
        provider(http).complete(model="claude-haiku-5-5", messages=CONVERSATION, tools=None, max_tokens=5)
    assert len(http.calls) == 2
    assert KEY not in str(exc.value) and "anthropic.com" not in str(exc.value)


def test_auth_error_names_no_detail_from_the_provider():
    http = FakeHttp(err(401, {"error": {"message": f"bad key {KEY}"}}))
    with pytest.raises(ProviderError) as exc:
        provider(http).complete(model="claude-haiku-5-5", messages=CONVERSATION, tools=None, max_tokens=5)
    assert KEY not in str(exc.value) and exc.value.status == 401


def test_unpriced_model_is_refused_before_any_call():
    http = FakeHttp()
    with pytest.raises(ProviderError, match="No price"):
        provider(http).complete(model="other", messages=CONVERSATION, tools=None, max_tokens=5)
    assert http.calls == []


# -- OpenAI and compatible -----------------------------------------------------


def openai_text(text="We have it.", finish="stop", usage=None):
    return {
        "model": "gpt-x",
        "choices": [{"finish_reason": finish, "message": {"role": "assistant", "content": text}}],
        "usage": usage or {"prompt_tokens": 100, "completion_tokens": 20},
    }


def test_openai_request_shape():
    body = oa.build_request(
        "gpt-x", CONVERSATION, TOOLS, 600, system_role="developer", token_param="max_completion_tokens"
    )
    assert body["max_completion_tokens"] == 600 and "max_tokens" not in body
    assert body["messages"][0] == {"role": "developer", "content": "You sell kurtis."}
    assistant = body["messages"][2]
    assert assistant["tool_calls"][0]["function"]["arguments"] == '{"query": "blue"}'  # a JSON string
    assert body["messages"][3] == {"role": "tool", "tool_call_id": "call_1", "content": '{"hits": 1}'}
    assert body["tools"][0]["function"]["parameters"] == TOOLS[0]["parameters"]


def test_openai_parses_text_calls_and_cost():
    data = openai_text()
    result = oa.parse_response(data, "gpt-x", 2.0, 10.0)
    assert (result.text, result.input_tokens, result.output_tokens, result.cost_micro) == (
        "We have it.",
        100,
        20,
        400,
    )
    data = {
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {"name": "search_products", "arguments": '{"query": "blue"}'},
                        }
                    ],
                },
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }
    assert oa.parse_response(data, "gpt-x", 1, 1).tool_calls == [
        {"id": "c1", "name": "search_products", "arguments": {"query": "blue"}}
    ]


def test_invalid_tool_arguments_are_an_error():
    data = {
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "tool_calls": [{"id": "c1", "function": {"name": "x", "arguments": "{not json"}}]
                },
            }
        ],
        "usage": {},
    }
    with pytest.raises(ProviderError, match="not valid JSON"):
        oa.parse_response(data, "m", 1, 1)
    with pytest.raises(ProviderError):
        parse_args("[1, 2]")


@pytest.mark.parametrize("finish", ["length", "content_filter"])
def test_openai_cut_off_or_filtered_reply_is_an_error(finish):
    with pytest.raises(ProviderError):
        oa.parse_response(openai_text(finish=finish), "m", 1, 1)


def oprovider(http, **kw):
    return oa.OpenAIProvider(
        KEY,
        {"gpt-x": (2.0, 10.0)},
        http=http,
        retry=kw.pop("retry", None) or Retry(sleep=lambda s: None, never_codes=oa.NEVER_RETRY),
        **kw,
    )


def test_openai_url_and_bearer_header_and_compatible_differences():
    http = FakeHttp(ok(openai_text()))
    oprovider(http).complete(model="gpt-x", messages=CONVERSATION, tools=None, max_tokens=5)
    url, headers, body = http.calls[0]
    assert url == "https://api.openai.com/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert body["messages"][0]["role"] == "developer" and "max_completion_tokens" in body

    http = FakeHttp(ok(openai_text()))
    oprovider(http, base_url="https://llm.example/v1/", compatible=True).complete(
        model="gpt-x", messages=CONVERSATION, tools=None, max_tokens=5
    )
    url, _, body = http.calls[0]
    assert url == "https://llm.example/v1/chat/completions"
    assert body["messages"][0]["role"] == "system" and "max_tokens" in body


def test_openai_quota_429_is_not_retried_but_rate_limit_is():
    http = FakeHttp(err(429, {"error": {"code": "credit_balance_exhausted", "message": "no credit"}}))
    with pytest.raises(ProviderError):
        oprovider(http).complete(model="gpt-x", messages=CONVERSATION, tools=None, max_tokens=5)
    assert len(http.calls) == 1
    http = FakeHttp(
        err(429, {"error": {"code": "rate_limit_exceeded", "message": "slow"}}, {"retry-after": "1"}),
        ok(openai_text()),
    )
    assert oprovider(http).complete(model="gpt-x", messages=CONVERSATION, tools=None, max_tokens=5).text
    assert len(http.calls) == 2


def test_openai_503_retried_once_then_error():
    http = FakeHttp(
        err(503, {"error": {"message": "overloaded"}}), err(503, {"error": {"message": "overloaded"}})
    )
    with pytest.raises(ProviderError, match="503"):
        oprovider(http).complete(model="gpt-x", messages=CONVERSATION, tools=None, max_tokens=5)
    assert len(http.calls) == 2


def test_key_is_removed_from_a_400_message():
    http = FakeHttp(err(400, {"error": {"message": f"Incorrect key {KEY} and sk-abcdefghijk"}}))
    with pytest.raises(ProviderError) as exc:
        oprovider(http).complete(model="gpt-x", messages=CONVERSATION, tools=None, max_tokens=5)
    assert KEY not in str(exc.value) and "sk-abcdefghijk" not in str(exc.value)


def test_redact_and_cost_helpers():
    assert "SECRET" not in redact("bad SECRET value", "SECRET")
    assert cost_micro(1_000_000, 0, 0.1, 0.5) == 100_000
