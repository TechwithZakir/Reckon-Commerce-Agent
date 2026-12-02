import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from rai_commerce_agent.tenancy.scope import protect_fields


class RAITenantSettings(Document):
    """One per company. ``kill_switch`` stops every outbound action."""

    def validate(self):
        # The plan comes from the platform subscription; tenants cannot set it.
        protect_fields(self, ["plan"])
        if self.price_floor_pct is not None and not 0 <= flt(self.price_floor_pct) <= 100:
            frappe.throw(_("Price floor must be between 0 and 100 percent."))
