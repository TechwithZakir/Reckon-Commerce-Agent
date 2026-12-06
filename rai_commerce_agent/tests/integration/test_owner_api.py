"""Owner API: permissions per method, two-tenant isolation, draft and approval flows.

Run on the test site:
    bench --site distribution-test.localhost run-tests --module rai_commerce_agent.tests.integration.test_owner_api
"""

import json
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.agents import review_report
from rai_commerce_agent.constants import (
    AGENT_ACTION,
    CHANNEL_CONNECTION,
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    TENANT_SETTINGS,
    USER_ROLE,
)
from rai_commerce_agent.platform_api import approvals, inbox, setup
from rai_commerce_agent.tests.fakes import FakeGraphClient
from rai_commerce_agent.tests.integration.test_tenant_isolation import TENANTS, _make_tenant

STAFF = {"company": TENANTS["A"]["company"], "user": "rai-leak-a-staff@example.com"}
DOCTYPES = (AGENT_ACTION, MESSAGE, CONVERSATION, CUSTOMER_PROFILE)


def _staff_user():
    """A user of company A with only the User role."""
    if not frappe.db.exists("User", STAFF["user"]):
        frappe.get_doc(
            {
                "doctype": "User",
                "email": STAFF["user"],
                "first_name": "Staff",
                "send_welcome_email": 0,
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("Tenant User Assignment", {"user": STAFF["user"]}):
        frappe.get_doc(
            {
                "doctype": "Tenant User Assignment",
                "user": STAFF["user"],
                "company": STAFF["company"],
                "role_profile": "Company Admin",
                "active": 1,
                "is_default": 1,
            }
        ).insert(ignore_permissions=True)
    user = frappe.get_doc("User", STAFF["user"])
    for role in [r for r in frappe.get_roles(STAFF["user"]) if r.startswith("Commerce Agent Admin")]:
        user.remove_roles(role)
    user.add_roles(USER_ROLE)


class TestOwnerApi(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            _make_tenant(spec)
        _staff_user()
        cls.a, cls.b = TENANTS["A"], TENANTS["B"]
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        companies = [s["company"] for s in TENANTS.values()]
        for doctype in (*DOCTYPES, CHANNEL_CONNECTION, "RAI Agent Policy", TENANT_SETTINGS):
            for name in frappe.get_all(doctype, filters={"company": ("in", companies)}, pluck="name"):
                frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
        for user in (*[s["user"] for s in TENANTS.values()], STAFF["user"]):
            for name in frappe.get_all("Tenant User Assignment", filters={"user": user}, pluck="name"):
                frappe.delete_doc("Tenant User Assignment", name, force=True, ignore_permissions=True)
            if frappe.db.exists("User", user):
                frappe.delete_doc("User", user, force=True, ignore_permissions=True)
        for company in companies:
            if frappe.db.exists("Company", company):
                frappe.delete_doc("Company", company, force=True, ignore_permissions=True)
        frappe.db.commit()
        super().tearDownClass()

    def setUp(self):
        frappe.set_user("Administrator")
        for doctype in DOCTYPES:
            for name in frappe.get_all(
                doctype, filters={"company": ("in", [s["company"] for s in TENANTS.values()])}, pluck="name"
            ):
                frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
        self.conv_a, self.conn_a = self._conversation(self.a, "A")
        self.conv_b, _ = self._conversation(self.b, "B")

    def _conversation(self, spec, tag):
        company = spec["company"]
        profile = frappe.get_doc(
            {"doctype": CUSTOMER_PROFILE, "company": company, "phone": f"1555000{tag}", "customer_name": tag}
        ).insert(ignore_permissions=True)
        connection = frappe.db.get_value(CHANNEL_CONNECTION, {"company": company})
        frappe.db.set_value(CHANNEL_CONNECTION, connection, {"status": "connected"})
        conv = frappe.get_doc(
            {
                "doctype": CONVERSATION,
                "company": company,
                "profile": profile.name,
                "channel_connection": connection,
                "window_expires_at": frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=20),
            }
        ).insert(ignore_permissions=True)
        return conv.name, connection

    def _message(self, conversation, company, status="draft", direction="outbound", text="hello"):
        return (
            frappe.get_doc(
                {
                    "doctype": MESSAGE,
                    "company": company,
                    "conversation": conversation,
                    "direction": direction,
                    "type": "text",
                    "text": text,
                    "sent_by": "ai",
                    "status": status,
                }
            )
            .insert(ignore_permissions=True)
            .name
        )

    def _action(self, company, risk="low", expires_in_hours=5, kind="request_handover", conv=None):
        return (
            frappe.get_doc(
                {
                    "doctype": AGENT_ACTION,
                    "company": company,
                    "agent": "sales",
                    "kind": kind,
                    "summary": "x",
                    "payload": json.dumps({"reason": "complaint"}),
                    "conversation": conv,
                    "risk": risk,
                    "decision": "needs_approval",
                    "status": "pending",
                    "expires_at": frappe.utils.add_to_date(
                        frappe.utils.now_datetime(), hours=expires_in_hours
                    ),
                    "fingerprint": frappe.generate_hash(length=20),
                }
            )
            .insert(ignore_permissions=True)
            .name
        )

    # -- permissions --------------------------------------------------------

    def test_guest_is_refused_everywhere(self):
        frappe.set_user("Guest")
        for call in (
            lambda: inbox.list_conversations(),
            lambda: inbox.get_conversation(self.conv_a),
            lambda: inbox.take_over(self.conv_a),
            lambda: inbox.send_reply(self.conv_a, "hi"),
            lambda: approvals.command_center(),
            lambda: approvals.list_pending_actions(),
            lambda: approvals.approve_action("x"),
        ):
            with self.assertRaises(frappe.PermissionError):
                call()

    def test_staff_role_cannot_approve_reject_edit_or_return_to_ai(self):
        draft = self._message(self.conv_a, self.a["company"])
        action = self._action(self.a["company"])
        frappe.set_user(STAFF["user"])
        for call in (
            lambda: inbox.approve_draft(draft),
            lambda: inbox.reject_draft(draft),
            lambda: inbox.return_to_ai(self.conv_a),
            lambda: approvals.approve_action(action),
            lambda: approvals.reject_action(action),
            lambda: approvals.edit_action(action, "{}"),
            lambda: approvals.bulk_approve_low_risk(),
        ):
            with self.assertRaises(frappe.PermissionError):
                call()
        self.assertEqual(frappe.db.get_value(MESSAGE, draft, "status"), "draft")
        self.assertEqual(frappe.db.get_value(AGENT_ACTION, action, "status"), "pending")

    def test_staff_role_can_read_and_take_over(self):
        frappe.set_user(STAFF["user"])
        self.assertEqual([r.name for r in inbox.list_conversations()], [self.conv_a])
        self.assertEqual(inbox.take_over(self.conv_a)["state"], "human")
        self.assertIn("pending_actions", approvals.command_center())

    def test_setup_status_is_admin_only(self):
        for user in ("Guest", STAFF["user"]):
            frappe.set_user(user)
            with self.assertRaises(frappe.PermissionError):
                setup.setup_status()

    def test_setup_status_reads_only_own_company(self):
        frappe.db.set_value(
            TENANT_SETTINGS, self.b["company"], {"owner_phone": "+8801700000001", "return_policy": "7 days"}
        )
        frappe.db.set_value(TENANT_SETTINGS, self.a["company"], {"owner_phone": "", "return_policy": ""})
        frappe.set_user(self.a["user"])
        result = setup.setup_status()
        flags = {i["key"]: i["done"] for i in result["items"]}
        self.assertFalse(flags["owner_phone"])
        self.assertFalse(flags["policies"])
        self.assertIn("whatsapp_connected", flags)
        self.assertEqual(result["total"], len(result["items"]))
        self.assertEqual(result["autonomy_mode"], "shadow")
        frappe.set_user("Administrator")
        frappe.db.set_value(TENANT_SETTINGS, self.a["company"], {"owner_phone": "+8801700000002"})
        frappe.set_user(self.a["user"])
        self.assertTrue({i["key"]: i["done"] for i in setup.setup_status()["items"]}["owner_phone"])

    def test_review_report_counts_only_the_named_company_and_is_vendor_only(self):
        self._message(self.conv_a, self.a["company"], status="approved", text="Tk 1200")
        self._message(self.conv_a, self.a["company"], status="rejected", text="no figure")
        self._message(self.conv_b, self.b["company"], status="approved", text="Tk 999")
        self._message(self.conv_b, self.b["company"], status="approved", text="Tk 998")
        today = frappe.utils.today()
        report = review_report.collect(self.a["company"], today, today)
        self.assertEqual(report["summary"]["drafts_shown"], 2)
        self.assertEqual(report["summary"]["approval_rate_without_edit"], 0.5)
        self.assertEqual([r["draft_text"] for r in report["spot_check"]], ["Tk 1200"])
        other = review_report.collect(self.b["company"], today, today)
        self.assertEqual(other["summary"]["drafts_shown"], 2)
        for user in ("Guest", STAFF["user"], self.a["user"]):
            frappe.set_user(user)
            with self.assertRaises(frappe.PermissionError):
                review_report.review_report(self.a["company"], today, today)
        frappe.set_user("Administrator")
        self.assertEqual(
            review_report.review_report(self.a["company"], today, today)["company"], self.a["company"]
        )

    # -- isolation ----------------------------------------------------------

    def test_user_of_a_cannot_see_or_touch_b(self):
        draft_b = self._message(self.conv_b, self.b["company"])
        action_b = self._action(self.b["company"])
        frappe.set_user(self.a["user"])
        self.assertEqual({r.name for r in inbox.list_conversations()}, {self.conv_a})
        self.assertEqual({r.name for r in approvals.list_pending_actions()}, set())
        for call in (
            lambda: inbox.get_conversation(self.conv_b),
            lambda: inbox.take_over(self.conv_b),
            lambda: inbox.return_to_ai(self.conv_b),
            lambda: inbox.send_reply(self.conv_b, "hi"),
            lambda: inbox.approve_draft(draft_b),
            lambda: inbox.reject_draft(draft_b),
            lambda: approvals.approve_action(action_b),
            lambda: approvals.reject_action(action_b),
            lambda: approvals.edit_action(action_b, "{}"),
        ):
            with self.assertRaises(frappe.DoesNotExistError):
                call()
        self.assertEqual(frappe.db.get_value(MESSAGE, draft_b, "status"), "draft")
        self.assertEqual(frappe.db.get_value(AGENT_ACTION, action_b, "status"), "pending")

    def test_command_center_counts_only_own_company(self):
        self._message(self.conv_b, self.b["company"])
        self._action(self.b["company"])
        frappe.set_user(self.a["user"])
        center = approvals.command_center()
        self.assertEqual((center["drafts_waiting"], center["pending_actions"]), (0, 0))
        self.assertEqual(center["conversations_ai"], 1)

    # -- inbox flows --------------------------------------------------------

    def test_reply_needs_takeover_and_return_is_explicit(self):
        frappe.set_user(self.a["user"])
        with self.assertRaises(frappe.ValidationError):
            inbox.send_reply(self.conv_a, "hi")
        inbox.take_over(self.conv_a)
        self.assertEqual(frappe.db.get_value(CONVERSATION, self.conv_a, "assigned_to"), self.a["user"])
        inbox.return_to_ai(self.conv_a)
        self.assertEqual(frappe.db.get_value(CONVERSATION, self.conv_a, "state"), "ai")

    def test_approve_draft_sends_once_and_records_the_review(self):
        draft = self._message(self.conv_a, self.a["company"], text="We have it.")
        frappe.set_user(self.a["user"])
        client = FakeGraphClient()
        with mock.patch("rai_commerce_agent.channels.graph_client.GraphClient", return_value=client):
            result = inbox.approve_draft(draft)
        self.assertTrue(result["sent"])
        self.assertFalse(result["edited"])
        row = frappe.db.get_value(
            MESSAGE, draft, ["status", "approved_by", "draft_edited", "original_text"], as_dict=True
        )
        self.assertEqual((row.status, row.approved_by, row.draft_edited), ("approved", self.a["user"], 0))
        self.assertEqual(len(client.sent), 1)
        with self.assertRaises(frappe.ValidationError):  # a second approval does not send again
            inbox.approve_draft(draft)
        self.assertEqual(len(client.sent), 1)

    def test_edited_draft_keeps_the_original_and_counts_as_human(self):
        draft = self._message(self.conv_a, self.a["company"], text="Price 100.")
        frappe.set_user(self.a["user"])
        client = FakeGraphClient()
        with mock.patch("rai_commerce_agent.channels.graph_client.GraphClient", return_value=client):
            result = inbox.approve_draft(draft, "Price is 120.")
        self.assertTrue(result["edited"])
        row = frappe.db.get_value(MESSAGE, draft, ["text", "original_text", "draft_edited"], as_dict=True)
        self.assertEqual((row.text, row.original_text, row.draft_edited), ("Price is 120.", "Price 100.", 1))
        self.assertEqual(frappe.db.get_value(MESSAGE, result["message"], "sent_by"), "human")

    def test_a_failed_send_still_saves_the_approval(self):
        draft = self._message(self.conv_a, self.a["company"])
        frappe.db.set_value(TENANT_SETTINGS, self.a["company"], "kill_switch", 1)
        frappe.set_user(self.a["user"])
        try:
            result = inbox.approve_draft(draft)
        finally:
            frappe.set_user("Administrator")
            frappe.db.set_value(TENANT_SETTINGS, self.a["company"], "kill_switch", 0)
        self.assertFalse(result["sent"])
        self.assertEqual(frappe.db.get_value(MESSAGE, draft, "status"), "approved")
        self.assertTrue(frappe.db.get_value(MESSAGE, draft, "error"))

    def test_reject_draft(self):
        draft = self._message(self.conv_a, self.a["company"])
        frappe.set_user(self.a["user"])
        inbox.reject_draft(draft)
        self.assertEqual(frappe.db.get_value(MESSAGE, draft, "status"), "rejected")
        with self.assertRaises(frappe.ValidationError):
            inbox.reject_draft(draft)

    # -- approvals ----------------------------------------------------------

    def test_expired_action_cannot_be_approved(self):
        action = self._action(self.a["company"], expires_in_hours=-1)
        frappe.set_user(self.a["user"])
        with self.assertRaises(frappe.ValidationError):
            approvals.approve_action(action)
        self.assertEqual(frappe.db.get_value(AGENT_ACTION, action, "status"), "pending")
        self.assertEqual(approvals.list_pending_actions(), [])

    def test_approve_action_runs_the_handler(self):
        action = self._action(self.a["company"], conv=self.conv_a)
        frappe.set_user(self.a["user"])
        result = approvals.approve_action(action)
        self.assertEqual(result["status"], "executed")
        self.assertEqual(frappe.db.get_value(CONVERSATION, self.conv_a, "state"), "human")
        with self.assertRaises(frappe.ValidationError):
            approvals.approve_action(action)

    def test_bulk_approve_touches_only_low_risk(self):
        low = self._action(self.a["company"], "low", conv=self.conv_a)
        high = self._action(self.a["company"], "high", conv=self.conv_a)
        frappe.set_user(self.a["user"])
        self.assertEqual(approvals.bulk_approve_low_risk()["approved"], 1)
        self.assertEqual(frappe.db.get_value(AGENT_ACTION, low, "status"), "executed")
        self.assertEqual(frappe.db.get_value(AGENT_ACTION, high, "status"), "pending")

    def test_reject_and_edit_action(self):
        action = self._action(self.a["company"])
        frappe.set_user(self.a["user"])
        approvals.edit_action(action, {"reason": "customer_request"})
        self.assertIn("customer_request", frappe.db.get_value(AGENT_ACTION, action, "payload"))
        approvals.reject_action(action)
        self.assertEqual(frappe.db.get_value(AGENT_ACTION, action, "status"), "rejected")

    def test_expire_stale_actions_job(self):
        from rai_commerce_agent.agents.policy import expire_stale_actions

        old = self._action(self.a["company"], expires_in_hours=-2)
        fresh = self._action(self.a["company"])
        self.assertGreaterEqual(expire_stale_actions(), 1)
        self.assertEqual(frappe.db.get_value(AGENT_ACTION, old, "status"), "expired")
        self.assertEqual(frappe.db.get_value(AGENT_ACTION, fresh, "status"), "pending")
