# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQuantityRulesOnTheOrder(TransactionCase):
    """ePromo does not round to its minimum or steps: the RFQ form does, and nothing invalid is sent."""

    def setUp(self):
        super().setUp()
        self.warehouse = self.env["stock.warehouse"].search([], limit=1)
        account = self.env["ucp.epromo.account"].create({"name": "acc"})
        self.context = self.env["ucp.epromo.context"].create({
            "account_id": account.id, "context_id": "c1", "context_type": "b2b",
            "warehouse_id": self.warehouse.id})
        self.flour = self.env["product.product"].create({"name": "Flour", "type": "consu"})
        self.map = self.env["ucp.epromo.product"].create({
            "product_id": self.flour.id, "epromo_item_id": "TEST-ITEM-190",
            "minimum_quantity": 25.0, "quantity_increment": 25.0})
        vendor = self.env["ucp.epromo.config"].get_singleton().get_ucp_vendor()
        self.po = self.env["purchase.order"].create({
            "partner_id": vendor.id, "picking_type_id": self.warehouse.in_type_id.id,
            "order_line": [(0, 0, {"product_id": self.flour.id, "product_qty": 25, "price_unit": 1.17, "name": "Flour"})],
        })

    def test_the_form_raises_a_quantity_to_the_next_valid_one(self):
        with Form(self.po) as form:
            with form.order_line.edit(0) as line:
                line.product_qty = 13
                self.assertEqual(line.product_qty, 25)
                line.product_qty = 30
                self.assertEqual(line.product_qty, 50)
        self.assertEqual(self.po.order_line.product_qty, 50)

    def test_a_valid_quantity_is_left_alone(self):
        with Form(self.po) as form:
            with form.order_line.edit(0) as line:
                line.product_qty = 75
                self.assertEqual(line.product_qty, 75)

    def test_an_item_without_rules_is_not_touched(self):
        self.map.write({"minimum_quantity": 0, "quantity_increment": 0})
        with Form(self.po) as form:
            with form.order_line.edit(0) as line:
                line.product_qty = 13
                self.assertEqual(line.product_qty, 13)

    def test_a_fractional_step_is_ordered_in_whole_multiples(self):
        # A 2.5 kg bag: UCP quantities are whole, so ePromo takes it in fives.
        self.map.write({"minimum_quantity": 2.5, "quantity_increment": 2.5})
        with Form(self.po) as form:
            with form.order_line.edit(0) as line:
                line.product_qty = 2.5
                self.assertEqual(line.product_qty, 5)
                line.product_qty = 7.5
                self.assertEqual(line.product_qty, 10)
        self.assertEqual(self.map.rule_text(), "from 5 in steps of 5 (its 2.5 step in whole numbers)")
        self.assertEqual(self.po._ucp_line_items(), [{"item": {"id": "TEST-ITEM-190"}, "quantity": 10}])

    def test_a_fraction_is_never_cut_down_when_sent(self):
        self.map.write({"minimum_quantity": 0, "quantity_increment": 0})
        with Form(self.po) as form:
            with form.order_line.edit(0) as line:
                line.product_qty = 2.5
                self.assertEqual(line.product_qty, 3)
        self.po.order_line.product_qty = 2.5   # e.g. set by an import, not the form
        with self.assertRaisesRegex(UserError, r"Flour: 2.5 — ePromo sells it in whole units \(next valid: 3\)"):
            self.po.action_ucp_quote()
        self.assertEqual(self.po._ucp_line_items()[0]["quantity"], 3)

    def test_an_order_that_is_not_for_epromo_is_not_touched(self):
        other = self.env["res.partner"].create({"name": "Other vendor"})
        po = self.env["purchase.order"].create({"partner_id": other.id})
        with Form(po) as form:
            with form.order_line.new() as line:
                line.product_id = self.flour
                line.product_qty = 13
                self.assertEqual(line.product_qty, 13)

    def test_an_invalid_quantity_is_never_quoted_or_placed(self):
        self.po.order_line.product_qty = 13   # e.g. set by an import, not the form
        with self.assertRaisesRegex(UserError, r"Flour: 13 — ePromo sells it from 25 in steps of 25 \(next valid: 25\)"):
            self.po.action_ucp_quote()
        with self.assertRaisesRegex(UserError, "can't be ordered from ePromo"):
            self.po.button_confirm()
        self.assertEqual(self.po.state, "draft")

    def test_adding_from_the_catalogue_brings_the_rule_up_to_date(self):
        self.map.write({"minimum_quantity": 0, "quantity_increment": 0})
        search = self.env["ucp.epromo.catalog.search"].create({"context_id": self.context.id})
        card = self.env["ucp.epromo.catalog.result"].create({
            "search_id": search.id, "item_id": "TEST-ITEM-190", "title": "Flour", "price_cents": 117,
            "minimum_quantity": 10.0, "quantity_increment": 5.0})
        card.action_add_selected()
        self.assertEqual((self.map.minimum_quantity, self.map.quantity_increment), (10.0, 5.0))
