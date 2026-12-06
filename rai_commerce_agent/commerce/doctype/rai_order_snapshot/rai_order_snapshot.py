from frappe.model.document import Document


class RAIOrderSnapshot(Document):
    """A read-only copy of one store order. Written by the sync job only; the shop's store stays the system of record."""
