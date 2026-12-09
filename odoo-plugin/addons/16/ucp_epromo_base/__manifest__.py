{
    "name": "ePromo UCP Base",
    "version": "16.0.1.0.0",
    "summary": "Shared UCP protocol / identity / catalogue layer for ePromo (public/PKCE client).",
    "description": """
ePromo UCP Base
===============
The reusable core shared by the ePromo procurement plugins:

* UCP (2026-04-08) client — discovery, headers, envelope, catalogue, checkout.
* Public/PKCE identity — connection config, account linking, B2B contexts (company channels),
  token rotation. Hosts the client's own UCP profile at /.well-known/ucp.
* Catalogue search + product mapping.
* The `place_credit_order` primitive both procurement plugins build on.

Install a procurement plugin on top: **ucp_epromo** (standalone orders) or
**ucp_epromo_purchase** (native purchase orders).
""",
    "author": "Sanitex",
    "website": "https://epromo.lt",
    "license": "LGPL-3",
    "category": "Inventory/Purchase",
    "depends": ["base", "stock"],
    "external_dependencies": {"python": ["requests", "cryptography"]},
    "data": [
        "security/groups.xml",
        "security/ir.model.access.csv",
        "data/config_data.xml",
        "data/ir_cron.xml",
        "views/ucp_config_views.xml",
        "views/ucp_account_views.xml",
        "views/ucp_context_views.xml",
        "views/ucp_product_views.xml",
        "views/ucp_catalog_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
        "views/ucp_webhook_event_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ucp_epromo_base/static/src/catalog_kanban.css",
        ],
    },
    "application": True,
    "installable": True,
    "auto_install": False,
}
