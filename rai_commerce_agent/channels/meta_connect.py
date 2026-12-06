"""Let a shop connect its own WhatsApp number and Facebook Page with one button, through Reckon's Meta app.

Ported from Reckon Sales Agent's working flow (agents/whatsapp_signup.py and agents/social_connect.py). The
Meta app id, secret, verify token and the Embedded Signup configuration id are set once by the vendor in RAI
Platform Settings. A shop never types a token: it signs in with Facebook, and the code Meta returns is
exchanged here, on the server. A token never goes back to the browser.

* WhatsApp: Embedded Signup. The browser gets a code plus the WhatsApp Business Account (WABA) id and the
  phone-number id from Meta, and posts them here (``finish_whatsapp``).
* Facebook Pages (and the Instagram account linked to each Page): Facebook Login. ``start_facebook`` builds
  the sign-in address with a signed ``state`` (shop, user, expiry); ``finish_facebook`` runs on the callback.

NOT yet verified against a live Meta app: the calls and fields below follow Sales Agent's code, not documents
read by us (see docs/open-questions.md). The Graph version comes from RAI Platform Settings; nothing runs while
it, the app id or the secret is empty. Messenger and Instagram connect here, but nothing answers their chats
yet (the webhook acknowledges and ignores them).

The state, id and parsing helpers are pure and unit tested.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
from urllib.parse import urlencode

STATE_TTL = 900  # seconds to finish signing in
ID = re.compile(r"^\d{5,25}$")
REDIRECT_PATH = "/api/method/rai_commerce_agent.platform_api.integrations.facebook_callback"
# What a shop grants for Messenger and Instagram chats (a subset of what Sales Agent asks for).
FACEBOOK_SCOPES = (
    "pages_show_list",
    "pages_read_engagement",
    "pages_manage_metadata",
    "pages_messaging",
    "instagram_basic",
    "instagram_manage_messages",
)
PAGE_TASKS = {"MANAGE", "MODERATE", "MESSAGING"}  # a Page role that can answer messages


# --------------------------------------------------------------------------- pure helpers


def sign_state(data: dict, secret: str, now: float | None = None) -> str:
    body = dict(data, exp=int((now or time.time()) + STATE_TTL))
    raw = base64.urlsafe_b64encode(json.dumps(body, sort_keys=True, separators=(",", ":")).encode())
    raw = raw.decode().rstrip("=")
    mac = hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{raw}.{mac}"


def read_state(state: str, secret: str, now: float | None = None) -> dict | None:
    """The signed data, or None when it was altered or has expired."""
    raw, _, mac = (state or "").partition(".")
    expected = hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]
    if not raw or not hmac.compare_digest(mac, expected):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    except ValueError:
        return None
    if not isinstance(data, dict) or int(data.get("exp") or 0) < (now or time.time()):
        return None
    return data


def ids_ok(code: str, waba_id: str, phone_number_id: str) -> bool:
    """True when the values Meta sent look like what a signup returns."""
    return (
        bool((code or "").strip())
        and len(code) <= 500
        and bool(ID.match(waba_id or ""))
        and bool(ID.match(phone_number_id or ""))
    )


def authorize_url(version: str, client_id: str, redirect_uri: str, state: str) -> str:
    return f"https://www.facebook.com/{version}/dialog/oauth?" + urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "response_type": "code",
            "scope": ",".join(FACEBOOK_SCOPES),
        }
    )


def meta_pages(pages: list[dict]) -> list[dict]:
    """Connection values from ``/me/accounts``: each Page, and its Instagram account when one is linked."""
    out = []
    for page in pages or []:
        if not isinstance(page, dict) or not page.get("id") or not page.get("access_token"):
            continue
        tasks = set(page.get("tasks") or [])
        if tasks and not tasks & PAGE_TASKS:
            continue
        out.append(
            {
                "channel": "messenger",
                "external_id": str(page["id"]),
                "display_name": page.get("name") or str(page["id"]),
                "token": page["access_token"],
            }
        )
        ig = page.get("instagram_business_account") or {}
        if ig.get("id"):
            out.append(
                {
                    "channel": "instagram",
                    "external_id": str(ig["id"]),
                    "display_name": ig.get("username") or f"{page.get('name') or ''} (Instagram)",
                    "token": page["access_token"],
                }
            )
    return out


# --------------------------------------------------------------------------- Frappe side


def _frappe():
    import frappe

    return frappe


def _platform_values() -> dict:
    """The vendor's Meta app settings as they stand (any part may be empty). Never throws."""
    frappe = _frappe()
    from rai_commerce_agent.constants import PLATFORM_SETTINGS

    settings = frappe.get_single(PLATFORM_SETTINGS)
    return {
        "app_id": (settings.meta_app_id or "").strip(),
        "secret": settings.get_password("meta_app_secret", raise_exception=False) or "",
        "version": (settings.graph_api_version or "").strip(),
        "config_id": (settings.whatsapp_signup_config_id or "").strip(),
        "verify_token": settings.get_password("meta_verify_token", raise_exception=False) or "",
    }


