from __future__ import annotations

import frappe

from rai_commerce_agent.constants import TENANT_SETTINGS


def run_ai_agent_seed(company: str, seed_version: str) -> dict:
    """Seed handler called by the platform's tenant seed job (get-or-create, safe to re-run).

    Creates the company's RAI Tenant Settings in the safest mode (shadow). It never copies
    business data from another tenant.
    """
    if not frappe.db.exists("Company", company):
        frappe.throw(frappe._("Company {0} does not exist.").format(company))

    created = []
    if not frappe.db.exists(TENANT_SETTINGS, company):
        frappe.get_doc(
            {
                "doctype": TENANT_SETTINGS,
                "company": company,
                "autonomy_mode": "shadow",
                "default_language": "bn",
            }
        ).insert(ignore_permissions=True)
        created.append(TENANT_SETTINGS)

    return {"company": company, "seed_version": seed_version, "status": "complete", "created": created}
