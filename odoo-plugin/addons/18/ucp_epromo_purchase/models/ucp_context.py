# -*- coding: utf-8 -*-
from odoo import models


class UcpContext(models.Model):
    _inherit = "ucp.epromo.context"

    def write(self, vals):
        before = self.mapped("warehouse_id")
        res = super().write(vals)
        if {"warehouse_id", "is_bound", "is_available", "context_type"} & set(vals):
            # Draft orders of the warehouses this touched follow the new binding.
            # sudo: whoever may bind a channel need not be allowed to edit purchase orders.
            self.env["purchase.order"].sudo()._ucp_rematch(before | self.mapped("warehouse_id"))
        return res
