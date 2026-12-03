"""Per-conversation lock so two messages never run two agent turns at once.

One atomic conditional UPDATE: it takes the lock only if nobody holds it or the hold has expired.
A hold lasts 150 seconds, so a crashed worker cannot block a customer for long (SDD section 6).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import frappe

from rai_commerce_agent.constants import CONVERSATION

LOCK_SECONDS = 150


def acquire(conversation: str, now: datetime | None = None) -> bool:
    now = now or frappe.utils.now_datetime()
    frappe.db.sql(
        f"update `tab{CONVERSATION}` set locked_until = %s "
        "where name = %s and (locked_until is null or locked_until < %s)",
        (now + timedelta(seconds=LOCK_SECONDS), conversation, now),
    )
    return bool(frappe.db.sql("select row_count()")[0][0])


def release(conversation: str) -> None:
    frappe.db.set_value(CONVERSATION, conversation, "locked_until", None, update_modified=False)
