from frappe.model.document import Document


class RAIPlatformSettings(Document):
    """Vendor-only: Meta app secret, webhook verify token, Graph API version and default limits."""
