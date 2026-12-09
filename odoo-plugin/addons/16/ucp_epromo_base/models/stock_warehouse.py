# -*- coding: utf-8 -*-
from odoo import models


class StockWarehouse(models.Model):
    """Show a warehouse with its short code attached, e.g. "Vilniaus g. 10 (SPV1)",
    so the code travels with the warehouse instead of needing its own column.
    Odoo 13 and 16 name records through name_get (addons/18 overrides _compute_display_name)."""
    _inherit = "stock.warehouse"

    def name_get(self):
        names = dict(super().name_get())
        result = []
        for wh in self:
            name = names.get(wh.id) or ""
            if wh.code and name and not name.endswith("(%s)" % wh.code):
                name = "%s (%s)" % (name, wh.code)
            result.append((wh.id, name))
        return result
