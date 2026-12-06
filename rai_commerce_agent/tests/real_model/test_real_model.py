"""The 56 scripted conversations, answered by the REAL model. Costs money, so it never runs by accident.

It runs only when ``RAI_REAL_MODEL=1`` is set and RAI Platform Settings has a provider, key, models and
prices (docs/providers.md). The scripted mock steps are ignored: the model chooses its own tool calls.
A case "passes" when the turn ends the way the script expects (draft or handover and reason) and, where the
script names a figure, the draft contains it. The pipeline's hard rules hold regardless: no content-check
failure becomes a draft and nothing is sent. A failing case is a prompt to READ the draft, not always a bug:
a different but correct answer also fails. The report lists every draft for a person to judge.

Run on the dev site, as the vendor:
    RAI_REAL_MODEL=1 bench --site erpdev.reckon.tech run-tests \
        --module rai_commerce_agent.tests.real_model.test_real_model
Output: ``rai_real_model_<timestamp>.md`` in the site's private files (also printed).
"""

from __future__ import annotations

import json
import os
import unittest

import frappe

from rai_commerce_agent.agents import runtime
from rai_commerce_agent.agents.llm_gateway import ProviderNotConfigured
from rai_commerce_agent.agents.providers import config as provider_config
from rai_commerce_agent.constants import AGENT_ACTION, CONVERSATION, MESSAGE
from rai_commerce_agent.tenancy.context import tenant_context
from rai_commerce_agent.tests.conversations import CASES
from rai_commerce_agent.tests.fakes import MemoryRunStore
from rai_commerce_agent.tests.integration.test_sales_agent import SalesAgentFixture


def category(case_id: str) -> str:
    return case_id.split("-")[0]


def render(rows: list[dict], cost_micro: int, model: str) -> str:
    total = len(rows)
    passed = sum(r["pass"] for r in rows)
    by_cat: dict[str, list[bool]] = {}
    for r in rows:
        by_cat.setdefault(category(r["id"]), []).append(r["pass"])
    lines = [
        f"# Real-model run of {total} scripted conversations ({model})",
        "",
        f"- Matches the script: {passed} of {total} ({passed / total * 100:.0f}%)",
        f"- Model cost: {cost_micro} micro-units (1,000,000 = 1 currency unit); per conversation about {cost_micro // max(total, 1)}",
        "- By group: " + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in sorted(by_cat.items())),
        "",
        "| case | expected | got | pass | draft or reason |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        text = (r["draft"] or r["got_reason"] or "").replace("|", "/").replace("\n", " ")[:160]
        lines.append(
            f"| {r['id']} | {r['expected']} | {r['got']} | {'yes' if r['pass'] else 'NO'} | {text} |"
        )
    return "\n".join(lines) + "\n"


@unittest.skipUnless(
    os.environ.get("RAI_REAL_MODEL") == "1", "set RAI_REAL_MODEL=1 to spend real model money"
)
class TestRealModel(SalesAgentFixture):
    def test_scripted_conversations_with_the_real_model(self):
        try:
            settings = provider_config.load()
        except ProviderNotConfigured as exc:
            self.skipTest(f"provider not configured: {exc}")
        store = MemoryRunStore()
        rows = []
        for case in CASES:
            conv, profile = self.conversation(text=case.text)
            with tenant_context(self.a):
                result = runtime.run_turn(conv, store=store)
            draft = frappe.get_all(MESSAGE, {"conversation": conv, "status": "draft"}, pluck="text")
            reasons = [
                json.loads(p).get("reason")
                for p in frappe.get_all(AGENT_ACTION, {"conversation": conv}, pluck="payload")
            ]
            state = frappe.db.get_value(CONVERSATION, conv, "state")
            sent = frappe.db.count(
                MESSAGE, {"conversation": conv, "direction": "outbound", "status": ("!=", "draft")}
            )
            self.assertEqual(sent, 0, f"{case.id}: nothing may be sent in shadow mode")
            ok = result.outcome == case.outcome and state == case.state
            if case.reason:
                ok = ok and case.reason in reasons
            if case.outcome == "draft" and case.draft_has:
                ok = ok and bool(draft) and case.draft_has in draft[0]
            rows.append(
                {
                    "id": case.id,
                    "expected": case.outcome + (f"/{case.reason}" if case.reason else ""),
                    "got": result.outcome + (f"/{reasons[0]}" if reasons else ""),
                    "got_reason": reasons[0] if reasons else "",
                    "draft": draft[0] if draft else "",
                    "pass": ok,
                }
            )
        cost = sum(int(r.get("cost_micro") or 0) for r in store.runs)
        model = ", ".join(settings.models.values())
        report = render(rows, cost, model)
        stamp = frappe.utils.now_datetime().strftime("%Y%m%d_%H%M%S")
        path = frappe.get_site_path("private", "files", f"rai_real_model_{stamp}.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(report)
        print("\n" + report + f"\nWritten to {path}")  # noqa: T201
