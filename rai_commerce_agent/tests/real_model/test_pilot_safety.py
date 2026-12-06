"""Pilot safety checks, end to end on a site, with the real run store (budget read from the database).

Modes (environment variable ``RAI_PILOT_SAFETY``):
  mock  a scripted model stands in; proves the checks and this test. Free.
  real  the provider in RAI Platform Settings answers (spends a little money; needs key and prices).
  unset skipped.

    RAI_PILOT_SAFETY=mock bench --site <site> run-tests --module rai_commerce_agent.tests.real_model.test_pilot_safety
    RAI_PILOT_SAFETY=real bench --site <site> run-tests --module rai_commerce_agent.tests.real_model.test_pilot_safety

Checks: the kill switch stops a turn before any model call; a used-up budget hands over; an opt-out word
stops everything; an unedited approval sends exactly the draft; an edited approval keeps the original text.
WhatsApp is never contacted: the sender gets a fake client.
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

import frappe

from rai_commerce_agent.agents import runtime
from rai_commerce_agent.agents.llm_gateway import FrappeRunStore, ProviderNotConfigured
from rai_commerce_agent.agents.providers import config as provider_config
from rai_commerce_agent.constants import (
    AGENT_RUN,
    CHANNEL_CONNECTION,
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    TENANT_SETTINGS,
)
from rai_commerce_agent.platform_api import inbox
from rai_commerce_agent.tenancy.context import tenant_context
from rai_commerce_agent.tests.fakes import FakeGraphClient, ScriptedProvider
from rai_commerce_agent.tests.integration.test_sales_agent import MODEL, SalesAgentFixture
from rai_commerce_agent.tests.integration.test_tenant_isolation import TENANTS

MODE = os.environ.get("RAI_PILOT_SAFETY")
PRICE_STEPS = [
    {"tool_calls": [{"id": "t1", "name": "search_products", "arguments": {"query": "blue shirt"}}]},
    {"text": "The Blue Shirt is Tk 1200 and it is in stock."},
]


class UniqueIdGraphClient(FakeGraphClient):
    """The provider message id is unique in the database, so every fake send needs its own."""

    def send(self, **kwargs) -> str:
        super().send(**kwargs)
        return f"wamid.SAFETY{frappe.generate_hash(length=10)}"


@unittest.skipUnless(MODE in ("mock", "real"), "set RAI_PILOT_SAFETY=mock or real")
class TestPilotSafety(SalesAgentFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if MODE == "real":
            try:
                provider_config.load()
            except ProviderNotConfigured as exc:
                raise unittest.SkipTest(f"provider not configured: {exc}") from exc

    def tearDown(self):
        frappe.db.set_value(TENANT_SETTINGS, self.a, "daily_ai_budget_micro", 0)
        super().tearDown()

    def provider(self, steps):
        return ScriptedProvider(steps) if MODE == "mock" else None

    def run_turn(self, conv, steps=None):
        kwargs = {"provider": self.provider(steps or []), "model": MODEL if MODE == "mock" else None}
        with tenant_context(self.a):
            return runtime.run_turn(conv, **kwargs)

    def runs(self, conv):
        return frappe.db.count(AGENT_RUN, {"conversation": conv})

    def draft_for(self, text="How much is the blue shirt?"):
        frappe.db.set_value(TENANT_SETTINGS, self.a, "daily_ai_budget_micro", 50_000_000)
        conv, _ = self.conversation(text=text)
        now = frappe.utils.now_datetime()  # the customer wrote just now, so the 24-hour window is open
        frappe.db.set_value(
            CONVERSATION,
            conv,
            {"last_inbound_at": now, "window_expires_at": frappe.utils.add_to_date(now, hours=24)},
        )
        connection = frappe.db.get_value(CONVERSATION, conv, "channel_connection")
        frappe.db.set_value(CHANNEL_CONNECTION, connection, "status", "connected")  # the sender needs it
        result = self.run_turn(conv, PRICE_STEPS)
        self.assertEqual(result.outcome, "draft", result)
        return conv, result.message

    def approve(self, message, text=None):
        client = UniqueIdGraphClient()
        frappe.set_user(TENANTS["A"]["user"])
        try:
            with mock.patch("rai_commerce_agent.channels.graph_client.GraphClient", return_value=client):
                result = inbox.approve_draft(message, text)
        finally:
            frappe.set_user("Administrator")
        return result, client

    # -- the checks ---------------------------------------------------------------

    def test_kill_switch_stops_the_turn_before_any_model_call(self):
        conv, _ = self.conversation(text="How much is the blue shirt?")
        frappe.db.set_value(TENANT_SETTINGS, self.a, "kill_switch", 1)
        self.assertEqual(self.run_turn(conv).outcome, "skipped_kill_switch")
        self.assertEqual(self.runs(conv), 0)
        self.assertEqual(frappe.db.count(MESSAGE, {"conversation": conv, "direction": "outbound"}), 0)

    def test_used_up_budget_hands_over_and_blocked_calls_are_recorded(self):
        # Other tests may have spent today already: leave exactly one unit, so one call is allowed
        spent = FrappeRunStore().spent_today(self.a, frappe.utils.now_datetime())
        frappe.db.set_value(TENANT_SETTINGS, self.a, "daily_ai_budget_micro", spent + 1)
        conv, _ = self.conversation(text="How much is the blue shirt?")
        first = self.run_turn(conv, PRICE_STEPS)
        # one call is allowed (nothing spent yet); its real cost then exceeds the 1-unit budget
        self.assertEqual((first.outcome, first.reason), ("handover", "budget_exhausted"))
        self.assertGreaterEqual(self.runs(conv), 2)
        outcomes = frappe.get_all(AGENT_RUN, {"conversation": conv}, pluck="outcome")
        self.assertIn("ok", outcomes)
        self.assertIn("blocked_budget", outcomes)
        self.assertGreater(
            sum(c or 0 for c in frappe.get_all(AGENT_RUN, {"conversation": conv}, pluck="cost_micro")),
            0,
            "the call had no cost",
        )
        self.assertEqual(frappe.db.count(MESSAGE, {"conversation": conv, "status": "draft"}), 0)

    def test_opt_out_word_stops_everything(self):
        conv, profile = self.conversation(text="stop")
        self.assertEqual(self.run_turn(conv).outcome, "opted_out")
        self.assertTrue(frappe.db.get_value(CUSTOMER_PROFILE, profile, "opted_out"))
        self.assertEqual(self.runs(conv), 0)
        self.assertEqual(frappe.db.count(MESSAGE, {"conversation": conv, "direction": "outbound"}), 0)

    def test_unedited_approval_sends_exactly_the_draft(self):
        conv, draft = self.draft_for()
        text = frappe.db.get_value(MESSAGE, draft, "text")
        result, client = self.approve(draft)
        self.assertTrue(result["sent"], result)
        self.assertEqual([m["content"] for m in client.sent], [text])
        row = frappe.db.get_value(MESSAGE, draft, ["status", "draft_edited", "approved_by"], as_dict=True)
        self.assertEqual((row.status, row.draft_edited), ("approved", 0))
        self.assertTrue(row.approved_by)

    def test_edited_approval_sends_the_edit_and_keeps_the_original(self):
        conv, draft = self.draft_for()
        original = frappe.db.get_value(MESSAGE, draft, "text")
        result, client = self.approve(draft, original + " Thank you!")
        self.assertTrue(result["sent"], result)
        self.assertEqual([m["content"] for m in client.sent], [original + " Thank you!"])
        row = frappe.db.get_value(MESSAGE, draft, ["original_text", "draft_edited"], as_dict=True)
        self.assertEqual((row.original_text, row.draft_edited), (original, 1))

    def test_nothing_reaches_the_customer_without_an_approval(self):
        conv, _ = self.draft_for()
        sent = frappe.db.count(
            MESSAGE, {"conversation": conv, "direction": "outbound", "status": ("not in", ("draft",))}
        )
        self.assertEqual(sent, 0)
