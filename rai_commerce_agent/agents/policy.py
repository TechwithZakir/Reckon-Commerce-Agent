"""Policy executor (SDD section 8). Every write by an agent becomes an RAI Agent Action here.

For each action the executor looks up the policy for (agent, kind): ``run`` executes now if within
limits, ``ask`` creates a pending approval for the owner, ``block`` refuses and says why. Limits are
checked on the server every time. Only this module changes an action's status.

The platform floor is in code (``DEFAULT_POLICIES``). A tenant row may tighten a policy (run -> ask
-> block, lower limits) but never loosen it below the floor.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass

import frappe

from rai_commerce_agent.constants import AGENT_ACTION, AGENT_POLICY

STRICTNESS = {"run": 0, "ask": 1, "block": 2}
RISKS = ("low", "medium", "high")

# agent, action kind -> platform default (and floor). Order and refund kinds are read-only scope: they
# never execute here; the agent hands over instead (CLAUDE.md rule 12).
DEFAULT_POLICIES: dict[tuple[str, str], dict] = {
    ("sales", "request_handover"): {"mode": "run", "limits": {"max_daily_count": 500}},
}

APPROVAL_TTL_HOURS = 24

RUN, ASK, BLOCK = "run", "ask", "block"
AUTO, NEEDS_APPROVAL, BLOCKED = "auto", "needs_approval", "blocked"


@dataclass(frozen=True)
class Decision:
    decision: str  # auto | needs_approval | blocked
    reason: str = ""


def validate_policy_row(agent: str, kind: str, mode: str, limits: dict) -> None:
    """A tenant policy may not loosen the platform floor."""
    floor = DEFAULT_POLICIES.get((agent, kind))
    if not floor:
        frappe.throw(f"Unknown agent action: {agent}/{kind}")
    if mode not in STRICTNESS:
        frappe.throw(f"Unknown mode: {mode}")
    if STRICTNESS[mode] < STRICTNESS[floor["mode"]]:
        frappe.throw("A policy cannot be looser than the platform default.")
    floor_max = floor["limits"].get("max_daily_count")
    mine = limits.get("max_daily_count")
    if floor_max is not None and mine is not None and mine > floor_max:
        frappe.throw("The daily limit cannot be higher than the platform default.")


def decide(mode: str, limits: dict, used_today: int) -> Decision:
    """Pure decision from the policy mode, limits and today's usage."""
    if mode == BLOCK:
        return Decision(BLOCKED, "This action is blocked by policy.")
    cap = limits.get("max_daily_count")
    if cap is not None and used_today >= cap:
        return Decision(BLOCKED, "The daily limit for this action is used up.")
    if mode == ASK:
        return Decision(NEEDS_APPROVAL)
    return Decision(AUTO)


def fingerprint(
    company: str, kind: str, target_doctype: str | None, target_name: str | None, payload: dict
) -> str:
    body = json.dumps(
        [company, kind, target_doctype, target_name, payload], sort_keys=True, default=str, ensure_ascii=False
    )
    return hashlib.sha256(body.encode()).hexdigest()


def effective_policy(company: str, agent: str, kind: str) -> dict:
    """The tenant's row if it is at least as strict as the floor, else the platform default."""
    default = DEFAULT_POLICIES.get((agent, kind))
    if not default:
        return {"mode": BLOCK, "limits": {}}  # an action nobody registered is never allowed
    row = frappe.db.get_value(
        AGENT_POLICY,
        {"company": company, "agent": agent, "action_kind": kind},
        ["mode", "limits"],
        as_dict=True,
    )
    if not row:
        return default
    limits = json.loads(row.limits) if row.limits else {}
    mode = row.mode if STRICTNESS.get(row.mode, 0) >= STRICTNESS[default["mode"]] else default["mode"]
    cap_floor = default["limits"].get("max_daily_count")
    cap = limits.get("max_daily_count", cap_floor)
    if cap_floor is not None and (cap is None or cap > cap_floor):
        cap = cap_floor
    return {"mode": mode, "limits": {**default["limits"], **limits, "max_daily_count": cap}}


