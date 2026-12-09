# -*- coding: utf-8 -*-
import logging
import werkzeug

from odoo import http
from odoo.http import request

from ..services import oauth
from ..services.errors import UcpError

_logger = logging.getLogger(__name__)


def _page(title, body):
    return request.make_response(
        "<html><head><title>%s</title></head><body style='font-family:sans-serif;max-width:640px;"
        "margin:40px auto'>%s</body></html>" % (title, body),
        headers=[("Content-Type", "text/html; charset=utf-8")],
    )


class UcpOAuthCallback(http.Controller):
    """OAuth redirect endpoint. Runs in the initiating manager's Odoo session
    (auth='user'), exchanges the code with PKCE, and persists the rotated token
    set — committing immediately so a rotation is never lost."""

    @http.route("/ucp/epromo/callback", type="http", auth="user", methods=["GET"], csrf=False)
    def callback(self, **params):
        error = params.get("error")
        if error:
            return _page("ePromo linking failed",
                         "<h3>Linking failed</h3><p>%s: %s</p>" % (
                             error, params.get("error_description", "")))

        state = params.get("state")
        code = params.get("code")
        iss = params.get("iss")
        if not state or not code:
            return _page("ePromo linking failed", "<h3>Missing code/state.</h3>")

        Flow = request.env["ucp.epromo.oauth.flow"].sudo()
        flow = Flow.search([("state", "=", state), ("used", "=", False)], limit=1)
        if not flow:
            return _page("ePromo linking failed", "<h3>Unknown or expired request (state).</h3>")

        cfg = request.env["ucp.epromo.config"].sudo().get_singleton()
        try:
            cfg.ensure_discovered()
        except UcpError as exc:
            return _page("ePromo linking failed", "<h3>Discovery failed: %s</h3>" % exc)

        # RFC 9207: iss MUST match the discovered issuer byte-for-byte.
        if iss and cfg.issuer and iss != cfg.issuer:
            return _page("ePromo linking failed",
                         "<h3>Issuer mismatch</h3><p>Expected %s, got %s.</p>" % (cfg.issuer, iss))

        try:
            tok = oauth.exchange_code(
                cfg.token_endpoint, code, flow.code_verifier, cfg.client_id, cfg.redirect_uri)
        except UcpError as exc:
            return _page("ePromo linking failed", "<h3>Token exchange failed</h3><p>%s</p>" % exc)

        account = flow.account_id.sudo()
        account.store_token_set(tok)
        # A fresh login starts a new chain in a context ePromo picks; until the sync
        # below says which, no local context may claim the token is bound to it.
        account.context_ids.write({"is_current": False})
        flow.used = True
        request.env.cr.commit()  # persist rotated refresh token immediately

        # Best-effort context discovery so the channels list is ready to bind.
        try:
            account.sync_contexts()
            request.env.cr.commit()
        except Exception as exc:  # non-fatal
            _logger.warning("ucp_epromo: sync_contexts after link failed: %s", exc)

        url = "/web#id=%s&model=ucp.epromo.account&view_type=form" % account.id
        return werkzeug.utils.redirect(url)
