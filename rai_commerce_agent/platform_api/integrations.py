"""State of the shop's stores and couriers for the Stores and couriers page. Read-only; no secret ever leaves the server."""

from __future__ import annotations

import frappe

from rai_commerce_agent.constants import OWNER_FIELD, SYNC_LOG, TENANT_SETTINGS
from rai_commerce_agent.platform_api import _guard, connections


def _store(company: str) -> dict:
    last = frappe.get_all(
        SYNC_LOG,
        filters={"company": company},
        fields=["object", "count", "status", "started_at"],
        order_by="started_at desc",
        limit_page_length=1,
    )
    return {
        "products": frappe.db.count("Item", {OWNER_FIELD: company, "disabled": 0, "rai_ai_sellable": 1}),
        "price_list": frappe.db.get_value(TENANT_SETTINGS, company, "selling_price_list"),
        "last_sync": (
            {**last[0], "started_at": str(last[0].started_at) if last[0].started_at else None}
            if last
            else None
        ),
    }


@frappe.whitelist()
def list_integrations() -> dict:
    company = _guard.staff()
    return {
        "shops": connections.shops_state(company),
        "is_admin": _guard.is_admin(company),
        "is_vendor": _guard._bypass(),
        "store": _store(company),
    }
