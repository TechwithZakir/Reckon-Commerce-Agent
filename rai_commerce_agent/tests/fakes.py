"""Fakes for tests. The fake Graph client stands in for Meta; nothing here touches the network."""

from __future__ import annotations


class FakeGraphClient:
    """Records what would have been sent and returns a fake provider message id."""

    def __init__(self, fail_with: Exception | None = None):
        self.sent: list[dict] = []
        self.fail_with = fail_with

    def send(self, **kwargs) -> str:
        if self.fail_with:
            raise self.fail_with
        self.sent.append(kwargs)
        return f"wamid.FAKE{len(self.sent)}"


class ScriptedProvider:
    """A mock model that replays a script. Each step is {"text": ...} or {"tool_calls": [...]}.

    This tests the pipeline around the model (tools, content check, handover, drafts), not model quality.
    """

    def __init__(self, steps: list[dict]):
        self.steps = list(steps)
        self.calls: list[dict] = []

    def complete(self, *, model, messages, tools, max_tokens):
        from rai_commerce_agent.agents.llm_gateway import ProviderResult

        self.calls.append({"messages": [dict(m) for m in messages], "tools": tools})
        if not self.steps:
            raise AssertionError(
                "The script ran out of steps: the pipeline called the model more often than expected."
            )
        step = self.steps.pop(0)
        if "raise" in step:
            raise RuntimeError(step["raise"])
        return ProviderResult(step.get("text", ""), step.get("tool_calls", []), 10, 5, 100, model)


class MemoryRunStore:
    """In-memory stand-in for the gateway's RAI Agent Run store."""

    def __init__(self, budget: int = 10**9):
        self.budget, self.runs = budget, []

    def spent_today(self, company, now):
        return sum(r.get("cost_micro") or 0 for r in self.runs if r["company"] == company)

    def budget_for(self, company):
        return self.budget

    def record(self, run):
        self.runs.append(run)
        return None
