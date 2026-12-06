"""Names shared by the module registration, installer and seed."""

MODULE_KEY = "commerce_agent"
MODULE_LABEL = "Reckon AI - Commerce Agent"

ADMIN_ROLE = "Commerce Agent Admin"
USER_ROLE = "Commerce Agent User"
ROLES = (ADMIN_ROLE, USER_ROLE)

# The platform creates "<prefix> Admin - <Company>" and "<prefix> User - <Company>" roles from this.
TENANT_ROLE_PREFIX = "Commerce Agent"

TENANT_SETTINGS = "RAI Tenant Settings"
CHANNEL_CONNECTION = "RAI Channel Connection"

# DocTypes tenants may open. Each needs the permission_query_conditions and
# has_permission pair (reckon_saas_platform.tenant_audit checks this).

AUTONOMY_MODES = ("shadow", "assisted", "live")
CHANNELS = ("whatsapp", "messenger", "instagram", "web")
CONNECTION_STATUSES = ("pending", "connected", "error", "disconnected")

# The platform's tenant helpers: row filter and single-record permission.
TENANT_QUERY = "reckon_saas_platform.tenant_security.get_tenant_owned_query"
TENANT_PERMISSION = "reckon_saas_platform.tenant_security.has_tenant_owned_permission"

# Phase 0.3
CUSTOMER_PROFILE = "RAI Customer Profile"
CONVERSATION = "RAI Conversation"
MESSAGE = "RAI Message"
AGENT_RUN = "RAI Agent Run"
PLATFORM_SETTINGS = "RAI Platform Settings"  # vendor-only single, no company, not a tenant DocType

# One queue for every background job of this app. Falls back to "long" until the bench has a worker
# for it (see docs/open-questions.md); change only here.
QUEUE_NAME = "rai_commerce_agent"
QUEUE_FALLBACK = "long"

# Phase 1.1
STORE_CONNECTION = "RAI Store Connection"
SYNC_LOG = "RAI Sync Log"
STORE_PLATFORMS = ("erpnext", "shopify", "woo", "bigcommerce", "sheet")
SYNC_LOG_KEEP_DAYS = 30

ORDER_SNAPSHOT = "RAI Order Snapshot"
COURIER_CONNECTION = "RAI Courier Connection"
PARCEL = "RAI Parcel"

# ERPNext masters (Item, Item Price, Price List) have no company. On this platform they share one owner
# field, ``rd_company``, created by Reckon Distribution and reused by Reckon Accounts so the modules agree.
# We use the same field (and create it only if missing) rather than a second one.
OWNER_FIELD = "rd_company"
OWNED_MASTERS = ("Item", "Item Price")

AGENT_ACTION = "RAI Agent Action"
AGENT_POLICY = "RAI Agent Policy"

TENANT_DOCTYPES = (
    TENANT_SETTINGS,
    CHANNEL_CONNECTION,
    CUSTOMER_PROFILE,
    CONVERSATION,
    MESSAGE,
    AGENT_RUN,
    STORE_CONNECTION,
    SYNC_LOG,
    AGENT_ACTION,
    AGENT_POLICY,
    ORDER_SNAPSHOT,
    COURIER_CONNECTION,
    PARCEL,
)
