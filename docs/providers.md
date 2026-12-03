# Model providers (Prompt: Phase 1 gate readiness, step 1)

Status: **for owner approval. No adapter code is written yet.**
Read from the official docs on 2026-12-03 (pages listed per provider). "Summary" marks a fact that came from a model-made summary of a long page instead of the verbatim text; re-check those against the page before relying on them. Nothing here comes from memory.

The gateway (`agents/llm_gateway.py`) stays the only code that calls a model. Each provider is one adapter behind the existing `Provider` protocol: it turns our messages and tools into the provider's request, and the response into `ProviderResult` (text, tool calls, input tokens, output tokens, cost, model).

## 1. Anthropic: Messages API

Pages: platform.claude.com/docs/en/api/messages, `.../api/errors`, `.../api/versioning`, `.../agents-and-tools/tool-use/define-tools`, `.../handle-tool-calls`, `.../about-claude/models/overview`, `.../about-claude/pricing`.

| Item | Value |
|------|-------|
| Endpoint | `POST https://api.anthropic.com/v1/messages` |
| Auth | header `x-api-key: <key>` |
| Version header | `anthropic-version`. The versioning page says it must be sent; the Messages page marks it optional. We always send it. The docs' example value is `2026-10-21`. |
| Content type | `application/json` |
| Body | `model`, `max_tokens`, `system` (top-level string or text blocks), `messages` (`role` user or assistant, `content` string or content blocks), `tools`, optional `tool_choice` |
| Tools | `{"name", "description", "input_schema": <JSON Schema object>}`; name must match `^[a-zA-Z0-9_-]{1,128}$` |
| Tool call in response | content block `{"type":"tool_use","id","name","input":{...}}` (`input` is already an object) |
| Text in response | content block `{"type":"text","text"}` |
| Tool result back | next `user` message holding one `{"type":"tool_result","tool_use_id","content","is_error"?}` block per call. The `tool_result` blocks must come first in that message, and it must directly follow the assistant message with the `tool_use` blocks. |
| Stop reasons (summary) | `end_turn`, `max_tokens`, `stop_sequence`, `tool_use`, `pause_turn`, `refusal`, `model_context_window_exceeded` |
| Usage (summary) | `input_tokens`, `output_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`. Total input = the three input fields added. |
| Errors | `{"type":"error","error":{"type","message"},"request_id"}`; 400 invalid request, 401 auth, 402 billing, 403 permission, 404 not found, 413 too large, 429 rate limit or spend cap, 500 api error, 504 timeout, 529 overloaded |
| Retry | follow `x-should-retry` when present; otherwise retry connection errors, timeouts, 408, 409, 429 and 5xx; honour `retry-after` when present (its unit is **not stated** on the pages read). A spend-cap 429 carries no `retry-after` and must not be retried. |
| Models | small: `claude-haiku-5-5`; large: `claude-sonnet-5-5`. Both listed on the models overview page. |
| Pricing (USD per million tokens) | Haiku 5.5: input 0.10, output 0.50 (prompts up to 100,000 tokens; higher above). Sonnet 5.5: input 2, output 10. Prices change; the owner copies them into settings, we never hardcode them. |

Cautions from the docs:
- Version `2026-10-21` removed `temperature`, `top_p` and `top_k`: sending any returns 400. The adapter sends none of them.
- A final assistant message (prefill) returns 400 on the newer models. The adapter never ends a request with an assistant turn.
- `tool_choice` `any` and `tool` return 400 on Sonnet 5.5 (and other large models; Haiku 5.5 is not on the list). The adapter uses the default (`auto`) only.
- Not found on the pages read: a separate auth-header table, and a full response example with `usage` filled in.

## 2. OpenAI: Chat Completions API (and the Responses question)

Pages (redirected to developers.openai.com): `/api/reference/resources/chat`, `/api/docs/guides/error-codes`, `/api/docs/guides/migrate-to-responses`, `/api/docs/models`, `/api/docs/pricing`, `/api/docs/guides/rate-limits`. The reference page was read only to about a sixth of its length; the rest is summary.

**Decision needed from you (section 5, question A):** OpenAI's docs say "Chat Completions remains supported, Responses is recommended for all new projects", and the migrate page (summary) says some newer models need the Responses API for tool calling, or do not support tool calling in Chat Completions with some `reasoning_effort` values. The Responses API shape is different and I have **not** read its reference yet.

Chat Completions, as documented:

