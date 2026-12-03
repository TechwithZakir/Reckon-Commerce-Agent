"""Approvals: actions the policy executor holds for the owner, and the Command Center numbers."""

from __future__ import annotations

import json

import frappe
from frappe import _

from rai_commerce_agent.agents import handover, policy  # noqa: F401  (handover registers its handler)
from rai_commerce_agent.constants import AGENT_ACTION, CONVERSATION, MESSAGE
from rai_commerce_agent.platform_api import _guard

ACTION_FIELDS = ["name", "kind", "summary", "risk", "payload", "conversation", "expires_at", "creation"]


def _pending_filters(company: str, now) -> list:
    return [
        ["company", "=", company],
        ["status", "=", "pending"],
        ["decision", "=", "needs_approval"],
        ["expires_at", ">", now],
    ]


@frappe.whitelist()
def list_pending_actions(limit: int = 50) -> list[dict]:
    company = _guard.staff()
    return frappe.get_all(
        AGENT_ACTION,
        filters=_pending_filters(company, frappe.utils.now_datetime()),
        fields=ACTION_FIELDS,
        order_by="creation desc",
        limit_page_length=max(1, min(int(limit or 50), 100)),
    )


def _open_action(name: str, company: str):
    row = _guard.load(AGENT_ACTION, name, company, ["name", "status", "decision", "expires_at"])
    if row.status == "expired" or (row.expires_at and row.expires_at < frappe.utils.now_datetime()):
        frappe.throw(_("This approval has expired. The assistant will ask again if it is still needed."))
    if row.status != "pending" or row.decision != "needs_approval":
        frappe.throw(_("This action is no longer waiting for approval."))
    return row


def _decide(name: str, status: str) -> None:
    """Move a pending action to ``approved`` or ``rejected`` exactly once."""
    frappe.db.sql(
        f"update `tab{AGENT_ACTION}` set status=%s, decided_by=%s, decided_at=%s "
        "where name=%s and status='pending'",
        (status, frappe.session.user, frappe.utils.now_datetime(), name),
    )
    if not frappe.db.sql("select row_count()")[0][0]:
        frappe.throw(_("This action was already decided."))


def _approve(name: str, company: str) -> dict:
    from rai_commerce_agent.tenancy.context import tenant_context

    _open_action(name, company)
    _decide(name, "approved")
    with tenant_context(company):
        done = policy.execute(name)  # the handler re-validates; a failure is recorded on the action
    return {"name": name, "status": done.status, "result": done.result}


@frappe.whitelist()
def approve_action(name: str) -> dict:
    return _approve(name, _guard.admin())


@frappe.whitelist()
def reject_action(name: str) -> dict:
    company = _guard.admin()
    _open_action(name, company)
    _decide(name, "rejected")
    return {"name": name, "status": "rejected"}


@frappe.whitelist()
def edit_action(name: str, payload: str | dict) -> dict:
    """Change the details of a pending action before approving it. The handler still re-validates them."""
    company = _guard.admin()
    _open_action(name, company)
    data = json.loads(payload) if isinstance(payload, str) else payload
    if not isinstance(data, dict):
        frappe.throw(_("The details must be an object."))
    frappe.db.set_value(AGENT_ACTION, name, "payload", json.dumps(data, ensure_ascii=False, default=str))
    return {"name": name, "status": "pending"}


@frappe.whitelist()
def bulk_approve_low_risk() -> dict:
    """Approve every unexpired pending action with low risk. Medium and high risk are never touched."""
    company = _guard.admin()
    filters = _pending_filters(company, frappe.utils.now_datetime()) + [["risk", "=", "low"]]
    approved, failed = 0, 0
    for name in frappe.get_all(AGENT_ACTION, filters=filters, pluck="name"):
        try:
            result = _approve(name, company)
        except frappe.ValidationError:
            failed += 1
            continue
        approved += result["status"] == "executed"
        failed += result["status"] != "executed"
    return {"approved": approved, "failed": failed}


@frappe.whitelist()
def command_center() -> dict:
    from rai_commerce_agent.agents.llm_gateway import FrappeRunStore

    company = _guard.staff()
    now = frappe.utils.now_datetime()
    today = frappe.utils.get_datetime(frappe.utils.today())
    week = frappe.utils.add_days(today, -7)
    count = frappe.db.count
    approved = count(MESSAGE, {"company": company, "status": "approved", "approved_at": (">=", week)})
    rejected = count(MESSAGE, {"company": company, "status": "rejected", "approved_at": (">=", week)})
    return {
        "pending_actions": len(frappe.get_all(AGENT_ACTION, filters=_pending_filters(company, now))),
        "drafts_waiting": count(MESSAGE, {"company": company, "status": "draft", "direction": "outbound"}),
        "conversations_ai": count(CONVERSATION, {"company": company, "state": "ai"}),
        "conversations_human": count(CONVERSATION, {"company": company, "state": "human"}),
        "handovers_today": count(
            AGENT_ACTION,
            {"company": company, "kind": "request_handover", "status": "executed", "creation": (">=", today)},
        ),
        "ai_cost_today_micro": FrappeRunStore().spent_today(company, now),
        "draft_approval_rate": round(approved / (approved + rejected), 2) if approved + rejected else None,
    }