# kind -> handler(action_doc) -> result dict. Handlers are registered by the code that owns the effect.
HANDLERS: dict[str, Callable] = {}


def register_handler(kind: str, handler: Callable) -> None:
    HANDLERS[kind] = handler


def propose(
    company: str,
    agent: str,
    kind: str,
    *,
    summary: str,
    payload: dict | None = None,
    target_doctype: str | None = None,
    target_name: str | None = None,
    conversation: str | None = None,
    agent_run: str | None = None,
    risk: str = "low",
):
    """Create an action, apply the policy, and execute it if it is allowed to run. Returns the action doc.

    The same (company, kind, target, payload) while a matching action is pending or executed returns that action.
    """
    from rai_commerce_agent.tenancy.scope import insert_as_system

    payload = payload or {}
    fp = fingerprint(company, kind, target_doctype, target_name, payload)
    existing = frappe.db.get_value(
        AGENT_ACTION, {"company": company, "fingerprint": fp, "status": ("in", ("pending", "executed"))}
    )
    if existing:
        return frappe.get_doc(AGENT_ACTION, existing)

    policy = effective_policy(company, agent, kind)
    start = frappe.utils.get_datetime(frappe.utils.today())
    used = frappe.db.count(
        AGENT_ACTION, {"company": company, "agent": agent, "kind": kind, "creation": (">=", start)}
    )
    verdict = decide(policy["mode"], policy["limits"], used)
    doc = frappe.get_doc(
        {
            "doctype": AGENT_ACTION,
            "company": company,
            "agent": agent,
            "kind": kind,
            "summary": summary,
            "payload": json.dumps(payload, default=str, ensure_ascii=False),
            "target_doctype": target_doctype,
            "target_name": target_name,
            "conversation": conversation,
            "agent_run": agent_run,
            "risk": risk if risk in RISKS else "high",
            "decision": verdict.decision,
            "status": "failed" if verdict.decision == BLOCKED else "pending",
            "result": verdict.reason or None,
            "fingerprint": fp,
            "expires_at": (
                frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=APPROVAL_TTL_HOURS)
                if verdict.decision == NEEDS_APPROVAL
                else None
            ),
        }
    )
    insert_as_system(doc)
    if verdict.decision == AUTO:
        return execute(doc.name)
    if verdict.decision == NEEDS_APPROVAL:
        from rai_commerce_agent.tenancy.realtime import publish

        publish(company, "action_pending", {"action": doc.name})
    return doc


def execute(action_name: str):
    """Run an approved or auto action. The handler re-validates; a failure is recorded, never raised to the agent."""
    doc = frappe.get_doc(AGENT_ACTION, action_name)
    if doc.status not in ("pending", "approved") or doc.decision == BLOCKED:
        return doc
    handler = HANDLERS.get(doc.kind)
    if not handler:
        doc.db_set({"status": "failed", "result": f"No handler for {doc.kind}"})
        return doc
    try:
        result = handler(doc) or {}
        doc.db_set({"status": "executed", "result": json.dumps(result, default=str, ensure_ascii=False)})
    except Exception as exc:
        frappe.log_error(title=f"RAI action {doc.kind} failed")
        doc.db_set({"status": "failed", "result": f"{type(exc).__name__}: {str(exc)[:300]}"})
    doc.reload()
    return doc


def expire_stale_actions() -> int:
    """Daily job: a pending action past its expiry becomes ``expired``. It is never approved automatically."""
    now = frappe.utils.now_datetime()
    names = frappe.get_all(
        AGENT_ACTION,
        filters={"status": "pending", "decision": NEEDS_APPROVAL, "expires_at": ("<", now)},
        pluck="name",
    )
    for name in names:
        frappe.db.set_value(AGENT_ACTION, name, "status", "expired", update_modified=False)
    return len(names)
