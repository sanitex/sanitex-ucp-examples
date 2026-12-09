# -*- coding: utf-8 -*-
import json
import logging

from odoo import http
from odoo.http import request

from .. import compat
from ..services import constants, webhook_verify

_logger = logging.getLogger(__name__)


class UcpOrderWebhook(http.Controller):
    """Receives ePromo's order webhooks: the URL this Odoo publishes as ``config.webhook_url`` on the
    order capability of its profile. Only a request ePromo signed is accepted; it is answered at once."""

    @http.route("/ucp/epromo/webhook", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def order_event(self, **kwargs):
        httpreq = request.httprequest
        body = httpreq.get_data()
        headers = {k.lower(): v for k, v in httpreq.headers.items()}
        cfg = request.env["ucp.epromo.config"].sudo().get_singleton()
        events = request.env["ucp.epromo.webhook.event"].sudo()

        # The sender must say it is the ePromo we are connected to (UCP-Agent), and prove it (signature).
        expected = (cfg.base_url or "").rstrip("/") + constants.WELL_KNOWN_UCP
        if webhook_verify.agent_profile(headers.get("ucp-agent")) != expected:
            return self._refuse(403, "UCP-Agent is not the connected ePromo")
        args = ("POST", httpreq.host, httpreq.path, headers, body)
        try:
            webhook_verify.verify(*args, keys=events._business_keys(cfg.base_url))
        except webhook_verify.WebhookRejected as exc:
            if not str(exc).startswith("unknown key"):
                return self._refuse(401, str(exc))
            try:   # ePromo may have rotated its key: read its profile again.
                webhook_verify.verify(*args, keys=events._business_keys(cfg.base_url, refresh=True))
            except webhook_verify.WebhookRejected as again:
                return self._refuse(401, str(again))

        try:
            order = json.loads(body)
        except ValueError:
            return self._refuse(400, "the body is not JSON")
        event_id = headers.get("webhook-id") or ""
        if not event_id or not isinstance(order, dict) or order.get("event_id", event_id) != event_id or not order.get("id"):
            return self._refuse(400, "Webhook-Id and the order are required")

        events._receive(event_id, order)
        return compat.json_response({"status": "ok"})

    @staticmethod
    def _refuse(status, reason):
        _logger.warning("ucp_epromo: webhook refused (%s): %s", status, reason)
        return compat.json_response({"error": reason}, status=status)
