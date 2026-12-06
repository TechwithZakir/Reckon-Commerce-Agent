"""Plan and payment state for the "Subscription and team" page. Read-only.

Billing and people are managed on the Reckon platform's account pages (/reckonerp-subscription and
/reckonerp-team), the same pages ReckonBooks uses. This page shows the plan at a glance and links there;
nothing here changes a subscription, an invoice or a user. If the platform cannot be read, the page still
shows the links.
"""

from __future__ import annotations

import frappe

from rai_commerce_agent.platform_api import _guard

SUBSCRIPTION_URL = "/reckonerp-subscription"
TEAM_URL = "/reckonerp-team"
FIELDS = ("status", "plan", "price", "currency", "end_date")


def _subscription(company: str) -> dict | None:
    try:
        from reckon_saas_platform.saas import get_company_subscription

        doc = get_company_subscription(company)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "RAI subscription info")
        return None
    if not doc:
        return None
    return {field: doc.get(field) for field in FIELDS}


def _is_company_admin(company: str) -> bool:
    if _guard._bypass():
        return True
    return bool(
        frappe.db.exists(
            "Tenant User Assignment",
            {"user": frappe.session.user, "company": company, "active": 1, "role_profile": "Company Admin"},
        )
    )


@frappe.whitelist()
def subscription_info() -> dict:
    company = _guard.staff()
    return {
        "company": company,
        "subscription": _subscription(company),
        "can_manage_team": _is_company_admin(company),
        "subscription_url": SUBSCRIPTION_URL,
        "team_url": TEAM_URL,
    }
