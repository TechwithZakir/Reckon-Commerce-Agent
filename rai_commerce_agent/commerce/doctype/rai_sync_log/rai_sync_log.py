from frappe.model.document import Document


class RAISyncLog(Document):
    """Written by sync and import code only; tenants read it. Purged after 30 days."""
