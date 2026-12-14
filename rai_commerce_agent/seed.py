from __future__ import annotations

import frappe

from rai_commerce_agent.constants import SETTINGS


def run_commerce_seed(company: str, seed_version: str) -> dict:
    """Seed handler called by the platform's tenant seed job (get-or-create, safe to re-run).

    Creates the company's Commerce Settings. It never copies business data from another tenant.
    """
    if not frappe.db.exists("Company", company):
        frappe.throw(frappe._("Company {0} does not exist.").format(company))
    created = []
    if not frappe.db.exists(SETTINGS, company):
        frappe.get_doc({"doctype": SETTINGS, "company": company}).insert(ignore_permissions=True)
        created.append(SETTINGS)
    return {"company": company, "seed_version": seed_version, "status": "complete", "created": created}
