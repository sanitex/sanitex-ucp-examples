# -*- coding: utf-8 -*-
from odoo import fields, models

from .. import compat


class UcpMessage(models.TransientModel):
    """What the other Odoo versions show as a notification (see compat.notification)."""
    _name = "ucp.epromo.message"
    _description = "ePromo message"

    title = fields.Char()
    message = fields.Text()
    kind = fields.Char(default="info")
    link_label = fields.Char()
    link_url = fields.Char()
    reload_after = fields.Boolean()

    def action_open_link(self):
        self.ensure_one()
        return {"type": "ir.actions.act_url", "url": self.link_url, "target": "self"}

    def action_close(self):
        self.ensure_one()
        return compat.reload_view() if self.reload_after else {"type": "ir.actions.act_window_close"}
