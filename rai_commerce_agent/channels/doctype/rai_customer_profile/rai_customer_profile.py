from frappe.model.document import Document

from rai_commerce_agent.tenancy.scope import protect_fields

SERVER_MANAGED = ("opted_out", "consent_at", "consent_source", "risk_score")


class RAICustomerProfile(Document):
    def validate(self):
        # Opt-out and consent are recorded by the system from what the customer did, never edited here.
        protect_fields(self, SERVER_MANAGED, new_values={"opted_out": 0})
