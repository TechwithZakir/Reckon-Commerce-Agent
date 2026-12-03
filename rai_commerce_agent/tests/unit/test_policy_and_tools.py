import frappe
import pytest

from rai_commerce_agent.agents import policy
from rai_commerce_agent.agents.runtime import asks_for_human, is_opt_out
from rai_commerce_agent.agents.tools import registry
from rai_commerce_agent.agents.tools.sales_tools import compute_quote


def test_decide_run_ask_block_and_limit():
    assert policy.decide("run", {}, 0).decision == policy.AUTO
    assert policy.decide("ask", {}, 0).decision == policy.NEEDS_APPROVAL
    assert policy.decide("block", {}, 0).decision == policy.BLOCKED
    assert policy.decide("run", {"max_daily_count": 3}, 3).decision == policy.BLOCKED
    assert policy.decide("run", {"max_daily_count": 3}, 2).decision == policy.AUTO


def test_fingerprint_is_stable_and_sensitive():
    a = policy.fingerprint("Acme", "k", "Conv", "C1", {"a": 1, "b": 2})
    assert a == policy.fingerprint("Acme", "k", "Conv", "C1", {"b": 2, "a": 1})
    assert a != policy.fingerprint("Other", "k", "Conv", "C1", {"a": 1, "b": 2})
    assert a != policy.fingerprint("Acme", "k", "Conv", "C2", {"a": 1, "b": 2})


def test_policy_cannot_be_looser_than_the_floor_or_unknown():
    with pytest.raises(frappe.ValidationError):
        policy.validate_policy_row("sales", "request_handover", "run", {"max_daily_count": 10**6})
    with pytest.raises(frappe.ValidationError):
        policy.validate_policy_row("sales", "refund_everything", "run", {})
    policy.validate_policy_row(
        "sales", "request_handover", "ask", {"max_daily_count": 5}
    )  # tightening is fine


def test_registry_rejects_unknown_tool_and_bad_arguments():
    ctx = registry.ToolContext("Acme", "C1")
    with pytest.raises(registry.ToolError):
        registry.call("create_order_draft", {}, ctx)  # out of scope: not registered
    with pytest.raises(registry.ToolError):
        registry.call("search_products", {}, ctx)
    with pytest.raises(registry.ToolError):
        registry.call("search_products", {"query": 5}, ctx)
    with pytest.raises(registry.ToolError):
        registry.call("search_products", {"query": "x", "extra": 1}, ctx)
    with pytest.raises(registry.ToolError):
        registry.call("search_products", {"query": "x" * 1000}, ctx)


def test_no_order_or_refund_tools_exist():
    forbidden = {"create_order_draft", "confirm_order", "create_refund_request", "propose_discount"}
    assert not forbidden & set(registry.REGISTRY)


def test_compute_quote_total_and_problems():
    lines = [
        {"item_code": "A", "qty": 2, "price": 100.0, "availability": "in_stock", "available_qty": 5.0},
        {"item_code": "B", "qty": 1, "price": 50.0, "availability": "out_of_stock", "available_qty": 0.0},
        {"item_code": "C", "qty": 9, "price": 10.0, "availability": "in_stock", "available_qty": 3.0},
        {"item_code": "D", "qty": 1, "price": None, "availability": "in_stock", "available_qty": 3.0},
    ]
    quote = compute_quote(lines)
    assert quote["total"] == 200.0 and quote["delivery_fee"] is None
    assert len(quote["problems"]) == 3


@pytest.mark.parametrize("text", ["STOP", " stop ", "Unsubscribe", "বন্ধ করুন", "থামুন"])
def test_opt_out_words(text):
    assert is_opt_out(text)


@pytest.mark.parametrize("text", ["please stop the order", "cancel my order", "I want to buy", ""])
def test_ordinary_text_is_not_opt_out(text):
    assert not is_opt_out(text)


@pytest.mark.parametrize(
    "text", ["Can I talk to a human?", "I want to speak to someone", "কারো সাথে কথা বলতে চাই"]
)
def test_asks_for_human(text):
    assert asks_for_human(text)


def test_normal_questions_do_not_ask_for_human():
    assert not asks_for_human("How much is the blue shirt?")
