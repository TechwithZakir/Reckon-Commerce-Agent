"""The owner's screen at /ai. The page is the built Vue app; this gives it the session's boot data."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.translate import get_messages_for_boot

from rai_commerce_agent.platform_api import _guard

no_cache = 1


def get_context(context=None):
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/ai"
        raise frappe.Redirect(302)  # not 301: a browser would keep a permanent redirect after sign-in
    context = context or frappe._dict()
    context.boot = get_boot()
    return context


def get_boot() -> dict:
    company = _guard.company()
    if not _guard.is_staff(company):
        frappe.throw(_("You do not have access to the Commerce Agent."), frappe.PermissionError)
    return {
        "site_name": frappe.local.site,
        "socketio_port": frappe.conf.socketio_port,
        "csrf_token": frappe.sessions.get_csrf_token(),
        "translated_messages": get_messages_for_boot(),
        "user": frappe.session.user,
        "user_fullname": frappe.utils.get_fullname(frappe.session.user),
        "company": company,
        "companies": _guard.vendor_companies() if _guard._bypass() else [],
        "company_name": frappe.db.get_value("Company", company, "company_name") or company,
        "is_admin": _guard.is_admin(company),
        "lang": frappe.local.lang,
    }
