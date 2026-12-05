"""Inbound Meta webhook (SDD section 7).

GET answers Meta's verification. POST checks ``X-Hub-Signature-256`` over the raw body before
anything is parsed, resolves the tenant from the connected asset id, stores each message once
(``RAI Message.external_id`` is unique) and queues one agent job per conversation.

The parsing and signature code is pure so it can be tested without a site. The payload shape
follows Meta's WhatsApp Cloud API webhook format; see docs/open-questions.md for what is still
to be confirmed against real recordings.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import timedelta

import frappe

from rai_commerce_agent.constants import (
    CHANNEL_CONNECTION,
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    PLATFORM_SETTINGS,
)

WHATSAPP_OBJECT = "whatsapp_business_account"
WINDOW = timedelta(hours=24)
SIGNATURE_PREFIX = "sha256="
STATUS_ALIASES = {"played": "read"}
STATUS_ORDER = {"queued": 0, "sent": 1, "delivered": 2, "read": 3}
MESSAGE_TYPES = {
    "text", "image", "audio", "video", "document", "location", "template", "interactive", "button"
}  # fmt: skip


@dataclass(frozen=True)
class InboundMessage:
    asset_id: str
    external_id: str
    sender: str
    sender_name: str | None
    type: str
    text: str | None


@dataclass(frozen=True)
class StatusUpdate:
    asset_id: str
    external_id: str
    status: str
    error: str | None


def signature_is_valid(raw_body: bytes, header: str | None, secret: str | None) -> bool:
    """Constant-time check of ``sha256=<hex hmac of the raw body>``. No secret means invalid."""
    if not secret or not header or not header.startswith(SIGNATURE_PREFIX):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len(SIGNATURE_PREFIX) :])


def _message_text(msg: dict, mtype: str) -> str | None:
    """The words the customer sent: a typed text, or the title of a tapped reply button or list row."""
    if mtype == "text":
        return (msg.get("text") or {}).get("body")
    if mtype == "button":
        return (msg.get("button") or {}).get("text")
    if mtype == "interactive":
        inter = msg.get("interactive") or {}
        picked = inter.get(inter.get("type") or "") or {}
        return picked.get("title")
    return None


def _status_error(errors: list) -> str | None:
    if not errors:
        return None
    first = errors[0]
    detail = first.get("title") or first.get("message") or ""
    code = first.get("code")
    return (f"{code}: {detail}" if code is not None else detail)[:300] or None


def parse_whatsapp(payload: dict) -> list[InboundMessage | StatusUpdate]:
    """Messages and delivery receipts in a WhatsApp webhook payload. Unknown shapes are skipped."""
    events: list[InboundMessage | StatusUpdate] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            asset_id = str((value.get("metadata") or {}).get("phone_number_id") or "")
            if not asset_id:
                continue
            names = {
                c.get("wa_id"): (c.get("profile") or {}).get("name") for c in value.get("contacts") or []
            }
            for msg in value.get("messages") or []:
                if not msg.get("id") or not msg.get("from"):
                    continue
                mtype = msg.get("type") or "other"
                events.append(
                    InboundMessage(
                        asset_id=asset_id,
                        external_id=str(msg["id"]),
                        sender=str(msg["from"]),
                        sender_name=names.get(msg["from"]),
                        type=mtype,
                        text=_message_text(msg, mtype),
                    )
                )
            for st in value.get("statuses") or []:
                if not st.get("id") or not st.get("status"):
                    continue
                status = str(st["status"])
                events.append(
                    StatusUpdate(
                        asset_id=asset_id,
                        external_id=str(st["id"]),
                        status=STATUS_ALIASES.get(status, status),  # a played voice note was read
                        error=_status_error(st.get("errors") or []),
                    )
                )
    return events


def _response(body: str, status: int):
    from werkzeug.wrappers import Response

    return Response(body, status=status, mimetype="text/plain")


def _secret(fieldname: str) -> str | None:
    return frappe.get_single(PLATFORM_SETTINGS).get_password(fieldname, raise_exception=False)


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def receive():
    """The one public webhook URL for Meta: /api/method/rai_commerce_agent.channels.meta_webhook.receive"""
    if frappe.request.method == "GET":
        return _verify_subscription(frappe.form_dict)
    return handle_post(frappe.request.get_data(), frappe.get_request_header("X-Hub-Signature-256"))


def _verify_subscription(args):
    expected = _secret("meta_verify_token")
    given = args.get("hub.verify_token") or ""
    if (
        args.get("hub.mode") == "subscribe"
        and expected
        and hmac.compare_digest(expected.encode(), given.encode())
    ):
        return _response(str(args.get("hub.challenge") or ""), 200)
    return _response("forbidden", 403)


def handle_post(raw_body: bytes, signature: str | None):
    """Signature first, then parse. Returns a werkzeug response."""
    if not signature_is_valid(raw_body, signature, _secret("meta_app_secret")):
        frappe.logger("rai_commerce_agent").warning("webhook refused: missing or invalid signature")
        return _response("invalid signature", 403)
    try:
        payload = json.loads(raw_body)
    except ValueError:
        return _response("bad payload", 400)
    if not isinstance(payload, dict) or payload.get("object") != WHATSAPP_OBJECT:
        # Messenger and Instagram arrive in a later phase; acknowledge so Meta does not retry.
        return _response("ignored", 200)

    failed = False
    for event in parse_whatsapp(payload):
        try:
            _store_event(event)
        except Exception:
            failed = True
            frappe.log_error(title="RAI webhook event failed")
    if failed:
        frappe.db.rollback()
        # A non-2xx makes Meta retry; storing is idempotent, so a retry is safe.
        return _response("error", 500)
    return _response("ok", 200)


def _store_event(event: InboundMessage | StatusUpdate) -> None:
    connection = frappe.db.get_value(
        CHANNEL_CONNECTION,
        {"channel": "whatsapp", "external_id": event.asset_id},
        ["name", "company", "status"],
        as_dict=True,
    )
    if not connection or connection.status == "disconnected":
        # Unknown asset: drop with a log line and acknowledge, so Meta does not retry forever.
        frappe.logger("rai_commerce_agent").info("webhook for unknown asset %s dropped", event.asset_id)
        return

    from rai_commerce_agent.tenancy.context import tenant_context

    with tenant_context(connection.company):
        if isinstance(event, StatusUpdate):
            _apply_status(connection.company, event)
        else:
            _store_message(connection, event)


def _apply_status(company: str, event: StatusUpdate) -> None:
    row = frappe.db.get_value(
        MESSAGE, {"external_id": event.external_id, "company": company}, ["name", "status"], as_dict=True
    )
    if not row:
        return
    # Receipts can arrive out of order: never move delivered or read back to sent, or failed to anything.
    if event.status != "failed" and STATUS_ORDER.get(event.status, -1) <= STATUS_ORDER.get(row.status, -1):
        return
    frappe.db.set_value(
        MESSAGE, row.name, {"status": event.status, "error": event.error}, update_modified=False
    )


def _store_message(connection, event: InboundMessage) -> None:
    from rai_commerce_agent.agents.runtime import process_inbound
    from rai_commerce_agent.tenancy.context import enqueue_for_tenant, queue_name
    from rai_commerce_agent.tenancy.scope import insert_as_system

    company = connection.company
    if frappe.db.exists(MESSAGE, {"external_id": event.external_id}):
        return  # already handled

    profile = _get_or_create_profile(company, event)
    now = frappe.utils.now_datetime()
    conversation = _get_or_create_conversation(company, connection.name, profile)
    frappe.db.set_value(
        CONVERSATION,
        conversation,
        {"last_inbound_at": now, "window_expires_at": now + WINDOW},
        update_modified=False,
    )

    message = frappe.get_doc(
        {
            "doctype": MESSAGE,
            "company": company,
            "conversation": conversation,
            "direction": "inbound",
            "type": event.type if event.type in MESSAGE_TYPES else "other",
            "text": event.text,
            "external_id": event.external_id,
            "sent_by": "customer",
            "status": "received",
            "created_at": now,
        }
    )
    frappe.db.savepoint("rai_message_insert")
    try:
        insert_as_system(message)
    except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
        frappe.db.rollback(save_point="rai_message_insert")
        return  # a parallel delivery won the race: stored once
    from rai_commerce_agent.tenancy.realtime import publish

    publish(company, "message", {"conversation": conversation, "message": message.name})
    enqueue_for_tenant(
        f"{process_inbound.__module__}.process_inbound",
        company,
        queue=queue_name(),
        conversation=conversation,
        enqueue_after_commit=True,
    )


def _get_or_create_profile(company: str, event: InboundMessage) -> str:
    from rai_commerce_agent.tenancy.scope import insert_as_system

    name = frappe.db.get_value(CUSTOMER_PROFILE, {"company": company, "phone": event.sender})
    if name:
        return name
    doc = frappe.get_doc(
        {
            "doctype": CUSTOMER_PROFILE,
            "company": company,
            "phone": event.sender,
            "customer_name": event.sender_name or event.sender,
        }
    )
    return insert_as_system(doc).name


def _get_or_create_conversation(company: str, connection_name: str, profile: str) -> str:
    from rai_commerce_agent.tenancy.scope import insert_as_system

    name = frappe.db.get_value(
        CONVERSATION,
        {
            "company": company,
            "profile": profile,
            "channel_connection": connection_name,
            "state": ("!=", "closed"),
        },
    )
    if name:
        return name
    doc = frappe.get_doc(
        {
            "doctype": CONVERSATION,
            "company": company,
            "profile": profile,
            "channel_connection": connection_name,
        }
    )
    return insert_as_system(doc).name
