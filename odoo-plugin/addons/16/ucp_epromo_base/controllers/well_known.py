# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request

from .. import compat
from ..services import constants


class UcpWellKnown(http.Controller):
    """Hosts this client's UCP *platform* profile. ePromo fetches it (the URL we
    send in the UCP-Agent header) to negotiate the capability/version intersection."""

    @http.route("/.well-known/ucp", type="http", auth="public", methods=["GET"], csrf=False)
    def ucp_profile(self, **kwargs):
        version = constants.UCP_VERSION
        capabilities = {cap: [{"version": version}] for cap in constants.PLATFORM_CAPABILITIES}
        # Order webhooks need an address ePromo can reach: a public https origin, never localhost.
        base = (request.env["ucp.epromo.config"].sudo().get_singleton().external_base_url or "").rstrip("/")
        if base.startswith("https://"):
            capabilities["dev.ucp.shopping.order"] = [
                {"version": version, "config": {"webhook_url": base + "/ucp/epromo/webhook"}}]
        profile = {
            "ucp": {
                "version": version,
                "capabilities": capabilities,
            }
        }
        return compat.json_response(profile)
