"""The only outbound path for customer messages (SDD section 7).

``send(conversation, content, kind)`` checks, in this order: kill switch, customer opt-out,
24-hour window (outside it only an approved template may go), content check, rate limit. It
writes the RAI Message row first as ``queued``, sends through the channel client, then records
the provider id and status. Nothing else in the code base may call Meta's send endpoints.

The checks are a pure function (``evaluate``) so they can be tested without a site; ``send``
loads the facts from the database and passes them in.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import frappe

from rai_commerce_agent.constants import (
    CHANNEL_CONNECTION,
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    PLATFORM_SETTINGS,
    TENANT_SETTINGS,
)

MAX_TEXT_LENGTH = 4096
DEFAULT_RATE_LIMIT_PER_MINUTE = 30

KILL_SWITCH = "kill_switch"
OPTED_OUT = "opted_out"
OUTSIDE_WINDOW = "outside_window"
EMPTY_CONTENT = "empty_content"
CONTENT_TOO_LONG = "content_too_long"
RATE_LIMITED = "rate_limited"
NOT_CONFIGURED = "not_configured"


class SendRefused(frappe.ValidationError):
    """A send check failed. ``reason`` is one of the constants above; nothing was sent or stored."""

    def __init__(self, reason: str):
        super().__init__(f"Message not sent: {reason}")
        self.reason = reason


@dataclass(frozen=True)
class SendContext:
    kill_switch: bool
    opted_out: bool
    window_expires_at: datetime | None
    now: datetime
    kind: str
    template_approved: bool
    content: str
    sent_last_minute: int
    rate_limit: int


def evaluate(ctx: SendContext) -> str | None:
    """The first failing check, or ``None`` when the message may go. The order is the contract."""
    if ctx.kill_switch:
        return KILL_SWITCH
    if ctx.opted_out:
        return OPTED_OUT
    inside_window = ctx.window_expires_at is not None and ctx.now < ctx.window_expires_at
    if not inside_window and not (ctx.kind == "template" and ctx.template_approved):
        return OUTSIDE_WINDOW
    if not (ctx.content or "").strip():
        return EMPTY_CONTENT
    if ctx.kind != "template" and len(ctx.content) > MAX_TEXT_LENGTH:
        return CONTENT_TOO_LONG
    if ctx.sent_last_minute >= ctx.rate_limit:
        return RATE_LIMITED
    return None


def _template_is_approved(connection: str, template: dict | None) -> bool:
    """Only approved templates may be sent. Templates are synced from Meta in a later phase; until the
    DocType exists nothing counts as approved, so template sends are refused."""
    if not template or not frappe.db.exists("DocType", "RAI Message Template"):
        return False
    return bool(
        frappe.db.exists(
            "RAI Message Template",
            {
                "channel_connection": connection,
                "name": template.get("name"),
                "language": template.get("language"),
                "status": "APPROVED",
            },
        )
    )


def send(
    conversation: str,
    content: str,
    kind: str = "text",
    *,
    template: dict | None = None,
    sent_by: str = "ai",
    client=None,
    now: datetime | None = None,
):
    """Send one message to the customer of ``conversation``. Returns the RAI Message row.

    Raises ``SendRefused`` when a check fails (nothing is stored). A provider failure is kept on
    the row (``status=failed``) and the row is returned.
    """
    from rai_commerce_agent.tenancy.context import tenant_context
    from rai_commerce_agent.tenancy.scope import insert_as_system

    conv = frappe.db.get_value(
        CONVERSATION,
        conversation,
        ["name", "company", "profile", "channel_connection", "window_expires_at", "shadow"],
        as_dict=True,
    )
    if not conv:
        raise frappe.DoesNotExistError(f"Conversation {conversation} not found")

    with tenant_context(conv.company):
        now = now or frappe.utils.now_datetime()
        connection = frappe.db.get_value(
            CHANNEL_CONNECTION, conv.channel_connection, ["name", "external_id", "status"], as_dict=True
        )
        profile = frappe.db.get_value(CUSTOMER_PROFILE, conv.profile, ["phone", "opted_out"], as_dict=True)
        settings_kill = bool(frappe.db.get_value(TENANT_SETTINGS, conv.company, "kill_switch"))
        rate_limit = (
            frappe.db.get_single_value(PLATFORM_SETTINGS, "send_rate_limit_per_minute")
            or DEFAULT_RATE_LIMIT_PER_MINUTE
        )
        sent_last_minute = frappe.db.count(
            MESSAGE,
            {"company": conv.company, "direction": "outbound", "creation": (">", now - timedelta(minutes=1))},
        )

        reason = evaluate(
            SendContext(
                kill_switch=settings_kill,
                opted_out=bool(profile and profile.opted_out),
                window_expires_at=conv.window_expires_at,
                now=now,
                kind=kind,
                template_approved=_template_is_approved(conv.channel_connection, template),
                content=content,
                sent_last_minute=sent_last_minute,
                rate_limit=rate_limit,
            )
        )
        if reason:
            raise SendRefused(reason)
        if not connection or connection.status != "connected" or not profile or not profile.phone:
            raise SendRefused(NOT_CONFIGURED)

        message = insert_as_system(
            frappe.get_doc(
                {
                    "doctype": MESSAGE,
                    "company": conv.company,
                    "conversation": conv.name,
                    "direction": "outbound",
                    "type": "template" if kind == "template" else "text",
                    "text": content,
                    "sent_by": sent_by,
                    "status": "queued",
                    "created_at": now,
                }
            )
        )
        if client is None:
            from rai_commerce_agent.channels.graph_client import GraphClient

            client = GraphClient()
        try:
            provider_id = client.send(
                phone_number_id=connection.external_id,
                connection=conv.channel_connection,
                to=profile.phone,
                kind=kind,
                content=content,
                template=template,
            )
        except Exception as exc:  # the provider failed: keep the row, record why
            frappe.db.set_value(MESSAGE, message.name, {"status": "failed", "error": str(exc)[:500]})
            message.reload()
            return message
        frappe.db.set_value(MESSAGE, message.name, {"external_id": provider_id, "status": "sent"})
        message.reload()
        return message
