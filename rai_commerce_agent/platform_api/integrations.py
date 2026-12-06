"""State of the shop's connections for the Integrations page. Read-only; no secret ever leaves the server.

Connection settings that route messages (the phone-number id, the Meta app secret and verify token) are
set by the vendor. The owner sees the state and the address the vendor uses; the owner cannot repoint
the number, because that id decides which shop an incoming message belongs to.
"""

from __future__ import annotations

import frappe

from rai_commerce_agent.channels import meta_connect
from rai_commerce_agent.constants import (
    CHANNEL_CONNECTION,
    OWNER_FIELD,
    PLATFORM_SETTINGS,
    SYNC_LOG,
    TENANT_SETTINGS,
)
from rai_commerce_agent.platform_api import _guard, connections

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


def _pages(company: str, channel: str) -> dict:
    """Messenger or Instagram accounts this shop connected (names and state only; never a token)."""
    rows = frappe.get_all(
        CHANNEL_CONNECTION,
        filters={"company": company, "channel": channel, "status": ("!=", "disconnected")},
        fields=["display_name", "status"],
        order_by="creation",
    )
    return {"connected": bool(rows), "accounts": [r.display_name for r in rows]}


@frappe.whitelist()
def list_integrations() -> dict:
    company = _guard.staff()
    admin = _guard.is_admin(company)
    return {
        "whatsapp": _whatsapp(company, admin),
        "messenger": _pages(company, "messenger"),
        "instagram": _pages(company, "instagram"),
        "meta_ready": meta_connect.ready(),
        "store": _store(company),
        "shops": connections.shops_state(company),
        "ai": _ai(company),
        "is_admin": admin,
        "is_vendor": _guard._bypass(),
    }


# -- connect buttons (WhatsApp Embedded Signup, Facebook Pages) ----------------------------------------------


@frappe.whitelist()
def whatsapp_signup_setup() -> dict:
    """What the browser needs to open Meta's WhatsApp sign-in. Admins only; nothing secret."""
    _guard.admin()
    return meta_connect.signup_setup()


@frappe.whitelist(methods=["POST"])
def whatsapp_signup_finish(code: str, waba_id: str, phone_number_id: str) -> dict:
    """Connect the number Meta returned to the caller's shop, then return the updated state."""
    company = _guard.admin()
    meta_connect.finish_whatsapp(company, code, str(waba_id or ""), str(phone_number_id or ""))
    frappe.db.commit()
    return list_integrations()


@frappe.whitelist()
def facebook_connect() -> str:
    """The Facebook sign-in address for the caller's shop (Messenger and Instagram)."""
    company = _guard.admin()
    return meta_connect.start_facebook(company, frappe.session.user)


@frappe.whitelist(methods=["POST"])
def disconnect(channel: str) -> dict:
    """Stop using the caller's connections of one channel and forget their tokens."""
    if channel not in ("whatsapp", "messenger", "instagram"):
        frappe.throw(frappe._("Unknown channel."))
    company = _guard.admin()
    meta_connect.disconnect(company, channel)
    frappe.db.commit()
    return list_integrations()


def _may_connect(company: str) -> bool:
    """The signed-in person may connect accounts for this shop: a vendor user for a shop that uses the
    Commerce Agent, or that shop's own admin."""
    if _guard._bypass():
        return company in {c["name"] for c in _guard.vendor_companies()}
    return _guard.company() == company and _guard.is_admin(company)


@frappe.whitelist(methods=["GET"])
def facebook_callback(code: str | None = None, state: str | None = None, error: str | None = None, **kwargs):
    """Where Facebook sends the person back after they approve access."""
    from urllib.parse import quote

    back = "/desk/commerce-ai-integrations"

    def go(query: str):
        frappe.local.response["type"] = "redirect"
        frappe.local.response["location"] = f"{back}?{query}"

    if error or not code:
        return go(
            "connect_error=" + quote(str(kwargs.get("error_description") or error or "cancelled")[:200])
        )
    try:
        company = meta_connect.state_company(state or "", frappe.session.user)
        if not _may_connect(company):
            frappe.throw(frappe._("Only a Commerce Agent admin can do this."), frappe.PermissionError)
        saved, skipped = meta_connect.finish_facebook(company, code)
    except (frappe.ValidationError, frappe.PermissionError) as exc:
        frappe.db.rollback()
        return go("connect_error=" + quote(str(exc)[:200]))
    frappe.db.commit()
    if not saved and skipped:
        message = frappe._("Already connected to another shop: {0}").format(", ".join(skipped))
        return go("connect_error=" + quote(message[:200]))
    extra = "&skipped=" + quote(", ".join(skipped)[:200]) if skipped else ""
    return go(f"connected={len(saved)}{extra}")
