"""Two-tenant leak test for the tenancy layer.

Run on a bench site that has reckon_saas_platform installed:
    bench --site <site> run-tests --app rai_commerce_agent

Everything created here is removed again in tearDownClass.
"""

import json

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.constants import ADMIN_ROLE, CHANNEL_CONNECTION, TENANT_SETTINGS
from rai_commerce_agent.seed import run_ai_agent_seed
from rai_commerce_agent.tenancy.context import TenantNotSet, get_tenant, tenant_job

TENANTS = {
    "A": {"company": "RAI Leak Test A", "abbr": "RLA", "user": "rai-leak-a@example.com"},
    "B": {"company": "RAI Leak Test B", "abbr": "RLB", "user": "rai-leak-b@example.com"},
}


def _make_tenant(spec: dict) -> None:
    if not frappe.db.exists("Company", spec["company"]):
        frappe.get_doc(
            {
                "doctype": "Company",
                "company_name": spec["company"],
                "abbr": spec["abbr"],
                "default_currency": "BDT",
                "country": "Bangladesh",
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("User", spec["user"]):
        frappe.get_doc(
            {
                "doctype": "User",
                "email": spec["user"],
                "first_name": spec["company"],
                "send_welcome_email": 0,
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("Tenant User Assignment", {"user": spec["user"], "company": spec["company"]}):
        frappe.get_doc(
            {
                "doctype": "Tenant User Assignment",
                "user": spec["user"],
                "company": spec["company"],
                "role_profile": "Company Admin",
                "active": 1,
                "is_default": 1,
            }
        ).insert(ignore_permissions=True)
    # The platform's team sync may reshape roles; give the module admin role after it has run.
    frappe.get_doc("User", spec["user"]).add_roles(ADMIN_ROLE)
    run_ai_agent_seed(spec["company"], "test")
    key = f"whatsapp-{spec['abbr']}-phone"
    if not frappe.db.exists(CHANNEL_CONNECTION, f"whatsapp-{key}"):
        frappe.get_doc(
            {
                "doctype": CHANNEL_CONNECTION,
                "company": spec["company"],
                "channel": "whatsapp",
                "external_id": key,
                "display_name": f"{spec['company']} WhatsApp",
            }
        ).insert(ignore_permissions=True)


class TestTenantIsolation(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            _make_tenant(spec)
        frappe.db.commit()
        cls.a, cls.b = TENANTS["A"], TENANTS["B"]
        cls.b_conn = frappe.db.get_value(CHANNEL_CONNECTION, {"company": cls.b["company"]}, "name")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            for doctype in ("RAI Agent Policy", CHANNEL_CONNECTION, TENANT_SETTINGS):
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

    def tearDown(self):
        frappe.set_user("Administrator")

    # -- lists and reports -------------------------------------------------

    def test_list_shows_only_own_company(self):
        frappe.set_user(self.a["user"])
        for doctype in (TENANT_SETTINGS, CHANNEL_CONNECTION):
            companies = {row.company for row in frappe.get_list(doctype, fields=["company"])}
            self.assertEqual(companies, {self.a["company"]}, doctype)
            self.assertEqual(frappe.get_list(doctype, filters={"company": self.b["company"]}), [])

    def test_report_view_shows_only_own_company(self):
        frappe.set_user(self.a["user"])
        frappe.form_dict.update(
            {"doctype": TENANT_SETTINGS, "fields": json.dumps(["`tabRAI Tenant Settings`.`company`"])}
        )
        try:
            from frappe.desk.reportview import get

            result = get()
        finally:
            frappe.form_dict.pop("doctype", None)
            frappe.form_dict.pop("fields", None)
        companies = {row[0] for row in result.get("values", [])}
        self.assertTrue(companies <= {self.a["company"]}, companies)

    # -- single records, through the DocType API -----------------------------------

    def test_cannot_read_other_tenant_record(self):
        frappe.set_user(self.a["user"])
        self.assertFalse(frappe.has_permission(TENANT_SETTINGS, "read", doc=self.b["company"]))
        with self.assertRaises(frappe.PermissionError):
            frappe.client.get(TENANT_SETTINGS, self.b["company"])
        with self.assertRaises(frappe.PermissionError):
            frappe.client.get(CHANNEL_CONNECTION, self.b_conn)

    def test_cannot_write_other_tenant_record(self):
        frappe.set_user(self.a["user"])
        with self.assertRaises(frappe.PermissionError):
            frappe.client.set_value(TENANT_SETTINGS, self.b["company"], "persona_name", "hijacked")
        self.assertNotEqual(
            frappe.db.get_value(TENANT_SETTINGS, self.b["company"], "persona_name"), "hijacked"
        )

    def test_cannot_delete_other_tenant_record(self):
        frappe.set_user(self.a["user"])
        with self.assertRaises(frappe.PermissionError):
            frappe.client.delete(TENANT_SETTINGS, self.b["company"])
        with self.assertRaises(frappe.PermissionError):
            frappe.client.delete(CHANNEL_CONNECTION, self.b_conn)
        self.assertTrue(frappe.db.exists(TENANT_SETTINGS, self.b["company"]))
        self.assertTrue(frappe.db.exists(CHANNEL_CONNECTION, self.b_conn))

    def test_cannot_move_own_record_to_other_company(self):
        frappe.set_user(self.a["user"])
        doc = frappe.get_doc(TENANT_SETTINGS, self.a["company"])
        doc.company = self.b["company"]
        with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
            doc.save()

    def test_tenant_cannot_set_plan(self):
        frappe.set_user(self.a["user"])
        doc = frappe.get_doc(TENANT_SETTINGS, self.a["company"])
        doc.plan = "Enterprise"
        doc.save()
        self.assertFalse(frappe.db.get_value(TENANT_SETTINGS, self.a["company"], "plan"))

    # -- the token ----------------------------------------------------------------

    def test_token_never_returned(self):
        name = frappe.db.get_value(CHANNEL_CONNECTION, {"company": self.a["company"]}, "name")
        frappe.get_doc(CHANNEL_CONNECTION, name).db_set("status", "connected")
        doc = frappe.get_doc(CHANNEL_CONNECTION, name)
        from frappe.utils.password import set_encrypted_password

        set_encrypted_password(CHANNEL_CONNECTION, name, "secret-token-value", "token")
        frappe.set_user(self.a["user"])
        returned = json.dumps(frappe.client.get(CHANNEL_CONNECTION, name), default=str)
        self.assertNotIn("secret-token-value", returned)
        self.assertNotIn("secret-token-value", json.dumps(doc.as_dict(), default=str))

    # -- whitelisted method ------------------------------------------------------------

    def test_whitelisted_method_refuses_other_company(self):
        frappe.set_user(self.a["user"])
        with self.assertRaises(frappe.PermissionError):
            frappe.call("rai_commerce_agent.tests.helpers.settings_for_company", company=self.b["company"])
        own = frappe.call("rai_commerce_agent.tests.helpers.settings_for_company", company=self.a["company"])
        self.assertEqual(own["company"], self.a["company"])

    def test_tenant_resolves_from_session_user(self):
        frappe.set_user(self.a["user"])
        self.assertEqual(frappe.call("rai_commerce_agent.tests.helpers.current_tenant"), self.a["company"])
        frappe.set_user(self.b["user"])
        self.assertEqual(frappe.call("rai_commerce_agent.tests.helpers.current_tenant"), self.b["company"])

    # -- background jobs -----------------------------------------------------------------

    def test_background_job_without_company_fails(self):
        @tenant_job
        def job():
            return get_tenant()

        with self.assertRaises(TenantNotSet):
            job()

    def test_background_job_runs_for_its_company_only(self):
        @tenant_job
        def job():
            return frappe.get_all(TENANT_SETTINGS, filters={"company": get_tenant()}, pluck="company")

        self.assertEqual(job(company=self.a["company"]), [self.a["company"]])
        self.assertEqual(job(company=self.b["company"]), [self.b["company"]])

    # -- the platform's own scoping audit ---------------------------------------------------

    def test_platform_scoping_audit_finds_no_open_doctype(self):
        from reckon_saas_platform.tenant_audit import audit_modules

        gaps = audit_modules().get("commerce_agent", [])
        self.assertEqual(gaps, [])
