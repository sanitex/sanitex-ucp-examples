# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from .. import compat
from ..services import constants, oauth
from ..services.errors import UcpError

_logger = logging.getLogger(__name__)


class UcpAccount(models.Model):
    _name = "ucp.epromo.account"
    _inherit = ["ucp.epromo.token.holder"]
    _description = "ePromo Linked Account"

    name = fields.Char(default="ePromo account", required=True)
    email = fields.Char(string="ePromo email",
                        help="Auto-filled from ePromo when available; otherwise enter it here for reference.")
    email_verified = fields.Boolean(string="Email verified", readonly=True)
    epromo_sub = fields.Char(string="ePromo subject id", readonly=True,
                             help="Stable identifier of the signed-in ePromo user (userinfo 'sub').")
    identity_label = fields.Char(compute="_compute_identity_label", string="Signed in as")

    @api.depends("email", "name", "epromo_sub")
    def _compute_identity_label(self):
        for acc in self:
            label = acc.email or (acc.name if acc.name != "ePromo account" else False)
            if not label:
                label = ("ePromo user %s" % acc.epromo_sub[:8]) if acc.epromo_sub else acc.name
            acc.identity_label = label
    user_id = fields.Many2one("res.users", string="Linked by", default=lambda s: s.env.user)
    context_ids = fields.One2many("ucp.epromo.context", "account_id", string="Contexts")
    context_b2b_ids = fields.One2many("ucp.epromo.context", "account_id", string="Company channels",
                                      domain=[("context_type", "=", "b2b")])
    context_b2c_ids = fields.One2many("ucp.epromo.context", "account_id", string="Delivery addresses",
                                      domain=[("context_type", "=", "b2c")])
    context_count = fields.Integer(compute="_compute_context_counts")
    b2b_count = fields.Integer(string="Company channel count", compute="_compute_context_counts")
    b2c_count = fields.Integer(string="Delivery address count", compute="_compute_context_counts")
    bound_count = fields.Integer(string="Bound warehouse count", compute="_compute_context_counts")
    warehouse_summary = fields.Char(string="Warehouse binding", compute="_compute_context_counts")
    stale_binding_text = fields.Char(
        string="Bound to channels ePromo no longer offers", compute="_compute_context_counts",
        help="Warehouses bound to channels that ePromo's latest list for this login no longer has.")

    @api.depends("context_ids", "context_ids.context_type", "context_ids.warehouse_id",
                 "context_ids.is_bound", "context_ids.is_available")
    def _compute_context_counts(self):
        for acc in self:
            acc.context_count = len(acc.context_ids)
            acc.b2b_count = len(acc.context_ids.filtered(lambda c: c.context_type == "b2b"))
            acc.b2c_count = len(acc.context_ids.filtered(lambda c: c.context_type == "b2c"))
            acc.bound_count = len(acc.context_ids.filtered("is_bound"))
            acc.warehouse_summary = "%d of %d company channels bound to a warehouse" % (
                acc.bound_count, acc.b2b_count)
            stale = acc.context_ids.filtered(lambda c: c.is_bound and not c.is_available)
            acc.stale_binding_text = (
                "ePromo no longer offers %s to this login, so no order can be placed for %s. Bind %s "
                "to a channel ePromo still lists (the greyed rows are the old ones)." % (
                    ", ".join("“%s”" % (c.label or c.context_id) for c in stale),
                    ", ".join(stale.mapped("warehouse_id.name")),
                    "that warehouse" if len(stale.mapped("warehouse_id")) == 1 else "those warehouses",
                )) if stale else False

    # ------------------------------------------------------------------ #
    def action_start_link(self):
        """Begin the OAuth authorization-code + PKCE flow (post-activation).

        Redirects the browser to ePromo's authorization endpoint. The rotated
        tokens land back via /ucp/epromo/callback.
        """
        self.ensure_one()
        cfg = self._config()
        cfg.ensure_discovered()
        if not cfg.client_id:
            raise UserError("Register the UCP client and enter its client id in the ePromo UCP settings first.")
        verifier, challenge = oauth.generate_pkce()
        state = oauth.random_state()
        self.env["ucp.epromo.oauth.flow"].create({
            "state": state,
            "code_verifier": verifier,
            "account_id": self.id,
            "kind": "link",
        })
        url = oauth.build_authorize_url(
            cfg.authorization_endpoint, cfg.client_id, cfg.redirect_uri,
            constants.SCOPE_STR, challenge, state)
        return {"type": "ir.actions.act_url", "url": url, "target": "self"}

    def action_sync_contexts(self):
        self.ensure_one()
        self.sync_contexts()
        return {
            "type": "ir.actions.act_window",
            "res_model": "ucp.epromo.context",
            "view_mode": "tree,form",
            "domain": [("account_id", "=", self.id)],
            "name": "ePromo Contexts",
        }

    def action_refresh_identity(self):
        """Re-pull userinfo on demand and report what ePromo returned."""
        self.ensure_one()
        info = self.fetch_identity() or {}
        got = [k for k in ("email", "name", "given_name", "family_name", "preferred_username")
               if info.get(k)]
        if got:
            msg = "Fetched from ePromo: %s" % ", ".join(got)
            kind = "success"
        else:
            msg = ("ePromo returned no profile claims for this token (only 'sub'). "
                   "The SSO profile isn't attached yet — sign out of ePromo and Re-link "
                   "with a fresh login, or check the profile on ePromo's side.")
            kind = "warning"
        return compat.notification(self.env, "ePromo identity", msg, kind=kind, sticky=True)

    def fetch_identity(self):
        """Store the signed-in ePromo email/name from the userinfo endpoint.
        Best-effort; never raises. Commits its own token rotation via get_client."""
        self.ensure_one()
        cfg = self._config()
        cfg.ensure_discovered()
        if not cfg.userinfo_endpoint:
            return
        try:
            info = oauth.get_userinfo(cfg.userinfo_endpoint, self.valid_access_token())
        except UcpError as exc:
            _logger.warning("ucp_epromo: userinfo fetch failed: %s", exc)
            return
        vals = {}
        email = info.get("email") or info.get("preferred_username")
        if email:
            vals["email"] = email
        if "email_verified" in info:
            vals["email_verified"] = bool(info.get("email_verified"))
        if info.get("sub"):
            vals["epromo_sub"] = info["sub"]
        # Prefer a full name; fall back to given+family, then company/username.
        name = info.get("name") or " ".join(
            p for p in (info.get("given_name"), info.get("family_name")) if p).strip()
        name = name or info.get("company_name") or info.get("preferred_username")
        if name:
            vals["name"] = name
        if vals:
            self.write(vals)
        return info

    def sync_contexts(self):
        """Populate/refresh the account's contexts from GET /ucp/identity/contexts."""
        self.ensure_one()
        self.fetch_identity()
        try:
            data = self.get_client().list_contexts()
        except UcpError as exc:
            raise UserError("Could not list contexts: %s" % exc)
        Context = self.env["ucp.epromo.context"]
        listed = set()
        for c in (data or {}).get("contexts", []):
            listed.add(c["id"])
            vals = {
                "is_available": True,
                "account_id": self.id,
                "context_id": c["id"],
                "context_type": c.get("type"),
                "label": c.get("label"),
                "address": c.get("address"),
                "is_current": bool(c.get("is_current")),
                "is_consented": bool(c.get("is_consented")),
            }
            existing = Context.search(
                [("account_id", "=", self.id), ("context_id", "=", c["id"])], limit=1)
            if existing:
                # Don't clobber the local warehouse binding.
                existing.write(vals)
            else:
                Context.create(vals)
        # Channels ePromo no longer lists for this login are kept with their binding, so it can be
        # seen and moved, but flagged: ePromo refuses to act for them (403 context_unavailable).
        gone = Context.search([("account_id", "=", self.id), ("context_id", "not in", list(listed))])
        gone.write({"is_available": False, "is_current": False})
        if gone.filtered("is_bound"):
            _logger.warning("ucp_epromo: ePromo no longer lists %d bound channel(s) for account %s: %s",
                            len(gone.filtered("is_bound")), self.id,
                            ", ".join(gone.filtered("is_bound").mapped("display_name")))
        return True


class UcpOAuthFlow(models.Model):
    """Short-lived server-side store binding an OAuth `state` to its PKCE
    verifier across the browser redirect. Read/deleted by the callback route."""
    _name = "ucp.epromo.oauth.flow"
    _description = "UCP OAuth Flow (PKCE state)"
    _rec_name = "state"

    state = fields.Char(required=True, index=True)
    code_verifier = fields.Char(required=True)
    account_id = fields.Many2one("ucp.epromo.account", ondelete="cascade")
    kind = fields.Char(default="link")  # link | (reserved) switch
    used = fields.Boolean(default=False)

    @api.model
    def gc_expired(self, minutes=30):
        """Vacuum stale/used flows."""
        limit = fields.Datetime.subtract(fields.Datetime.now(), minutes=minutes)
        self.search(["|", ("used", "=", True), ("create_date", "<", limit)]).unlink()
