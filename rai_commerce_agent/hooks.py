from rai_commerce_agent.constants import TENANT_DOCTYPES, TENANT_PERMISSION, TENANT_QUERY

app_name = "rai_commerce_agent"
app_title = "Reckon AI - Commerce Agent"
app_publisher = "Reckon Technologies"
app_description = "AI commerce agent for shops, a module of Reckon SaaS Platform"
app_email = ""
app_license = "Proprietary"

app_logo_url = "/assets/rai_commerce_agent/images/commerce-ai.svg"
app_icon_url = app_logo_url
app_icon_title = "eCommerce Agent"
app_icon_route = "/desk/commerce-ai"

# The desk tile. Tenant users with a Commerce Agent role and vendor users see it.
add_to_apps_screen = [
    {
        "name": app_name,
        "logo": app_logo_url,
        "title": "eCommerce Agent",
        "route": app_icon_route,
        "desk_route": app_icon_route,
        "has_permission": "rai_commerce_agent.platform_api.app.check_app_permission",
        "sequence_id": 30,
    }
]

app_include_css = ["/assets/rai_commerce_agent/css/rai_desk.css?v=20261208c"]
app_include_js = ["/assets/rai_commerce_agent/js/rai_desk.js?v=20261208c"]

# The app's older DocType modules ship code only. Their screens live in the "eCommerce Agent" sidebar
# groups, so they stay out of the Modules menu (they remain reachable, with the same permissions).
code_only_modules = {
    module: ["eCommerce Agent"]
    for module in ("Tenancy", "Channels", "Agents", "Commerce", "Fulfilment", "Billing", "Platform API")
}

# The platform owns tenant sign-up, plans and subscription; we never create tenants.
required_apps = ["frappe", "erpnext", "reckon_saas_platform", "crm"]

after_install = "rai_commerce_agent.install.after_install"
after_migrate = "rai_commerce_agent.install.after_migrate"

# Registers this app as a SaaS module on Reckon SaaS Platform.
reckon_saas_modules = ["rai_commerce_agent.saas_module.get_module_definition"]

# Isolation: every tenant DocType gets the platform's row filter and record permission.
permission_query_conditions = {doctype: TENANT_QUERY for doctype in TENANT_DOCTYPES}
has_permission = {doctype: TENANT_PERMISSION for doctype in TENANT_DOCTYPES}

_VALIDATE = "rai_commerce_agent.tenancy.scope.validate_company_document"
doc_events = {doctype: {"validate": _VALIDATE} for doctype in TENANT_DOCTYPES}

scheduler_events = {
    "hourly": [
        "rai_commerce_agent.tenancy.queue_health.request_beat",
        "rai_commerce_agent.commerce.order_sync.sync_all",
        "rai_commerce_agent.fulfilment.tracking.poll_open_parcels",
    ],
    "daily": [
        "rai_commerce_agent.commerce.sync_log.purge_old",
        "rai_commerce_agent.agents.policy.expire_stale_actions",
    ],
}

# The owner's screen (Vue app, built from frontend/). The built page is www/ai.html.
website_route_rules = [{"from_route": "/ai/<path:app_path>", "to_route": "ai"}]
