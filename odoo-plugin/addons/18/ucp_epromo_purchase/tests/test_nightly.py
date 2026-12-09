# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


class FakeClient:
    """ePromo's catalogue lookup: a price for each item id in prices, nothing for the others."""

    def __init__(self, prices):
        self.prices = prices
        self.asked = []

    def catalog_lookup(self, ids, context=None):
        self.asked.append(sorted(ids))
        return {"products": [{"id": i, "variants": [{"id": i, "sku": i, "price": {"amount": self.prices[i]}}]}
                             for i in ids if i in self.prices]}


@tagged("post_install", "-at_install")
class TestNightlyReorder(TransactionCase):
    """The nightly job with real reordering rules, stock and mappings: only the call to ePromo is faked."""

    def setUp(self):
        super().setUp()
        cfg = self.env["ucp.epromo.config"].get_singleton()
        cfg.client_id = "test-client"
        cfg.auto_confirm_reorder = False
        self.vendor = cfg.get_ucp_vendor()
        self.warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        self.stock = self.warehouse.lot_stock_id
        account = self.env["ucp.epromo.account"].create({"name": "acc"})
        self.context = self.env["ucp.epromo.context"].create({
            "account_id": account.id, "context_id": "c1", "context_type": "b2b", "label": "Kitchen",
            "warehouse_id": self.warehouse.id})
        buy = self.env.ref("purchase_stock.route_warehouse0_buy")
        self.flour = self._product("Flour", "SKU-FLOUR", buy)
        self.milk = self._product("Milk", "SKU-MILK", buy)
        self.Cron = self.env["ucp.epromo.reorder.purchase.cron"]
        self.Ctx = type(self.env["ucp.epromo.context"])

    def _product(self, name, item_id, route, **mapping):
        product = self.env["product.product"].create({
            "name": name, "type": "consu", "is_storable": True, "route_ids": [(6, 0, route.ids)]})
        if item_id:
            self.env["ucp.epromo.product"].create(dict(mapping, product_id=product.id, epromo_item_id=item_id))
        return product

    def _rule(self, product, low, high, **extra):
        vals = {"product_id": product.id, "warehouse_id": self.warehouse.id, "location_id": self.stock.id,
                "product_min_qty": low, "product_max_qty": high}
        vals.update(extra)
        return self.env["stock.warehouse.orderpoint"].create(vals)

    def _on_hand(self, product, qty):
        self.env["stock.quant"]._update_available_quantity(product, self.stock, qty)

    def _run(self, prices=None):
        client = FakeClient(prices if prices is not None else {"SKU-FLOUR": 117, "SKU-MILK": 113})
        # The job commits per warehouse unless the registry is in test mode.
        with patch.object(type(self.env.registry), "in_test_mode", lambda *a: True), \
                patch.object(self.Ctx, "get_client", lambda *a, **kw: client):
            self.Cron.run_reordering()
        return client

    def _rfqs(self):
        return self.env["purchase.order"].search([("partner_id", "=", self.vendor.id), ("state", "=", "draft")])

    def _ordered(self, product):
        lines = self.env["purchase.order.line"].search([("product_id", "=", product.id), ("state", "=", "draft")])
        return sum(lines.mapped("product_qty"))

    # ---- what is needed ---------------------------------------------------- #
    def test_what_is_below_its_minimum_is_ordered_up_to_the_maximum(self):
        self._rule(self.flour, 10, 50)
        self._on_hand(self.flour, 4)
        self._rule(self.milk, 5, 20)
        self._on_hand(self.milk, 12)  # above its minimum
        self.assertEqual([(p, q) for p, q, _op in self.Cron._needed_lines(self.warehouse)], [(self.flour, 46)])

    def test_epromo_s_minimum_and_step_round_the_quantity_up(self):
        cheese = self._product("Mozzarella", "SKU-CHEESE", self.env.ref("purchase_stock.route_warehouse0_buy"),
                               minimum_quantity=2.5, quantity_increment=2.5)
        self._rule(cheese, 10, 54)
        self.assertEqual([q for _p, q, _op in self.Cron._needed_lines(self.warehouse)], [55])

    def test_an_unmapped_product_is_left_to_the_buyer(self):
        salt = self._product("Salt", None, self.env.ref("purchase_stock.route_warehouse0_buy"))
        self._rule(salt, 10, 50)
        self.assertEqual(self.Cron._needed_lines(self.warehouse), [])

    # ---- the RFQ ----------------------------------------------------------- #
    def test_one_priced_rfq_per_warehouse_with_lines_linked_to_their_rules(self):
        flour_rule = self._rule(self.flour, 10, 50)
        milk_rule = self._rule(self.milk, 5, 20)
        client = self._run()
        rfq = self._rfqs()
        self.assertEqual(len(rfq), 1)
        self.assertEqual(rfq.ucp_context_id, self.context)
        self.assertEqual(rfq.picking_type_id, self.warehouse.in_type_id)
        self.assertEqual(client.asked, [["SKU-FLOUR", "SKU-MILK"]])
        by_product = {l.product_id: l for l in rfq.order_line}
        self.assertEqual((by_product[self.flour].product_qty, round(by_product[self.flour].price_unit, 2),
                          by_product[self.flour].orderpoint_id), (50, 1.17, flour_rule))
        self.assertEqual((by_product[self.milk].product_qty, round(by_product[self.milk].price_unit, 2),
                          by_product[self.milk].orderpoint_id), (20, 1.13, milk_rule))

    def test_a_second_night_does_not_order_the_same_again(self):
        self._rule(self.flour, 10, 50)
        self._run()
        self._run()
        self.assertEqual(len(self._rfqs()), 1)
        self.assertEqual(self._ordered(self.flour), 50)

    def test_after_a_placed_order_its_incoming_counts(self):
        self._rule(self.flour, 10, 50)
        self._run()
        rfq = self._rfqs()
        rfq.write({"partner_ref": "ULT1"})
        # Placed outside ePromo's call: the incoming receipt is what matters here.
        with patch.object(type(rfq), "_ucp_place_order", lambda *a, **kw: None):
            rfq.button_confirm()
        self.assertEqual(rfq.state, "purchase")
        self._run()
        self.assertFalse(self._rfqs(), "50 are on their way, above the minimum of 10")

    def test_odoo_s_own_scheduler_does_not_order_it_again(self):
        self._rule(self.flour, 10, 50)
        self._run()
        self.assertEqual(self._ordered(self.flour), 50)
        Scheduler = self.env["procurement.group"] if "procurement.group" in self.env else self.env["stock.rule"]
        Scheduler.run_scheduler()
        self.assertEqual(self._ordered(self.flour), 50, "the ePromo RFQ already covers the rule")

    def test_a_product_epromo_does_not_price_is_named_on_the_rfq(self):
        self._rule(self.flour, 10, 50)
        self._rule(self.milk, 5, 20)
        self._run(prices={"SKU-FLOUR": 117})
        rfq = self._rfqs()
        milk = rfq.order_line.filtered(lambda l: l.product_id == self.milk)
        self.assertEqual(milk.price_unit, 0.0)
        notes = " ".join(rfq.message_ids.mapped("body"))
        self.assertIn("gave no price for: Milk.", notes)
        self.assertNotIn("Flour", notes.split("gave no price for:")[1])

    def test_a_warehouse_without_a_channel_is_not_reordered(self):
        self.context.warehouse_id = False
        self._rule(self.flour, 10, 50)
        self._run()
        self.assertFalse(self._rfqs())

    def test_a_warehouse_whose_link_is_switched_off_is_not_reordered(self):
        self.context.is_bound = False
        self._rule(self.flour, 10, 50)
        self._run()
        self.assertFalse(self._rfqs())
        self.context.is_bound = True
        self._run()
        self.assertTrue(self._rfqs())

    def test_nothing_is_ordered_until_the_client_is_set_up(self):
        self.env["ucp.epromo.config"].get_singleton().client_id = False
        self._rule(self.flour, 10, 50)
        self._run()
        self.assertFalse(self._rfqs())

    # ---- placed by the job ------------------------------------------------- #
    def _quote(self, qty=50):
        return {"delivery_options": [{"option_id": "opt1", "title": "Tomorrow", "earliest": "2026-10-20T09:00:00Z",
                                      "latest": "2026-10-20T17:00:00Z", "shipping_cents": 500}],
                "min_order": {"satisfied": True}, "free_delivery": {},
                "line_items": [{"item": {"id": "SKU-FLOUR"}, "quantity": qty,
                                "totals": [{"type": "subtotal", "amount": 117 * qty}]}],
                "delivery_cents": 500, "tax_cents": 0, "total_cents": 117 * qty + 500,
                "messages": [], "adjustments": [], "credit": {"offered": True}}

    def _run_placing(self, quote):
        self.env["ucp.epromo.config"].get_singleton().auto_confirm_reorder = True
        placed = []

        def place(ctx, line_items, **kw):
            placed.append(line_items)
            return {"order_id": "ord_1", "order_number": "ULT9", "line_items": [], "total_cents": 6350,
                    "delivery_cents": 500, "debt_cover_cents": 0}
        with patch.object(self.Ctx, "switch_to", lambda *a, **kw: {}), \
                patch.object(self.Ctx, "quote_credit_order", lambda *a, **kw: quote), \
                patch.object(self.Ctx, "place_credit_order", place):
            self._run()
        return placed

    def test_with_automatic_placing_on_the_rfq_is_placed(self):
        self._rule(self.flour, 10, 50)
        placed = self._run_placing(self._quote())
        self.assertEqual(len(placed), 1)
        po = self.env["purchase.order"].search([("partner_id", "=", self.vendor.id)])
        self.assertEqual((po.state, po.ucp_order_number), ("purchase", "ULT9"))

    def test_a_quantity_epromo_changes_is_left_for_the_buyer(self):
        self._rule(self.flour, 10, 50)
        quote = self._quote(qty=40)
        quote["adjustments"] = [{"item_id": "SKU-FLOUR", "requested": 50, "quantity": 40}]
        placed = self._run_placing(quote)
        self.assertEqual(placed, [])
        rfq = self._rfqs()
        self.assertEqual(len(rfq), 1)
        self.assertIn("Not placed automatically", " ".join(rfq.message_ids.mapped("body")))
