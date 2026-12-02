from __future__ import annotations

import frappe

from rai_commerce_agent.constants import ROLES


def after_install() -> None:
    ensure_roles()


def after_migrate() -> None:
    ensure_roles()


def ensure_roles() -> None:
    """Create the module's roles if missing. Idempotent."""
    for role in ROLES:
        if not frappe.db.exists("Role", role):
            frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
                ignore_permissions=True
            )
