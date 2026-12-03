import json

import frappe
from frappe import _
from frappe.model.document import Document


class RAIAgentPolicy(Document):
    def validate(self):
        from rai_commerce_agent.agents.policy import validate_policy_row

        try:
            limits = json.loads(self.limits) if self.limits else {}
        except ValueError:
            frappe.throw(_("Limits must be valid JSON."))
        validate_policy_row(self.agent, self.action_kind, self.mode, limits)
