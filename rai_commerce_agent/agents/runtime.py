"""Agent runtime. Phase 0.3 only has the job entry point; the turn pipeline arrives in Phase 1."""

from __future__ import annotations

import frappe

from rai_commerce_agent.tenancy.context import tenant_job


@tenant_job
def process_inbound(conversation: str) -> None:
    """Handle new customer messages in one conversation (one job per conversation).

    Skeleton: it records that the job ran and does nothing else. No model is called here.
    """
    frappe.logger("rai_commerce_agent").info("process_inbound: conversation %s received", conversation)
