"""Commerce Agent data for the Sales Agent Integrations page (hook ``sales_agent_integration_data``).

Computed for one company only. Never any key or secret: connections report state, not credentials.
"""

from __future__ import annotations

import frappe

from rai_commerce_agent.constants import OWNER_FIELD, SETTINGS, SYNC_LOG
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
        "price_list": frappe.db.get_value(SETTINGS, company, "selling_price_list"),
        "last_sync": (
            {**last[0], "started_at": str(last[0].started_at) if last[0].started_at else None}
            if last
            else None
        ),
    }


def overview(company: str) -> dict:
    """The Commerce part of the Integrations page for ``company``."""
    return {
        "commerce": {
            "shops": connections.shops_state(company),
            "is_admin": _guard.is_admin(company),
            "is_vendor": _guard._bypass(),
            "store": _store(company),
        }
    }
