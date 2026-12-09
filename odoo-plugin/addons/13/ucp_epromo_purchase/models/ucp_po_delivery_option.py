# -*- coding: utf-8 -*-
from odoo import api, fields, models


class UcpPoDeliveryOption(models.Model):
    """A delivery slot offered by ePromo for a specific purchase order's checkout.
    Rows are (re)built each time the buyer refreshes the ePromo quote; the order's
    `ucp_delivery_option_id` points at the chosen one."""
    _name = "ucp.epromo.po.delivery.option"
    _description = "ePromo Delivery Option (Purchase Order)"
    _order = "earliest, id"
    # The picker searches the slot title; the label adds the fee.
    _rec_name = "title"

    order_id = fields.Many2one("purchase.order", required=True, ondelete="cascade", index=True)
    option_id = fields.Char(string="ePromo option id", required=True)
    group_id = fields.Char()
    method_id = fields.Char()
    title = fields.Char(string="Delivery slot")
    description = fields.Char()
    earliest = fields.Datetime(string="Earliest")
    earliest_iso = fields.Char(help="Raw ePromo fulfilment time, echoed back to select this slot.")
    latest = fields.Datetime(string="Latest")
    shipping_cents = fields.Integer()
    shipping = fields.Float(string="Delivery fee", compute="_compute_shipping")

    def _compute_shipping(self):
        for rec in self:
            rec.shipping = (rec.shipping_cents or 0) / 100.0

    @api.depends("title", "option_id", "shipping_cents", "order_id.currency_id")
    def _compute_display_name(self):
        for rec in self:
            currency = rec.order_id.currency_id.name or "EUR"
            fee = ("delivery %.2f %s" % (rec.shipping_cents / 100.0, currency)) if rec.shipping_cents else "free delivery"
            rec.display_name = "%s · %s" % (rec.title or rec.option_id or "", fee)

    def name_get(self):
        return [(rec.id, rec.display_name) for rec in self]