def _platform() -> dict:
    """The vendor's Meta app. Throws, in plain words, while any part is missing."""
    values = _platform_values()
    if not (values["app_id"] and values["secret"] and values["version"]):
        _frappe().throw(_frappe()._("Reckon has not set up the Meta app yet. Ask your Reckon contact."))
    return values


def signup_setup() -> dict:
    """What the browser needs to open WhatsApp Embedded Signup. Nothing secret."""
    p = _platform()
    if not p["config_id"]:
        _frappe().throw(_frappe()._("Reckon has not set up WhatsApp sign-in yet. Ask your Reckon contact."))
    return {"app_id": p["app_id"], "config_id": p["config_id"], "version": p["version"]}


def ready() -> bool:
    """Whether the vendor has set up the Meta app (the id, the secret and the Graph version)."""
    values = _platform_values()
    return bool(values["app_id"] and values["secret"] and values["version"])


def redirect_uri() -> str:
    return _frappe().utils.get_url(REDIRECT_PATH)


def _state_secret() -> str:
    from frappe.utils.password import get_encryption_key

    return get_encryption_key()


def _get(url: str, **kw) -> dict:
    frappe = _frappe()
    import requests

    method = kw.pop("method", "GET")
    try:
        response = requests.request(method, url, timeout=30, **kw)
    except requests.RequestException:
        frappe.throw(frappe._("Meta could not be reached. Try again in a moment."))
    if response.status_code >= 400:
        reason = ""
        try:
            error = (response.json() or {}).get("error") or {}
            reason = str(error.get("message") or "")[:200] if isinstance(error, dict) else ""
        except ValueError:
            pass
        frappe.throw(frappe._("Meta refused the request. {0}").format(reason).strip())
    try:
        return response.json() if response.content else {}
    except ValueError:
        return {}


def _exchange(code: str, p: dict, redirect: str | None = None) -> str:
    params = {"client_id": p["app_id"], "client_secret": p["secret"], "code": code}
    if redirect:
        params["redirect_uri"] = redirect
    token = _get(f"https://graph.facebook.com/{p['version']}/oauth/access_token", params=params).get(
        "access_token"
    )
    if not token:
        _frappe().throw(_frappe()._("Meta did not give a token. Start the connection again."))
    return token


def save_connection(
    company: str, channel: str, external_id: str, display_name: str, token: str, waba_id: str = ""
):
    """Create or refresh this shop's connection. An asset another shop already has is refused."""
    frappe = _frappe()
    from rai_commerce_agent.constants import CHANNEL_CONNECTION
    from rai_commerce_agent.tenancy.scope import insert_as_system

    name = f"{channel}-{external_id}"
    existing = frappe.db.get_value(CHANNEL_CONNECTION, name, "company")
    if existing and existing != company:
        frappe.throw(frappe._("This account is already connected to another shop."))
    values = {
        "display_name": (display_name or external_id)[:140],
        "waba_id": waba_id or None,
        "token": token,
        "status": "connected",
        "webhook_subscribed": 1,
        "connected_on": frappe.utils.now_datetime(),
        "last_error": None,
    }
    if existing:
        doc = frappe.get_doc(CHANNEL_CONNECTION, name)
        doc.update(values)
        doc.flags.ignore_permissions = True
        doc.save()
        return doc.name
    doc = frappe.get_doc(
        {
            "doctype": CHANNEL_CONNECTION,
            "company": company,
            "channel": channel,
            "external_id": external_id,
            **values,
        }
    )
    return insert_as_system(doc).name


