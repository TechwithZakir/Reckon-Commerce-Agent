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
TENANT_DOCTYPES = (TENANT_SETTINGS, CHANNEL_CONNECTION)

AUTONOMY_MODES = ("shadow", "assisted", "live")
CHANNELS = ("whatsapp", "messenger", "instagram", "web")
CONNECTION_STATUSES = ("pending", "connected", "error", "disconnected")

# The platform's tenant helpers: row filter and single-record permission.
TENANT_QUERY = "reckon_saas_platform.tenant_security.get_tenant_owned_query"
TENANT_PERMISSION = "reckon_saas_platform.tenant_security.has_tenant_owned_permission"
