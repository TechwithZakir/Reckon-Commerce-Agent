"""The shop owner's own settings. Admins only. Only the fields below can be changed from here: the model
provider, budget, autonomy mode and WhatsApp connection belong to the vendor."""

from __future__ import annotations

import json
import re

import frappe
from frappe import _

from rai_commerce_agent.constants import CHANNEL_CONNECTION, OWNER_FIELD, TENANT_SETTINGS
from rai_commerce_agent.platform_api import _guard

POLICY_MAX = 2000
EDITABLE = (
    "return_policy",
    "delivery_policy",
    "payment_policy",
    "owner_phone",
    "default_language",
    "persona_name",
    "selling_price_list",
    "kill_switch",
)
READ_ONLY = ("plan", "autonomy_mode", "daily_ai_budget_micro")
PHONE = re.compile(r"^\+?[0-9][0-9 \-]{5,18}$")


def _clean(values: dict, company: str) -> dict:
    unknown = sorted(set(values) - set(EDITABLE))
    if unknown:
        frappe.throw(_("These settings cannot be changed here: {0}").format(", ".join(unknown)))
    out = {}
    for key, raw in values.items():
        if key in ("return_policy", "delivery_policy", "payment_policy"):
            text = (raw or "").strip()
            if len(text) > POLICY_MAX:
                frappe.throw(_("A policy can have at most {0} characters.").format(POLICY_MAX))
            out[key] = text
        elif key == "owner_phone":
            phone = (raw or "").strip()
            if phone and not PHONE.match(phone):
                frappe.throw(_("Enter a valid phone number."))
            out[key] = phone
        elif key == "default_language":
            if raw not in ("bn", "en"):
                frappe.throw(_("Language must be Bangla or English."))
            out[key] = raw
        elif key == "persona_name":
            name = (raw or "").strip()
            if len(name) > 40:
                frappe.throw(_("The assistant name can have at most 40 characters."))
            out[key] = name
        elif key == "selling_price_list":
            name = (raw or "").strip()
            if name and name not in {p["name"] for p in price_lists(company)}:
                frappe.throw(_("Choose one of your own selling price lists."))
            out[key] = name or None
        elif key == "kill_switch":
            out[key] = 1 if int(raw or 0) else 0
    return out


def price_lists(company: str) -> list[dict]:
    return frappe.get_all(
        "Price List",
        filters={OWNER_FIELD: company, "selling": 1, "enabled": 1},
        fields=["name", "currency"],
        order_by="name asc",
    )


@frappe.whitelist()
def get_settings() -> dict:
    company = _guard.admin()
    row = (
        frappe.db.get_value(TENANT_SETTINGS, company, [*EDITABLE, *READ_ONLY], as_dict=True) or frappe._dict()
    )
    connection = frappe.db.get_value(
        CHANNEL_CONNECTION,
        {"company": company, "channel": "whatsapp"},
        ["display_name", "status", "webhook_subscribed"],
        as_dict=True,
    )
    return {
        "values": {k: row.get(k) for k in EDITABLE},
        "read_only": {k: row.get(k) for k in READ_ONLY},
        "whatsapp": connection,
        "price_lists": price_lists(company),
    }


@frappe.whitelist()
def save_settings(values: str | dict) -> dict:
    company = _guard.admin()
    if isinstance(values, str):
        try:
            values = json.loads(values)
        except ValueError:
            frappe.throw(_("The settings could not be read."))
    if not isinstance(values, dict) or not values:
        frappe.throw(_("Nothing to save."))
    clean = _clean(values, company)
    frappe.db.set_value(TENANT_SETTINGS, company, clean)
    if "kill_switch" in clean:
        frappe.logger("rai_commerce_agent").info(
            "kill switch %s for %s by %s",
            "ON" if clean["kill_switch"] else "off",
            company,
            frappe.session.user,
        )
    return get_settings()
