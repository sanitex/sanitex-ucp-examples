# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import UserError

from .. import compat


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Plain fields populated by get_values()/set_values() from the singleton
    # config. (Relating through a computed, non-view Many2one leaves the settings
    # form blank, because res.config.settings default_get doesn't traverse it.)
    ucp_base_url = fields.Char(string="ePromo base URL")
    ucp_external_base_url = fields.Char(string="This Odoo public URL")
    ucp_client_id = fields.Char(string="client_id")
    ucp_redirect_uri = fields.Char(string="Redirect URI", readonly=True)
    ucp_profile_url = fields.Char(string="Hosted profile URL", readonly=True)
    ucp_shopping_endpoint = fields.Char(string="Shopping endpoint", readonly=True)
    ucp_auto_vendor_bill = fields.Boolean(string="Auto-create vendor bills")
    ucp_vendor_partner_id = fields.Many2one("res.partner", string="ePromo vendor")

    # Linked-account status (read-only, populated from the account singleton).
    ucp_account_id = fields.Many2one("ucp.epromo.account", string="Linked account", readonly=True)
    ucp_account_linked = fields.Boolean(readonly=True)
    ucp_account_needs_reconnect = fields.Boolean(readonly=True)
    ucp_account_info = fields.Char(string="ePromo account", readonly=True)
    ucp_account_detail = fields.Char(readonly=True)
    ucp_account_token = fields.Char(readonly=True)
    ucp_account_email = fields.Char(readonly=True)

    def _ucp_config(self):
        return self.env["ucp.epromo.config"].get_singleton()

    def _ucp_account(self):
        return self.env["ucp.epromo.account"].search([], limit=1)

    def get_values(self):
        res = super().get_values()
        cfg = self._ucp_config()
        account = self._ucp_account()
        res.update(
            ucp_base_url=cfg.base_url,
            ucp_external_base_url=cfg.external_base_url,
            ucp_client_id=cfg.client_id,
            ucp_redirect_uri=cfg.redirect_uri,
            ucp_profile_url=cfg.profile_url,
            ucp_shopping_endpoint=cfg.shopping_endpoint,
            ucp_auto_vendor_bill=cfg.auto_create_vendor_bill,
            ucp_vendor_partner_id=cfg.vendor_partner_id.id,
            ucp_account_id=account.id,
            ucp_account_linked=bool(account and account.linked),
            ucp_account_needs_reconnect=bool(account and account.needs_reconnect),
            ucp_account_info=self._account_info(account),
            ucp_account_detail=self._account_detail(account),
            ucp_account_token=self._account_token(account),
            ucp_account_email=account.email if account else False,
        )
        return res

    @staticmethod
    def _account_info(account):
        if account and account.linked:
            if account.email:
                who = account.email + ("" if account.email_verified else " (unverified)")
            elif account.epromo_sub:
                who = "ePromo user %s (no email provided)" % account.epromo_sub[:8]
            else:
                who = account.name
            return "Linked as %s" % who
        if account:
            return "Not linked yet"
        return "No ePromo account linked yet"

    @staticmethod
    def _account_detail(account):
        if not (account and account.linked):
            return "Click Connect to ePromo to sign in and pull your companies and addresses."
        companies = len(set(c for c in account.context_b2b_ids.mapped("company_name") if c))
        text = "%d compan%s · %d company channel(s) · %d delivery address(es) · %d bound to a warehouse" % (
            companies, "y" if companies == 1 else "ies",
            account.b2b_count, account.b2c_count, account.bound_count)
        if account.stale_binding_text:
            text += " · ⚠ " + account.stale_binding_text
        return text

    @staticmethod
    def _account_token(account):
        if account and account.linked:
            if account.token_expires_at:
                return ("Session stays active — access token refreshes automatically "
                        "(current one renews around %s UTC)" % account.token_expires_at)
            return "Session stays active — tokens refresh automatically"
        return ""

    def set_values(self):
        super().set_values()
        self._ucp_config().write({
            "base_url": self.ucp_base_url,
            "external_base_url": self.ucp_external_base_url,
            "client_id": self.ucp_client_id,
            "auto_create_vendor_bill": self.ucp_auto_vendor_bill,
            "vendor_partner_id": self.ucp_vendor_partner_id.id,
        })

    def action_ucp_discover(self):
        # Persist any typed base URL first, then discover against it.
        self.set_values()
        self._ucp_config().action_discover()
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_ucp_validate(self):
        """Run the connection health-check and report each result."""
        self.set_values()  # persist any edits (base URL, client_id) before testing
        ok, lines = self._ucp_config().validate_connection()
        return compat.notification(
            self.env, "ePromo settings OK" if ok else "ePromo settings need attention", "\n".join(lines),
            kind="success" if ok else "warning", sticky=True)

    def action_ucp_connect(self):
        """Start the ePromo OAuth (public/PKCE) linking flow from Settings.

        Persists the settings, ensures a linked-account record exists, and
        redirects the browser to ePromo's authorization endpoint.
        """
        self.set_values()
        cfg = self._ucp_config()
        if not cfg.client_id:
            raise UserError("Set the client_id (from ePromo) and Save before connecting.")
        cfg.ensure_discovered()
        account = self._ucp_account() or self.env["ucp.epromo.account"].create({"name": "ePromo account"})
        return account.action_start_link()

    def action_ucp_open_account(self):
        account = self._ucp_account()
        if not account:
            raise UserError("No ePromo account yet — click Connect to ePromo.")
        return {
            "type": "ir.actions.act_window",
            "name": "ePromo Account",
            "res_model": "ucp.epromo.account",
            "res_id": account.id,
            "view_mode": "form",
            "target": "current",
        }
