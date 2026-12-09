# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import constants, oauth
from ..services.client import UcpClient
from ..services.errors import UcpError

_logger = logging.getLogger(__name__)


class UcpConfig(models.Model):
    _name = "ucp.epromo.config"
    _description = "ePromo UCP Connection"

    name = fields.Char(default="ePromo UCP", required=True)

    # Discovery root of the merchant (ePromo).
    base_url = fields.Char(
        string="ePromo base URL", required=True, default=constants.DEFAULT_BASE_URL,
        help="Merchant discovery root; /.well-known/ucp and /.well-known/oauth-authorization-server "
             "are read from here.")

    # Our own public origin — drives the redirect_uri and the hosted profile URL.
    external_base_url = fields.Char(
        string="This Odoo's public URL", required=True, default="http://localhost:8069",
        help="Public origin of this Odoo. The OAuth redirect and the UCP-Agent profile are built "
             "from it and MUST match what is registered with ePromo byte-for-byte.")

    redirect_uri = fields.Char(compute="_compute_urls")
    profile_url = fields.Char(compute="_compute_urls",
                              help="Hosted UCP platform profile sent in the UCP-Agent header.")

    # Public/PKCE client id — provisioned out-of-band and entered here. The
    # addon does not register clients; it only consumes this id.
    client_id = fields.Char(copy=False, help="Public OAuth client_id issued by ePromo.")

    # Discovered OAuth server metadata (RFC 8414).
    issuer = fields.Char(readonly=True)
    authorization_endpoint = fields.Char(readonly=True)
    token_endpoint = fields.Char(readonly=True)
    revocation_endpoint = fields.Char(readonly=True)
    userinfo_endpoint = fields.Char(readonly=True)

    # Discovered REST base for dev.ucp.shopping.
    shopping_endpoint = fields.Char(readonly=True)

    # Vendor-bill (middle path) settings.
    auto_create_vendor_bill = fields.Boolean(
        string="Auto-create vendor bills",
        help="When an ePromo order completes, also post a native vendor bill for accounting.")
    vendor_partner_id = fields.Many2one(
        "res.partner", string="ePromo vendor",
        help="Supplier used on generated vendor bills.")

    # ------------------------------------------------------------------ #
    @api.depends("external_base_url")
    def _compute_urls(self):
        for cfg in self:
            base = (cfg.external_base_url or "").rstrip("/")
            cfg.redirect_uri = base + "/ucp/epromo/callback"
            cfg.profile_url = base + constants.WELL_KNOWN_UCP

    @api.model
    def get_singleton(self):
        cfg = self.search([], limit=1)
        if not cfg:
            cfg = self.create({})
        return cfg

    # ------------------------------------------------------------------ #
    def action_discover(self):
        """Fetch OAuth server metadata + the shopping REST endpoint."""
        self.ensure_one()
        try:
            meta = oauth.discover_oauth_metadata(self.base_url)
            shopping = oauth.discover_shopping_endpoint(self.base_url)
        except UcpError as exc:
            raise UserError("Discovery failed: %s" % exc)
        self.write({
            "issuer": meta.get("issuer"),
            "authorization_endpoint": meta.get("authorization_endpoint"),
            "token_endpoint": meta.get("token_endpoint"),
            "revocation_endpoint": meta.get("revocation_endpoint"),
            "userinfo_endpoint": meta.get("userinfo_endpoint"),
            "shopping_endpoint": shopping,
        })
        return True

    def ensure_discovered(self):
        self.ensure_one()
        if not (self.token_endpoint and self.authorization_endpoint and self.shopping_endpoint):
            self.action_discover()
        return self

    def validate_connection(self):
        """Health-check the configuration. Returns (ok: bool, lines: list[str])."""
        self.ensure_one()
        import requests
        lines = []
        ok = True

        # 1) client_id present.
        if self.client_id:
            lines.append("✓ client_id set")
        else:
            ok = False
            lines.append("✗ client_id is missing — paste the id from ePromo")

        # 2) Merchant discovery (also fills the OAuth + shopping endpoints).
        try:
            self.action_discover()
            lines.append("✓ ePromo discovery OK (authorize/token/shopping endpoints resolved)")
        except (UcpError, UserError) as exc:
            ok = False
            lines.append("✗ ePromo discovery failed: %s" % exc)

        # 3) This Odoo actually serves its UCP profile. The public port (e.g. 8070
        #    host) can differ from the in-container port (8069), so the container
        #    can't always reach its own public URL — try the internal loopback too.
        candidates = [self.profile_url,
                      "http://127.0.0.1:8069/.well-known/ucp",
                      "http://localhost:8069/.well-known/ucp"]
        served = False
        for url in candidates:
            try:
                resp = requests.get(url, timeout=5)
                if resp.status_code == 200 and isinstance(resp.json(), dict) \
                        and "ucp" in resp.json():
                    served = True
                    break
            except Exception:  # noqa: BLE001 - try the next candidate
                continue
        if served:
            lines.append("✓ This Odoo serves its UCP profile (/.well-known/ucp)")
        else:
            ok = False
            lines.append("✗ /.well-known/ucp is not being served by this Odoo")

        return ok, lines

    # ------------------------------------------------------------------ #
    def get_client(self, access_token=None):
        """Build a UcpClient bound to the discovered endpoints."""
        self.ensure_one()
        self.ensure_discovered()
        return UcpClient(
            endpoint=self.shopping_endpoint,
            profile_url=self.profile_url,
            epromo_root=self.base_url,
            access_token=access_token,
        )
