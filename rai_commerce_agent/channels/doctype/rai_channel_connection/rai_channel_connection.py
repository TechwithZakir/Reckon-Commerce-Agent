import frappe
from frappe import _
from frappe.model.document import Document

from rai_commerce_agent.tenancy.scope import protect_fields

SERVER_MANAGED = ("waba_id", "token", "status", "webhook_subscribed", "connected_on", "last_error")


class RAIChannelConnection(Document):
    """A tenant's connected channel asset. The token never leaves the server."""

    def validate(self):
        self.external_id = (self.external_id or "").strip()
        if not self.external_id:
            frappe.throw(_("External ID is required."))
        # Connection state and the token are written by server code only.
        protect_fields(self, SERVER_MANAGED, new_values={"status": "pending"})

    def as_dict(self, *args, **kwargs):
        """The token is a secret: no API response or print carries it, not even masked."""
        data = super().as_dict(*args, **kwargs)
        if "token" in data:
            data["token"] = None
        return data
