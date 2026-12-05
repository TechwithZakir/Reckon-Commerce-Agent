"""Send body and error handling, per docs/meta-whatsapp.md. Responses are doc-shaped, not recorded."""

from __future__ import annotations

import frappe
import pytest

from rai_commerce_agent.channels import graph_client as gc


def err(code, details="x", status=400):
    return status, {
        "error": {"message": "m", "type": "OAuthException", "code": code, "error_data": {"details": details}}
    }


def test_text_body_has_recipient_type():
    assert gc.build_body("15550000002", "text", "hi") == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "15550000002",
        "type": "text",
        "text": {"body": "hi"},
    }


def test_template_body_passes_components():
    comps = [{"type": "body", "parameters": [{"type": "text", "text": "Rina"}]}]
    body = gc.build_body("1", "template", "", {"name": "hello", "language": "en_US", "components": comps})
    assert body["template"] == {"name": "hello", "language": {"code": "en_US"}, "components": comps}
    plain = gc.build_body("1", "template", "", {"name": "hello", "language": "en_US"})
    assert "components" not in plain["template"]


def test_error_keeps_code_and_details_only():
    e = gc.parse_error(*err(131047, "More than 24 hours"))
    assert (e.code, e.outside_window, e.retryable) == (131047, True, False)
    assert "131047" in str(e) and "More than 24 hours" in str(e)
    assert gc.parse_error(*err(190)).needs_new_token
    assert gc.parse_error(*err(131050)).do_not_contact
    assert gc.parse_error(*err(130429)).retryable
    assert str(gc.parse_error(502, "<html>")) == "Graph API returned 502"
    assert gc.parse_error(502, None).retryable


def test_success_needs_a_message_id():
    assert gc.parse_success({"messages": [{"id": "wamid.1"}]}) == "wamid.1"
    with pytest.raises(gc.GraphError):
        gc.parse_success({"messages": []})


class Posts:
    def __init__(self, *results):
        self.results, self.calls = list(results), 0

    def __call__(self, url, token, body):
        self.calls += 1
        return self.results.pop(0)


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(frappe.db, "get_single_value", lambda *a: "v27.0", raising=False)
    doc = type("D", (), {"get_password": lambda self, f, raise_exception=True: "tok"})()
    monkeypatch.setattr(frappe, "get_doc", lambda *a: doc, raising=False)


def send(post):
    client = gc.GraphClient(post=post, sleep=lambda s: None)
    return client.send(phone_number_id="P", connection="C", to="1", kind="text", content="hi")


def test_retry_once_on_wait_and_retry_code(configured):
    post = Posts(err(130429, status=429), (200, {"messages": [{"id": "wamid.9"}]}))
    assert send(post) == "wamid.9" and post.calls == 2


def test_no_retry_for_window_error_and_one_retry_only(configured):
    post = Posts(err(131047))
    with pytest.raises(gc.GraphError) as exc:
        send(post)
    assert exc.value.outside_window and post.calls == 1
    post = Posts(err(130429), err(130429))
    with pytest.raises(gc.GraphError):
        send(post)
    assert post.calls == 2


def test_missing_version_or_token_refuses(monkeypatch):
    monkeypatch.setattr(frappe.db, "get_single_value", lambda *a: "", raising=False)
    with pytest.raises(gc.GraphNotConfigured):
        send(Posts())
