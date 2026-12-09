# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ucp_auto_confirm_reorder = fields.Boolean(string="Auto-confirm nightly RFQs")

    def get_values(self):
        res = super().get_values()
        cfg = self._ucp_config()
        res["ucp_auto_confirm_reorder"] = cfg.auto_confirm_reorder
        return res

    def set_values(self):
        super().set_values()
        self._ucp_config().auto_confirm_reorder = self.ucp_auto_confirm_reorder
