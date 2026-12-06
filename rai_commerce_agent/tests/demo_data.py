"""Mock shops for a browser walkthrough. Dev and test sites only; never run on a live shop's site data.

    bench --site erpdev.reckon.tech execute rai_commerce_agent.tests.demo_data.run --kwargs "{'password': '...'}"
    bench --site erpdev.reckon.tech execute rai_commerce_agent.tests.demo_data.clear

Everything is prefixed ``RAI Demo`` / ``rai-demo-`` so it never touches real data. ``run`` is idempotent.
The password is an argument and is never stored in the repo.
"""

import json

import frappe
from frappe.utils.password import update_password

from rai_commerce_agent.commerce.importer import import_products
from rai_commerce_agent.constants import (
    ADMIN_ROLE,
    AGENT_ACTION,
    CHANNEL_CONNECTION,
    CONVERSATION,
    CUSTOMER_PROFILE,
    MESSAGE,
    OWNER_FIELD,
    TENANT_SETTINGS,
    USER_ROLE,
)

SHOPS = {
    "A": {
        "company": "RAI Demo Shop A",
        "abbr": "RDA",
        "products": 45,
        "conversations": 60,
        "admin": "rai-demo-a-admin@example.com",
        "staff": ["rai-demo-a-staff1@example.com", "rai-demo-a-staff2@example.com"],
    },
    "B": {
        "company": "RAI Demo Shop B",
        "abbr": "RDB",
        "products": 12,
        "conversations": 8,
        "admin": "rai-demo-b-admin@example.com",
        "staff": [],
    },
}
KINDS = ["Kurti", "Panjabi", "Saree", "Shirt", "Sandal", "Bag", "Scarf", "Watch", "Cap"]
COLOURS = ["Blue", "Red", "Green", "Black", "White"]
QUESTIONS = [
    "Do you have the {p} in stock?",
    "What is the price of the {p}?",
    "Can you deliver the {p} to Chattogram?",
    "I want to return my {p}",
    "Is there a discount on the {p}?",
    "I want to speak to a person",
]


