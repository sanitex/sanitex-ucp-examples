# -*- coding: utf-8 -*-
import logging
import time

import requests

from odoo import api, fields, models

from . import ucp_utils
from ..services import constants

_logger = logging.getLogger(__name__)

# ePromo's signing keys, by discovery root: (fetched at, keys). Refetched hourly, or when a webhook
# names a key we do not know (key rotation), at most once a minute.
_KEYS = {}
_KEYS_TTL = 3600
_KEYS_RETRY = 60


class UcpWebhookEvent(models.Model):
    """One order webhook received from ePromo. The event id is unique, so a redelivery (ePromo
    retries until it gets a 2xx) is recognised and not applied twice."""
    _name = "ucp.epromo.webhook.event"
    _description = "ePromo order webhook"
    _order = "id desc"

    event_id = fields.Char(required=True, index=True, readonly=True)
    order_id = fields.Char(string="ePromo order id", index=True, readonly=True)
    order_number = fields.Char(string="ePromo order", readonly=True)
    created_time = fields.Datetime(string="Event time", readonly=True)
    state = fields.Selection([
        ("applied", "Applied"),
        ("stale", "Older than what is shown"),
        ("unknown", "No matching order"),
    ], readonly=True)
    note = fields.Char(readonly=True)

    _sql_constraints = [("event_id_unique", "unique(event_id)", "This ePromo event was already received.")]

    @api.model
    def _receive(self, event_id, order):
        """Records and applies one verified event; a repeated event id is acknowledged and ignored."""
        if self.search_count([("event_id", "=", event_id)]):
            return False
        event = self.create({
            "event_id": event_id,
            "order_id": order.get("id"),
            "order_number": order.get("lt.epromo.order_number"),
            "created_time": ucp_utils.parse_dt(order.get("created_time")),
        })
        state, note = event._apply_order_event(order)
        event.write({"state": state, "note": note})
        return event

    def _apply_order_event(self, order):
        """Hook for the procurement plugins: bring the matching order up to date. Returns (state, note)."""
        return "unknown", False

    # ------------------------------------------------------------------ #
    @api.model
    def _business_keys(self, base_url, refresh=False):
        """The signing keys (JWKs) in ePromo's own profile."""
        cached = _KEYS.get(base_url)
        age = time.time() - cached[0] if cached else None
        if cached and (age < _KEYS_TTL and not (refresh and age >= _KEYS_RETRY)):
            return cached[1]
        try:
            resp = requests.get(base_url.rstrip("/") + constants.WELL_KNOWN_UCP, timeout=10)
            resp.raise_for_status()
            keys = resp.json().get("keys") or []
        except (requests.RequestException, ValueError) as exc:
            _logger.warning("ucp_epromo: could not read ePromo's signing keys: %s", exc)
            return cached[1] if cached else []
        _KEYS[base_url] = (time.time(), keys)
        return keys
