"""The /ai page: refuses Guest and users without the module role, boots only the caller's own company.

bench --site distribution-test.localhost run-tests --module rai_commerce_agent.tests.integration.test_ui_route
"""

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.tests.integration.test_owner_api import STAFF, TestOwnerApi, _staff_user
from rai_commerce_agent.tests.integration.test_tenant_isolation import TENANTS, _make_tenant
from rai_commerce_agent.www import ai


class TestUiRoute(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            _make_tenant(spec)
        _staff_user()
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        TestOwnerApi.tearDownClass.__func__(
            TestOwnerApi
        )  # same clean-up of the two tenants and the staff user

    def test_guest_is_sent_to_login(self):
        frappe.set_user("Guest")
        with self.assertRaises(frappe.Redirect):
            ai.get_context()
        self.assertIn("/login", frappe.local.flags.redirect_location)

    def test_admin_boot_has_only_own_company(self):
        frappe.set_user(TENANTS["A"]["user"])
        boot = ai.get_context().boot
        self.assertEqual(boot["company"], TENANTS["A"]["company"])
        self.assertTrue(boot["is_admin"])
        self.assertNotIn(TENANTS["B"]["company"], str(boot))

    def test_staff_boot_is_not_admin(self):
        frappe.set_user(STAFF["user"])
        self.assertFalse(ai.get_context().boot["is_admin"])

    def test_user_without_the_module_role_is_refused(self):
        email = "rai-norole@example.com"
        frappe.set_user("Administrator")
        if not frappe.db.exists("User", email):
            frappe.get_doc(
                {"doctype": "User", "email": email, "first_name": "No", "send_welcome_email": 0}
            ).insert(ignore_permissions=True)
        frappe.set_user(email)
        try:
            with self.assertRaises(frappe.PermissionError):
                ai.get_context()
        finally:
            frappe.set_user("Administrator")
            frappe.delete_doc("User", email, force=True, ignore_permissions=True)
