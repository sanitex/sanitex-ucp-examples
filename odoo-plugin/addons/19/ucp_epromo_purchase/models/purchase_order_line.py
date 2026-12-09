# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    ucp_stock_text = fields.Char(string="ePromo stock", copy=False,
                                 help="ePromo's stock of the item when the line was priced from its catalogue.")

    def _ucp_quantity_rule(self):
        """The product mapping when this is a mapped ePromo line: it holds the item's minimum and step,
        and even without them ePromo takes whole quantities only."""
        if self.display_type or not self.product_id or not self.order_id.ucp_context_id:
            return False
        return self.env["ucp.epromo.product"].item_for_product(self.product_id) or False

    def _ucp_buyable(self):
        """What ePromo would accept instead of this line's quantity, or None when it is fine."""
        pm = self._ucp_quantity_rule()
        if not pm or not self.product_qty:
            return None
        qty = pm.buyable_in(self.product_qty, self.product_uom_id)
        return qty if abs(qty - self.product_qty) > 1e-6 else None

    @api.onchange("product_id")
    def onchange_ucp_order_unit(self):
        """On an ePromo order a product is ordered in its mapping's order unit. Named to run after
        Odoo's onchange_product_id, which sets the purchase unit (Odoo runs them in name order)."""
        pm = self._ucp_quantity_rule()
        if pm and pm.order_uom_id and self.product_uom_id != pm.order_uom_id:
            self.product_uom_id = pm.order_uom_id

    @api.onchange("product_qty", "product_id")
    def onchange_ucp_quantity(self):
        """After onchange_ucp_order_unit: the quantity is rounded in the line's final unit."""
        qty = self._ucp_buyable()
        if qty is None:
            return
        asked = self.product_qty
        self.product_qty = qty
        pm = self._ucp_quantity_rule()
        unit = pm.unit_text(self.product_uom_id)
        return {"warning": {
            "title": "ePromo quantity",
            "message": "ePromo sells %s %s%s, so %g was raised to %g." % (
                self.product_id.display_name, pm.rule_text(), " (%s)" % unit if unit else "", asked, qty),
        }}
