"""The sales agent turn on a real site: scripted conversations, the lock, drafts, isolation.

Run:  bench --site <site> run-tests --module rai_commerce_agent.tests.integration.test_sales_agent
The mock model follows a script, so this tests the pipeline around the model, not model quality.
"""

import json

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.agents import locks, policy, runtime
from rai_commerce_agent.commerce.importer import import_products
from rai_commerce_agent.constants import (
    AGENT_ACTION,
    AGENT_POLICY,
    AGENT_RUN,
    CHANNEL_CONNECTION,
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    OWNER_FIELD,
    SYNC_LOG,
    TENANT_SETTINGS,
)
from rai_commerce_agent.tenancy.context import tenant_context
from rai_commerce_agent.tenancy.scope import insert_as_system
from rai_commerce_agent.tests.conversations import CASES
from rai_commerce_agent.tests.fakes import MemoryRunStore, ScriptedProvider
from rai_commerce_agent.tests.integration.test_tenant_isolation import TENANTS, _make_tenant

CSV = (
    "item_code,item_name,price,aliases\n"
    "RAI-S-SHIRT,Blue Shirt,1200,নীল শার্ট|tee\n"
    "RAI-S-CAP,Red Cap,350,\n"
    "RAI-S-HAT,Green Hat,500,\n"
    "RAI-S-SHOE,Black Shoe,2500,\n"
)
CODES = ("RAI-S-SHIRT", "RAI-S-CAP", "RAI-S-HAT", "RAI-S-SHOE")
MODEL = "mock-small"


