"""Company stamping and server-managed fields for RAI DocTypes."""

from __future__ import annotations

import frappe
from frappe import _


def validate_company_document(doc, method=None) -> None:
    """``validate`` doc_event for every RAI DocType.

    The company must be set; for tenant users it is stamped from their own tenant (never from
    client input) and cannot be changed after insert. A different company than the user's own
    is refused. These rules come from the platform's tenant_security helpers.
    """
    from reckon_saas_platform.tenant_security import validate_tenant_owned_doc

    validate_tenant_owned_doc(doc)
    if not doc.get("company"):
        frappe.throw(_("Company is required."), frappe.PermissionError)


def is_system_actor() -> bool:
    from reckon_saas_platform.tenant_security import user_can_bypass_tenant

    return frappe.session.user in ("Administrator", "Guest") or user_can_bypass_tenant()


def protect_fields(doc, fields, new_values: dict | None = None) -> None:
    """Server-managed fields: tenant users cannot set them through forms or the API.

    Services change them as the system (``ignore_permissions``). A tenant save keeps the stored
    values (or ``new_values`` on insert).
    """
    if is_system_actor() or doc.flags.ignore_permissions:
        return
    if doc.is_new():
        for field in fields:
            doc.set(field, (new_values or {}).get(field))
        return
    for field in fields:
        doc.set(field, doc.get_db_value(field))
