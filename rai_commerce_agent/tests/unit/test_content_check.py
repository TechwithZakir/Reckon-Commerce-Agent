from rai_commerce_agent.agents.content_check import check

SHIRT = {
    "tool": "search_products",
    "result": {
        "matches": [
            {
                "item_code": "S1",
                "name": "Blue Shirt",
                "price": 1200.0,
                "currency": "BDT",
                "availability": "in_stock",
                "available_qty": 10.0,
            }
        ]
    },
}
CAP = {
    "tool": "get_product",
    "result": {
        "product": {
            "item_code": "C1",
            "name": "Red Cap",
            "price": 350.0,
            "currency": "BDT",
            "availability": "out_of_stock",
            "available_qty": 0.0,
        }
    },
}
HAT = {
    "tool": "get_product",
    "result": {
        "product": {
            "item_code": "H1",
            "name": "Hat",
            "price": None,
            "currency": None,
            "availability": "no_stock_record",
            "available_qty": 0.0,
        }
    },
}
QUOTE = {"tool": "quote_cart", "result": {"lines": [{"item_code": "S1", "qty": 2, "unit_price": 1200.0, "line_total": 2400.0}], "total": 2400.0}}  # fmt: skip


def ok(draft, *facts):
    return check(draft, list(facts)).ok


def test_price_from_a_tool_passes_in_every_format():
    for text in ("The Blue Shirt is Tk 1200.", "দাম ১২০০ টাকা", "৳1,200 only", "1200 BDT", "1200 taka"):
        assert ok(text, SHIRT), text


def test_invented_price_is_rejected():
    for text in ("It costs 999 taka", "Tk 1300", "৳ ১১০০", "just 1199 BDT"):
        assert not ok(text, SHIRT), text


def test_price_with_no_tool_result_is_rejected():
    assert not ok(
        "It is 500 taka",
    )


def test_total_and_line_total_from_quote_pass():
    assert ok("Two shirts come to Tk 2400.", QUOTE)
    assert not ok("Two shirts come to Tk 2300.", QUOTE)


def test_stock_quantity_must_match():
    assert ok("We have 10 pieces left.", SHIRT)
    assert not ok("We have 12 pieces left.", SHIRT)
    assert not ok("মাত্র ৫ টি আছে", SHIRT)


def test_availability_claims_must_match_tools():
    assert ok("Yes, the Blue Shirt is in stock.", SHIRT)
    assert not ok("Yes, the Red Cap is in stock.", CAP)
    assert ok("Sorry, the Red Cap is out of stock.", CAP)
    assert not ok("Sorry, the Blue Shirt is out of stock.", SHIRT)
    assert ok("Sorry, that is not available right now.", HAT)


def test_availability_claim_without_any_tool_is_rejected():
    assert not ok("Yes it is available")
    assert not ok("স্টকে আছে")
    assert not ok("sold out")


def test_plain_reply_without_figures_passes():
    assert ok("I will check with the shop and come back to you.")
    assert ok("আমি দোকানে জেনে আপনাকে জানাচ্ছি।")


def test_unrelated_numbers_are_not_treated_as_prices():
    assert ok("Your reference is 4521 and we are open until 9.")
