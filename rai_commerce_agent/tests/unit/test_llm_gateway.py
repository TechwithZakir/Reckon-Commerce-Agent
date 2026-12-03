"""The LLM gateway with a mock provider and an in-memory run store. No site, no network."""

from __future__ import annotations

import types
from datetime import datetime

import pytest

from rai_commerce_agent.agents import llm_gateway as gw

NOW = datetime(2026, 12, 2, 12, 0, 0)


class MemoryStore:
    def __init__(self, budget: int):
        self.budget = budget
        self.runs: list[dict] = []

    def spent_today(self, company, now):
        return sum(r.get("cost_micro") or 0 for r in self.runs if r["company"] == company)

    def budget_for(self, company):
        return self.budget

    def record(self, run):
        self.runs.append(run)
        return f"RUN-{len(self.runs)}"


def call(store, provider=None, **kw):
    return gw.complete(
        "Acme",
        "sales",
        [{"role": "user", "content": "hi"}],
        provider=provider or gw.MockProvider(),
        store=store,
        model="mock-small",
        now=NOW,
        **kw,
    )


def test_a_call_returns_the_reply_and_records_one_run():
    store = MemoryStore(budget=1000)
    result = call(store)
    assert result.text == "mock reply" and result.run == "RUN-1"
    assert len(store.runs) == 1
    run = store.runs[0]
    assert (run["company"], run["agent"], run["outcome"], run["cost_micro"]) == ("Acme", "sales", "ok", 100)


def test_gateway_stops_at_the_daily_budget():
    store = MemoryStore(budget=250)
    provider = gw.MockProvider(cost_micro=100)
    for _ in range(3):  # 100, 200, 300: the third call is allowed because 200 < 250
        call(store, provider)
    with pytest.raises(gw.BudgetExceeded):
        call(store, provider)
    assert len(provider.calls) == 3  # the provider was not called for the blocked one
    assert store.runs[-1]["outcome"] == "blocked_budget"


def test_zero_budget_means_no_calls():
    provider = gw.MockProvider()
    with pytest.raises(gw.BudgetExceeded):
        call(MemoryStore(budget=0), provider)
    assert provider.calls == []


def test_another_tenants_spend_does_not_count():
    store = MemoryStore(budget=150)
    store.runs.append({"company": "Other", "cost_micro": 10_000})
    assert call(store).text == "mock reply"


def test_max_tokens_is_capped_by_the_hard_limit():
    provider = gw.MockProvider()
    call(MemoryStore(1000), provider, max_tokens=10**6)
    assert provider.calls[0]["max_tokens"] == gw.MAX_TOKENS_PER_CALL


def test_a_turn_stops_after_its_call_limit():
    store = MemoryStore(budget=10**9)
    turn = gw.TurnState()
    provider = gw.MockProvider()
    for _ in range(gw.MAX_CALLS_PER_TURN):
        call(store, provider, turn=turn)
    with pytest.raises(gw.TurnLimitExceeded):
        call(store, provider, turn=turn)
    assert len(provider.calls) == gw.MAX_CALLS_PER_TURN
    assert store.runs[-1]["outcome"] == "blocked_turn_limit"


def test_a_turn_stops_after_its_token_limit():
    store = MemoryStore(budget=10**9)
    turn = gw.TurnState(tokens=gw.MAX_TOKENS_PER_TURN - 10)
    with pytest.raises(gw.TurnLimitExceeded):
        call(store, gw.MockProvider(), turn=turn, max_tokens=1024)


def test_provider_errors_are_recorded_and_raised():
    class Broken:
        def complete(self, **kw):
            raise RuntimeError("provider down")

    store = MemoryStore(budget=1000)
    with pytest.raises(RuntimeError):
        call(store, Broken())
    assert store.runs[-1]["outcome"] == "error"


def test_unconfigured_provider_fails_clearly(monkeypatch):
    import frappe

    monkeypatch.setattr(
        frappe, "get_single", lambda name: types.SimpleNamespace(llm_provider=""), raising=False
    )
    with pytest.raises(gw.ProviderNotConfigured):
        gw.complete("Acme", "sales", [], store=MemoryStore(1000), model="m", now=NOW)


def test_unknown_tier_is_refused():
    with pytest.raises(gw.GatewayError):
        call(MemoryStore(1000), tier="huge")
