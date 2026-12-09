# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    """Odoo 13 has whoever creates a purchase line give its unit, date, description and price (the form does it
    on change of product); Odoo 18 works them out from the product. The plugin creates lines the 18 way, so
    what is missing is filled in here as 18 would."""
    _inherit = "purchase.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        products = self.env["product.product"]
        orders = self.env["purchase.order"]
        for vals in vals_list:
            if vals.get("display_type") or not vals.get("product_id"):
                continue
            product = products.browse(vals["product_id"])
            vals.setdefault("product_uom", (product.uom_po_id or product.uom_id).id)
            vals.setdefault("name", product.display_name)
            vals.setdefault("price_unit", 0.0)
            if not vals.get("date_planned"):
                order = orders.browse(vals.get("order_id"))
                vals["date_planned"] = order.date_order or fields.Datetime.now()
        return super().create(vals_list)
