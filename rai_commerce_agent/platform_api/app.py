"""Whitelisted methods for the owner's screens. Permission checks happen here, then services do the work."""

from __future__ import annotations

from dataclasses import asdict

import frappe
from frappe import _

from rai_commerce_agent.commerce.importer import import_products, require_text
from rai_commerce_agent.constants import ADMIN_ROLE
from rai_commerce_agent.tenancy.context import get_tenant

MAX_CSV_BYTES = 2 * 1024 * 1024


@frappe.whitelist()
def import_products_csv(csv_text: str) -> dict:
    """Import products from CSV text for the signed-in user's own company. Returns the validation report."""
    company = get_tenant()  # from the session, never from the request
    if not _can_manage(company):
        frappe.throw(_("Only a Commerce Agent admin can import products."), frappe.PermissionError)
    require_text(csv_text)
    if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        frappe.throw(_("The CSV file is too large (limit 2 MB)."))
    return asdict(import_products(company, csv_text))


def _can_manage(company: str) -> bool:
    from reckon_saas_platform.tenant_security import user_can_bypass_tenant

    if user_can_bypass_tenant():
        return True
    roles = set(frappe.get_roles())
    return ADMIN_ROLE in roles or f"Commerce Agent Admin - {company}" in roles
