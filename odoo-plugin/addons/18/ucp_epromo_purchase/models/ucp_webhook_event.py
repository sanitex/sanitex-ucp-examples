# -*- coding: utf-8 -*-
from odoo import models

PAYMENT_LABELS = {"settled": "Paid", "pending": "Awaiting payment", "failed": "Payment failed", "refunded": "Refunded"}


def order_status(order):
    """One line for the buyer from the order's line statuses."""
    statuses = [li.get("status") for li in order.get("line_items") or []]
    if statuses and all(s == "removed" for s in statuses):
        return "Cancelled"
    if statuses and all(s in ("fulfilled", "removed") for s in statuses):
        return "Delivered"
    if any(s in ("partial", "fulfilled") for s in statuses):
        return "Partly delivered"
    return "Processing"


class UcpWebhookEventPurchase(models.Model):
    _inherit = "ucp.epromo.webhook.event"

    def _apply_order_event(self, order):
        po = self.env["purchase.order"].search([("ucp_order_id", "=", order.get("id"))], limit=1)
        if not po:
            return super()._apply_order_event(order)
        # Every event is the whole order; an older one arriving late must not undo a newer one.
        if self.created_time and po.ucp_order_event_at and self.created_time <= po.ucp_order_event_at:
            return "stale", "an event of %s was already applied" % po.ucp_order_event_at
        return "applied", po._ucp_apply_order(order, self.created_time)
