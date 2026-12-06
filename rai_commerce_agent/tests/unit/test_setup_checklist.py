from rai_commerce_agent.platform_api.setup import build_checklist

READY = {
    "connection_status": "connected",
    "webhook_subscribed": 1,
    "products": 12,
    "price_list": "Standard Selling",
    "return_policy": "7 days",
    "delivery_policy": "2 days",
    "payment_policy": "COD",
    "owner_phone": "+8801700000000",
    "budget_micro": 500000,
    "queue_state": "ok",
}


def done(facts):
    return {i["key"]: i["done"] for i in build_checklist(facts)}


def test_everything_ready():
    assert all(done(READY).values())


def test_empty_shop_has_nothing_done():
    assert not any(done({}).values())


def test_each_step_flips_on_its_own_fact():
    for fact, key in [
        ("connection_status", "whatsapp_connected"),
        ("webhook_subscribed", "webhook_subscribed"),
        ("products", "products_loaded"),
        ("price_list", "price_list"),
        ("owner_phone", "owner_phone"),
        ("budget_micro", "budget"),
        ("queue_state", "queue_worker"),
    ]:
        flags = done({**READY, fact: None})
        assert flags.pop(key) is False and all(flags.values()), key


def test_pending_connection_is_not_connected():
    assert done({**READY, "connection_status": "pending"})["whatsapp_connected"] is False


def test_policies_name_what_is_missing_and_blank_counts_as_missing():
    items = {i["key"]: i for i in build_checklist({**READY, "delivery_policy": "  ", "payment_policy": None})}
    assert items["policies"]["done"] is False
    assert items["policies"]["detail"] == "delivery_policy,payment_policy"


def test_queue_fallback_counts_as_working_stale_does_not():
    assert done({**READY, "queue_state": "fallback"})["queue_worker"] is True
    assert done({**READY, "queue_state": "stale"})["queue_worker"] is False
