# -*- coding: utf-8 -*-
import datetime
import logging

import odoo
from odoo import api, fields, models

from .. import compat
from ..services import oauth, tokens
from ..services.errors import UcpError

_logger = logging.getLogger(__name__)


class UcpTokenHolder(models.AbstractModel):
    """Mixin for records that hold an OAuth token set (the linked account).

    Refresh tokens rotate, so the ONLY place we refresh is here, and we commit
    the rotated token immediately. Call `valid_access_token()` / `get_client()`
    exclusively from controller routes or the cron's own transaction — never
    from a read-only/report path, or a rotation could be rolled back and log the
    user out.
    """
    _name = "ucp.epromo.token.holder"
    _description = "UCP Token Holder Mixin"

    access_token = fields.Char(readonly=True, copy=False, groups="ucp_epromo_base.group_ucp_manager")
    refresh_token = fields.Char(readonly=True, copy=False, groups="ucp_epromo_base.group_ucp_manager")
    token_expires_epoch = fields.Integer(readonly=True, copy=False)
    token_expires_at = fields.Datetime(compute="_compute_token_expires_at", string="Token expires")
    scope = fields.Char(readonly=True, copy=False)
    linked = fields.Boolean(compute="_compute_linked", string="Linked")
    needs_reconnect = fields.Boolean(
        readonly=True, copy=False, string="Reconnect required",
        help="Set when ePromo rejects the stored session (expired/revoked). Ordering, "
             "pricing and credit checks won't work until the account is reconnected.")

    @api.depends("token_expires_epoch")
    def _compute_token_expires_at(self):
        for rec in self:
            rec.token_expires_at = datetime.datetime.fromtimestamp(
                rec.token_expires_epoch, datetime.timezone.utc).replace(tzinfo=None) \
                if rec.token_expires_epoch else False

    @api.depends("refresh_token", "access_token")
    def _compute_linked(self):
        for rec in self:
            # Token fields are manager-only; anyone may know whether a session exists.
            tok = rec.sudo()
            rec.linked = bool(tok.refresh_token or tok.access_token)

    # ------------------------------------------------------------------ #
    def _config(self):
        return self.env["ucp.epromo.config"].get_singleton()

    def store_token_set(self, tok):
        """Persist a normalized token response. Keeps the existing refresh token
        if the response omits one (e.g. some context-switch responses)."""
        self.ensure_one()
        vals = {
            "access_token": tok.get("access_token"),
            "token_expires_epoch": tok.get("expires_at") or 0,
            "scope": tok.get("scope") or self.scope,
        }
        if tok.get("refresh_token"):
            vals["refresh_token"] = tok["refresh_token"]
        # Any successful token set means the session is healthy again.
        if self.needs_reconnect:
            vals["needs_reconnect"] = False
        self.sudo().write(vals)

    def _flag_needs_reconnect(self):
        self.sudo().write({"needs_reconnect": True})
        self._commit()

    def _commit(self):
        # Persist rotated refresh tokens right away, except inside test transactions.
        if not (self.env.registry.in_test_mode() or odoo.modules.module.current_test):
            self.env.cr.commit()

    def lock_token_row(self):
        """Serialize every rotation of THIS holder's token (refresh or context switch).

        A refresh token is single-use; if two requests rotate the same token
        concurrently (e.g. the credit field computing on a form load while a
        catalogue search runs), ePromo accepts the first and flags the second as a
        REPLAY — revoking the entire chain. The row lock makes the second wait, then
        re-read the token the first one just rotated. Released by the next commit."""
        self.ensure_one()
        self.env.cr.execute(
            "SELECT id FROM %s WHERE id = %%s FOR UPDATE" % self._table, (self.id,))
        compat.invalidate(self, ["access_token", "refresh_token", "token_expires_epoch"])
        if "context_ids" in self._fields:
            compat.invalidate(self.context_ids, ["is_current"])

    def _refresh(self):
        self.ensure_one()
        cfg = self._config()
        self.lock_token_row()
        # Double-checked: another request may have refreshed while we waited on the lock.
        if not tokens.needs_refresh(self.token_expires_epoch):
            return self.access_token
        if not self.refresh_token:
            self._flag_needs_reconnect()
            raise UcpError("ePromo session expired — reconnect the ePromo account "
                           "(Settings ▸ ePromo UCP ▸ Reconnect).")
        cfg.ensure_discovered()
        try:
            tok = oauth.refresh_access_token(cfg.token_endpoint, self.refresh_token, cfg.client_id)
        except UcpError as exc:
            # A rejected/revoked refresh token can only be recovered by reconnecting —
            # flag it so the UI can prompt the admin instead of surfacing raw OAuth text.
            if "invalid_grant" in str(exc):
                self._flag_needs_reconnect()
                raise UcpError("ePromo session expired — reconnect the ePromo account "
                               "(Settings ▸ ePromo UCP ▸ Reconnect).")
            raise
        self.store_token_set(tok)
        self._commit()  # persists the rotation and releases the row lock
        _logger.info("ucp_epromo: refreshed + rotated token for %s (id=%s)", self._name, self.id)
        return self.access_token

    def valid_access_token(self):
        self.ensure_one()
        if tokens.needs_refresh(self.token_expires_epoch):
            return self._refresh()
        return self.access_token

    def get_client(self):
        """A UcpClient carrying a valid (refreshed) token for this holder."""
        self.ensure_one()
        cfg = self._config()
        return cfg.get_client(access_token=self.valid_access_token())
