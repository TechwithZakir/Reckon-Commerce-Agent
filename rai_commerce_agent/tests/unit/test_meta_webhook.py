"""Webhook logic that needs no site: signature, parsing, and the 403 / unknown-asset / duplicate paths."""

from __future__ import annotations

import hashlib
import hmac
import json
import types
from pathlib import Path

import frappe
import pytest

from rai_commerce_agent.channels import meta_webhook as mw

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "meta"
SECRET = "test-app-secret"


def _sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


@pytest.fixture
def spies(monkeypatch):
    """Replace secrets and storage with spies; ``calls`` lists every event the handler tried to store."""
    calls: list = []
    monkeypatch.setattr(mw, "_secret", lambda fieldname: SECRET)
    monkeypatch.setattr(mw, "_store_event", lambda event: calls.append(event))
    return calls


# --- signature -------------------------------------------------------------------------------


def test_valid_signature_passes():
    body = b'{"a": 1}'
    assert mw.signature_is_valid(body, _sign(body), SECRET)


@pytest.mark.parametrize("header", [None, "", "sha256=", "sha256=deadbeef", "md5=abc", "abc"])
def test_bad_or_missing_signature_fails(header):
    assert not mw.signature_is_valid(b"{}", header, SECRET)


def test_signature_over_a_different_body_fails():
    assert not mw.signature_is_valid(b'{"a": 2}', _sign(b'{"a": 1}'), SECRET)


def test_no_secret_means_invalid_even_with_a_matching_looking_header():
    body = b"{}"
    assert not mw.signature_is_valid(body, _sign(body, ""), "")
    assert not mw.signature_is_valid(body, _sign(body, ""), None)


# --- parsing ---------------------------------------------------------------------------------


def test_parses_a_text_message():
    events = mw.parse_whatsapp(json.loads(_fixture("whatsapp_text_message.json")))
    assert events == [
        mw.InboundMessage(
            asset_id="SYNTHETIC-PHONE-1",
            external_id="wamid.SYNTHETIC1",
            sender="15550000002",
            sender_name="Test Customer",
            type="text",
            text="Do you have this in blue?",
        )
    ]


def test_parses_a_delivery_receipt():
    events = mw.parse_whatsapp(json.loads(_fixture("whatsapp_status.json")))
    assert events == [mw.StatusUpdate("SYNTHETIC-PHONE-1", "wamid.SYNTHETIC-OUT1", "delivered", None)]


def _events(name):
    return mw.parse_whatsapp(json.loads(_fixture(name)))


def test_button_and_list_taps_keep_the_words_the_customer_chose():
    (button,) = _events("whatsapp_button_reply.json")
    assert (button.type, button.text) == ("button", "Yes please")
    (row,) = _events("whatsapp_interactive_reply.json")
    assert (row.type, row.text) == ("interactive", "Blue kurti")


def test_image_has_no_text_and_keeps_its_type():
    (image,) = _events("whatsapp_image_message.json")
    assert (image.type, image.text) == ("image", None)


def test_failed_status_keeps_code_and_title():
    (status,) = _events("whatsapp_status_failed.json")
    assert (status.status, status.error) == ("failed", "131047: Re-engagement message")


def test_played_voice_note_counts_as_read_and_needs_no_recipient_id():
    (status,) = _events("whatsapp_status_played.json")
    assert status.status == "read"


def test_unknown_shapes_are_skipped_not_fatal():
    assert mw.parse_whatsapp({}) == []
    assert mw.parse_whatsapp({"entry": [{"changes": [{"value": {"messages": [{"id": "x"}]}}]}]}) == []


# --- POST handling ---------------------------------------------------------------------------


def test_bad_signature_returns_403_and_stores_nothing(spies):
    body = _fixture("whatsapp_text_message.json")
    response = mw.handle_post(body, _sign(body, "wrong-secret"))
    assert response.status_code == 403
    assert spies == []


def test_missing_signature_returns_403_and_stores_nothing(spies):
    response = mw.handle_post(_fixture("whatsapp_text_message.json"), None)
    assert response.status_code == 403
    assert spies == []


