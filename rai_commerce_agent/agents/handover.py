"""Handover to a human: the one write the sales agent can make in Phase 1."""

from __future__ import annotations

import frappe

from rai_commerce_agent.agents import policy
from rai_commerce_agent.constants import CONVERSATION

KIND = "request_handover"
REASONS = (
    "customer_request",
    "complaint",
    "order_or_refund_request",
    "low_confidence",
    "content_check_failed",
    "no_policy_text",
    "model_unavailable",
    "budget_exhausted",
    "unknown_product",
)


def _apply(action) -> dict:
    conversation = action.conversation
    if not conversation or frappe.db.get_value(CONVERSATION, conversation, "company") != action.company:
        raise frappe.PermissionError("Conversation does not belong to this company.")
    import json

    reason = (json.loads(action.payload or "{}")).get("reason", "low_confidence")
    # human back to ai only by an explicit staff action (SDD section 8)
    frappe.db.set_value(
        CONVERSATION, conversation, {"state": "human", "handover_reason": reason}, update_modified=True
    )
    from rai_commerce_agent.tenancy.realtime import publish

    publish(action.company, "conversation_state", {"conversation": conversation, "state": "human"})
    return {"state": "human", "reason": reason}


policy.register_handler(KIND, _apply)


def request_handover(
    company: str, conversation: str, reason: str, summary: str, agent_run: str | None = None
):
    if reason not in REASONS:
        reason = "low_confidence"
    return policy.propose(
        company,
        "sales",
        KIND,
        summary=summary[:300],
        payload={"reason": reason},
        target_doctype=CONVERSATION,
        target_name=conversation,
        conversation=conversation,
        agent_run=agent_run,
    )
