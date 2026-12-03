"""Shared checks for the owner's API. The company always comes from the session, never from the request."""

from __future__ import annotations

import frappe
from frappe import _

from rai_commerce_agent.constants import ADMIN_ROLE, USER_ROLE
from rai_commerce_agent.tenancy.context import get_tenant


def company() -> str:
    if frappe.session.user == "Guest":
        frappe.throw(_("Please sign in."), frappe.PermissionError)
    return get_tenant()


def _bypass() -> bool:
    from reckon_saas_platform.tenant_security import user_can_bypass_tenant

    return user_can_bypass_tenant()


def is_admin(company_name: str) -> bool:
    roles = set(frappe.get_roles())
    return _bypass() or ADMIN_ROLE in roles or f"Commerce Agent Admin - {company_name}" in roles


def is_staff(company_name: str) -> bool:
    roles = set(frappe.get_roles())
    return is_admin(company_name) or USER_ROLE in roles or f"Commerce Agent User - {company_name}" in roles


def staff() -> str:
    """The caller's company, after checking they may work the inbox."""
    name = company()
    if not is_staff(name):
        frappe.throw(_("You do not have access to the Commerce Agent."), frappe.PermissionError)
    return name


def admin() -> str:
    """The caller's company, after checking they are a Commerce Agent admin."""
    name = company()
    if not is_admin(name):
        frappe.throw(_("Only a Commerce Agent admin can do this."), frappe.PermissionError)
    return name


def load(doctype: str, name: str, company_name: str, fields: list[str]):
    """A row of the caller's own company. Another company's row looks exactly like a missing one."""
    row = frappe.db.get_value(doctype, {"name": name, "company": company_name}, fields, as_dict=True)
    if not row:
        frappe.throw(_("Not found."), frappe.DoesNotExistError)
    return row
