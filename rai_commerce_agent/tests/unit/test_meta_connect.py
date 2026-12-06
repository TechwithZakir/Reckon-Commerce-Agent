"""Pure helpers of channels/meta_connect.py: the signed state, the id check and the Page parsing."""

from __future__ import annotations

from rai_commerce_agent.channels import meta_connect as mc

SECRET = "site-key"


def test_state_round_trips_and_names_shop_and_user():
    state = mc.sign_state({"c": "Shop A", "u": "a@x.com"}, SECRET, now=1000)
    data = mc.read_state(state, SECRET, now=1001)
    assert data["c"] == "Shop A" and data["u"] == "a@x.com"


def test_state_altered_expired_or_signed_with_another_key_is_refused():
    state = mc.sign_state({"c": "Shop A", "u": "a@x.com"}, SECRET, now=1000)
    raw, _, mac = state.partition(".")
    assert mc.read_state(raw + "x." + mac, SECRET, now=1001) is None
    assert mc.read_state(state, "other-key", now=1001) is None
    assert mc.read_state(state, SECRET, now=1000 + mc.STATE_TTL + 1) is None
    assert mc.read_state("", SECRET) is None and mc.read_state("garbage", SECRET) is None


def test_ids_must_look_like_meta_ids():
    assert mc.ids_ok("code", "123456789012345", "109876543210987")
    assert not mc.ids_ok("", "123456789012345", "109876543210987")
    assert not mc.ids_ok("code", "abc", "109876543210987")
    assert not mc.ids_ok("code", "123456789012345", "12; drop")
    assert not mc.ids_ok("x" * 501, "123456789012345", "109876543210987")


def test_authorize_url_carries_the_signed_state_and_messaging_scopes():
    url = mc.authorize_url("v99.0", "APPID", "https://x.test/cb", "STATE")
    assert url.startswith("https://www.facebook.com/v99.0/dialog/oauth?")
    assert "client_id=APPID" in url and "state=STATE" in url and "pages_messaging" in url
    assert "pages_manage_posts" not in url  # we do not ask to publish or run ads


def test_pages_become_messenger_and_instagram_connections():
    rows = mc.meta_pages(
        [
            {
                "id": "11",
                "name": "Shop Page",
                "access_token": "t1",
                "tasks": ["MESSAGING"],
                "instagram_business_account": {"id": "22", "username": "shop_ig"},
            },
            {"id": "33", "name": "Viewer only", "access_token": "t3", "tasks": ["ANALYZE"]},
            {"id": "44", "name": "No token"},
            "junk",
        ]
    )
    assert [(r["channel"], r["external_id"], r["display_name"]) for r in rows] == [
        ("messenger", "11", "Shop Page"),
        ("instagram", "22", "shop_ig"),
    ]
    assert rows[0]["token"] == "t1" and rows[1]["token"] == "t1"
