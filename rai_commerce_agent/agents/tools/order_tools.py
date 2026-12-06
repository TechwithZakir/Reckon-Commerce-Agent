"""Read-only order and parcel tools (CLAUDE.md rules 6, 7, 12). They read the local copy of the shop's own orders.

An order is shown only when its phone number matches the customer in this conversation; otherwise the tool says
it could not verify the order and the agent hands over. No phone number is ever returned.
"""

from __future__ import annotations

import frappe

from rai_commerce_agent.agents.tools.registry import ToolContext, ToolError, register
from rai_commerce_agent.commerce.phones import digits_tail
from rai_commerce_agent.constants import CONVERSATION, CUSTOMER_PROFILE, ORDER_SNAPSHOT, PARCEL

NOT_VERIFIED = {
    "found": False,
    "reason": "Could not verify this order for this customer. Hand over to staff.",
}


def _customer_tail(ctx: ToolContext) -> str:
    profile = frappe.db.get_value(CONVERSATION, {"name": ctx.conversation, "company": ctx.company}, "profile")
    phone = (
        frappe.db.get_value(CUSTOMER_PROFILE, {"name": profile, "company": ctx.company}, "phone")
        if profile
        else None
    )
    return digits_tail(phone)


def _parcel_dict(row) -> dict:
    return {
        "courier": row.courier,
        "tracking_reference": row.reference,
        "status": row.status or None,
        "courier_status_text": row.raw_status,
        "last_event": row.last_event_text,
        "last_event_at": row.last_event_at,
        "checked_at": str(row.checked_at) if row.checked_at else None,
    }


_PARCEL_FIELDS = [
    "courier",
    "reference",
    "status",
    "raw_status",
    "last_event_text",
    "last_event_at",
    "checked_at",
    "order_snapshot",
]


@register(
    "get_order_status",
    "Look up this customer's order by its order number: status, total and parcel progress. Read only; it cannot change an order.",
    {
        "type": "object",
        "properties": {"order_number": {"type": "string", "maxLength": 60}},
        "required": ["order_number"],
    },
)
def get_order_status(ctx: ToolContext, order_number: str) -> dict:
    mine = _customer_tail(ctx)
    if not mine:
        return NOT_VERIFIED
    rows = frappe.get_all(
        ORDER_SNAPSHOT,
        filters={"company": ctx.company, "number": order_number.strip().lstrip("#")},
        fields=["name", "number", "status", "total", "currency", "items_text", "phone", "synced_at"],
        limit_page_length=5,
    )
    row = next((r for r in rows if digits_tail(r.phone) == mine), None)
    if not row:
        return NOT_VERIFIED
    parcels = frappe.get_all(
        PARCEL,
        filters={"company": ctx.company, "order_snapshot": row.name},
        fields=_PARCEL_FIELDS,
        limit_page_length=5,
    )
    return {
        "found": True,
        "order_number": row.number,
        "status": row.status,
        "total": row.total,
        "currency": row.currency,
        "items": row.items_text,
        "as_of": str(row.synced_at) if row.synced_at else None,
        "parcels": [_parcel_dict(p) for p in parcels],
    }


@register(
    "track_parcel",
    "Look up a parcel by its courier tracking reference for this customer. Read only.",
    {
        "type": "object",
        "properties": {"tracking_reference": {"type": "string", "maxLength": 80}},
        "required": ["tracking_reference"],
    },
)
def track_parcel(ctx: ToolContext, tracking_reference: str) -> dict:
    ref = tracking_reference.strip()
    if not ref:
        raise ToolError("Give the tracking reference.")
    mine = _customer_tail(ctx)
    if not mine:
        return NOT_VERIFIED
    for p in frappe.get_all(
        PARCEL, filters={"company": ctx.company, "reference": ref}, fields=_PARCEL_FIELDS, limit_page_length=5
    ):
        phone = frappe.db.get_value(ORDER_SNAPSHOT, p.order_snapshot, "phone") if p.order_snapshot else None
        if digits_tail(phone) == mine:
            return {"found": True, "parcel": _parcel_dict(p)}
    return NOT_VERIFIED
