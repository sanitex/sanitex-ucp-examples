# -*- coding: utf-8 -*-
"""Static UCP / ePromo constants derived from the live specs (version 2026-04-08).

Nothing here is secret. Endpoint *base* URLs and the OAuth server metadata are
discovered at runtime from the merchant's well-known documents; the values below
are protocol-level names (capabilities, scopes, header names, relative paths).
"""

UCP_VERSION = "2026-04-08"

# ePromo discovery root (production); the sandbox address comes with your sandbox access.
DEFAULT_BASE_URL = "https://ucp.epromo.lt"
WELL_KNOWN_UCP = "/.well-known/ucp"
WELL_KNOWN_OAUTH = "/.well-known/oauth-authorization-server"

# The service key under ucp.services in the merchant profile whose `endpoint`
# is the REST base URL for all shopping calls.
SHOPPING_SERVICE = "dev.ucp.shopping"

# Required request headers (OpenAPI components.parameters).
HDR_UCP_AGENT = "UCP-Agent"
HDR_REQUEST_ID = "Request-Id"
HDR_IDEMPOTENCY = "Idempotency-Key"
HDR_AUTHORIZATION = "Authorization"

# Relative REST paths (joined onto the discovered shopping endpoint).
PATH_CATALOG_SEARCH = "/catalog/search"
PATH_CATALOG_LOOKUP = "/catalog/lookup"
PATH_CATALOG_PRODUCT = "/catalog/product"
# The merchant answers request_too_large past this many ids in one lookup.
CATALOG_LOOKUP_MAX_IDS = 1000
PATH_CARTS = "/carts"
PATH_CART = "/carts/%s"
PATH_CART_CANCEL = "/carts/%s/cancel"
PATH_CHECKOUTS = "/checkout-sessions"
PATH_CHECKOUT = "/checkout-sessions/%s"
PATH_CHECKOUT_COMPLETE = "/checkout-sessions/%s/complete"
PATH_CHECKOUT_CANCEL = "/checkout-sessions/%s/cancel"
PATH_ORDER = "/orders/%s"

# ePromo identity/account extension paths (absolute on the ePromo host).
PATH_CONTEXTS = "/ucp/identity/contexts"
PATH_SWITCH_CONTEXT = "/ucp/identity/switch-context"
PATH_ACCOUNT_CREDIT = "/ucp/account/credit"

# Full scope set advertised by ePromo.
SCOPES = [
    "dev.ucp.shopping.catalog.search:read",
    "dev.ucp.shopping.catalog.lookup:read",
    "dev.ucp.shopping.cart:manage",
    "dev.ucp.shopping.checkout:manage",
    "dev.ucp.shopping.order:read",
    "dev.ucp.shopping.order:manage",
    "lt.epromo.profile:read",
    "lt.epromo.address:read",
    "lt.epromo.account.credit:read",
]
SCOPE_STR = " ".join(SCOPES)

# Capabilities this client (platform) consumes; advertised in our own profile so
# the merchant can negotiate the intersection.
PLATFORM_CAPABILITIES = [
    "dev.ucp.shopping.catalog.search",
    "dev.ucp.shopping.catalog.lookup",
    "dev.ucp.shopping.cart",
    "dev.ucp.shopping.checkout",
    "dev.ucp.shopping.fulfillment",
    "dev.ucp.shopping.discount",
    "dev.ucp.shopping.order",
    "dev.ucp.common.identity_linking",
]

# B2B credit payment handler (from the merchant profile / credit-account-v1 spec).
CREDIT_HANDLER_ID = "epromo-credit-account"
CREDIT_INSTRUMENT_TYPE = "credit_account"

# Refresh a token this many seconds before its stated expiry.
TOKEN_EXPIRY_SKEW = 60
