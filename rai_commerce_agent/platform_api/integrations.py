"""State of the shop's connections for the Integrations page. Read-only; no secret ever leaves the server.

Connection settings that route messages (the phone-number id, the Meta app secret and verify token) are
set by the vendor. The owner sees the state and the address the vendor uses; the owner cannot repoint
the number, because that id decides which shop an incoming message belongs to.
"""

from __future__ import annotations

import frappe

from rai_commerce_agent.constants import (
    CHANNEL_CONNECTION,
    OWNER_FIELD,
    PLATFORM_SETTINGS,
    SYNC_LOG,
    TENANT_SETTINGS,
)
from rai_commerce_agent.platform_api import _guard

WEBHOOK_PATH = "/api/method/rai_commerce_agent.channels.meta_webhook.receive"


def _whatsapp(company: str, admin: bool) -> dict:
    row = frappe.db.get_value(
        CHANNEL_CONNECTION,
        {"company": company, "channel": "whatsapp"},
        ["display_name", "external_id", "status", "webhook_subscribed", "connected_on", "last_error"],
        as_dict=True,
    )
    if not row:
        return {"configured": False}
    out = {
        "configured": True,
        "display_name": row.display_name,
        "status": row.status,
        "webhook_subscribed": bool(row.webhook_subscribed),
        "connected_on": str(row.connected_on) if row.connected_on else None,
        "last_error": row.last_error,
    }
    if admin:
        out["phone_number_id"] = row.external_id
        out["callback_url"] = frappe.utils.get_url(WEBHOOK_PATH)
    return out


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


def _ai(company: str) -> dict:
    from rai_commerce_agent.agents.llm_gateway import FrappeRunStore

    settings = frappe.get_single(PLATFORM_SETTINGS)
    own = frappe.db.get_value(
        TENANT_SETTINGS, company, ["daily_ai_budget_micro", "autonomy_mode"], as_dict=True
    )
    budget = (own.daily_ai_budget_micro if own else 0) or settings.default_daily_ai_budget_micro or 0
    return {
        "provider": settings.llm_provider,
        "model": settings.large_model or settings.small_model,
        "mode": (own.autonomy_mode if own else None) or "shadow",
        "budget_micro": int(budget),
        "spent_micro": int(FrappeRunStore().spent_today(company, frappe.utils.now_datetime())),
    }


@frappe.whitelist()
def list_integrations() -> dict:
    company = _guard.staff()
    admin = _guard.is_admin(company)
    return {
        "whatsapp": _whatsapp(company, admin),
        "store": _store(company),
        "ai": _ai(company),
        "is_admin": admin,
    }