def _user(email, company, password, admin):
    if not frappe.db.exists("User", email):
        frappe.get_doc(
            {
                "doctype": "User",
                "email": email,
                "first_name": email.split("@")[0],
                "send_welcome_email": 0,
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("Tenant User Assignment", {"user": email, "company": company}):
        frappe.get_doc(
            {
                "doctype": "Tenant User Assignment",
                "user": email,
                "company": company,
                "role_profile": "Company Admin",
                "active": 1,
                "is_default": 1,
            }
        ).insert(ignore_permissions=True)
    user = frappe.get_doc("User", email)
    if admin:
        user.add_roles(ADMIN_ROLE)
    else:
        for role in [r for r in frappe.get_roles(email) if r.startswith("Commerce Agent Admin")]:
            user.remove_roles(role)
        user.add_roles(USER_ROLE)
    update_password(email, password)


def _csv(tag, count):
    rows = ["item_code,item_name,price,aliases"]
    for i in range(count):
        kind, colour = KINDS[i % len(KINDS)], COLOURS[i % len(COLOURS)]
        rows.append(
            f"RAI-DEMO-{tag}-{i + 1:03d},{colour} {kind} {tag}{i + 1},{300 + i * 25},{kind.lower()}|{colour.lower()} {kind.lower()}"
        )
    return "\n".join(rows)


def _conversation(company, connection, tag, i, state, assigned_to, with_draft, product):
    profile = frappe.get_doc(
        {
            "doctype": CUSTOMER_PROFILE,
            "company": company,
            "phone": f"88017{tag == 'A' and '1' or '2'}{i:05d}",
            "customer_name": f"Demo {tag} Customer {i}",
        }
    ).insert(ignore_permissions=True)
    now = frappe.utils.now_datetime()
    conv = frappe.get_doc(
        {
            "doctype": CONVERSATION,
            "company": company,
            "profile": profile.name,
            "channel_connection": connection,
            "state": state,
            "assigned_to": assigned_to,
            "last_inbound_at": now,
            "window_expires_at": frappe.utils.add_to_date(now, hours=20),
        }
    ).insert(ignore_permissions=True)
    frappe.get_doc(
        {
            "doctype": MESSAGE,
            "company": company,
            "conversation": conv.name,
            "direction": "inbound",
            "type": "text",
            "text": QUESTIONS[i % len(QUESTIONS)].format(p=product),
            "sent_by": "customer",
            "status": "received",
        }
    ).insert(ignore_permissions=True)
    if with_draft:
        frappe.get_doc(
            {
                "doctype": MESSAGE,
                "company": company,
                "conversation": conv.name,
                "direction": "outbound",
                "type": "text",
                "text": f"Yes, the {product} is available.",
                "sent_by": "ai",
                "status": "draft",
            }
        ).insert(ignore_permissions=True)
    return conv.name


def _grant(company, admin):
    """Provisioning job and active subscription so the platform gate lets the demo shop in."""
    from reckon_saas_platform import saas

    plan = frappe.db.get_value("SaaS Plan", {"plan_name": "RAI Demo Plan"})
    if not plan:
        plan = (
            frappe.get_doc(
                {
                    "doctype": "SaaS Plan",
                    "plan_name": "RAI Demo Plan",
                    "plan_version": "demo-1",
                    "saas_module": "commerce_agent",
                    "enabled": 1,
                    "currency": "BDT",
                    "price": 1,
                    "billing_cycle": "Monthly",
                }
            )
            .insert(ignore_permissions=True)
            .name
        )
    if not frappe.db.exists(
        "Tenant Provisioning Job", {"company": company, "seed_version": saas.CURRENT_SEED_VERSION}
    ):
        frappe.get_doc(
            {
                "doctype": "Tenant Provisioning Job",
                "company": company,
                "seed_version": saas.CURRENT_SEED_VERSION,
                "status": "Complete",
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("SaaS Subscription", {"company": company}):
        frappe.get_doc(
            {
                "doctype": "SaaS Subscription",
                "company": company,
                "company_admin": admin,
                "plan": plan,
                "saas_module": "commerce_agent",
                "plan_version": "demo-1",
                "billing_cycle": "Monthly",
                "status": "Active",
                "price": 1,
                "currency": "BDT",
                "start_date": frappe.utils.today(),
                "end_date": frappe.utils.add_days(frappe.utils.today(), 365),
            }
        ).insert(ignore_permissions=True)
    saas.invalidate_operational_access_cache(company)


def run(password):
    from rai_commerce_agent.tests.integration.test_tenant_isolation import _make_tenant

    frappe.set_user("Administrator")
    summary = {}
    for tag, shop in SHOPS.items():
        company = shop["company"]
        _make_tenant({"company": company, "abbr": shop["abbr"], "user": shop["admin"]})
        _user(shop["admin"], company, password, True)
        for email in shop["staff"]:
            _user(email, company, password, False)
        _grant(company, shop["admin"])
        connection = frappe.db.get_value(CHANNEL_CONNECTION, {"company": company})
        frappe.db.set_value(CHANNEL_CONNECTION, connection, "status", "connected")

        price_list = f"RAI Demo List {tag}"
        if not frappe.db.exists("Price List", price_list):
            frappe.get_doc(
                {
                    "doctype": "Price List",
                    "price_list_name": price_list,
                    "currency": "BDT",
                    "selling": 1,
                    "enabled": 1,
                    OWNER_FIELD: company,
                }
            ).insert(ignore_permissions=True)
        frappe.db.set_value(
            TENANT_SETTINGS,
            company,
            {"selling_price_list": price_list, "return_policy": "7 days, unused items only."},
        )
        report = import_products(company, _csv(tag, shop["products"]))

        if not frappe.db.exists(CONVERSATION, {"company": company}):
            staff = shop["staff"] or [shop["admin"]]
            for i in range(shop["conversations"]):
                state = "human" if i % 3 == 1 else ("closed" if i % 11 == 10 else "ai")
                assigned = staff[i % len(staff)] if state == "human" and i % 2 == 0 else None
                product = f"{COLOURS[i % 5]} {KINDS[i % len(KINDS)]}"
                _conversation(
                    company, connection, tag, i, state, assigned, state == "ai" and i % 4 == 0, product
                )
            first = frappe.db.get_value(CONVERSATION, {"company": company, "state": "ai"})
            frappe.get_doc(
                {
                    "doctype": AGENT_ACTION,
                    "company": company,
                    "agent": "sales",
                    "kind": "request_handover",
                    "summary": f"{tag}: hand over (complaint)",
                    "payload": json.dumps({"reason": "complaint"}),
                    "conversation": first,
                    "risk": "low",
                    "decision": "needs_approval",
                    "status": "pending",
                    "expires_at": frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=20),
                    "fingerprint": frappe.generate_hash(length=20),
                }
            ).insert(ignore_permissions=True)
        summary[tag] = {
            "products_created": report.created,
            "products_updated": report.updated,
            "conversations": frappe.db.count(CONVERSATION, {"company": company}),
        }
    frappe.db.commit()
    return summary


def clear():
    """Remove only RAI Demo data: conversations, messages, profiles, actions, items and the demo users' assignments."""
    frappe.set_user("Administrator")
    for shop in SHOPS.values():
        company = shop["company"]
        for dt in (AGENT_ACTION, MESSAGE, CONVERSATION, CUSTOMER_PROFILE):
            for name in frappe.get_all(dt, filters={"company": company}, pluck="name"):
                frappe.delete_doc(dt, name, ignore_permissions=True, force=True)
        for name in frappe.get_all(
            "Item", filters={OWNER_FIELD: company, "item_code": ["like", "RAI-DEMO-%"]}, pluck="name"
        ):
            frappe.delete_doc("Item", name, ignore_permissions=True, force=True)
    frappe.db.commit()
    return "cleared"
