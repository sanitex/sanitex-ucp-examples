# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from . import ucp_utils


class UcpProduct(models.Model):
    """Maps an Odoo product to its ePromo catalogue item so the nightly job can
    reorder by `item.id` without a live search."""
    _name = "ucp.epromo.product"
    _description = "ePromo Product Mapping"
    _rec_name = "epromo_title"

    product_id = fields.Many2one("product.product", string="Odoo product",
                                 required=True, ondelete="cascade", index=True)
    epromo_item_id = fields.Char(string="ePromo item id / SKU", required=True,
                                 help="Value sent as line_item.item.id to ePromo.")
    epromo_title = fields.Char(string="ePromo title")
    measure_unit = fields.Char(help="e.g. kg, vnt.")
    packaging_amount = fields.Float(help="Units per package (informational).")
    minimum_quantity = fields.Float(help="Smallest quantity ePromo sells (catalogue metadata.minimum_quantity).")
    quantity_increment = fields.Float(
        help="ePromo sells only multiples of this (quantity_unit.increment / metadata.quantity_increment), e.g. 24 for a box.")
    # The buyer's own unit: orders are in it, ePromo gets its own units.
    order_uom_id = fields.Many2one(
        "uom.uom", string="Order unit",
        help="The unit your buyers order this product in, e.g. a box or a bag. Empty: an order line's own unit.")
    epromo_per_order_unit = fields.Float(
        string="ePromo units per order unit", default=1.0, digits=(16, 4),
        help="How many of ePromo's units (Measure Unit) one order unit is: 12 for a box of 12 vnt., 25 for a "
             "25 kg bag. Quantities sent to ePromo and prices on the order are converted with it.")
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("product_uniq", "unique(product_id)", "Each Odoo product maps to one ePromo item."),
    ]

    @api.constrains("epromo_per_order_unit", "order_uom_id", "product_id")
    def _check_order_unit(self):
        for pm in self:
            if pm.epromo_per_order_unit <= 0:
                raise ValidationError("%s: ePromo units per order unit must be more than 0." % pm.display_name)
            if pm.order_uom_id and pm.product_id:
                try:
                    pm.product_id.uom_id._compute_quantity(1.0, pm.order_uom_id, round=False)
                except Exception:
                    raise ValidationError("%s: the order unit %s can't be converted to the product's unit %s." % (
                        pm.product_id.display_name, pm.order_uom_id.name, pm.product_id.uom_id.name))

    @api.model
    def item_for_product(self, product):
        return self.search([("product_id", "=", product.id), ("active", "=", True)], limit=1)

    def ordering_step(self):
        """The step an order goes up in: the increment, or its smallest whole multiple."""
        self.ensure_one()
        return ucp_utils.whole_step(self.quantity_increment)

    def ordering_offset(self):
        """Where the steps start: the minimum's remainder when it is off the step (3 by 2: 1), else 0."""
        self.ensure_one()
        return ucp_utils.step_offset(self.minimum_quantity, self.quantity_increment)

    def ordering_minimum(self):
        """The smallest quantity an order can have: the minimum, raised to the step."""
        self.ensure_one()
        step = self.ordering_step()
        return ucp_utils.round_up(self.minimum_quantity or step, step, self.ordering_offset())

    def rule_text(self):
        """"from 25 in steps of 25" — how ePromo sells the item."""
        self.ensure_one()
        step = self.ordering_step()
        parts = []
        if self.minimum_quantity:
            parts.append("from %g" % self.ordering_minimum())
        if step != 1:
            parts.append("in steps of %g" % step)
        text = " ".join(parts) or "in whole units"
        if self.quantity_increment and step != self.quantity_increment:
            text += " (its %g step in whole numbers)" % self.quantity_increment
        return text

    # ---- the buyer's unit and ePromo's ------------------------------------ #
    def epromo_per(self, uom=None):
        """ePromo units in one `uom` of the product (an order line's unit; None: the order unit)."""
        self.ensure_one()
        factor = self.epromo_per_order_unit or 1.0
        if self.order_uom_id and uom and uom != self.order_uom_id:
            factor *= uom._compute_quantity(1.0, self.order_uom_id, round=False)
        return factor

    def to_epromo(self, qty, uom=None):
        """`qty` in `uom` as ePromo's quantity."""
        return qty * self.epromo_per(uom)

    def from_epromo(self, qty, uom=None):
        """ePromo's quantity `qty` in `uom`."""
        return qty / self.epromo_per(uom)

    def buyable_in(self, qty, uom=None):
        """Round `qty` in `uom` up to what ePromo sells, in that unit."""
        per = self.epromo_per(uom)
        return self.buyable_quantity(round(qty * per, 6)) / per

    def unit_text(self, uom=None):
        """"1 Box = 12 vnt." when an order unit isn't one of ePromo's, else ""."""
        self.ensure_one()
        per = self.epromo_per(uom)
        if abs(per - 1.0) < 1e-9:
            return ""
        unit = uom or self.order_uom_id
        return "1 %s = %g %s" % (unit.name if unit else "order unit", per, self.measure_unit or "ePromo units")

    def buyable_quantity(self, qty):
        """Round `qty` up to what ePromo sells: a whole number, at least the minimum,
        on the step (counted from the minimum when the minimum is off it)."""
        self.ensure_one()
        step = self.ordering_step()
        return ucp_utils.round_up(max(qty, self.ordering_minimum() if self.minimum_quantity else 0), step,
                                  self.ordering_offset())
