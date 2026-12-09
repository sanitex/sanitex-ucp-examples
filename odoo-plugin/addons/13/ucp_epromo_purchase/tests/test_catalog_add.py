# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged

from odoo.addons.ucp_epromo_base import compat


@tagged("post_install", "-at_install")
class TestCatalogAddToOrder(TransactionCase):
    """Adding from the catalogue: ePromo's minimum and steps, one line per product, and a clear answer."""

    def setUp(self):
        super().setUp()
        self.warehouse = self.env["stock.warehouse"].search([], limit=1)
        account = self.env["ucp.epromo.account"].create({"name": "acc"})
        self.context = self.env["ucp.epromo.context"].create({
            "account_id": account.id, "context_id": "c1", "context_type": "b2b",
            "warehouse_id": self.warehouse.id})
        self.product = self.env["product.product"].create({"name": "Flour", "type": "consu"})
        self.env["ucp.epromo.product"].create({"product_id": self.product.id, "epromo_item_id": "TEST-ITEM-190"})
        self.search = self.env["ucp.epromo.catalog.search"].create({"context_id": self.context.id})

    def _card(self, minimum=25.0, step=25.0, item="TEST-ITEM-190"):
        return self.env["ucp.epromo.catalog.result"].create({
            "search_id": self.search.id, "item_id": item, "title": "Itališki miltai CAPUTO, 25 kg",
            "price_cents": 117, "currency": "EUR", "measure_unit": "kg",
            "minimum_quantity": minimum, "quantity_increment": step})

    def _lines(self):
        po = self.env["purchase.order"].search([("ucp_context_id", "=", self.context.id), ("state", "=", "draft")])
        return po, po.order_line.filtered(lambda l: l.product_id == self.product)

    def test_the_first_add_is_epromo_s_minimum(self):
        card = self._card()
        self.assertEqual(card.add_qty, 25.0)
        action = card.action_add_selected()
        po, line = self._lines()
        self.assertEqual((len(line), line.product_qty, line.price_unit), (1, 25.0, 1.17))
        params = action["params"]
        self.assertEqual(params["type"], "success")
        self.assertIn(po.name, params["title"])
        self.assertIn("25 kg", params["message"])
        self.assertEqual(params["links"][0]["url"], compat.record_url(po))
        self.assertEqual(params["next"], compat.reload_view())

    def test_adding_again_raises_the_same_line_by_one_step(self):
        card = self._card()
        card.action_add_selected()
        card.action_add_selected()
        card.action_add_selected()
        po, line = self._lines()
        self.assertEqual(len(po.order_line), 1, "one line per product")
        self.assertEqual(line.product_qty, 75.0)
        self.assertEqual(line.price_unit, 1.17, "the ePromo price survives the quantity change")
        compat.invalidate(card, ["in_order_info"])
        self.assertEqual(card.in_order_info, "75 kg in %s" % po.name)

    def test_a_hand_edited_quantity_is_rounded_up_to_the_next_valid_one(self):
        card = self._card(minimum=10.0, step=10.0)
        card.action_add_selected()
        po, line = self._lines()
        line.product_qty = 13
        card.action_add_selected()
        self.assertEqual(line.product_qty, 20.0)

    def test_without_rules_one_is_added(self):
        card = self._card(minimum=0.0, step=0.0)
        self.assertEqual(card.add_qty, 1.0)
        card.action_add_selected()
        self.assertEqual(self._lines()[1].product_qty, 1.0)

    def test_steps_and_minimums_combine(self):
        card = self._card(minimum=5.0, step=2.5)
        # UCP quantities are whole: a 2.5 step is ordered in fives, as ePromo applies it.
        self.assertEqual(card._ucp_next_qty(0), 5)
        self.assertEqual(card._ucp_next_qty(5), 10)
        self.assertEqual(card._ucp_next_qty(6), 10)
        self.assertEqual(card._ucp_next_qty(7.5), 10)
        self.assertEqual(self._card(minimum=2.5, step=2.5)._ucp_next_qty(0), 5)

    def test_a_minimum_off_its_step_is_added_from_the_minimum(self):
        # ePromo sells 3 by 2 as 3, 5, 7 and refuses 4.
        card = self._card(minimum=3.0, step=2.0)
        self.assertEqual(card.add_qty, 3.0)
        self.assertEqual([card._ucp_next_qty(q) for q in (0, 3, 4, 5)], [3, 5, 5, 7])

    def test_an_unmapped_item_says_what_to_do(self):
        action = self._card(item="UNMAPPED").action_add_selected()
        self.assertEqual(action["params"]["title"], "Map this item first")
        self.assertFalse(self._lines()[0])
