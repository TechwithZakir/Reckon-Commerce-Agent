from __future__ import annotations

import json

import frappe

from rai_commerce_agent.agents.policy import DEFAULT_POLICIES
from rai_commerce_agent.constants import AGENT_POLICY, TENANT_SETTINGS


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

    for (agent, kind), default in DEFAULT_POLICIES.items():
        if not frappe.db.exists(AGENT_POLICY, {"company": company, "agent": agent, "action_kind": kind}):
            frappe.get_doc(
                {
                    "doctype": AGENT_POLICY,
                    "company": company,
                    "agent": agent,
                    "action_kind": kind,
                    "mode": default["mode"],
                    "limits": json.dumps(default["limits"]),
                }
            ).insert(ignore_permissions=True)
            created.append(f"{AGENT_POLICY}:{agent}/{kind}")

    return {"company": company, "seed_version": seed_version, "status": "complete", "created": created}
