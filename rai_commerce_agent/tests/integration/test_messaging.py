"""Two-tenant tests for the messaging layer: isolation, webhook, sender.

Run on a bench site that has reckon_saas_platform and crm installed:
    bench --site <site> run-tests --app rai_commerce_agent

NOT RUN YET: no test site has this app installed (docs/open-questions.md). Treat as unverified.
"""

import hashlib
import hmac
import json
from pathlib import Path
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.channels import meta_webhook, sender
from rai_commerce_agent.constants import (
    AGENT_RUN,
    CHANNEL_CONNECTION,
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    PLATFORM_SETTINGS,
    TENANT_SETTINGS,
)
from rai_commerce_agent.tests.fakes import FakeGraphClient
from rai_commerce_agent.tests.integration.test_tenant_isolation import TENANTS, _make_tenant

SECRET = "integration-test-secret"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "meta"
PHONE_A, PHONE_B = "SYNTHETIC-PHONE-1", "SYNTHETIC-PHONE-2"
MESSAGING_DOCTYPES = (MESSAGE, CONVERSATION, CUSTOMER_PROFILE, AGENT_RUN)


def _sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _body() -> bytes:
    return (FIXTURES / "whatsapp_text_message.json").read_bytes()


class TestMessaging(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            _make_tenant(spec)
        cls.a, cls.b = TENANTS["A"], TENANTS["B"]
        for spec, phone in ((cls.a, PHONE_A), (cls.b, PHONE_B)):
            if not frappe.db.exists(CHANNEL_CONNECTION, f"whatsapp-{phone}"):
                frappe.get_doc(
                    {
                        "doctype": CHANNEL_CONNECTION,
                        "company": spec["company"],
                        "channel": "whatsapp",
                        "external_id": phone,
                    }
                ).insert(ignore_permissions=True)
            frappe.db.set_value(CHANNEL_CONNECTION, f"whatsapp-{phone}", "status", "connected")
        settings = frappe.get_single(PLATFORM_SETTINGS)
        settings.meta_app_secret = SECRET
        settings.save(ignore_permissions=True)
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            for doctype in (*MESSAGING_DOCTYPES, CHANNEL_CONNECTION, "RAI Agent Policy", TENANT_SETTINGS):
                for name in frappe.get_all(doctype, filters={"company": spec["company"]}, pluck="name"):
                    frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
            for name in frappe.get_all(
                "Tenant User Assignment", filters={"user": spec["user"]}, pluck="name"
            ):
                frappe.delete_doc("Tenant User Assignment", name, force=True, ignore_permissions=True)
            if frappe.db.exists("User", spec["user"]):
                frappe.delete_doc("User", spec["user"], force=True, ignore_permissions=True)
            if frappe.db.exists("Company", spec["company"]):
                frappe.delete_doc("Company", spec["company"], force=True, ignore_permissions=True)
        frappe.db.commit()
        super().tearDownClass()

    def setUp(self):
        frappe.set_user("Administrator")
        for doctype in MESSAGING_DOCTYPES:
            for name in frappe.get_all(
                doctype, filters={"company": ("in", [s["company"] for s in TENANTS.values()])}, pluck="name"
            ):
                frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)

    def _count(self, doctype, company):
        return frappe.db.count(doctype, {"company": company})

    def _deliver(self, body=None, signature=None):
        body = body or _body()
        with mock.patch("rai_commerce_agent.tenancy.context.enqueue_for_tenant") as enqueue:
            response = meta_webhook.handle_post(body, signature or _sign(body))
        return response, enqueue

    # -- webhook ------------------------------------------------------------

    def test_bad_signature_returns_403_and_stores_nothing(self):
        response, enqueue = self._deliver(signature=_sign(_body(), "wrong"))
        self.assertEqual(response.status_code, 403)
        enqueue.assert_not_called()
        for doctype in MESSAGING_DOCTYPES:
            for company in (self.a["company"], self.b["company"]):
                self.assertEqual(self._count(doctype, company), 0, doctype)

    def test_valid_message_is_stored_for_the_right_tenant_only(self):
        response, enqueue = self._deliver()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._count(MESSAGE, self.a["company"]), 1)
        self.assertEqual(self._count(MESSAGE, self.b["company"]), 0)
        self.assertEqual(self._count(CUSTOMER_PROFILE, self.a["company"]), 1)
        self.assertEqual(self._count(CONVERSATION, self.a["company"]), 1)
        enqueue.assert_called_once()
        self.assertEqual(enqueue.call_args.args[1], self.a["company"])

    def test_duplicate_external_id_is_stored_once(self):
        self._deliver()
        response, enqueue = self._deliver()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(frappe.db.count(MESSAGE, {"external_id": "wamid.SYNTHETIC1"}), 1)
        enqueue.assert_not_called()

    def test_unknown_asset_returns_200_and_stores_nothing(self):
        payload = json.loads(_body())
        payload["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"] = "NOT-CONNECTED"
        body = json.dumps(payload).encode()
        response, enqueue = self._deliver(body)
        self.assertEqual(response.status_code, 200)
        enqueue.assert_not_called()
        for company in (self.a["company"], self.b["company"]):
            self.assertEqual(self._count(MESSAGE, company), 0)

    def test_delivery_receipt_updates_status_only(self):
        self._deliver()
        conversation = frappe.db.get_value(CONVERSATION, {"company": self.a["company"]})
        out = frappe.get_doc(
            {
                "doctype": MESSAGE,
                "company": self.a["company"],
                "conversation": conversation,
                "direction": "outbound",
                "external_id": "wamid.SYNTHETIC-OUT1",
                "status": "sent",
            }
        ).insert(ignore_permissions=True)
        receipt = (FIXTURES / "whatsapp_status.json").read_bytes()
        self.assertEqual(self._deliver(receipt)[0].status_code, 200)
        self.assertEqual(frappe.db.get_value(MESSAGE, out.name, "status"), "delivered")
        self.assertEqual(self._count(MESSAGE, self.a["company"]), 2)

    def test_button_reply_is_stored_with_the_customers_words(self):
        body = (FIXTURES / "whatsapp_button_reply.json").read_bytes()
        self.assertEqual(self._deliver(body)[0].status_code, 200)
        row = frappe.db.get_value(
            MESSAGE, {"external_id": "wamid.SYNTHETIC-BTN1"}, ["type", "text", "company"], as_dict=True
        )
        self.assertEqual((row.type, row.text, row.company), ("button", "Yes please", self.a["company"]))

    def test_failed_receipt_keeps_the_code_and_late_receipts_do_not_go_backwards(self):
        self._deliver()
        conversation = frappe.db.get_value(CONVERSATION, {"company": self.a["company"]})
        for ext, status in (("wamid.SYNTHETIC-OUT2", "sent"), ("wamid.SYNTHETIC-OUT3", "read")):
            frappe.get_doc(
                {
                    "doctype": MESSAGE,
                    "company": self.a["company"],
                    "conversation": conversation,
                    "direction": "outbound",
                    "external_id": ext,
                    "status": status,
                }
            ).insert(ignore_permissions=True)
        self._deliver((FIXTURES / "whatsapp_status_failed.json").read_bytes())
        failed = frappe.db.get_value(
            MESSAGE, {"external_id": "wamid.SYNTHETIC-OUT2"}, ["status", "error"], as_dict=True
        )
        self.assertEqual((failed.status, failed.error), ("failed", "131047: Re-engagement message"))
        # a played receipt maps to read; a read message is not moved back by a delivered one
        self._deliver((FIXTURES / "whatsapp_status.json").read_bytes())
        self.assertEqual(
            frappe.db.get_value(MESSAGE, {"external_id": "wamid.SYNTHETIC-OUT3"}, "status"), "read"
        )

    # -- isolation ----------------------------------------------------------

    def test_tenant_user_sees_only_own_messaging_records(self):
        self._deliver()
        # a record for B, created as the system
        profile = frappe.get_doc(
            {"doctype": CUSTOMER_PROFILE, "company": self.b["company"], "phone": "15550000009"}
        ).insert(ignore_permissions=True)
        frappe.set_user(self.a["user"])
        for doctype in (CUSTOMER_PROFILE, CONVERSATION, MESSAGE):
            companies = {row.company for row in frappe.get_list(doctype, fields=["company"])}
            self.assertEqual(companies, {self.a["company"]}, doctype)
        with self.assertRaises(frappe.PermissionError):
            frappe.get_doc(CUSTOMER_PROFILE, profile.name).check_permission("read")
        with self.assertRaises(frappe.PermissionError):
            frappe.get_doc({"doctype": MESSAGE, "company": self.a["company"]}).insert()

    def test_tenant_user_cannot_clear_an_opt_out(self):
        self._deliver()
        name = frappe.db.get_value(CUSTOMER_PROFILE, {"company": self.a["company"]})
        frappe.db.set_value(CUSTOMER_PROFILE, name, "opted_out", 1)
        frappe.set_user(self.a["user"])
        with self.assertRaises(frappe.PermissionError):
            frappe.set_value(CUSTOMER_PROFILE, name, "opted_out", 0)
        self.assertEqual(frappe.db.get_value(CUSTOMER_PROFILE, name, "opted_out"), 1)

    # -- sender -------------------------------------------------------------

    def _conversation(self):
        self._deliver()
        return frappe.db.get_value(CONVERSATION, {"company": self.a["company"]})

    def test_sender_sends_inside_the_window(self):
        conversation = self._conversation()
        client = FakeGraphClient()
        message = sender.send(conversation, "We have it in blue.", client=client)
        self.assertEqual((message.status, message.external_id), ("sent", "wamid.FAKE1"))
        self.assertEqual(client.sent[0]["to"], "15550000002")

    def test_sender_refuses_with_kill_switch(self):
        conversation = self._conversation()
        frappe.db.set_value(TENANT_SETTINGS, self.a["company"], "kill_switch", 1)
        client = FakeGraphClient()
        try:
            with self.assertRaises(sender.SendRefused) as ctx:
                sender.send(conversation, "hi", client=client)
        finally:
            frappe.db.set_value(TENANT_SETTINGS, self.a["company"], "kill_switch", 0)
        self.assertEqual(ctx.exception.reason, sender.KILL_SWITCH)
        self.assertEqual(client.sent, [])

    def test_sender_refuses_when_opted_out(self):
        conversation = self._conversation()
        profile = frappe.db.get_value(CONVERSATION, conversation, "profile")
        frappe.db.set_value(CUSTOMER_PROFILE, profile, "opted_out", 1)
        client = FakeGraphClient()
        with self.assertRaises(sender.SendRefused) as ctx:
            sender.send(conversation, "hi", client=client)
        self.assertEqual(ctx.exception.reason, sender.OPTED_OUT)
        self.assertEqual(client.sent, [])
        self.assertEqual(frappe.db.count(MESSAGE, {"direction": "outbound", "company": self.a["company"]}), 0)

    def test_sender_refuses_outside_the_window_without_a_template(self):
        conversation = self._conversation()
        frappe.db.set_value(CONVERSATION, conversation, "window_expires_at", "2000-01-01 00:00:00")
        client = FakeGraphClient()
        with self.assertRaises(sender.SendRefused) as ctx:
            sender.send(conversation, "hi", client=client)
        self.assertEqual(ctx.exception.reason, sender.OUTSIDE_WINDOW)
        with self.assertRaises(sender.SendRefused):  # a template that is not approved is refused too
            sender.send(
                conversation, "hi", kind="template", template={"name": "x", "language": "en"}, client=client
            )
        self.assertEqual(client.sent, [])

    def test_a_provider_failure_is_kept_on_the_row(self):
        conversation = self._conversation()
        message = sender.send(conversation, "hi", client=FakeGraphClient(fail_with=RuntimeError("boom")))
        self.assertEqual(message.status, "failed")
        self.assertIn("boom", message.error)
