{
    "name": "ePromo UCP Procurement (Native Purchase)",
    "version": "19.0.1.0.0",
    "summary": "Order ePromo over UCP through native Odoo purchase orders.",
    "description": """
ePromo UCP Procurement — Native Purchase Orders
===============================================
Procurement layer on top of **ucp_epromo_base** that routes ePromo buying through
native `purchase.order`:

* Confirming a PO (with an ePromo context) places the B2B credit order over UCP,
  stamps the PO with the ePromo order id / permalink / delivery date, reconciles
  line prices to ePromo's, and adds the debt-cover surcharge line. Native receipts
  and vendor bills then flow normally.
* Nightly job turns low stock (reordering rules) into RFQs — auto-confirmed
  (=placed) when enabled, otherwise left for a buyer to approve.
* ePromo is set up as a vendor; mapped products get a supplierinfo.

Alternative to the standalone plugin **ucp_epromo**. Install one or the other.
""",
    "author": "Sanitex",
    "website": "https://epromo.lt",
    "license": "LGPL-3",
    "category": "Inventory/Purchase",
    "depends": ["ucp_epromo_base", "purchase", "purchase_stock"],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/purchase_order_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "application": False,
    "installable": True,
    "auto_install": False,
}
