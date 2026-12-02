from frappe.model.document import Document


class RAIMessage(Document):
    """Written by the webhook and the sender only; tenants read it."""
