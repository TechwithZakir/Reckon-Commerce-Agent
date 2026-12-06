"""The sales agent turn pipeline (SDD section 8, steps 1 to 8). Shadow only: it stores drafts, never sends.

One turn for one conversation:
 1. take the per-conversation lock
 2. stop if the conversation is with a human or the kill switch is on
 3. load the last messages
 4. cheap checks: opt-out words, a request for a person
 5. call the model through the gateway, run its tool calls (at most four rounds)
 6. content check on the reply: one rewrite, then hand over
 7. store the reply as a draft for the owner
 8. release the lock, and run again if a newer customer message arrived

Every failure ends in a safe place: a handover with a reason, never a guess sent to the customer.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import frappe

from rai_commerce_agent.agents import content_check, handover, llm_gateway, locks
from rai_commerce_agent.agents.prompts import build_system_prompt
from rai_commerce_agent.agents.tools import order_tools, registry, sales_tools  # noqa: F401  (registers the tools)
from rai_commerce_agent.constants import (
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    TENANT_SETTINGS,
)
from rai_commerce_agent.tenancy.context import enqueue_for_tenant, queue_name, tenant_job
from rai_commerce_agent.tenancy.realtime import publish

HISTORY = 10
MAX_TOOL_ROUNDS = 4
MAX_TOKENS = 600

OPT_OUT_WORDS = {
    "stop", "unsubscribe", "opt out", "optout", "stop messages", "stop messaging",
    "বন্ধ", "বন্ধ করুন", "থামুন", "আনসাবস্ক্রাইব",
}  # fmt: skip
HUMAN_PHRASES = (
    "human", "real person", "speak to someone", "talk to someone", "talk to a person", "customer service",
    "মানুষের সাথে", "মানুষের সঙ্গে", "কারো সাথে কথা", "কারও সাথে কথা", "কর্মীর সাথে", "প্রতিনিধির সাথে",
)  # fmt: skip


@dataclass
class TurnResult:
    outcome: str  # draft | handover | opted_out | skipped_locked | skipped_state | skipped_kill_switch | nothing_to_do
    message: str | None = None
    reason: str | None = None
    answered: str | None = None  # the customer message this turn dealt with


def _norm(text: str) -> str:
    from rai_commerce_agent.agents.content_check import _norm as norm

    return norm(text).strip()


def is_opt_out(text: str) -> bool:
    return _norm(text) in OPT_OUT_WORDS


def asks_for_human(text: str) -> bool:
    low = _norm(text)
    return any(p in low for p in HUMAN_PHRASES)


def _history(conversation: str) -> list:
    rows = frappe.get_all(
        MESSAGE,
        filters={"conversation": conversation, "status": ("not in", ("draft", "failed", "queued"))},
        fields=["name", "direction", "type", "text", "creation"],
        order_by="creation desc, name desc",
        limit_page_length=HISTORY,
    )
    return list(reversed(rows))


def _to_model_messages(rows: list) -> list[dict]:
    messages = []
    for r in rows:
        text = r.text or f"[{r.type or 'message'}]"
        messages.append({"role": "user" if r.direction == "inbound" else "assistant", "content": text})
    return messages


def _last_inbound(rows: list):
    for r in reversed(rows):
        if r.direction == "inbound":
            return r
    return None


def _draft(company: str, conversation: str, text: str, agent_run: str | None) -> str:
    from rai_commerce_agent.tenancy.scope import insert_as_system

    doc = frappe.get_doc(
        {
            "doctype": MESSAGE,
            "company": company,
            "conversation": conversation,
            "direction": "outbound",
            "type": "text",
            "text": text,
            "sent_by": "ai",
            "status": "draft",
            "agent_run": agent_run,
            "created_at": frappe.utils.now_datetime(),
        }
    )
    return insert_as_system(doc).name


def _hand_over(company, conversation, reason, summary, ctx=None) -> TurnResult:
    handover.request_handover(company, conversation, reason, summary, getattr(ctx, "agent_run", None))
    return TurnResult("handover", reason=reason)


def run_turn(conversation: str, *, provider=None, store=None, model=None, now=None) -> TurnResult:
    """Run one turn. ``provider``, ``store`` and ``model`` are for tests; production passes none of them."""
    conv = frappe.db.get_value(
        CONVERSATION,
        conversation,
        ["name", "company", "state", "profile", "channel_connection"],
        as_dict=True,
    )
    if not conv:
        raise frappe.DoesNotExistError(conversation)
    company = conv.company

    if not locks.acquire(conversation, now):
        return TurnResult("skipped_locked")
    try:
        return _turn(conv, company, provider, store, model, now)
    finally:
        locks.release(conversation)


def _turn(conv, company, provider, store, model, now) -> TurnResult:
    result = _turn_inner(conv, company, provider, store, model, now)
    if result.outcome in ("draft", "handover", "opted_out"):
        last = _last_inbound(_history(conv.name))
        result.answered = last.name if last else None
    return result


def _turn_inner(conv, company, provider, store, model, now) -> TurnResult:
    conversation = conv.name
    settings = (
        frappe.db.get_value(
            TENANT_SETTINGS, company, ["kill_switch", "default_language", "persona_name"], as_dict=True
        )
        or frappe._dict()
    )
    if settings.kill_switch:
        return TurnResult("skipped_kill_switch")
    if conv.state != "ai":
        return TurnResult("skipped_state")

    rows = _history(conversation)
    last = _last_inbound(rows)
    if not last or not last.text and last.type == "text":
        return TurnResult("nothing_to_do")
    if rows and rows[-1].direction != "inbound":
        return TurnResult("nothing_to_do")  # already answered
    if frappe.db.exists(
        MESSAGE, {"conversation": conversation, "status": "draft", "creation": (">", last.creation)}
    ):
        return TurnResult("nothing_to_do")  # a draft for this message is waiting for the owner

    text = last.text or ""
    if is_opt_out(text):
        # opt-out is final; nothing is sent, not even a confirmation
        frappe.db.set_value(CUSTOMER_PROFILE, conv.profile, "opted_out", 1)
        return TurnResult("opted_out")
    ctx = registry.ToolContext(company=company, conversation=conversation)
    if asks_for_human(text):
        return _hand_over(company, conversation, "customer_request", "The customer asked for a person.", ctx)

    shop = frappe.db.get_value("Company", company, "company_name") or company
    messages = [
        {
            "role": "system",
            "content": build_system_prompt(settings.default_language or "en", settings.persona_name, shop),
        },
        *_to_model_messages(rows),
    ]
    turn = llm_gateway.TurnState()

    def call_model():
        result = llm_gateway.complete(
            company, "sales", messages, registry.schemas(), "small", MAX_TOKENS,
            conversation=conversation, turn=turn, provider=provider, store=store, model=model, now=now,
        )  # fmt: skip
        ctx.agent_run = result.run
        return result

    try:
        reply = None
        for round_no in range(MAX_TOOL_ROUNDS + 1):
            result = call_model()
            if not result.tool_calls:
                reply = result.text
                break
            if round_no == MAX_TOOL_ROUNDS:
                return _hand_over(company, conversation, "low_confidence", "Too many tool rounds.", ctx)
            messages.append({"role": "assistant", "content": result.text, "tool_calls": result.tool_calls})
            for call in result.tool_calls:
                messages.append(_run_tool(call, ctx))

        verdict = content_check.check(reply or "", ctx.facts)
        if not verdict.ok:
            messages.append({"role": "assistant", "content": reply or ""})
            messages.append(
                {
                    "role": "user",
                    "content": "Your reply was rejected: "
                    + " ".join(verdict.problems)
                    + " Rewrite it using only numbers and availability from tool results, or call a tool first.",
                }
            )
            reply = call_model().text
            verdict = content_check.check(reply or "", ctx.facts)
        if not verdict.ok or not (reply or "").strip():
            return _hand_over(
                company, conversation, "content_check_failed", "; ".join(verdict.problems)[:280], ctx
            )
    except llm_gateway.BudgetExceeded:
        return _hand_over(company, conversation, "budget_exhausted", "The daily AI budget is used up.", ctx)
    except llm_gateway.TurnLimitExceeded:
        return _hand_over(company, conversation, "low_confidence", "The turn limit was reached.", ctx)
    except Exception:
        frappe.log_error(title="RAI agent turn failed")
        return _hand_over(company, conversation, "model_unavailable", "The assistant could not answer.", ctx)

    # A tool (request_handover) may have moved the conversation to a human: keep the reply as a draft anyway.
    _keep_facts(ctx)
    name = _draft(company, conversation, reply.strip(), ctx.agent_run)
    publish(company, "draft_ready", {"conversation": conversation, "message": name})
    return TurnResult("draft", message=name)


def _keep_facts(ctx) -> None:
    """Store the tool results the reply was checked against on the run, for the review report's spot-check."""
    if not ctx.agent_run or not ctx.facts:
        return
    frappe.db.set_value(
        "RAI Agent Run",
        ctx.agent_run,
        "trace",
        json.dumps(ctx.facts, ensure_ascii=False, default=str)[:20000],
        update_modified=False,
    )


def _run_tool(call: dict, ctx) -> dict:
    name = call.get("name", "")
    try:
        output = registry.call(name, call.get("arguments") or {}, ctx)
    except registry.ToolError as exc:
        output = {"error": str(exc)}
    return {
        "role": "tool",
        "tool_call_id": call.get("id"),
        "name": name,
        "content": json.dumps(output, ensure_ascii=False, default=str),
    }


@tenant_job
def process_inbound(conversation: str) -> None:
    """Background job: one per conversation. Runs the turn, and again if a newer customer message arrived."""
    result = run_turn(conversation)
    frappe.logger("rai_commerce_agent").info("turn for %s: %s", conversation, result.outcome)
    if result.outcome == "draft":
        rows = _history(conversation)
        if rows and rows[-1].direction == "inbound" and rows[-1].name != result.answered:
            company = frappe.db.get_value(CONVERSATION, conversation, "company")
            enqueue_for_tenant(
                f"{__name__}.process_inbound", company, queue=queue_name(), conversation=conversation,
                enqueue_after_commit=True,
            )  # fmt: skip


__all__ = ["TurnResult", "process_inbound", "run_turn"]
