"""Client for Meta's Graph API send endpoint. Only ``channels/sender.py`` uses it.

Request and error shapes follow docs/meta-whatsapp.md (read from Meta's WhatsApp Cloud API docs on
2026-12-03). Not yet exercised against a real number: the first live send is the check. It refuses to run
until the Graph API version is set in RAI Platform Settings, so nothing is sent by accident.
"""

from __future__ import annotations

import time

import frappe

from rai_commerce_agent.constants import CHANNEL_CONNECTION, PLATFORM_SETTINGS

TIMEOUT_SECONDS = 10
RETRY_WAIT_SECONDS = 1  # one bounded retry; the docs' 4^X backoff starts at 4^0 = 1 second

# Error codes from Meta's error-codes page. "Wait and retry" ones get one retry; the rest never do.
RETRYABLE_CODES = {2, 4, 80007, 130429, 131000, 131016, 131056}
TOKEN_CODES = {0, 190, 200}
WINDOW_CODE = 131047
DO_NOT_CONTACT_CODES = {130403, 131050}  # business blocked the user / user stopped marketing messages


class GraphError(Exception):
    """A send failed. ``code`` is Meta's ``error.code`` when there was one."""

    def __init__(self, message: str, code: int | None = None, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.status = status

    @property
    def retryable(self) -> bool:
        if self.code is not None:
            return self.code in RETRYABLE_CODES
        return self.status is not None and (self.status == 429 or self.status >= 500)

    @property
    def needs_new_token(self) -> bool:
        return self.code in TOKEN_CODES

    @property
    def outside_window(self) -> bool:
        return self.code == WINDOW_CODE

    @property
    def do_not_contact(self) -> bool:
        return self.code in DO_NOT_CONTACT_CODES


class GraphNotConfigured(GraphError):
    pass


def build_body(to: str, kind: str, content: str, template: dict | None = None) -> dict:
    body: dict = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to}
    if kind == "template":
        tpl = {"name": template["name"], "language": {"code": template["language"]}}
        if template.get("components"):
            tpl["components"] = template["components"]
        body.update({"type": "template", "template": tpl})
    else:
        body.update({"type": "text", "text": {"body": content}})
    return body


def parse_error(status: int, data) -> GraphError:
    """Turn an error response into a GraphError. Only Meta's code and message are kept, never the token."""
    err = (data or {}).get("error") if isinstance(data, dict) else None
    if not isinstance(err, dict):
        return GraphError(f"Graph API returned {status}", status=status)
    code = err.get("code")
    detail = (err.get("error_data") or {}).get("details") or err.get("message") or ""
    text = f"{code}: {detail}" if code is not None else str(detail)
    return GraphError(f"Graph API {status} {text}".strip()[:300], code=code, status=status)


def parse_success(data) -> str:
    messages = (data or {}).get("messages") if isinstance(data, dict) else None
    if not messages or not messages[0].get("id"):
        raise GraphError("Graph API reply had no message id")
    return messages[0]["id"]


def _post(url: str, token: str, body: dict):
    import requests

    try:
        response = requests.post(
            url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT_SECONDS
        )
    except requests.RequestException as exc:  # no URL or headers in the message
        raise GraphError(f"Graph API unreachable ({type(exc).__name__})") from None
    try:
        data = response.json()
    except ValueError:
        data = None
    return response.status_code, data


class GraphClient:
    def __init__(self, post=_post, sleep=time.sleep):
        self._post, self._sleep = post, sleep

    def send(
        self,
        *,
        phone_number_id: str,
        connection: str,
        to: str,
        kind: str,
        content: str,
        template: dict | None = None,
    ) -> str:
        version = (frappe.db.get_single_value(PLATFORM_SETTINGS, "graph_api_version") or "").strip()
        if not version:
            raise GraphNotConfigured("Graph API version is not set in RAI Platform Settings.")
        token = frappe.get_doc(CHANNEL_CONNECTION, connection).get_password("token", raise_exception=False)
        if not token:
            raise GraphNotConfigured("This channel connection has no token.")

        url = f"https://graph.facebook.com/{version}/{phone_number_id}/messages"
        body = build_body(to, kind, content, template)
        for attempt in (0, 1):
            try:
                status, data = self._post(url, token, body)
                if status >= 400:
                    raise parse_error(status, data)
                return parse_success(data)
            except GraphError as exc:
                if attempt == 0 and exc.retryable:
                    self._sleep(RETRY_WAIT_SECONDS)
                    continue
                raise
