from __future__ import annotations

import frappe

from rai_commerce_agent.constants import OWNED_MASTERS, OWNER_FIELD, ROLES


def after_install() -> None:
    ensure_roles()
    ensure_custom_fields()


def after_migrate() -> None:
    ensure_roles()
    ensure_custom_fields()


def ensure_roles() -> None:
    """Create the module's roles if missing. Idempotent."""
    for role in ROLES:
        if not frappe.db.exists("Role", role):
            frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
                ignore_permissions=True
            )


def ensure_custom_fields() -> None:
    """Custom fields on ERPNext masters. Idempotent; never changes a field another app already made."""
    from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

    fields = {
        "Item": [
            {
                "fieldname": "rai_aliases",
                "label": "AI Aliases",
                "fieldtype": "Small Text",
                "insert_after": "item_name",
                "description": "Other names customers use, one per line (Bangla and English).",
            },
            {
                "fieldname": "rai_ai_sellable",
                "label": "AI May Sell",
                "fieldtype": "Check",
                "insert_after": "rai_aliases",
            },
        ]
    }
    # The shared owner field. Created only where no other Reckon app has made it yet.
    for doctype in OWNED_MASTERS:
        if not frappe.db.has_column(doctype, OWNER_FIELD):
            fields.setdefault(doctype, []).append(
                {
                    "fieldname": OWNER_FIELD,
                    "label": "Company",
                    "fieldtype": "Link",
                    "options": "Company",
                    "no_copy": 1,
                    "search_index": 1,
                    "insert_after": "item_name" if doctype == "Item" else "item_code",
                }
            )
    create_custom_fields(fields, ignore_validate=True)
