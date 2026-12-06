"""Inbox: conversations, drafts waiting for the owner, and staff replies."""

from __future__ import annotations

import frappe
from frappe import _

from rai_commerce_agent.channels import sender
from rai_commerce_agent.constants import CONVERSATION, CUSTOMER_PROFILE, MESSAGE
from rai_commerce_agent.platform_api import _guard
from rai_commerce_agent.tenancy.realtime import publish

PAGE = 30
THREAD_LIMIT = 100
# Review records of drafts that were approved or rejected; the thread shows the sent message instead.
HIDDEN_STATUSES = ("approved", "rejected")


def _page(limit, start) -> tuple[int, int]:
    return max(1, min(int(limit or PAGE), 100)), max(int(start or 0), 0)


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"


def _filters(company: str, state, assigned_to, has_draft, q) -> dict | None:
    """Conversation filters for the caller's company, or ``None`` when nothing can match."""
    filters: dict = {"company": company}
    if state in ("ai", "human", "closed"):
        filters["state"] = state
    if assigned_to:
        filters["assigned_to"] = frappe.session.user if assigned_to == "me" else assigned_to
    names: set | None = None
    if has_draft:
        names = set(
            frappe.get_all(
                MESSAGE,
                filters={"company": company, "direction": "outbound", "status": "draft"},
                pluck="conversation",
            )
        )
    q = (q or "").strip()[:80]
    if q:
        like = _like(q)
        profiles = frappe.get_all(
            CUSTOMER_PROFILE,
            filters={"company": company},
            or_filters=[["customer_name", "like", like], ["phone", "like", like]],
            pluck="name",
            limit_page_length=500,
        )
        found = set(
            frappe.get_all(
                CONVERSATION, filters={"company": company, "profile": ("in", profiles)}, pluck="name"
            )
            if profiles
            else []
        )
        found |= set(
            frappe.get_all(
                MESSAGE,
                filters={"company": company, "text": ("like", like), "status": ("not in", HIDDEN_STATUSES)},
                pluck="conversation",
                limit_page_length=1000,
            )
        )
        names = found if names is None else names & found
    if names is not None:
        if not names:
            return None
        filters["name"] = ("in", list(names))
    return filters


@frappe.whitelist()
def list_conversations(
    state: str | None = None,
    limit: int = PAGE,
    start: int = 0,
    q: str | None = None,
    assigned_to: str | None = None,
    has_draft: int = 0,
) -> list[dict]:
    company = _guard.staff()
    limit, start = _page(limit, start)
    filters = _filters(company, state, assigned_to, int(has_draft or 0), q)
    if filters is None:
        return []
    rows = frappe.get_all(
        CONVERSATION,
        filters=filters,
        fields=["name", "profile", "state", "assigned_to", "handover_reason", "last_inbound_at", "modified"],
        order_by="modified desc",
        limit_start=start,
        limit_page_length=limit,
    )
    for row in rows:
        profile = frappe.db.get_value(
            CUSTOMER_PROFILE,
            {"name": row.profile, "company": company},
            ["customer_name", "phone"],
            as_dict=True,
        )
        row["customer_name"] = profile.customer_name if profile else None
        row["phone"] = profile.phone if profile else None
        last = frappe.get_all(
            MESSAGE,
            filters={"company": company, "conversation": row.name, "status": ("not in", HIDDEN_STATUSES)},
            fields=["text", "direction", "status"],
            order_by="creation desc, name desc",
            limit_page_length=1,
        )
        row["last_message"] = last[0].text if last else None
        row["has_draft"] = bool(last and last[0].status == "draft")
    return rows


@frappe.whitelist()
def count_conversations(
    state: str | None = None, q: str | None = None, assigned_to: str | None = None, has_draft: int = 0
) -> int:
    """How many conversations match the same filters as ``list_conversations`` (for the pager)."""
    company = _guard.staff()
    filters = _filters(company, state, assigned_to, int(has_draft or 0), q)
    return 0 if filters is None else frappe.db.count(CONVERSATION, filters)


@frappe.whitelist()
def get_conversation(name: str, limit: int = THREAD_LIMIT) -> dict:
    company = _guard.staff()
    conv = _guard.load(
        CONVERSATION,
        name,
        company,
        ["name", "profile", "state", "assigned_to", "handover_reason", "window_expires_at", "summary"],
    )
    limit = max(1, min(int(limit or THREAD_LIMIT), 200))
    messages = frappe.get_all(
        MESSAGE,
        filters={"company": company, "conversation": name, "status": ("not in", HIDDEN_STATUSES)},
        fields=["name", "direction", "type", "text", "sent_by", "status", "error", "creation", "agent_run"],
        order_by="creation desc, name desc",
        limit_page_length=limit,
    )
    profile = frappe.db.get_value(
        CUSTOMER_PROFILE,
        {"name": conv.profile, "company": company},
        ["customer_name", "phone", "language", "opted_out"],
        as_dict=True,
    )
    return {"conversation": conv, "profile": profile, "messages": list(reversed(messages))}


