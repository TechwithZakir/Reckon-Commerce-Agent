"""The only module that calls a model (CLAUDE.md rule 3, SDD section 8).

``complete(tenant, agent, messages, tools, tier, max_tokens)`` picks the model by tier, enforces
the hard per-turn limit and the tenant's daily budget BEFORE calling the provider, and records
one RAI Agent Run per call. Provider keys come from site config, never from tenant records.

Phase 0.3 is a skeleton: a provider interface, a mock provider for tests and development, and a
configured-provider placeholder that fails clearly. No real model API is called, so no endpoint
is assumed. Prompt caching, provider fallback, timeouts and retries are added with the real
provider.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

# Hard limits. They are code, not tenant settings: a tenant cannot raise them.
MAX_TOKENS_PER_CALL = 4096
MAX_TOKENS_PER_TURN = 12000
MAX_CALLS_PER_TURN = 5  # the first call plus at most four tool rounds (SDD section 8)

TIERS = ("small", "large")


class GatewayError(Exception):
    pass


class BudgetExceeded(GatewayError):
    """The tenant's daily AI budget is used up."""


class TurnLimitExceeded(GatewayError):
    """This customer turn has used its calls or tokens."""


class ProviderNotConfigured(GatewayError):
    """No provider key or model name in site config."""


@dataclass
class ProviderResult:
    text: str
    tool_calls: list[dict]
    input_tokens: int
    output_tokens: int
    cost_micro: int
    model: str


@dataclass
class GatewayResult:
    text: str
    tool_calls: list[dict]
    input_tokens: int
    output_tokens: int
    cost_micro: int
    run: str | None = None  # the RAI Agent Run name


@dataclass
class TurnState:
    """Tracks one customer turn across its model calls. Create one per turn, pass it to each call."""

    calls: int = 0
    tokens: int = 0


class Provider(Protocol):
    def complete(
        self, *, model: str, messages: list[dict], tools: list[dict] | None, max_tokens: int
    ) -> ProviderResult: ...


@dataclass
class MockProvider:
    """Deterministic provider for tests and local development. It never makes a network call."""

    reply: str = "mock reply"
    input_tokens: int = 10
    output_tokens: int = 5
    cost_micro: int = 100
    tool_calls: list[dict] = field(default_factory=list)
    calls: list[dict] = field(default_factory=list)

    def complete(self, *, model, messages, tools, max_tokens):
        self.calls.append({"model": model, "messages": messages, "tools": tools, "max_tokens": max_tokens})
        return ProviderResult(
            self.reply, list(self.tool_calls), self.input_tokens, self.output_tokens, self.cost_micro, model
        )


class ConfiguredProvider:
    """Placeholder for the real provider. The key and model names come from site config
    (``rai_llm_api_key``, ``rai_llm_models``); the HTTP call is added once a provider is chosen."""

    def complete(self, *, model, messages, tools, max_tokens):
        raise ProviderNotConfigured("No LLM provider is configured yet.")


class RunStore(Protocol):
    def spent_today(self, company: str, now: datetime) -> int: ...
    def budget_for(self, company: str) -> int: ...
    def record(self, run: dict) -> str | None: ...


class FrappeRunStore:
    """Daily spend and the budget live in RAI Agent Run and the settings DocTypes."""

    def spent_today(self, company, now):
        import frappe

        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        from frappe.query_builder.functions import Sum

        run = frappe.qb.DocType("RAI Agent Run")
        rows = (
            frappe.qb.from_(run)
            .select(Sum(run.cost_micro))
            .where(run.company == company)
            .where(run.creation >= start)
            .run()
        )
        return int((rows[0][0] if rows else 0) or 0)

    def budget_for(self, company):
        import frappe

        own = frappe.db.get_value("RAI Tenant Settings", company, "daily_ai_budget_micro")
        if own:
            return int(own)
        return int(frappe.db.get_single_value("RAI Platform Settings", "default_daily_ai_budget_micro") or 0)

    def record(self, run):
        import frappe

        from rai_commerce_agent.tenancy.scope import insert_as_system

        return insert_as_system(frappe.get_doc({"doctype": "RAI Agent Run", **run})).name


def model_for(tier: str) -> str:
    """The model name for a tier from site config ``rai_llm_models`` ({"small": ..., "large": ...})."""
    import frappe

    models = frappe.conf.get("rai_llm_models") or {}
    if tier not in models:
        raise ProviderNotConfigured(f"No model is configured for tier '{tier}'.")
    return models[tier]


def complete(
    tenant: str,
    agent: str,
    messages: list[dict],
    tools: list[dict] | None = None,
    tier: str = "small",
    max_tokens: int = 1024,
    *,
    conversation: str | None = None,
    turn: TurnState | None = None,
    provider: Provider | None = None,
    store: RunStore | None = None,
    model: str | None = None,
    now: datetime | None = None,
) -> GatewayResult:
    """One model call for ``tenant`` (a Company name). Limits are checked before the provider is called."""
    if tier not in TIERS:
        raise GatewayError(f"Unknown tier '{tier}'.")
    store = store or FrappeRunStore()
    if now is None:
        import frappe

        now = frappe.utils.now_datetime()
    max_tokens = min(max(int(max_tokens), 1), MAX_TOKENS_PER_CALL)
    base = {"company": tenant, "agent": agent, "conversation": conversation, "tier": tier}

    if turn is not None and (
        turn.calls >= MAX_CALLS_PER_TURN or turn.tokens + max_tokens > MAX_TOKENS_PER_TURN
    ):
        store.record({**base, "outcome": "blocked_turn_limit"})
        raise TurnLimitExceeded("This turn has reached its call or token limit.")

    if store.spent_today(tenant, now) >= store.budget_for(tenant):
        store.record({**base, "outcome": "blocked_budget"})
        raise BudgetExceeded("The daily AI budget for this tenant is used up.")

    provider = provider or ConfiguredProvider()
    model = model or model_for(tier)
    started = time.monotonic()
    try:
        result = provider.complete(model=model, messages=messages, tools=tools, max_tokens=max_tokens)
    except Exception as exc:
        store.record(
            {
                **base,
                "model": model,
                "outcome": "error",
                "trace": str(exc)[:500],
                "latency_ms": int((time.monotonic() - started) * 1000),
            }
        )
        raise
    if turn is not None:
        turn.calls += 1
        turn.tokens += result.input_tokens + result.output_tokens

    run = store.record(
        {
            **base,
            "model": result.model,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cost_micro": result.cost_micro,
            "outcome": "ok",
            "latency_ms": int((time.monotonic() - started) * 1000),
        }
    )
    return GatewayResult(
        result.text, result.tool_calls, result.input_tokens, result.output_tokens, result.cost_micro, run
    )