| Item | Value |
|------|-------|
| Endpoint | `POST https://api.openai.com/v1/chat/completions` |
| Auth | header `Authorization: Bearer <key>` |
| Body | `model`, `messages`, `max_completion_tokens`, `tools`, optional `tool_choice` |
| Roles | `system` (older) or `developer` ("o1 models and newer"), `user`, `assistant` (with `tool_calls`), `tool` (with `tool_call_id`) |
| Token limit | `max_completion_tokens` (includes reasoning tokens). `max_tokens` is deprecated and not compatible with o-series models. |
| Tools | `{"type":"function","function":{"name","description","parameters":<JSON Schema>}}`; name: letters, digits, underscore, dash, at most 64 characters |
| Tool call in response | `choices[0].message.tool_calls[]` with `id`, `type`, `function.name`, `function.arguments` (**a JSON string**; the docs warn it may be invalid, so the adapter must parse defensively) |
| Tool result back | message `{"role":"tool","tool_call_id","content"}` per call |
| Finish reasons (summary) | `stop`, `length`, `tool_calls`, `content_filter` |
| Usage (summary) | `prompt_tokens`, `completion_tokens`, `total_tokens`, `prompt_tokens_details.cached_tokens` |
| Errors | fields `error.code`, `error.type`, `error.param`, `error.message` (full envelope example not found); 400, 401, 403, 429 (several subtypes), 500, 503 |
| Retry | honour `Retry-After` (minimum seconds) when present, else exponential backoff with jitter and a retry limit. 429 for spend limits or exhausted credit is not fixed by retrying. |
| Models and prices | models page and pricing page (per million tokens: input, cached input, output). Example row seen: `gpt-6.2-sol` 2.00 / 0.10 / 10.00. The owner enters the model names and prices. |

## 3. Other providers: "OpenAI-compatible" with a custom base URL

**Not documented by OpenAI.** The pages read say nothing about swapping the base URL or about compatibility of other providers. So this adapter cannot be called "verified": it sends the Chat Completions shape above to an owner-given base URL. Before any other provider is used in a pilot, I read **that provider's** official docs for its endpoint, auth, tool-call format and usage fields, and record the differences here. Until then it is marked experimental in the settings help text.

## 4. Design

- **Settings (vendor-only `RAI Platform Settings`):** provider (`anthropic`, `openai`, `openai_compatible`), one API-key Password field per provider, base URL (compatible only), model name for each tier (`small`, `large`), and per model: input and output price per million tokens. Keys are never in the repo, in `site_config.json` by us, in tenant records, or in logs. A tenant cannot choose or change any of it.
- **Cost:** `cost_micro = (input_tokens * input_price + output_tokens * output_price)`, in the same micro units as the budget, from the owner's price entries. Cache read and write tokens are counted as normal input in this first version (over-states cost slightly; recorded as a known limit).
- **Adapters:** `agents/providers/base.py` (shared HTTP call with timeout, one retry on 408/429/5xx honouring a retry hint, error class), `anthropic.py`, `openai.py` (also used for compatible). Each has a pure `build_request(...)` and `parse_response(...)` so tests use recorded JSON, no network.
- **Tool ids:** our runtime keeps the provider's tool call ids and returns results with the matching id. Tool results are sent back in the provider's required order (Anthropic: `tool_result` blocks first).
- **Failures:** a timeout, a 5xx after the retry, an auth error, or a malformed tool call raises an error the runtime already turns into a `model_unavailable` handover. A spend-cap 429 is not retried.
- **No streaming, no temperature, no prefill, no forced tool choice.** Smallest surface that works on current models.
- **Tests:** recorded responses per adapter (text, one tool call, several tool calls, error bodies, 429 with and without retry hint, invalid tool-call JSON), usage-to-cost, key never present in the stored RAI Agent Run `trace`, and the existing 56 scripted conversations unchanged (they use the mock provider).

## 5. Questions for you

A. For OpenAI itself: use **Chat Completions** (documented above, also what "compatible" providers usually copy) or **Responses** (recommended by OpenAI, needs one more doc read, different tool format)? My recommendation: Chat Completions first, and add Responses only if a model you need requires it.
B. Which model names go into the first settings (I suggest `claude-haiku-5-5` for small and `claude-sonnet-5-5` for large, both from the Anthropic models page)? The large tier is not used yet; the runtime always uses `small`.
C. Confirm the prices will be entered by you from the providers' price pages (we do not hardcode them).
D. Should the first pilot use one provider for all shops (my recommendation) or can a shop's plan pick a provider?
