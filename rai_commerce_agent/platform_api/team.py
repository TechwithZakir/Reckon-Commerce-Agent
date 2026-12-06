"""Who can work the inbox. Read-only: adding and removing people is done in the platform's Team page."""

from __future__ import annotations

import frappe

from rai_commerce_agent.constants import ADMIN_ROLE, USER_ROLE
from rai_commerce_agent.platform_api import _guard


def members(company: str) -> list[dict]:
    """Active, enabled people of this company who hold a Commerce Agent role, with how many open conversations
    each one has. Always filtered by company."""
    assignments = frappe.get_all(
        "Tenant User Assignment", filters={"company": company, "active": 1}, pluck="user"
    )
    load = {
        row.assigned_to: row.n
        for row in frappe.db.sql(
            "select assigned_to, count(*) n from `tabRAI Conversation` "
            "where company=%s and state='human' and assigned_to is not null group by assigned_to",
            company,
            as_dict=True,
        )
    }
    people = []
    for user in dict.fromkeys(assignments):
        enabled, full_name = frappe.db.get_value("User", user, ["enabled", "full_name"]) or (0, None)
        if not enabled:
            continue
        roles = set(frappe.get_roles(user))
        admin = ADMIN_ROLE in roles or f"{ADMIN_ROLE} - {company}" in roles
        staff = admin or USER_ROLE in roles or f"{USER_ROLE} - {company}" in roles
        if staff:
            people.append(
                {
                    "user": user,
                    "full_name": full_name or user,
                    "role": "admin" if admin else "user",
                    "assigned": int(load.get(user, 0)),
                }
            )
    return sorted(people, key=lambda p: (p["role"] != "admin", p["full_name"].lower()))


def is_member(company: str, user: str) -> bool:
    return any(p["user"] == user for p in members(company))


@frappe.whitelist()
def list_team() -> list[dict]:
    return members(_guard.staff())


__all__ = ["is_member", "list_team", "members"]
