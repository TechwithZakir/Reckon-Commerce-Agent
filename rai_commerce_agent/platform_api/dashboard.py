"""Numbers for the owner's Dashboard page. Read-only; the company always comes from the session."""

from __future__ import annotations

import frappe

from rai_commerce_agent.constants import AGENT_ACTION, CONVERSATION, MESSAGE
from rai_commerce_agent.platform_api import _guard

MAX_DAYS = 180


def _clamp(days) -> int:
    try:
        return max(1, min(int(days or 30), MAX_DAYS))
    except (TypeError, ValueError):
        return 30


def _since(days: int):
    return frappe.utils.add_days(frappe.utils.get_datetime(frappe.utils.today()), -(days - 1))


def _per_day(rows, days: int, keys: list[str]) -> list[dict]:
    """Fill every day of the period so a quiet day shows as zero, not as a gap."""
    first = frappe.utils.getdate(_since(days))
    by_day: dict[str, dict] = {}
    for i in range(days):
        day = str(frappe.utils.add_days(first, i))
        by_day[day] = {"day": day, **dict.fromkeys(keys, 0)}
    for day, key, count in rows:
        slot = by_day.get(str(day))
        if slot is not None and key in slot:
            slot[key] += count
    return list(by_day.values())


@frappe.whitelist()
def dashboard(days: int = 30) -> dict:
    company = _guard.staff()
    days = _clamp(days)
    since = _since(days)

    messages = frappe.db.sql(
        f"""select date(creation), sent_by, count(*) from `tab{MESSAGE}`
        where company=%s and creation>=%s and status not in ('draft','rejected')
        group by date(creation), sent_by""",
        (company, since),
    )
    handovers = frappe.db.sql(
        f"""select date(creation), 'handovers', count(*) from `tab{AGENT_ACTION}`
        where company=%s and creation>=%s and kind='request_handover' and status='executed'
        group by date(creation)""",
        (company, since),
    )
    drafts = {
        status: frappe.db.count(
            MESSAGE,
            {"company": company, "direction": "outbound", "status": status, "creation": (">=", since)},
        )
        for status in ("approved", "rejected", "draft")
    }
    decided = drafts["approved"] + drafts["rejected"]
    return {
        "days": days,
        "messages": _per_day(messages, days, ["customer", "ai", "human"]),
        "handovers": _per_day(handovers, days, ["handovers"]),
        "drafts": drafts,
        "approval_rate": round(drafts["approved"] / decided, 2) if decided else None,
        "conversations": {
            state: frappe.db.count(CONVERSATION, {"company": company, "state": state})
            for state in ("ai", "human", "closed")
        },
        "new_conversations": frappe.db.count(CONVERSATION, {"company": company, "creation": (">=", since)}),
    }
