"""Setup checklist for the shop owner (admins only). Read-only: it reports, it never changes anything.

The pure ``build_checklist`` turns facts into items so it can be tested without a site; ``setup_status``
loads the facts for the caller's own company, taken from the session.
"""

from __future__ import annotations

import frappe

from rai_commerce_agent.constants import (
    CHANNEL_CONNECTION,
    OWNER_FIELD,
    PLATFORM_SETTINGS,
    TENANT_SETTINGS,
)
from rai_commerce_agent.platform_api import _guard

POLICY_FIELDS = ("return_policy", "delivery_policy", "payment_policy")


def _item(key: str, done: bool, detail: str | None = None) -> dict:
    return {"key": key, "done": bool(done), "detail": detail}


def build_checklist(facts: dict) -> list[dict]:
    """``key`` names the step (the screen translates it); ``detail`` is a short machine value for the screen."""
    missing = [f for f in POLICY_FIELDS if not (facts.get(f) or "").strip()]
    return [
        _item(
            "whatsapp_connected",
            facts.get("connection_status") == "connected",
            facts.get("connection_status"),
        ),
        _item("webhook_subscribed", facts.get("webhook_subscribed")),
        _item("products_loaded", (facts.get("products") or 0) > 0, str(facts.get("products") or 0)),
        _item("price_list", (facts.get("price_list") or "").strip()),
        _item("policies", not missing, ",".join(missing) or None),
        _item("owner_phone", (facts.get("owner_phone") or "").strip()),
        _item("budget", (facts.get("budget_micro") or 0) > 0),
        _item("queue_worker", facts.get("queue_state") in ("ok", "fallback"), facts.get("queue_state")),
    ]


def _facts(company: str) -> dict:
    from rai_commerce_agent.tenancy import queue_health

    settings = (
        frappe.db.get_value(
            TENANT_SETTINGS,
            company,
            [
                "autonomy_mode",
                "kill_switch",
                "owner_phone",
                "selling_price_list",
                "daily_ai_budget_micro",
                *POLICY_FIELDS,
            ],
            as_dict=True,
        )
        or frappe._dict()
    )
    connection = (
        frappe.db.get_value(
            CHANNEL_CONNECTION,
            {"company": company, "channel": "whatsapp"},
            ["status", "webhook_subscribed"],
            as_dict=True,
        )
        or frappe._dict()
    )
    budget = settings.daily_ai_budget_micro or int(
        frappe.db.get_single_value(PLATFORM_SETTINGS, "default_daily_ai_budget_micro") or 0
    )
    return {
        "connection_status": connection.status,
        "webhook_subscribed": connection.webhook_subscribed,
        "products": frappe.db.count("Item", {OWNER_FIELD: company, "disabled": 0, "rai_ai_sellable": 1}),
        "price_list": settings.selling_price_list,
        "owner_phone": settings.owner_phone,
        "budget_micro": budget,
        "queue_state": queue_health.status()["state"],
        **{f: settings.get(f) for f in POLICY_FIELDS},
        "_mode": settings.autonomy_mode or "shadow",
        "_kill_switch": bool(settings.kill_switch),
    }


@frappe.whitelist()
def setup_status() -> dict:
    company = _guard.admin()
    facts = _facts(company)
    items = build_checklist(facts)
    return {
        "items": items,
        "done": sum(1 for i in items if i["done"]),
        "total": len(items),
        "autonomy_mode": facts["_mode"],
        "kill_switch": facts["_kill_switch"],
    }
