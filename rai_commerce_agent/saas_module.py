from __future__ import annotations

from rai_commerce_agent.constants import (
    ADMIN_ROLE,
    MODULE_KEY,
    MODULE_LABEL,
    ROLES,
    TENANT_DOCTYPES,
    TENANT_ROLE_PREFIX,
)


def get_module_definition() -> dict:
    """Registration with Reckon SaaS Platform (``reckon_saas_modules`` hook).

    ``workspace`` and ``home_route`` are placeholders until the Phase 1 screens exist.
    """
    return {
        "key": MODULE_KEY,
        "label": MODULE_LABEL,
        "description": "AI commerce agent for shops: answers customers on WhatsApp and Messenger, "
        "takes orders and tracks parcels, with the owner in control.",
        "workspace": "app/commerce-ai",
        "home_route": "/desk/commerce-ai",
        "admin_role": ADMIN_ROLE,
        "roles": list(ROLES),
        "seed_handler": "rai_commerce_agent.seed.run_ai_agent_seed",
        "subscription_features": [],
        "desk_pages": [
            "commerce-ai",
            "commerce-ai-dashboard",
            "commerce-ai-integrations",
            "commerce-ai-inbox",
            "commerce-ai-products",
            "commerce-ai-orders",
            "commerce-ai-subscription",
            "commerce-ai-settings",
        ],
        "desk_doctypes": sorted(TENANT_DOCTYPES),
        "desk_reference_doctypes": [],
        "desk_reports": [],
        # The platform creates per-company roles and reconciles team access for these.
        "tenant_role_prefix": TENANT_ROLE_PREFIX,
        "tenant_doctypes": sorted(TENANT_DOCTYPES),
        # Settings and connections are server-managed: tenant admins edit, never create or delete.
        "tenant_grants": {
            "Admin": {"read": 1, "write": 1},
            "User": {"read": 1},
        },
    }