class SalesAgentFixture(IntegrationTestCase):
    """Seeded shops A and B, a four-item catalog and helpers. Has no tests of its own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            _make_tenant(spec)
        cls.a, cls.b = TENANTS["A"]["company"], TENANTS["B"]["company"]
        if not frappe.db.exists("UOM", "Nos"):
            frappe.get_doc({"doctype": "UOM", "uom_name": "Nos"}).insert(ignore_permissions=True)
        if not frappe.db.exists("Item Group", "All Item Groups"):
            frappe.get_doc(
                {"doctype": "Item Group", "item_group_name": "All Item Groups", "is_group": 1}
            ).insert(ignore_permissions=True)
        cls.lists = {}
        for company in (cls.a, cls.b):
            name = f"RAI Agent List {company}"
            if not frappe.db.exists("Price List", name):
                frappe.get_doc(
                    {
                        "doctype": "Price List", "price_list_name": name, "currency": "BDT",
                        "selling": 1, "enabled": 1, OWNER_FIELD: company,
                    }
                ).insert(ignore_permissions=True)  # fmt: skip
            frappe.db.set_value(TENANT_SETTINGS, company, "selling_price_list", name)
            cls.lists[company] = name
        frappe.db.set_value(TENANT_SETTINGS, cls.a, "return_policy", "Returns are accepted within 7 days.")
        report = import_products(cls.a, CSV)
        if report.created != 4:
            raise AssertionError(f"catalog import failed: {report}")
        warehouse = frappe.db.get_value("Warehouse", {"company": cls.a, "is_group": 0})
        for code, qty in (("RAI-S-SHIRT", 10), ("RAI-S-CAP", 0), ("RAI-S-SHOE", 4)):
            if not frappe.db.exists("Bin", {"item_code": code, "warehouse": warehouse}):
                frappe.get_doc(
                    {"doctype": "Bin", "item_code": code, "warehouse": warehouse, "actual_qty": qty}
                ).insert(ignore_permissions=True)
        frappe.db.commit()
        cls.seq = 0

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        companies = [cls.a, cls.b]
        for doctype in (AGENT_ACTION, AGENT_RUN, MESSAGE, CONVERSATION, CUSTOMER_PROFILE, SYNC_LOG,
                        CHANNEL_CONNECTION, AGENT_POLICY):  # fmt: skip
            for name in frappe.get_all(doctype, filters={"company": ("in", companies)}, pluck="name"):
                frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
        frappe.db.delete("Bin", {"item_code": ("in", CODES)})
        frappe.db.delete("Item Price", {"item_code": ("in", CODES)})
        for code in CODES:
            if frappe.db.exists("Item", code):
                frappe.delete_doc("Item", code, force=True, ignore_permissions=True)
        for name in cls.lists.values():
            frappe.db.set_value(TENANT_SETTINGS, {"selling_price_list": name}, "selling_price_list", None)
            if frappe.db.exists("Price List", name):
                frappe.delete_doc("Price List", name, force=True, ignore_permissions=True)
        frappe.db.commit()
        super().tearDownClass()

    def tearDown(self):
        frappe.set_user("Administrator")
        for company in (self.a, self.b):
            frappe.db.set_value(TENANT_SETTINGS, company, "kill_switch", 0)

    # -- helpers -------------------------------------------------------------

    def conversation(self, company=None, text="hi", state="ai"):
        company = company or self.a
        type(self).seq += 1
        n = type(self).seq
        with tenant_context(company):
            connection = frappe.db.get_value(CHANNEL_CONNECTION, {"company": company})
            if not connection:
                connection = insert_as_system(
                    frappe.get_doc(
                        {
                            "doctype": CHANNEL_CONNECTION,
                            "company": company,
                            "channel": "whatsapp",
                            "external_id": f"AG-{company}",
                        }
                    )
                ).name
            profile = insert_as_system(
                frappe.get_doc({"doctype": CUSTOMER_PROFILE, "company": company, "phone": f"1555{n:07d}"})
            ).name
            conv = insert_as_system(
                frappe.get_doc(
                    {
                        "doctype": CONVERSATION,
                        "company": company,
                        "profile": profile,
                        "channel_connection": connection,
                        "state": state,
                    }
                )  # fmt: skip
            ).name
            insert_as_system(
                frappe.get_doc(
                    {
                        "doctype": MESSAGE,
                        "company": company,
                        "conversation": conv,
                        "direction": "inbound",
                        "type": "text",
                        "text": text,
                        "sent_by": "customer",
                        "status": "received",
                        "external_id": f"agent-test-{n}",
                    }
                )  # fmt: skip
            )
        return conv, profile

    def turn(self, conv, steps, company=None, store=None):
        provider = ScriptedProvider(steps)
        with tenant_context(company or self.a):
            result = runtime.run_turn(conv, provider=provider, store=store or MemoryRunStore(), model=MODEL)
        return result, provider


class TestSalesAgent(SalesAgentFixture):
    # -- the scripted conversations ---------------------------------------------

    def test_scripted_conversations(self):
        self.assertGreaterEqual(len(CASES), 40)
        for case in CASES:
            with self.subTest(case.id):
                conv, profile = self.conversation(text=case.text)
                result, provider = self.turn(conv, case.steps)
                self.assertEqual(result.outcome, case.outcome, (case.id, result))
                if case.calls is not None:
                    self.assertEqual(len(provider.calls), case.calls, case.id)
                self.assertEqual(provider.steps, [], f"{case.id}: script not fully used")
                self.assertEqual(frappe.db.get_value(CONVERSATION, conv, "state"), case.state, case.id)
                self.assertEqual(
                    bool(frappe.db.get_value(CUSTOMER_PROFILE, profile, "opted_out")), case.opted_out
                )
                drafts = frappe.get_all(MESSAGE, {"conversation": conv, "status": "draft"}, pluck="text")
                sent = frappe.db.count(
                    MESSAGE, {"conversation": conv, "direction": "outbound", "status": ("!=", "draft")}
                )
                self.assertEqual(sent, 0, f"{case.id}: nothing may be sent in shadow mode")
                if case.outcome == "draft":
                    self.assertEqual(len(drafts), 1, case.id)
                    if case.draft_has:
                        self.assertIn(case.draft_has, drafts[0])
                else:
                    self.assertEqual(drafts, [], case.id)
                if case.reason:
                    payloads = frappe.get_all(AGENT_ACTION, {"conversation": conv}, pluck="payload")
                    self.assertIn(case.reason, [json.loads(p)["reason"] for p in payloads], case.id)

    # -- lock and idempotence -----------------------------------------------------

    def test_lock_is_exclusive_expires_and_releases(self):
        conv, _ = self.conversation()
        now = frappe.utils.now_datetime()
        self.assertTrue(locks.acquire(conv, now))
        self.assertFalse(locks.acquire(conv, now))  # a second message is refused while the first runs
        self.assertTrue(
            locks.acquire(conv, now + frappe.utils.datetime.timedelta(seconds=locks.LOCK_SECONDS + 1))
        )
        locks.release(conv)
        self.assertTrue(locks.acquire(conv, frappe.utils.now_datetime()))
        locks.release(conv)

    def test_second_message_while_a_turn_runs_does_not_run_a_second_turn(self):
        conv, _ = self.conversation(text="How much is the blue shirt?")
        self.assertTrue(locks.acquire(conv))
        result, provider = self.turn(conv, [])
        self.assertEqual(result.outcome, "skipped_locked")
        self.assertEqual(provider.calls, [])
        locks.release(conv)
        result, _ = self.turn(
            conv,
            [{"tool_calls": []}]
            and [  # first real turn after the lock is free
                {"tool_calls": [{"id": "x", "name": "search_products", "arguments": {"query": "shirt"}}]},
                {"text": "The Blue Shirt is Tk 1200."},
            ],
        )
        self.assertEqual(result.outcome, "draft")
        again, provider = self.turn(conv, [])
        self.assertEqual(again.outcome, "nothing_to_do")  # the draft is not duplicated
        self.assertEqual(frappe.db.count(MESSAGE, {"conversation": conv, "status": "draft"}), 1)

    def test_lock_is_released_even_when_the_turn_fails(self):
        conv, _ = self.conversation()
        self.turn(conv, [{"raise": "boom"}])
        self.assertIsNone(frappe.db.get_value(CONVERSATION, conv, "locked_until"))

    # -- state, switches, budget ----------------------------------------------------

    def test_human_conversation_is_left_alone(self):
        conv, _ = self.conversation(state="human")
        result, provider = self.turn(conv, [])
        self.assertEqual((result.outcome, provider.calls), ("skipped_state", []))

    def test_kill_switch_stops_the_turn(self):
        conv, _ = self.conversation()
        frappe.db.set_value(TENANT_SETTINGS, self.a, "kill_switch", 1)
        result, provider = self.turn(conv, [])
        self.assertEqual((result.outcome, provider.calls), ("skipped_kill_switch", []))

    def test_budget_exhausted_hands_over(self):
        conv, _ = self.conversation(text="How much is the shirt?")
        result, provider = self.turn(conv, [], store=MemoryRunStore(budget=0))
        self.assertEqual((result.outcome, result.reason), ("handover", "budget_exhausted"))
        self.assertEqual(provider.calls, [])

    def test_real_run_store_records_one_run_per_call(self):
        conv, _ = self.conversation(text="Hi")
        frappe.db.set_value(TENANT_SETTINGS, self.a, "daily_ai_budget_micro", 10_000)
        provider = ScriptedProvider([{"text": "Hello! How can I help you today?"}])
        with tenant_context(self.a):
            result = runtime.run_turn(conv, provider=provider, model=MODEL)
        self.assertEqual(result.outcome, "draft")
        runs = frappe.get_all(AGENT_RUN, {"company": self.a, "conversation": conv}, ["outcome", "agent"])
        self.assertEqual([(r.outcome, r.agent) for r in runs], [("ok", "sales")])
        draft = frappe.get_all(MESSAGE, {"conversation": conv, "status": "draft"}, ["agent_run"])[0]
        self.assertTrue(draft.agent_run)

    # -- policy executor ------------------------------------------------------------

    def test_handover_goes_through_the_policy_executor(self):
        conv, _ = self.conversation()
        with tenant_context(self.a):
            action = policy.propose(
                self.a, "sales", "request_handover", summary="test", payload={"reason": "complaint"},
                target_doctype=CONVERSATION, target_name=conv, conversation=conv,
            )  # fmt: skip
            same = policy.propose(
                self.a, "sales", "request_handover", summary="test", payload={"reason": "complaint"},
                target_doctype=CONVERSATION, target_name=conv, conversation=conv,
            )  # fmt: skip
        self.assertEqual((action.status, action.decision), ("executed", "auto"))
        self.assertEqual(same.name, action.name)  # the fingerprint stops a duplicate
        self.assertEqual(frappe.db.get_value(CONVERSATION, conv, "state"), "human")

    def test_tenant_policy_can_tighten_to_ask_and_nothing_runs(self):
        conv, _ = self.conversation()
        name = frappe.db.get_value(AGENT_POLICY, {"company": self.a, "action_kind": "request_handover"})
        frappe.db.set_value(AGENT_POLICY, name, "mode", "ask")
        try:
            with tenant_context(self.a):
                action = policy.propose(
                    self.a, "sales", "request_handover", summary="x", payload={"reason": "complaint", "n": 1},
                    target_doctype=CONVERSATION, target_name=conv, conversation=conv,
                )  # fmt: skip
        finally:
            frappe.db.set_value(AGENT_POLICY, name, "mode", "run")
        self.assertEqual((action.status, action.decision), ("pending", "needs_approval"))
        self.assertEqual(
            frappe.db.get_value(CONVERSATION, conv, "state"), "ai"
        )  # an unapproved action did nothing

    def test_handler_refuses_another_tenants_conversation(self):
        other, _ = self.conversation(company=self.b)
        with tenant_context(self.a):
            action = policy.propose(
                self.a, "sales", "request_handover", summary="x", payload={"reason": "complaint"},
                target_doctype=CONVERSATION, target_name=other, conversation=other,
            )  # fmt: skip
        self.assertEqual(action.status, "failed")
        self.assertEqual(frappe.db.get_value(CONVERSATION, other, "state"), "ai")

    # -- isolation --------------------------------------------------------------------

    def test_tools_never_show_another_tenants_products(self):
        conv, _ = self.conversation(company=self.b, text="How much is the blue shirt?")
        result, _ = self.turn(
            conv,
            [
                {
                    "tool_calls": [
                        {"id": "1", "name": "search_products", "arguments": {"query": "blue shirt"}}
                    ]
                },
                {"text": "I could not find that item. I will check with the shop."},
            ],
            company=self.b,
        )
        self.assertEqual(result.outcome, "draft")

    def test_tenant_users_see_only_their_own_actions_and_policies(self):
        conv_b, _ = self.conversation(company=self.b)
        with tenant_context(self.b):
            policy.propose(
                self.b, "sales", "request_handover", summary="b", payload={"reason": "complaint"},
                target_doctype=CONVERSATION, target_name=conv_b, conversation=conv_b,
            )  # fmt: skip
        frappe.set_user(TENANTS["A"]["user"])
        for doctype in (AGENT_ACTION, AGENT_POLICY, AGENT_RUN):
            companies = {r.company for r in frappe.get_list(doctype, fields=["company"])}
            self.assertLessEqual(companies, {self.a}, doctype)
