"""Client for Meta's Graph API send endpoint. Only ``channels/sender.py`` uses it.

Not exercised against Meta yet: the request shape below follows Meta's WhatsApp Cloud API
documentation as understood when this was written and must be checked against the current
documentation before a tenant is connected (docs/open-questions.md). It refuses to run until the
Graph API version is set in RAI Platform Settings, so nothing is sent by accident.
"""

from __future__ import annotations

import frappe

from rai_commerce_agent.constants import CHANNEL_CONNECTION, PLATFORM_SETTINGS

TIMEOUT_SECONDS = 10


class GraphError(Exception):
    pass


class GraphNotConfigured(GraphError):
    pass


class GraphClient:
    def send(
        self,
        *,
        phone_number_id: str,
        connection: str,
        to: str,
        kind: str,
        content: str,
        template: dict | None = None,
    ) -> str:
        import requests

        version = (frappe.db.get_single_value(PLATFORM_SETTINGS, "graph_api_version") or "").strip()
        if not version:
            raise GraphNotConfigured("Graph API version is not set in RAI Platform Settings.")
        token = frappe.get_doc(CHANNEL_CONNECTION, connection).get_password("token", raise_exception=False)
        if not token:
            raise GraphNotConfigured("This channel connection has no token.")

        body: dict = {"messaging_product": "whatsapp", "to": to}
        if kind == "template":
            body["type"] = "template"
            body["template"] = {"name": template["name"], "language": {"code": template["language"]}}
        else:
            body["type"] = "text"
            body["text"] = {"body": content}

        response = requests.post(
            f"https://graph.facebook.com/{version}/{phone_number_id}/messages",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code >= 400:
            raise GraphError(f"Graph API returned {response.status_code}")
        messages = (response.json() or {}).get("messages") or []
        if not messages or not messages[0].get("id"):
            raise GraphError("Graph API reply had no message id")
        return messages[0]["id"]
