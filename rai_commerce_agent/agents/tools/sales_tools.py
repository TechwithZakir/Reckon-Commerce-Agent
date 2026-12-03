"""The Phase 1 sales tools. The only agent code allowed to use the commerce layer."""

from __future__ import annotations

import frappe

from rai_commerce_agent.agents import handover
from rai_commerce_agent.agents.tools.registry import ToolContext, ToolError, register
from rai_commerce_agent.commerce import catalog
from rai_commerce_agent.constants import TENANT_SETTINGS

MAX_CART_LINES = 20
MAX_QTY = 1000


def _hit_to_dict(hit) -> dict:
    return {
        "item_code": hit.item_code,
        "name": hit.item_name,
        "price": hit.price,
        "currency": hit.currency,
        "availability": hit.availability,
        "available_qty": hit.available_qty,
    }


@register(
    "search_products",
    "Search this shop's products by name or alias. Returns live price and stock. Use it before saying anything about a product.",
    {"type": "object", "properties": {"query": {"type": "string", "maxLength": 200}}, "required": ["query"]},
)
def search_products(ctx: ToolContext, query: str) -> dict:
    return {"matches": [_hit_to_dict(h) for h in catalog.search(ctx.company, query)]}


@register(
    "get_product",
    "Get one product by its item code, with live price and stock.",
    {
        "type": "object",
        "properties": {"item_code": {"type": "string", "maxLength": 140}},
        "required": ["item_code"],
    },
)
def get_product(ctx: ToolContext, item_code: str) -> dict:
    hit = catalog.get_item(ctx.company, item_code)
    return {"product": _hit_to_dict(hit) if hit else None}


def compute_quote(lines: list[dict]) -> dict:
    """Pure: lines of {item_code, qty, price, availability, available_qty} -> a quote. No delivery fee is known."""
    out, total, problems = [], 0.0, []
    for line in lines:
        price, qty = line["price"], line["qty"]
        entry = {
            "item_code": line["item_code"],
            "qty": qty,
            "unit_price": price,
            "availability": line["availability"],
            "available_qty": line["available_qty"],
        }
        if price is None:
            problems.append(f"{line['item_code']}: no price")
        elif line["availability"] != catalog.IN_STOCK:
            problems.append(f"{line['item_code']}: not available")
        elif qty > line["available_qty"]:
            problems.append(f"{line['item_code']}: only {line['available_qty']:g} available")
        else:
            entry["line_total"] = round(price * qty, 2)
            total += entry["line_total"]
        out.append(entry)
    return {"lines": out, "total": round(total, 2), "delivery_fee": None, "problems": problems}


@register(
    "quote_cart",
    "Work out line totals and the total for items and quantities. It creates nothing and the delivery fee is not known yet.",
    {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "description": "A list of objects with item_code (string) and qty (integer, at least 1).",
            }
        },
        "required": ["items"],
    },
)
def quote_cart(ctx: ToolContext, items: list) -> dict:
    if not items or len(items) > MAX_CART_LINES:
        raise ToolError(f"Give between 1 and {MAX_CART_LINES} items.")
    lines = []
    for entry in items:
        if not isinstance(entry, dict) or not isinstance(entry.get("item_code"), str):
            raise ToolError("Each item needs an item_code.")
        qty = entry.get("qty", 1)
        if not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= MAX_QTY:
            raise ToolError("qty must be a whole number from 1 to 1000.")
        hit = catalog.get_item(ctx.company, entry["item_code"])
        if not hit:
            raise ToolError(f"Unknown product: {entry['item_code']}")
        lines.append({**_hit_to_dict(hit), "qty": qty})
    return compute_quote(lines)


POLICY_TOPICS = {"returns": "return_policy", "delivery": "delivery_policy", "payment": "payment_policy"}


@register(
    "get_policy_answer",
    "Get the shop's approved text for returns, delivery or payment. Quote it; do not add to it.",
    {
        "type": "object",
        "properties": {"topic": {"type": "string", "maxLength": 20}},
        "required": ["topic"],
    },
)
def get_policy_answer(ctx: ToolContext, topic: str) -> dict:
    field = POLICY_TOPICS.get(topic)
    if not field:
        raise ToolError("topic must be returns, delivery or payment.")
    text = frappe.db.get_value(TENANT_SETTINGS, ctx.company, field)
    return {"topic": topic, "text": (text or "").strip() or None}


@register(
    "request_handover",
    "Pass the conversation to the shop's staff. Use it for orders, refunds, discounts, complaints, or when unsure.",
    {
        "type": "object",
        "properties": {
            "reason": {"type": "string", "maxLength": 40},
            "summary": {"type": "string", "maxLength": 300},
        },
        "required": ["reason", "summary"],
    },
)
def request_handover(ctx: ToolContext, reason: str, summary: str) -> dict:
    action = handover.request_handover(ctx.company, ctx.conversation, reason, summary, ctx.agent_run)
    return {"status": action.status}