def _set_state(name: str, company: str, state: str, assigned_to: str | None) -> dict:
    frappe.db.set_value(
        CONVERSATION, name, {"state": state, "assigned_to": assigned_to}, update_modified=True
    )
    publish(company, "conversation_state", {"conversation": name, "state": state})
    return {"state": state, "assigned_to": assigned_to}


@frappe.whitelist()
def take_over(name: str) -> dict:
    """A staff member takes the conversation from the AI. No draft is produced while it is human."""
    company = _guard.staff()
    conv = _guard.load(CONVERSATION, name, company, ["state"])
    if conv.state == "closed":
        frappe.throw(_("This conversation is closed."))
    return _set_state(name, company, "human", frappe.session.user)


@frappe.whitelist()
def assign_conversation(name: str, user: str | None = None) -> dict:
    """Give a conversation to a person of this company (or, with no user, to nobody). It is then with staff."""
    from rai_commerce_agent.platform_api import team

    company = _guard.staff()
    conv = _guard.load(CONVERSATION, name, company, ["state"])
    if conv.state == "closed":
        frappe.throw(_("This conversation is closed."))
    if user and not team.is_member(company, user):
        frappe.throw(_("This person is not on your team."))
    return _set_state(name, company, "human", user or None)


@frappe.whitelist()
def return_to_ai(name: str) -> dict:
    """Give a conversation back to the AI. Only an admin, and only by this explicit action."""
    company = _guard.admin()
    conv = _guard.load(CONVERSATION, name, company, ["state"])
    if conv.state == "closed":
        frappe.throw(_("This conversation is closed."))
    return _set_state(name, company, "ai", None)


def _send(conversation: str, text: str, sent_by: str) -> dict:
    try:
        message = sender.send(conversation, text, sent_by=sent_by)
    except sender.SendRefused as exc:
        return {"sent": False, "refused": exc.reason, "message": None}
    return {
        "sent": message.status == "sent",
        "refused": None,
        "message": message.name,
        "status": message.status,
        "error": message.error,
    }


@frappe.whitelist()
def send_reply(name: str, text: str) -> dict:
    """A staff reply. The conversation must be with a human, so the AI and staff never both answer."""
    company = _guard.staff()
    conv = _guard.load(CONVERSATION, name, company, ["state"])
    text = (text or "").strip()
    if not text:
        frappe.throw(_("Write a message first."))
    if conv.state != "human":
        frappe.throw(_("Take over the conversation before replying."))
    return _send(name, text, "human")


def _review(message: str, company: str) -> frappe._dict:
    row = _guard.load(MESSAGE, message, company, ["name", "conversation", "direction", "status", "text"])
    if row.direction != "outbound" or row.status != "draft":
        frappe.throw(_("This draft is no longer waiting for review."))
    return row


def _claim(message: str, status: str, **values) -> None:
    """Move a draft out of ``draft`` exactly once, even if two people click at the same time."""
    values.update(status=status, approved_by=frappe.session.user, approved_at=frappe.utils.now_datetime())
    frappe.db.sql(
        f"update `tab{MESSAGE}` set {', '.join(f'`{k}`=%({k})s' for k in values)} "
        "where name=%(name)s and status='draft'",
        {**values, "name": message},
    )
    if not frappe.db.sql("select row_count()")[0][0]:
        frappe.throw(_("This draft was already reviewed."))


@frappe.whitelist()
def approve_draft(message: str, text: str | None = None) -> dict:
    """Approve (and send) a draft, optionally with edited text. The review is saved even if the send fails."""
    company = _guard.admin()
    row = _review(message, company)
    final = (text if text is not None else row.text or "").strip()
    if not final:
        frappe.throw(_("The message is empty."))
    edited = final != (row.text or "").strip()
    values = {"text": final}
    if edited:
        values.update(original_text=row.text, draft_edited=1)
    _claim(message, "approved", **values)
    result = _send(row.conversation, final, "human" if edited else "ai")
    if not result["sent"]:
        frappe.db.set_value(
            MESSAGE, message, "error", (result.get("refused") or result.get("error") or "send failed")[:500]
        )
    return {"approved": True, "edited": edited, **result}


@frappe.whitelist()
def reject_draft(message: str) -> dict:
    company = _guard.admin()
    _review(message, company)
    _claim(message, "rejected")
    return {"rejected": True}
