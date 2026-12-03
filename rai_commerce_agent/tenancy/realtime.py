"""Realtime events for the owner's screens.

Frappe's socket server lets a browser join only its own user room and per-doctype or per-document
rooms (which check doctype permission, not company). A per-company room would either be unjoinable or,
if built on a doctype room, would leak across tenants. So events go to each active user of the company
in that user's own room. Payloads carry ids only; the screen fetches the data through the permission-checked methods.
"""

from __future__ import annotations

import frappe

EVENTS = ("message", "conversation_state", "action_pending", "draft_ready")


def company_users(company: str) -> list[str]:
    return frappe.get_all("Tenant User Assignment", filters={"company": company, "active": 1}, pluck="user")


def publish(company: str, event: str, payload: dict) -> None:
    if event not in EVENTS:
        raise ValueError(f"Unknown realtime event: {event}")
    for user in company_users(company):
        frappe.publish_realtime(event, {"company": company, **payload}, user=user, after_commit=True)