def test_body_is_not_parsed_before_the_signature_is_checked(spies, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("parsed before verifying")

    monkeypatch.setattr(mw.json, "loads", boom)
    assert mw.handle_post(b"not json", "sha256=00").status_code == 403


def test_valid_signature_stores_the_event(spies):
    body = _fixture("whatsapp_text_message.json")
    assert mw.handle_post(body, _sign(body)).status_code == 200
    assert [e.external_id for e in spies] == ["wamid.SYNTHETIC1"]


def test_other_objects_are_acknowledged_and_ignored(spies):
    body = b'{"object": "page", "entry": []}'
    assert mw.handle_post(body, _sign(body)).status_code == 200
    assert spies == []


def test_unparseable_json_with_a_valid_signature_is_400(spies):
    body = b"not json"
    assert mw.handle_post(body, _sign(body)).status_code == 400


def test_a_failing_event_returns_500_so_meta_retries(monkeypatch):
    monkeypatch.setattr(mw, "_secret", lambda fieldname: SECRET)
    monkeypatch.setattr(mw, "_store_event", lambda event: (_ for _ in ()).throw(RuntimeError("db down")))
    monkeypatch.setattr(frappe, "db", types.SimpleNamespace(rollback=lambda **k: None), raising=False)
    body = _fixture("whatsapp_text_message.json")
    assert mw.handle_post(body, _sign(body)).status_code == 500


# --- unknown asset and duplicates ------------------------------------------------------------


def test_unknown_asset_is_dropped_with_200_and_stores_nothing(monkeypatch):
    stored = []
    monkeypatch.setattr(mw, "_secret", lambda fieldname: SECRET)
    monkeypatch.setattr(frappe, "db", types.SimpleNamespace(get_value=lambda *a, **k: None), raising=False)
    monkeypatch.setattr(mw, "_store_message", lambda *a: stored.append(a))
    monkeypatch.setattr(mw, "_apply_status", lambda *a: stored.append(a))
    body = _fixture("whatsapp_text_message.json")
    assert mw.handle_post(body, _sign(body)).status_code == 200
    assert stored == []


def test_duplicate_external_id_is_not_stored_again(monkeypatch):
    """The first check in _store_message is the idempotency check; a known id stops everything."""
    touched = []
    db = types.SimpleNamespace(exists=lambda doctype, filters=None: True)
    monkeypatch.setattr(frappe, "db", db, raising=False)
    monkeypatch.setattr(mw, "_get_or_create_profile", lambda *a: touched.append("profile"))
    monkeypatch.setattr(mw, "_get_or_create_conversation", lambda *a: touched.append("conversation"))
    event = mw.parse_whatsapp(json.loads(_fixture("whatsapp_text_message.json")))[0]
    mw._store_message(types.SimpleNamespace(company="Acme", name="whatsapp-1"), event)
    assert touched == []


# --- GET verification ------------------------------------------------------------------------


def test_verification_echoes_the_challenge(monkeypatch):
    monkeypatch.setattr(mw, "_secret", lambda fieldname: "verify-me")
    response = mw._verify_subscription(
        {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "12345"}
    )
    assert (response.status_code, response.get_data(as_text=True)) == (200, "12345")


@pytest.mark.parametrize(
    "args",
    [
        {"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"},
        {"hub.mode": "unsubscribe", "hub.verify_token": "verify-me", "hub.challenge": "1"},
        {"hub.challenge": "1"},
    ],
)
def test_verification_refuses_a_wrong_token_or_mode(monkeypatch, args):
    monkeypatch.setattr(mw, "_secret", lambda fieldname: "verify-me")
    assert mw._verify_subscription(args).status_code == 403


def test_verification_refuses_when_no_token_is_configured(monkeypatch):
    monkeypatch.setattr(mw, "_secret", lambda fieldname: None)
    assert (
        mw._verify_subscription(
            {"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"}
        ).status_code
        == 403
    )
