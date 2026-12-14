"""Names shared by the module registration, installer and seed.

Commerce Agent is an extension of the Reckon Sales Agent app: inbox, channels, AI providers, approvals and roles
come from there. This app keeps only the shop's data: stores, products, orders, couriers and parcels.
"""

# The Sales Agent's roles (same strings as reckon_sales_agent.constants; kept literal so this file needs no import of it).
ADMIN_ROLE = "Reckon Sales Agent Admin"
MANAGER_ROLE = "Reckon Sales Agent Manager"
USER_ROLE = "Reckon Sales Agent User"

MODULE_KEY = "commerce_agent"
MODULE_LABEL = "Reckon AI - Commerce Agent"
ROLES = ()  # the Sales Agent's roles are used; this app creates none

# DocTypes (prefix "Commerce ", owner decision 2026-12-14).
SETTINGS = "Commerce Settings"  # per Company
PLATFORM_SETTINGS = "Commerce Platform Settings"  # vendor-only single, no company, not a tenant DocType
STORE_CONNECTION = "Commerce Store Connection"
SYNC_LOG = "Commerce Sync Log"
ORDER_SNAPSHOT = "Commerce Order Snapshot"
COURIER_CONNECTION = "Commerce Courier Connection"
PARCEL = "Commerce Parcel"
TENANT_SETTINGS = SETTINGS  # kept name used by the importer and order sync

STORE_PLATFORMS = ("erpnext", "shopify", "woo", "bigcommerce", "sheet")
SYNC_LOG_KEEP_DAYS = 30
CONNECTION_STATUSES = ("pending", "connected", "error", "disconnected")

# The platform's tenant helpers: row filter and single-record permission.
TENANT_QUERY = "reckon_saas_platform.tenant_security.get_tenant_owned_query"
TENANT_PERMISSION = "reckon_saas_platform.tenant_security.has_tenant_owned_permission"

# One queue for every background job of this app. Falls back to "long" until the bench has a worker for it.
QUEUE_NAME = "rai_commerce_agent"
QUEUE_FALLBACK = "long"

# ERPNext masters (Item, Item Price, Price List) have no company. On this platform they share one owner
# field, ``rd_company``, created by Reckon Distribution and reused by Reckon Accounts so the modules agree.
OWNER_FIELD = "rd_company"
OWNED_MASTERS = ("Item", "Item Price")

TENANT_DOCTYPES = (SETTINGS, STORE_CONNECTION, SYNC_LOG, ORDER_SNAPSHOT, COURIER_CONNECTION, PARCEL)
