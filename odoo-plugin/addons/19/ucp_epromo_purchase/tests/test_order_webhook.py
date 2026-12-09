# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOrderWebhookOnPurchaseOrder(TransactionCase):
    """An ePromo order webhook brings the matching purchase order's ePromo status up to date."""

    def setUp(self):
        super().setUp()
        vendor = self.env["ucp.epromo.config"].get_singleton().get_ucp_vendor()
        self.po = self.env["purchase.order"].create({"partner_id": vendor.id, "ucp_order_id": "ord-1"})
        self.Events = self.env["ucp.epromo.webhook.event"]

    @staticmethod
    def _order(statuses, payment="settled", at="2026-10-14T10:00:00Z", number="ULT00012345"):
        return {
            "id": "ord-1", "created_time": at, "lt.epromo.order_number": number,
            "lt.epromo.payment": {"status": payment},
            "line_items": [{"id": "li_%d" % i, "status": s} for i, s in enumerate(statuses)],
        }

    def test_the_order_shows_epromo_s_status_and_payment(self):
        event = self.Events._receive("evt_1", self._order(["processing", "processing"], payment="pending"))
        self.assertEqual(event.state, "applied")
        self.assertEqual((self.po.ucp_order_status, self.po.ucp_payment_status), ("Processing", "Awaiting payment"))
        self.assertEqual(self.po.ucp_order_number, "ULT00012345")
        self.assertIn("Processing (0 of 2 lines done), Awaiting payment", " ".join(self.po.message_ids.mapped("body")))

    def test_delivery_progress_is_followed(self):
        self.Events._receive("evt_1", self._order(["partial", "processing"], at="2026-10-14T10:00:00Z"))
        self.assertEqual(self.po.ucp_order_status, "Partly delivered")
        self.Events._receive("evt_2", self._order(["fulfilled", "removed"], at="2026-10-14T11:00:00Z"))
        self.assertEqual(self.po.ucp_order_status, "Delivered")
        self.Events._receive("evt_3", self._order(["removed", "removed"], at="2026-10-14T12:00:00Z"))
        self.assertEqual(self.po.ucp_order_status, "Cancelled")

    def test_an_older_event_arriving_late_changes_nothing(self):
        self.Events._receive("evt_new", self._order(["fulfilled"], at="2026-10-14T11:00:00Z"))
        late = self.Events._receive("evt_old", self._order(["processing"], at="2026-10-14T10:00:00Z"))
        self.assertEqual(late.state, "stale")
        self.assertEqual(self.po.ucp_order_status, "Delivered")

    def test_an_unchanged_status_posts_no_new_note(self):
        self.Events._receive("evt_1", self._order(["processing"], at="2026-10-14T10:00:00Z"))
        notes = len(self.po.message_ids)
        self.Events._receive("evt_2", self._order(["processing"], at="2026-10-14T10:05:00Z"))
        self.assertEqual(len(self.po.message_ids), notes)

    def test_a_redelivered_event_is_ignored(self):
        self.Events._receive("evt_1", self._order(["processing"]))
        self.assertFalse(self.Events._receive("evt_1", self._order(["fulfilled"], at="2026-10-14T12:00:00Z")))
        self.assertEqual(self.po.ucp_order_status, "Processing")

    def test_an_event_for_an_order_not_placed_here_is_kept_as_unknown(self):
        order = dict(self._order(["processing"]), id="someone-else")
        self.assertEqual(self.Events._receive("evt_x", order).state, "unknown")
        self.assertFalse(self.po.ucp_order_status)