def finish_whatsapp(company: str, code: str, waba_id: str, phone_number_id: str) -> str:
    """Connect the number Meta returned to this shop. Returns the connection's name."""
    frappe = _frappe()
    from rai_commerce_agent.constants import CHANNEL_CONNECTION

    if not ids_ok(code, waba_id, phone_number_id):
        frappe.throw(
            frappe._(
                "Meta did not return the WhatsApp account and number. Finish the steps in Meta, then try again."
            )
        )
    owner = frappe.db.get_value(CHANNEL_CONNECTION, f"whatsapp-{phone_number_id}", "company")
    if owner and owner != company:  # checked before any call to Meta
        frappe.throw(frappe._("This WhatsApp number is already connected to another shop."))
    p = _platform()
    token = _exchange(code, p)
    # Our app receives this account's messages (the webhook address is set once, on the Meta app).
    _get(
        f"https://graph.facebook.com/{p['version']}/{waba_id}/subscribed_apps",
        method="POST",
        params={"access_token": token},
    )
    return save_connection(company, "whatsapp", phone_number_id, phone_number_id, token, waba_id)


def start_facebook(company: str, user: str) -> str:
    p = _platform()
    state = sign_state({"c": company, "u": user}, _state_secret())
    return authorize_url(p["version"], p["app_id"], redirect_uri(), state)


def state_company(state: str, user: str) -> str:
    """The shop this sign-in was started for; refused if the state was altered, expired or is someone else's."""
    frappe = _frappe()
    data = read_state(state, _state_secret())
    if not data or data.get("u") != user or not data.get("c"):
        frappe.throw(
            frappe._("This sign-in link expired or belongs to someone else. Start again."),
            frappe.PermissionError,
        )
    return data["c"]


def finish_facebook(company: str, code: str) -> tuple[list[str], list[str]]:
    """Save the Pages (and Instagram accounts) the person manages. Returns (saved names, skipped names).

    An account another shop already has is skipped and reported; the rest still connect."""
    frappe = _frappe()
    p = _platform()
    base = f"https://graph.facebook.com/{p['version']}"
    short = _exchange(code, p, redirect_uri())
    long = _get(
        f"{base}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": p["app_id"],
            "client_secret": p["secret"],
            "fb_exchange_token": short,
        },
    )
    pages = _get(
        f"{base}/me/accounts",
        params={
            "fields": "id,name,access_token,tasks,instagram_business_account{id,username}",
            "limit": 100,
            "access_token": long.get("access_token") or short,
        },
    )
    saved, skipped = [], []
    for row in meta_pages(pages.get("data") or []):
        try:
            if row["channel"] == "messenger":
                _get(
                    f"{base}/{row['external_id']}/subscribed_apps",
                    method="POST",
                    params={
                        "subscribed_fields": "messages,messaging_postbacks",
                        "access_token": row["token"],
                    },
                )
            save_connection(company, row["channel"], row["external_id"], row["display_name"], row["token"])
            saved.append(row["display_name"])
        except frappe.ValidationError:
            skipped.append(row["display_name"])
    return saved, skipped


def disconnect(company: str, channel: str) -> int:
    """Stop using this shop's connections of one channel and forget their tokens. Returns how many."""
    frappe = _frappe()
    from rai_commerce_agent.constants import CHANNEL_CONNECTION

    names = frappe.get_all(CHANNEL_CONNECTION, filters={"company": company, "channel": channel}, pluck="name")
    for name in names:
        doc = frappe.get_doc(CHANNEL_CONNECTION, name)
        doc.update({"status": "disconnected", "webhook_subscribed": 0, "token": None})
        doc.flags.ignore_permissions = True
        doc.save()
    return len(names)
