"""The shop's sellable products, for the owner's Products screen. Read-only; import is ``app.import_products_csv``."""

from __future__ import annotations

import frappe

from rai_commerce_agent.commerce import catalog
from rai_commerce_agent.constants import OWNER_FIELD
from rai_commerce_agent.platform_api import _guard
from rai_commerce_agent.platform_api.inbox import _like, _page
from rai_commerce_agent.tenancy.context import tenant_context

PAGE = 20


def _filters(company: str, q: str | None):
    filters = {OWNER_FIELD: company, "disabled": 0, "rai_ai_sellable": 1}
    q = (q or "").strip()[:80]
    if not q:
        return filters, None
    like = _like(q)
    return filters, [["item_name", "like", like], ["name", "like", like], ["rai_aliases", "like", like]]


@frappe.whitelist()
def list_products(q: str | None = None, start: int = 0, limit: int = PAGE) -> list[dict]:
    company = _guard.staff()
    limit, start = _page(limit, start)
    filters, or_filters = _filters(company, q)
    items = frappe.get_all(
        "Item",
        filters=filters,
        or_filters=or_filters,
        fields=["name", "item_name", "item_group"],
        order_by="item_name asc, name asc",
        limit_start=start,
        limit_page_length=limit,
    )
    with tenant_context(company):
        hits = catalog._with_live_data(company, [(0, item) for item in items])
    groups = {item.name: item.item_group for item in items}
    return [
        {
            "item_code": h.item_code,
            "item_name": h.item_name,
            "item_group": groups.get(h.item_code),
            "price": h.price,
            "currency": h.currency,
            "available_qty": h.available_qty,
            "availability": h.availability,
        }
        for h in hits
    ]


@frappe.whitelist()
def count_products(q: str | None = None) -> int:
    company = _guard.staff()
    filters, or_filters = _filters(company, q)
    return len(frappe.get_all("Item", filters=filters, or_filters=or_filters, pluck="name"))
