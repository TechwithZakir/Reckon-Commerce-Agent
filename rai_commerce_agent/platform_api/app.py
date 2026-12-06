"""Whitelisted methods for the owner's screens. Permission checks happen here, then services do the work."""

from __future__ import annotations

from dataclasses import asdict

import frappe
from frappe import _

from rai_commerce_agent.commerce.importer import import_products, require_text
from rai_commerce_agent.constants import ADMIN_ROLE, USER_ROLE
from rai_commerce_agent.platform_api import _guard

MAX_CSV_BYTES = 2 * 1024 * 1024


@frappe.whitelist()
def import_products_csv(csv_text: str, dry_run: int = 0) -> dict:
    """Import products from CSV text for the signed-in user's own company. Returns the validation report.

    With ``dry_run`` nothing is saved: the report says what an import would do."""
    company = _guard.company()  # from the session (vendor users choose from real tenants), never free text
    if not _can_manage(company):
        frappe.throw(_("Only a Commerce Agent admin can import products."), frappe.PermissionError)
    require_text(csv_text)
    if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        frappe.throw(_("The CSV file is too large (limit 2 MB)."))
    return asdict(import_products(company, csv_text, dry_run=bool(int(dry_run or 0))))


def _can_manage(company: str) -> bool:
    from reckon_saas_platform.tenant_security import user_can_bypass_tenant

    if user_can_bypass_tenant():
        return True
    roles = set(frappe.get_roles())
    return ADMIN_ROLE in roles or f"Commerce Agent Admin - {company}" in roles


def check_app_permission() -> bool:
    """Show the desk tile to Commerce Agent users (base or per-company role) and to vendor users."""
    user = frappe.session.user
    if user == "Guest":
        return False
    if user == "Administrator":
        return True
    roles = set(frappe.get_roles(user))
    if roles & {"Reckon Vendor Superuser", "System Manager", ADMIN_ROLE, USER_ROLE}:
        return True
    return any(r.startswith(("Commerce Agent Admin - ", "Commerce Agent User - ")) for r in roles)


@frappe.whitelist()
def vendor_companies() -> list[dict]:
    """Companies a vendor user may switch between; empty for a shop user, who is fixed to their own."""
    if frappe.session.user == "Guest" or not _guard._bypass():
        return []
    return _guard.vendor_companies()
