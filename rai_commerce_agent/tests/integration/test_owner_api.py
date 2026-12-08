"""Owner API: permissions per method, two-tenant isolation, draft and approval flows.

Run on the test site:
    bench --site distribution-test.localhost run-tests --module rai_commerce_agent.tests.integration.test_owner_api
"""

import json
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.agents import review_report
from rai_commerce_agent.commerce.importer import import_products
from rai_commerce_agent.constants import (
    AGENT_ACTION,
    CHANNEL_CONNECTION,
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    TENANT_SETTINGS,
    USER_ROLE,
)
from rai_commerce_agent.platform_api import app, approvals, inbox, products, setup, team
from rai_commerce_agent.platform_api import settings as owner_settings
from rai_commerce_agent.tests.fakes import FakeGraphClient
from rai_commerce_agent.tests.integration.test_tenant_isolation import TENANTS, _make_tenant

STAFF = {"company": TENANTS["A"]["company"], "user": "rai-leak-a-staff@example.com"}
DOCTYPES = (
    "RAI Parcel",
    "RAI Order Snapshot",
    "RAI Courier Connection",
    "RAI Store Connection",
    AGENT_ACTION,
    MESSAGE,
    CONVERSATION,
    CUSTOMER_PROFILE,
)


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
        for doctype in (
            *DOCTYPES,
            "RAI Parcel",
            "RAI Order Snapshot",
            "RAI Courier Connection",
            "RAI Store Connection",
            "RAI Sync Log",
            CHANNEL_CONNECTION,
            "RAI Agent Policy",
            TENANT_SETTINGS,
        ):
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

    def _message(
        self, conversation, company, status="draft", direction="outbound", text="hello", sent_by="ai"
    ):
        return (
            frappe.get_doc(
                {
                    "doctype": MESSAGE,
                    "company": company,
                    "conversation": conversation,
                    "direction": direction,
                    "type": "text",
                    "text": text,
                    "sent_by": sent_by,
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

    # -- owner screens: search, filter, pages, team, settings, products ------------

    def _extra_conversation(self, spec, name, phone, text, state="ai", assigned_to=None, draft=False):
        company = spec["company"]
        profile = frappe.get_doc(
            {"doctype": CUSTOMER_PROFILE, "company": company, "phone": phone, "customer_name": name}
        ).insert(ignore_permissions=True)
        connection = frappe.db.get_value(CHANNEL_CONNECTION, {"company": company})
        conv = frappe.get_doc(
            {
                "doctype": CONVERSATION,
                "company": company,
                "profile": profile.name,
                "channel_connection": connection,
                "state": state,
                "assigned_to": assigned_to,
            }
        ).insert(ignore_permissions=True)
        self._message(conv.name, company, status="received", direction="inbound", text=text)
        if draft:
            self._message(conv.name, company, status="draft", text="draft for " + name)
        return conv.name

    def test_dashboard_and_integrations_are_per_company_and_hide_secrets(self):
        from rai_commerce_agent.platform_api import dashboard, integrations

        self._message(
            self.conv_a,
            self.a["company"],
            status="received",
            direction="inbound",
            text="hi a",
            sent_by="customer",
        )
        frappe.db.commit()
        frappe.set_user(self.a["user"])
        a = dashboard.dashboard(days=7)
        self.assertEqual(sum(r["customer"] for r in a["messages"]), 1)
        self.assertEqual(len(a["messages"]), 7)
        frappe.set_user(self.b["user"])
        b = dashboard.dashboard(days=7)
        self.assertEqual(sum(r["customer"] for r in b["messages"]), 0)  # shop A's message never counted for B
        info = integrations.list_integrations()
        self.assertTrue(info["is_admin"])
        blob = frappe.as_json(info)
        for secret in ("token", "app_secret", "verify"):
            self.assertNotIn(f'"{secret}"', blob)
        self.assertEqual(dashboard._clamp(10**6), dashboard.MAX_DAYS)
        frappe.set_user("Administrator")

    def test_subscription_info_is_per_company_read_only_and_survives_a_platform_error(self):
        from unittest import mock

        from rai_commerce_agent.platform_api import subscription

        frappe.set_user(self.a["user"])
        info = subscription.subscription_info()
        self.assertEqual(info["company"], self.a["company"])  # the session decides, not the request
        self.assertEqual(info["team_url"], "/reckonerp-team")
        with mock.patch(
            "reckon_saas_platform.saas.get_company_subscription", side_effect=RuntimeError("down")
        ):
            self.assertIsNone(
                subscription.subscription_info()["subscription"]
            )  # the page still shows its links
        frappe.set_user(self.b["user"])
        self.assertEqual(subscription.subscription_info()["company"], self.b["company"])
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            subscription.subscription_info()
        frappe.set_user("Administrator")

    def _fake_meta(self, pages=None):
        """Meta is faked: a settings dict and a Graph answer. Nothing leaves the test."""
        from unittest import mock

        from rai_commerce_agent.channels import meta_connect

        platform = {"app_id": "111", "secret": "s", "version": "v0.0", "config_id": "c", "verify_token": "v"}

        def get(url, **kw):
            if url.endswith("/me/accounts"):
                return {"data": pages or []}
            return {"access_token": "SECRET-TOKEN-XYZ"}

        return (
            mock.patch.object(meta_connect, "_platform", return_value=platform),
            mock.patch.object(meta_connect, "_get", side_effect=get),
        )

    def test_connect_whatsapp_is_admin_only_per_shop_and_never_returns_a_token(self):
        from rai_commerce_agent.platform_api import integrations

        waba, phone = "123456789012345", "109876543210001"
        platform, graph = self._fake_meta()
        with platform, graph:
            frappe.set_user(STAFF["user"])
            with self.assertRaises(frappe.PermissionError):  # staff may look, not connect
                integrations.whatsapp_signup_finish("code", waba, phone)
            frappe.set_user(self.a["user"])
            state = integrations.whatsapp_signup_finish("code", waba, phone)
            self.assertEqual(state["whatsapp"]["status"], "connected")
            self.assertNotIn("SECRET-TOKEN-XYZ", frappe.as_json(state))
            row = frappe.get_doc(CHANNEL_CONNECTION, f"whatsapp-{phone}")
            self.assertEqual(row.company, self.a["company"])
            self.assertTrue(row.webhook_subscribed)
            frappe.set_user(self.b["user"])
            with self.assertRaises(frappe.ValidationError):  # the same number cannot belong to shop B
                integrations.whatsapp_signup_finish("code", waba, phone)
            with self.assertRaises(frappe.ValidationError):  # ids that are not Meta ids
                integrations.whatsapp_signup_finish("code", "abc", "12; drop")
            frappe.set_user(self.a["user"])
            integrations.disconnect("whatsapp")
            row.reload()
            self.assertEqual(row.status, "disconnected")
            self.assertFalse(row.get_password("token", raise_exception=False))
        frappe.set_user("Administrator")
        frappe.delete_doc(CHANNEL_CONNECTION, row.name, force=True, ignore_permissions=True)

    def test_connect_facebook_page_state_is_signed_and_pages_stay_with_their_shop(self):
        from rai_commerce_agent.channels import meta_connect
        from rai_commerce_agent.platform_api import integrations

        pages = [
            {
                "id": "5550001",
                "name": "Shop A Page",
                "access_token": "PAGE-TOKEN",
                "tasks": ["MESSAGING"],
                "instagram_business_account": {"id": "5550002", "username": "shop_a_ig"},
            }
        ]
        platform, graph = self._fake_meta(pages)
        with platform, graph:
            frappe.set_user(self.a["user"])
            url = integrations.facebook_connect()
            state = url.split("state=")[1].split("&")[0]
            from urllib.parse import unquote

            state = unquote(state)
            self.assertEqual(meta_connect.state_company(state, self.a["user"]), self.a["company"])
            frappe.set_user(self.b["user"])
            with self.assertRaises(
                frappe.PermissionError
            ):  # a link started by shop A's admin is useless to B
                meta_connect.state_company(state, self.b["user"])
            with self.assertRaises(frappe.PermissionError):
                meta_connect.state_company(state + "x", self.a["user"])
            saved, skipped = meta_connect.finish_facebook(self.a["company"], "code")
            self.assertEqual((len(saved), skipped), (2, []))
            saved_b, skipped_b = meta_connect.finish_facebook(self.b["company"], "code")
            self.assertEqual((saved_b, len(skipped_b)), ([], 2))  # B cannot take A's Page or Instagram
            frappe.set_user(self.a["user"])
            info = integrations.list_integrations()
            self.assertEqual(info["messenger"]["accounts"], ["Shop A Page"])
            self.assertEqual(info["instagram"]["accounts"], ["shop_a_ig"])
            self.assertNotIn("PAGE-TOKEN", frappe.as_json(info))
            frappe.set_user(self.b["user"])
            self.assertFalse(integrations.list_integrations()["messenger"]["connected"])
        frappe.set_user("Administrator")
        for name in ("messenger-5550001", "instagram-5550002"):
            frappe.delete_doc(CHANNEL_CONNECTION, name, force=True, ignore_permissions=True)

    # -- stores, couriers, order tools, model settings -----------------------------------------------------

    def _visible(self, doctype):
        """What the signed-in user can list through Frappe's permission layer (no access counts as nothing)."""
        try:
            return frappe.get_list(doctype, limit_page_length=5)
        except frappe.PermissionError:
            return []

    def _fake_store(self, orders):
        from rai_commerce_agent.commerce.stores.http import StoreError

        class Fake:
            def test_connection(self):
                if getattr(Fake, "refuse", False):
                    raise StoreError("The store refused the keys.")

            def pull_orders(self, since=None):
                return orders

            def pull_products(self, since=None):
                return []

            def pull_stock(self, since=None):
                return []

        return Fake

    def test_store_keys_are_tested_first_admin_only_never_returned_and_per_shop(self):
        from rai_commerce_agent.commerce.stores.base import OrderDTO
        from rai_commerce_agent.platform_api import connections, integrations

        order = OrderDTO(
            "7", "1007", "completed", 99.5, "BDT", "Rina", "1555000", (("Shirt", "S1", 1.0),), "21A", "RedX"
        )
        Fake = self._fake_store([order])
        with (
            mock.patch.object(connections.store_factory, "build", lambda *a, **k: Fake()),
            mock.patch("rai_commerce_agent.commerce.order_sync.factory.build", lambda *a, **k: Fake()),
        ):
            frappe.set_user(STAFF["user"])
            with self.assertRaises(frappe.PermissionError):
                connections.connect_store("woo", "https://a.example", "ck", "cs-SECRET-1")
            frappe.set_user(self.a["user"])
            Fake.refuse = True
            with self.assertRaises(frappe.ValidationError):  # the store refused: nothing is saved
                connections.connect_store("woo", "https://a.example", "ck", "cs-SECRET-1")
            self.assertFalse(frappe.db.exists("RAI Store Connection", {"company": self.a["company"]}))
            Fake.refuse = False
            state = connections.connect_store("woo", "https://a.example", "ck", "cs-SECRET-1")
            self.assertTrue(state["stores"]["woo"]["connected"])
            self.assertNotIn("SECRET-1", frappe.as_json(integrations.list_integrations()))
            result = connections.sync_store_now("woo")
            self.assertTrue(result["ok"])
            self.assertEqual(frappe.db.count("RAI Order Snapshot", {"company": self.a["company"]}), 1)
            frappe.set_user(self.b["user"])
            self.assertEqual(connections.shops_state(self.b["company"])["stores"], {})
            with self.assertRaises(frappe.DoesNotExistError):  # B cannot sync or drop A's connection
                connections.sync_store_now("woo")
            self.assertEqual(self._visible("RAI Order Snapshot"), [])

    def _snapshot(self, company, number, phone, status, total):
        from rai_commerce_agent.commerce.order_sync import upsert_snapshot
        from rai_commerce_agent.commerce.stores.base import OrderDTO

        conn = frappe.get_doc(
            {
                "doctype": "RAI Store Connection",
                "company": company,
                "platform": "woo",
                "base_url": "https://x.example",
            }
        )
        if not frappe.db.exists("RAI Store Connection", conn.name or f"{company}-woo"):
            conn.flags.ignore_permissions = True
            conn.insert()
        name = f"{company}-woo"
        return upsert_snapshot(company, name, OrderDTO(number, number, status, total, "BDT", "X", phone))

    def test_order_tools_need_the_customers_phone_and_stay_in_their_shop(self):
        from rai_commerce_agent.agents.tools import order_tools
        from rai_commerce_agent.agents.tools.registry import ToolContext

        a_snap = self._snapshot(self.a["company"], "9001", "1555000", "shipped", 111.0)
        self._snapshot(
            self.b["company"], "9001", "1555000", "pending", 222.0
        )  # same number and phone, other shop
        self._snapshot(self.a["company"], "9002", "01999888777", "pending", 5.0)  # another customer's order
        from rai_commerce_agent.fulfilment import tracking

        tracking.link_parcel(self.a["company"], "redx", "21A", "tracking", a_snap)
        frappe.db.set_value(
            "RAI Parcel", {"company": self.a["company"]}, {"status": "in_transit", "raw_status": "x"}
        )
        ctx_a = ToolContext(self.a["company"], self.conv_a)
        ctx_b = ToolContext(self.b["company"], self.conv_b)
        got = order_tools.get_order_status(ctx_a, "#9001")
        self.assertEqual((got["found"], got["total"], got["status"]), (True, 111.0, "shipped"))
        self.assertEqual(got["parcels"][0]["status"], "in_transit")
        self.assertNotIn("1555000", frappe.as_json(got))  # no phone number leaves the tool
        self.assertEqual(order_tools.get_order_status(ctx_b, "9001")["total"], 222.0)
        self.assertFalse(order_tools.get_order_status(ctx_a, "9002")["found"])  # not this customer's order
        self.assertFalse(order_tools.get_order_status(ctx_a, "404")["found"])
        self.assertTrue(order_tools.track_parcel(ctx_a, "21A")["found"])
        self.assertFalse(order_tools.track_parcel(ctx_b, "21A")["found"])  # parcels are per shop too

    def test_courier_keys_parcels_and_status_only_move_forward(self):
        from rai_commerce_agent.commerce.stores.http import StoreError
        from rai_commerce_agent.fulfilment import tracking
        from rai_commerce_agent.fulfilment.couriers.base import CourierEvent, TrackResult
        from rai_commerce_agent.platform_api import connections

        class Fake:
            def __init__(self, *a, **k):
                pass

            def test_connection(self):
                pass

            status = "delivered"

            def track(self, ref, kind="tracking"):
                if ref == "BAD":
                    raise StoreError("The store refused the keys.")
                return TrackResult(
                    self.status, self.status, [CourierEvent(ref, self.status, self.status, "text", "t")]
                )

        with mock.patch.object(connections.courier_factory, "build", lambda *a, **k: Fake()):
            frappe.set_user(STAFF["user"])
            with self.assertRaises(frappe.PermissionError):
                connections.connect_courier("redx", "TOKEN-XYZ")
            frappe.set_user(self.a["user"])
            state = connections.connect_courier("redx", "TOKEN-XYZ")
            self.assertTrue(state["couriers"]["redx"]["connected"])
            self.assertNotIn("TOKEN-XYZ", frappe.as_json(state))
            parcel = tracking.link_parcel(self.a["company"], "redx", "21A", "tracking")
            tracking.refresh(parcel, Fake())
            self.assertEqual(frappe.db.get_value("RAI Parcel", parcel, "status"), "delivered")
            Fake.status = "in_transit"  # an older word arrives later: the status must not go back
            tracking.refresh(parcel, Fake())
            self.assertEqual(frappe.db.get_value("RAI Parcel", parcel, "status"), "delivered")
            bad = tracking.link_parcel(self.a["company"], "redx", "BAD", "tracking")
            tracking.refresh(bad, Fake())
            self.assertIn("refused", frappe.db.get_value("RAI Parcel", bad, "last_error"))
            frappe.set_user(self.b["user"])
            self.assertEqual(connections.shops_state(self.b["company"])["couriers"], {})
            self.assertEqual(self._visible("RAI Parcel"), [])

    def test_model_settings_are_vendor_only_and_never_show_keys(self):
        from rai_commerce_agent.platform_api import connections

        frappe.set_user(self.a["user"])
        for call in (
            lambda: connections.model_settings(),
            lambda: connections.save_model_settings("{}", "{}"),
            lambda: connections.test_model("small"),
        ):
            with self.assertRaises(frappe.PermissionError):
                call()
        frappe.set_user("Administrator")
        shown = connections.model_settings()
        self.assertTrue(all(isinstance(v, bool) for v in shown["keys_set"].values()))
        with self.assertRaises(frappe.ValidationError):
            connections.save_model_settings("{}", '{"meta_app_secret": "x"}')

    def test_orders_screen_is_per_shop_masks_phones_and_only_admins_refresh(self):
        from rai_commerce_agent.fulfilment import tracking
        from rai_commerce_agent.platform_api import orders

        a_snap = self._snapshot(self.a["company"], "7001", "+8801711000111", "shipped", 10.0)
        self._snapshot(
            self.b["company"], "7001", "+8801711000111", "pending", 20.0
        )  # same number, other shop
        parcel = tracking.link_parcel(self.a["company"], "redx", "21A", "tracking", a_snap)
        frappe.set_user(self.a["user"])
        rows = orders.list_orders()
        self.assertEqual([(r["number"], r["total"]) for r in rows], [("7001", 10.0)])
        self.assertEqual(rows[0]["phone"], "***111")
        self.assertNotIn("8801711000111", frappe.as_json([rows, orders.order_detail(a_snap)]))
        self.assertEqual(orders.count_orders(), 1)
        self.assertEqual(orders.count_orders(q="nothing-matches"), 0)
        self.assertEqual(orders.overview()["parcels"], 1)
        self.assertEqual([p["reference"] for p in orders.list_parcels()], ["21A"])
        frappe.set_user(self.b["user"])
        self.assertEqual([r["total"] for r in orders.list_orders()], [20.0])
        self.assertEqual(orders.list_parcels(), [])
        with self.assertRaises(frappe.DoesNotExistError):  # B cannot open A's order or refresh A's parcel
            orders.order_detail(a_snap)
        with self.assertRaises(frappe.DoesNotExistError):
            orders.refresh_parcel(parcel)
        frappe.set_user(STAFF["user"])
        with self.assertRaises(frappe.PermissionError):  # staff may read, not refresh
            orders.refresh_parcel(parcel)

    def test_redx_callback_address_is_per_shop_and_events_stay_in_their_shop(self):
        from unittest import mock as _m

        from rai_commerce_agent.constants import COURIER_CONNECTION, PARCEL
        from rai_commerce_agent.fulfilment import redx_webhook
        from rai_commerce_agent.platform_api import connections
        from rai_commerce_agent.tenancy.scope import insert_as_system

        for t in (self.a, self.b):
            insert_as_system(
                frappe.get_doc(
                    {
                        "doctype": COURIER_CONNECTION,
                        "company": t["company"],
                        "courier": "redx",
                        "api_key": "k",
                    }
                )
            )
        a_snap = self._snapshot(self.a["company"], "8001", "+8801711000111", "shipped", 10.0)
        self._snapshot(self.b["company"], "8001", "+8801711000111", "shipped", 10.0)
        frappe.set_user(STAFF["user"])
        with self.assertRaises(frappe.PermissionError):
            connections.create_redx_webhook()
        frappe.set_user(self.a["user"])
        url = connections.create_redx_webhook()["url"]
        token = url.split("token=")[1]
        self.assertFalse(
            frappe.db.exists(COURIER_CONNECTION, {"webhook_token_hash": token})
        )  # only the hash is stored
        self.assertTrue(connections.shops_state()["couriers"]["redx"]["webhook_set"])
        frappe.set_user("Guest")
        body = json.dumps({"tracking_number": "21A", "status": "delivered", "message_en": "done"}).encode()
        req = _m.MagicMock()
        req.get_data.return_value = body
        with _m.patch.object(frappe, "request", req, create=True):
            self.assertEqual(redx_webhook.receive(token="nope" * 8).status_code, 403)
            # 21A is on shop A's own order only after it is linked or carries that tracking number
            self.assertEqual(redx_webhook.receive(token=token).status_code, 200)
        self.assertFalse(frappe.db.exists(PARCEL, {"reference": "21A"}))  # no order carries it: ignored
        frappe.db.set_value("RAI Order Snapshot", a_snap, "tracking_number", "21A")
        with _m.patch.object(frappe, "request", req, create=True):
            redx_webhook.receive(token=token)
            req.get_data.return_value = json.dumps(
                {"tracking_number": "21A", "status": "delivery-in-progress"}
            ).encode()
            redx_webhook.receive(token=token)  # a late, older word cannot undo delivered
        rows = frappe.get_all(
            PARCEL, filters={"reference": "21A"}, fields=["company", "status", "raw_status"]
        )
        self.assertEqual([r.company for r in rows], [self.a["company"]])  # shop B never got a parcel
        self.assertEqual(rows[0].status, "delivered")

    def test_vendor_user_chooses_a_real_tenant_and_a_tenant_user_cannot(self):
        from rai_commerce_agent.platform_api import _guard

        frappe.set_user("Administrator")
        frappe.form_dict["company"] = self.b["company"]
        try:
            self.assertEqual(_guard.company(), self.b["company"])
            frappe.form_dict["company"] = "No Such Company"
            with self.assertRaises(frappe.DoesNotExistError):
                _guard.company()
            frappe.set_user(self.a["user"])
            frappe.form_dict["company"] = self.b["company"]  # a tenant user's own assignment wins
            self.assertEqual(_guard.company(), self.a["company"])
        finally:
            frappe.form_dict.pop("company", None)
            frappe.set_user("Administrator")

    def test_inbox_search_filters_and_pager_are_per_company(self):
        a, b = self.a, self.b
        c1 = self._extra_conversation(
            a, "Rahim Uddin", "8801711000001", "Do you have blue shirts?", draft=True
        )
        c2 = self._extra_conversation(
            a, "Karim", "8801711000002", "price of the red cap", "human", STAFF["user"]
        )
        self._extra_conversation(b, "Rahim Secret", "8801722000001", "blue shirts for B only")
        frappe.set_user(a["user"])
        names = lambda **kw: {r.name for r in inbox.list_conversations(**kw)}  # noqa: E731
        self.assertEqual(names(q="rahim"), {c1})  # B's "Rahim Secret" never shows
        self.assertEqual(names(q="8801711000002"), {c2})
        self.assertEqual(names(q="blue shirts"), {c1})
        self.assertEqual(names(q="no such thing"), set())
        self.assertEqual(names(q="%"), set())  # a wildcard is text, not a pattern
        self.assertEqual(names(has_draft=1), {c1})
        self.assertEqual(names(state="human"), {c2})
        self.assertEqual(names(assigned_to=STAFF["user"]), {c2})
        self.assertEqual(names(q="rahim", has_draft=1, state="ai"), {c1})
        self.assertEqual(inbox.count_conversations(q="rahim"), 1)
        self.assertEqual(inbox.count_conversations(), len(names()))
        everything = [r.name for r in inbox.list_conversations()]
        paged = []
        for start in range(0, len(everything) + 2, 2):
            paged += [r.name for r in inbox.list_conversations(limit=2, start=start)]
        self.assertEqual(paged, everything)  # pages join up with no gap or repeat
        frappe.set_user(STAFF["user"])
        self.assertEqual({r.name for r in inbox.list_conversations(assigned_to="me")}, {c2})

    def test_assign_conversation_only_to_own_team(self):
        frappe.set_user(self.a["user"])
        self.assertEqual({p["user"] for p in team.list_team()} >= {self.a["user"], STAFF["user"]}, True)
        self.assertNotIn(self.b["user"], {p["user"] for p in team.list_team()})
        result = inbox.assign_conversation(self.conv_a, STAFF["user"])
        self.assertEqual((result["state"], result["assigned_to"]), ("human", STAFF["user"]))
        with self.assertRaises(frappe.ValidationError):
            inbox.assign_conversation(self.conv_a, self.b["user"])  # another company's person
        with self.assertRaises(frappe.ValidationError):
            inbox.assign_conversation(self.conv_a, "nobody@example.com")
        with self.assertRaises(frappe.DoesNotExistError):
            inbox.assign_conversation(self.conv_b, STAFF["user"])  # another company's conversation
        self.assertEqual(inbox.assign_conversation(self.conv_a, None)["assigned_to"], None)
        self.assertEqual(next(p for p in team.list_team() if p["user"] == STAFF["user"])["role"], "user")
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            team.list_team()

    def test_settings_are_admin_only_allow_listed_and_per_company(self):
        frappe.set_user(STAFF["user"])
        with self.assertRaises(frappe.PermissionError):
            owner_settings.get_settings()
        with self.assertRaises(frappe.PermissionError):
            owner_settings.save_settings({"owner_phone": "+8801700000009"})
        frappe.set_user(self.a["user"])
        before_b = frappe.db.get_value(TENANT_SETTINGS, self.b["company"], ["owner_phone", "kill_switch"])
        saved = owner_settings.save_settings(
            {
                "return_policy": "7 days",
                "owner_phone": "+880 1700-000009",
                "default_language": "en",
                "kill_switch": 1,
            }
        )
        self.assertEqual(saved["values"]["return_policy"], "7 days")
        self.assertEqual(saved["values"]["kill_switch"], 1)
        self.assertEqual(
            frappe.db.get_value(TENANT_SETTINGS, self.b["company"], ["owner_phone", "kill_switch"]), before_b
        )
        for bad in (
            {"autonomy_mode": "live"},
            {"daily_ai_budget_micro": 99},
            {"company": self.b["company"]},
            {"owner_phone": "call me"},
            {"default_language": "fr"},
            {"selling_price_list": "Standard Selling"},
            {"return_policy": "x" * 2001},
        ):
            with self.assertRaises(frappe.ValidationError, msg=str(bad)):
                owner_settings.save_settings(bad)
        self.assertEqual(frappe.db.get_value(TENANT_SETTINGS, self.a["company"], "autonomy_mode"), "shadow")
        owner_settings.save_settings({"kill_switch": 0})

    def test_products_list_search_count_and_dry_run_are_per_company(self):
        lists = {}
        for spec in (self.a, self.b):
            name = f"RAI UI List {spec['company']}"
            if not frappe.db.exists("Price List", name):
                frappe.get_doc(
                    {
                        "doctype": "Price List",
                        "price_list_name": name,
                        "currency": "BDT",
                        "selling": 1,
                        "enabled": 1,
                        "rd_company": spec["company"],
                    }  # fmt: skip
                ).insert(ignore_permissions=True)
            frappe.db.set_value(TENANT_SETTINGS, spec["company"], "selling_price_list", name)
            lists[spec["company"]] = name
        codes = ("RAI-UI-A1", "RAI-UI-A2", "RAI-UI-A3", "RAI-UI-B1")
        try:
            rows_a = "item_code,item_name,price\nRAI-UI-A1,Alpha Shirt,100\nRAI-UI-A2,Alpha Cap,200\nRAI-UI-A3,Zulu Shoe,300\n"
            self.assertEqual(import_products(self.a["company"], rows_a).created, 3)
            self.assertEqual(
                import_products(
                    self.b["company"], "item_code,item_name,price\nRAI-UI-B1,Alpha Secret,50\n"
                ).created,
                1,
            )
            frappe.set_user(self.a["user"])
            listed = products.list_products()
            self.assertEqual([p["item_code"] for p in listed], ["RAI-UI-A2", "RAI-UI-A1", "RAI-UI-A3"])
            self.assertEqual(products.count_products(), 3)
            self.assertEqual([p["item_code"] for p in products.list_products(q="shirt")], ["RAI-UI-A1"])
            self.assertEqual(products.count_products(q="alpha"), 2)  # B's "Alpha Secret" is not counted
            self.assertEqual(
                [p["item_code"] for p in products.list_products(limit=2, start=2)], ["RAI-UI-A3"]
            )
            self.assertEqual(listed[2]["price"], 300)
            # a dry run reports, and keeps nothing
            report = app.import_products_csv(
                "item_code,item_name,price\nRAI-UI-A9,New Thing,10\nRAI-UI-A1,Alpha Shirt,150\n,bad,1\n",
                dry_run=1,
            )
            self.assertEqual((report["created"], report["updated"], report["rejected"]), (1, 1, 1))
            self.assertFalse(frappe.db.exists("Item", "RAI-UI-A9"))
            self.assertEqual(products.list_products(q="shirt")[0]["price"], 100)
            frappe.set_user(STAFF["user"])
            self.assertEqual(products.count_products(), 3)  # staff may read
            with self.assertRaises(frappe.PermissionError):
                app.import_products_csv("item_code,item_name,price\nX,Y,1\n", dry_run=1)
        finally:
            frappe.set_user("Administrator")
            frappe.db.delete("Item Price", {"item_code": ("in", codes)})
            for code in (*codes, "RAI-UI-A9"):
                if frappe.db.exists("Item", code):
                    frappe.delete_doc("Item", code, force=True, ignore_permissions=True)
            for spec in (self.a, self.b):
                frappe.db.set_value(TENANT_SETTINGS, spec["company"], "selling_price_list", None)
            for name in lists.values():
                if frappe.db.exists("Price List", name):
                    frappe.delete_doc("Price List", name, force=True, ignore_permissions=True)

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
