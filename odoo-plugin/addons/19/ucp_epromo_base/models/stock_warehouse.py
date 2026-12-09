# -*- coding: utf-8 -*-
from odoo import api, models


class StockWarehouse(models.Model):
    """Show a warehouse with its short code attached, e.g. "Vilniaus g. 10 (SPV1)",
    so the code travels with the warehouse instead of needing its own column."""
    _inherit = "stock.warehouse"

    @api.depends("code")
    def _compute_display_name(self):
        super()._compute_display_name()
        for wh in self:
            code = wh.code
            if code and wh.display_name and not wh.display_name.endswith("(%s)" % code):
                wh.display_name = "%s (%s)" % (wh.display_name, code)
