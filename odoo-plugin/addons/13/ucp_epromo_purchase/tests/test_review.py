# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged

from odoo.addons.ucp_epromo_base import compat


@tagged("post_install", "-at_install")
class TestConfirmThroughReview(TransactionCase):
    """Confirm Order on an ePromo order shows ePromo's answer first; Place order places it in the chosen slot."""

    def setUp(self):
        super().setUp()
        warehouse = self.env["stock.warehouse"].search([], limit=1)
        account = self.env["ucp.epromo.account"].create({"name": "acc"})
        self.context = self.env["ucp.epromo.context"].create({
            "account_id": account.id, "context_id": "c1", "context_type": "b2b", "warehouse_id": warehouse.id})
        flour = self.env["product.product"].create({"name": "Flour", "type": "consu"})
        self.env["ucp.epromo.product"].create({"product_id": flour.id, "epromo_item_id": "SKU1"})
        vendor = self.env["ucp.epromo.config"].get_singleton().get_ucp_vendor()
        self.po = self.env["purchase.order"].create({
            "partner_id": vendor.id, "picking_type_id": warehouse.in_type_id.id,
            "order_line": [(0, 0, {"product_id": flour.id, "product_qty": 3, "price_unit": 1.0, "name": "Flour"})]})
        self.Ctx = type(self.env["ucp.epromo.context"])

    def _quote(self, satisfied=True):
        slot = lambda i, day: {"option_id": "opt%d" % i, "title": "Delivery %s" % day,
                               "earliest": "2026-10-%sT09:00:00Z" % day, "latest": "2026-10-%sT17:00:00Z" % day,
                               "shipping_cents": 500}
        return {
            "delivery_options": [slot(1, "20"), slot(2, "21")],
            "min_order": {"satisfied": satisfied, "current_cents": 300, "minimum_cents": 5000,
                          "remaining_cents": 4700, "currency": "EUR"},
            "free_delivery": {"remaining_cents": 1000, "currency": "EUR"},
            "line_items": [{"item": {"id": "SKU1"}, "quantity": 3, "totals": [{"type": "subtotal", "amount": 519}]}],
            "delivery_cents": 500, "tax_cents": 0, "total_cents": 1019, "messages": [], "adjustments": [],
        }

    def test_confirm_opens_the_review_with_epromo_s_answer(self):
        with patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: self._quote()):
            action = self.po.action_ucp_review()
        review = self.env.ref("ucp_epromo_purchase.view_purchase_order_ucp_review")
        self.assertEqual((action["target"], action["res_id"], action["views"][0][0]), ("new", self.po.id, review.id))
        self.assertEqual(self.po.state, "draft", "nothing is ordered by opening the review")
        self.assertEqual(len(self.po.ucp_delivery_option_ids), 2)
        self.assertEqual(self.po.ucp_delivery_option_id.option_id, "opt1", "the earliest slot is preselected")
        self.assertAlmostEqual(self.po.order_line.filtered(lambda l: l.product_id.name == "Flour").price_unit, 1.73)
        self.assertTrue(self.po.ucp_min_order_ok)

    def test_place_order_uses_the_slot_the_buyer_picked(self):
        with patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: self._quote()):
            self.po.action_ucp_review()
        self.po.ucp_delivery_option_id = self.po.ucp_delivery_option_ids.filtered(lambda o: o.option_id == "opt2")
        seen = {}

        def place(ctx, line_items, idempotency_key=None, target_time=None, **kw):
            seen["target_time"] = target_time
            return {"order_id": "ord_1", "order_number": "ULT1", "line_items": [], "total_cents": 1019,
                    "delivery_cents": 500, "debt_cover_cents": 0}
        with patch.object(self.Ctx, "place_credit_order", place):
            action = self.po.action_ucp_place()
        self.assertEqual(seen["target_time"], "2026-10-21T09:00:00Z")
        self.assertEqual(self.po.state, "purchase")
        self.assertEqual(self.po.ucp_order_number, "ULT1")
        self.assertEqual(action, compat.reload_view())

    def test_below_the_minimum_is_shown_and_nothing_placed(self):
        with patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: self._quote(satisfied=False)):
            self.po.action_ucp_review()
        self.assertFalse(self.po.ucp_min_order_ok)
        self.assertIn("add 47.00 EUR", self.po.ucp_min_order_info)
        self.assertEqual(self.po.state, "draft")

    def test_the_review_view_loads(self):
        review = self.env.ref("ucp_epromo_purchase.view_purchase_order_ucp_review")
        arch = compat.form_arch(self.env["purchase.order"], review.id)
        self.assertIn('name="action_ucp_place"', arch)
        main = compat.form_arch(self.env["purchase.order"])
        self.assertIn('name="action_ucp_review"', main)
        self.assertNotIn("ePromo delivery &amp; totals", main)

    def test_another_slot_brings_its_delivery_fee(self):
        quote = self._quote()
        quote["delivery_options"][1]["shipping_cents"] = 900
        with patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: quote):
            self.po.action_ucp_review()
        review = self.env.ref("ucp_epromo_purchase.view_purchase_order_ucp_review")
        with Form(self.po, view=review) as form:
            form.ucp_delivery_option_id = self.po.ucp_delivery_option_ids.filtered(lambda o: o.option_id == "opt2")
            self.assertAlmostEqual(form.amount_untaxed, 5.19 + 9.00)
        line = self.po.order_line.filtered(lambda l: l.product_id.default_code == "EPROMO-DELIVERY")
        self.assertAlmostEqual(line.price_unit, 9.0, msg="the fee of the chosen slot is kept")

    def test_the_slot_picker_can_search(self):
        with patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: self._quote()):
            self.po.action_ucp_review()
        found = self.env["ucp.epromo.po.delivery.option"].name_search("Delivery 21", [("order_id", "=", self.po.id)])
        self.assertEqual([name for _id, name in found], ["Delivery 21 · delivery 5.00 %s" % self.po.currency_id.name])

    # ---- credit ePromo won't give ----------------------------------------- #
    def _quote_without_credit(self):
        quote = self._quote()
        note = "Credit-account payment is not available: 0.00 EUR remaining on the company credit line does not cover this order (10.19 EUR)."
        quote["credit"] = {"offered": False, "note": note}
        quote["messages"] = [{"code": "lt.epromo.credit_insufficient", "content": note}]
        return quote

    def test_the_review_says_when_credit_cannot_pay_and_nothing_is_placed(self):
        with patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: self._quote_without_credit()):
            self.po.action_ucp_review()
        self.assertFalse(self.po.ucp_credit_ok)
        self.assertIn("0.00 EUR remaining", self.po.ucp_credit_note)
        self.assertFalse(self.po.ucp_quote_messages, "the credit note is the red box, not an ePromo change")
        placed = []
        with patch.object(self.Ctx, "place_credit_order", lambda *a, **kw: placed.append(1)), \
                self.assertRaisesRegex(UserError, "Not placed: Credit-account payment is not available"):
            self.po.action_ucp_place()
        self.assertEqual((placed, self.po.state), ([], "draft"))

    def test_credit_is_available_again_on_the_next_quote(self):
        with patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: self._quote_without_credit()):
            self.po.action_ucp_review()
        with patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: self._quote()):
            self.po.action_ucp_review()
        self.assertTrue(self.po.ucp_credit_ok)
        self.assertFalse(self.po.ucp_credit_note)

    def test_the_credit_line_says_what_is_left(self):
        credit = {"credit_balance": {"amount": 110565241, "currency": "EUR"},
                  "credit_limit": {"amount": 99999900, "currency": "EUR"},
                  "credit_remaining": {"amount": 0, "currency": "EUR"},
                  "credit_blocked": False, "credit_unlimited": False}
        with patch.object(self.Ctx, "get_credit", lambda *a, **kw: credit):
            self.assertEqual(self.po._ucp_credit_text(),
                             "1105652.41 EUR balance · 999999.00 EUR limit · 0.00 EUR left · ⚠ no credit left")
        credit["credit_remaining"]["amount"] = 50000
        with patch.object(self.Ctx, "get_credit", lambda *a, **kw: credit):
            self.assertTrue(self.po._ucp_credit_text().endswith("· 500.00 EUR left"))

    def test_the_nightly_job_says_on_the_rfq_why_it_was_not_placed(self):
        Cron = self.env["ucp.epromo.reorder.purchase.cron"]
        flour = self.po.order_line.product_id
        self.po.button_cancel()
        warehouse = self.context.warehouse_id
        rule = self.env["stock.warehouse.orderpoint"].create({
            "product_id": flour.id, "warehouse_id": warehouse.id, "location_id": warehouse.lot_stock_id.id,
            "product_min_qty": 1, "product_max_qty": 3})
        # The job commits per warehouse unless the registry is in test mode.
        with patch.object(type(self.env.registry), "in_test_mode", lambda *a: True), \
                patch.object(type(Cron), "_needed_lines", lambda *a, **kw: [(flour, 3, rule)]), \
                patch.object(self.Ctx, "switch_to", lambda *a, **kw: {}), \
                patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: self._quote_without_credit()):
            Cron._reorder_one(self.context, self.po.partner_id, True)
        rfq = self.env["purchase.order"].search([("state", "=", "draft"), ("id", "!=", self.po.id)],
                                                order="id desc", limit=1)
        self.assertIn(flour, rfq.order_line.product_id)
        self.assertEqual(rfq.order_line.filtered(lambda l: l.product_id == flour).orderpoint_id, rule,
                         "linked to its rule, Odoo's own scheduler counts the line as being bought")
        self.assertIn("Not placed automatically: Credit-account payment is not available",
                      " ".join(rfq.message_ids.mapped("body")))
