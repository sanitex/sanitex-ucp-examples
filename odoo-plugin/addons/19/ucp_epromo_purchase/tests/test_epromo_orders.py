# -*- coding: utf-8 -*-
"""An ePromo order is an ordinary purchase order with the ePromo vendor, it never goes by email, and the buyer can order in their own unit."""
from unittest.mock import patch

from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged

from odoo.addons.ucp_epromo_base import compat


class FakeClient:
    def __init__(self, items):
        self.items = items  # {item id: (price cents, stock text)}

    def catalog_lookup(self, ids, context=None):
        return {"products": [{"id": i, "variants": [{"id": i, "sku": i, "price": {"amount": self.items[i][0]},
                                                     "metadata": {"stock_text": self.items[i][1]}}]}
                             for i in ids if i in self.items]}


@tagged("post_install", "-at_install")
class TestEpromoOrders(TransactionCase):

    def setUp(self):
        super().setUp()
        self.warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        account = self.env["ucp.epromo.account"].create({"name": "acc"})
        self.context = self.env["ucp.epromo.context"].create({
            "account_id": account.id, "context_id": "c1", "context_type": "b2b", "warehouse_id": self.warehouse.id})
        self.vendor = self.env["ucp.epromo.config"].get_singleton().get_ucp_vendor()
        self.other_vendor = self.env["res.partner"].create({"name": "Local dairy", "email": "orders@dairy.test"})
        self.units = self.env.ref("uom.product_uom_unit")
        self.box = compat.bigger_uom(self.env, "Dėžė (12)", self.units, 12)
        self.milk = self.env["product.product"].create({"name": "Milk", "type": "consu", "is_storable": True})
        self.map = self.env["ucp.epromo.product"].create({
            "product_id": self.milk.id, "epromo_item_id": "T1001", "measure_unit": "vnt.",
            "minimum_quantity": 12, "quantity_increment": 12})
        self.Ctx = type(self.context)

    def _order(self, vendor=None, qty=12, uom=None):
        return self.env["purchase.order"].create({
            "partner_id": (vendor or self.vendor).id, "picking_type_id": self.warehouse.in_type_id.id,
            "order_line": [(0, 0, {"product_id": self.milk.id, "name": "Milk", "product_qty": qty, "price_unit": 0.68,
                                   "product_uom_id": (uom or self.units).id})]})

    def _in_boxes(self):
        self.map.write({"order_uom_id": self.box.id, "epromo_per_order_unit": 12})

    # ---- never by email ------------------------------------------- #
    def test_an_epromo_order_is_not_sent_by_email(self):
        with self.assertRaisesRegex(UserError, "goes to ePromo through the plugin, not by email"):
            self._order().action_rfq_send()

    def test_another_vendor_s_order_is_still_sent_by_email(self):
        action = self._order(vendor=self.other_vendor).action_rfq_send()
        self.assertEqual(action.get("res_model"), "mail.compose.message")

    def test_the_email_buttons_are_hidden_on_epromo_orders(self):
        arch = etree.fromstring(compat.form_arch(self.env["purchase.order"]))
        buttons = arch.xpath("//header/button[@name='action_rfq_send']")
        self.assertEqual(len(buttons), 3)
        for button in buttons:
            self.assertIn("ucp_context_id", etree.tostring(button, encoding="unicode"))

    def test_epromo_orders_get_no_receipt_reminder_email(self):
        PO = self.env["purchase.order"]
        if not hasattr(PO, "_get_orders_to_remind"):
            return  # Odoo 13 sends none
        self.vendor.receipt_reminder_email = True
        self.other_vendor.receipt_reminder_email = True
        epromo, other = self._order(), self._order(vendor=self.other_vendor)
        (epromo | other).write({"state": "purchase"})
        reminded = PO._get_orders_to_remind()
        self.assertIn(other, reminded)
        self.assertNotIn(epromo, reminded)

    # ---- the standard purchase order ------------------------------ #
    def test_another_vendor_s_order_is_confirmed_as_before(self):
        order = self._order(vendor=self.other_vendor)
        self.assertFalse(order.ucp_context_id)
        with patch.object(self.Ctx, "place_credit_order", side_effect=AssertionError("not an ePromo order")):
            order.button_confirm()
        self.assertEqual(order.state, "purchase")

    def test_the_epromo_vendor_and_a_linked_warehouse_make_an_epromo_order(self):
        order = self.env["purchase.order"].create({"partner_id": self.other_vendor.id,
                                                   "picking_type_id": self.warehouse.in_type_id.id})
        self.assertFalse(order.ucp_context_id)
        order.partner_id = self.vendor
        self.assertEqual(order.ucp_context_id, self.context)

    def test_lines_show_epromo_s_price_and_stock(self):
        order = self._order()
        order.order_line.price_unit = 0
        with patch.object(self.Ctx, "get_client", lambda *a, **kw: FakeClient({"T1001": (68, "50+")})):
            order.action_ucp_refresh_prices()
        self.assertAlmostEqual(order.order_line.price_unit, 0.68)
        self.assertEqual(order.order_line.ucp_stock_text, "50+")

    def test_the_catalogue_opened_from_an_order_adds_to_that_order(self):
        older, newer = self._order(), self._order()
        older.order_line.unlink()
        action = older.action_ucp_catalogue()
        search = self.env["ucp.epromo.catalog.search"].with_context(**action["context"]).create({})
        self.assertEqual((search.context_id, search.purchase_id), (self.context, older))
        row = self.env["ucp.epromo.catalog.result"].create({
            "search_id": search.id, "item_id": "T1001", "title": "Pienas", "price_cents": 68,
            "minimum_quantity": 12, "quantity_increment": 12, "measure_unit": "vnt.", "stock_text": "50+"})
        row.action_add_selected()
        self.assertEqual(older.order_line.product_id, self.milk)
        self.assertEqual(older.order_line.ucp_stock_text, "50+")
        self.assertEqual(len(newer.order_line), 1, "the newer draft is left alone")

    # ---- placing: one order, one idempotency key --------------------------- #
    def test_two_orders_named_alike_never_share_a_key(self):
        """Another company's P00001 (or another Odoo's) with the same lines is another order: ePromo
        would refuse it with 409 as a repeat of the first."""
        first, second = self._order(), self._order()
        second.name = first.name
        self.assertNotEqual(first._ucp_idem_key(), second._ucp_idem_key())
        database = self.env["ir.config_parameter"].sudo().get_param("database.uuid")[:8]
        self.assertIn(database, first._ucp_idem_key())

    def test_the_same_lines_keep_the_key_and_edited_lines_get_a_new_one(self):
        order = self._order()
        key = order._ucp_idem_key()
        self.assertEqual(order._ucp_idem_key(), key, "a confirm retry hits the same checkout")
        order.order_line.product_qty = 24
        self.assertNotEqual(order._ucp_idem_key(), key)

    # ---- the buyer's own unit ------------------------------------- #
    def test_by_default_an_order_is_in_epromo_s_units(self):
        self.assertEqual(self._order(qty=24)._ucp_line_items(), [{"item": {"id": "T1001"}, "quantity": 24}])

    def test_one_box_goes_to_epromo_as_12(self):
        self._in_boxes()
        order = self._order(qty=1, uom=self.box)
        self.assertEqual(order._ucp_line_items(), [{"item": {"id": "T1001"}, "quantity": 12}])

    def test_40_bags_go_to_epromo_as_1000_kg(self):
        kg = self.env.ref("uom.product_uom_kgm")
        bag = compat.bigger_uom(self.env, "Maišas (25 kg)", kg, 25)
        Product = self.env["product.product"]
        # Bought in kg too: Odoo 13 and 18 have a purchase unit (uom_po...), 19 doesn't.
        flour = Product.create(dict({"name": "Flour", "type": "consu", "uom_id": kg.id},
                                    **{f: kg.id for f in Product._fields if f.startswith("uom_po")}))
        self.env["ucp.epromo.product"].create({
            "product_id": flour.id, "epromo_item_id": "T1002", "measure_unit": "kg", "minimum_quantity": 25,
            "quantity_increment": 25, "order_uom_id": bag.id, "epromo_per_order_unit": 25})
        order = self.env["purchase.order"].create({
            "partner_id": self.vendor.id, "picking_type_id": self.warehouse.in_type_id.id,
            "order_line": [(0, 0, {"product_id": flour.id, "name": "Flour", "product_qty": 40, "price_unit": 1,
                                   "product_uom_id": bag.id})]})
        self.assertEqual(order._ucp_line_items(), [{"item": {"id": "T1002"}, "quantity": 1000}])
        self.assertAlmostEqual(order.order_line.product_uom_qty, 1000, msg="Odoo receives 1000 kg too")

    def test_a_box_is_priced_as_12_of_epromo_s(self):
        self._in_boxes()
        order = self._order(qty=1, uom=self.box)
        order.order_line.price_unit = 0
        with patch.object(self.Ctx, "get_client", lambda *a, **kw: FakeClient({"T1001": (68, "50+")})):
            order.action_ucp_refresh_prices()
        self.assertAlmostEqual(order.order_line.price_unit, 8.16)

    def test_epromo_s_quantities_and_prices_come_back_in_boxes(self):
        self._in_boxes()
        order = self._order(qty=1, uom=self.box)
        order._ucp_apply_pricing({"line_items": [
            {"item": {"id": "T1001"}, "quantity": 24, "totals": [{"type": "subtotal", "amount": 1632}]}]})
        self.assertAlmostEqual(order.order_line.product_qty, 2)
        self.assertAlmostEqual(order.order_line.price_unit, 8.16)
        order._ucp_set_quantities({"T1001": 36})
        self.assertAlmostEqual(order.order_line.product_qty, 3)

    def test_picking_the_product_puts_the_line_in_boxes(self):
        self._in_boxes()
        with Form(self._order(qty=12)) as form:
            with form.order_line.new() as line:
                line.product_id = self.milk
                self.assertEqual(line.product_uom_id if "product_uom_id" in line._view["fields"] else self.box, self.box)
                self.assertEqual(line.product_qty, 1, "one box: ePromo's minimum of 12")

    def test_a_box_that_isn_t_epromo_s_step_is_raised_and_said_so(self):
        box10 = compat.bigger_uom(self.env, "Dėžė (10)", self.units, 10)
        self.map.write({"order_uom_id": box10.id, "epromo_per_order_unit": 10})
        line = self._order(qty=1, uom=box10).order_line
        self.assertAlmostEqual(line._ucp_buyable(), 1.2, msg="12 vnt. is the least ePromo sells")
        with self.assertRaisesRegex(UserError, r"from 12 in steps of 12 \(1 Dėžė \(10\) = 10 vnt\.\)"):
            line.order_id._ucp_check_quantities()

    def test_the_catalogue_adds_a_box(self):
        self._in_boxes()
        order = self._order()
        order.order_line.unlink()
        search = self.env["ucp.epromo.catalog.search"].create({"context_id": self.context.id, "purchase_id": order.id})
        row = self.env["ucp.epromo.catalog.result"].create({
            "search_id": search.id, "item_id": "T1001", "title": "Pienas", "price_cents": 68,
            "minimum_quantity": 12, "quantity_increment": 12, "measure_unit": "vnt."})
        row.action_add_selected()
        self.assertEqual((order.order_line.product_qty, order.order_line.product_uom_id), (1, self.box))
        self.assertAlmostEqual(order.order_line.price_unit, 8.16)
        row.action_add_selected()
        self.assertEqual(order.order_line.product_qty, 2, "one more of ePromo's steps: one more box")
        self.assertIn("2 Dėžė (12) (24 vnt.) in", row.in_order_info)

    def test_the_nightly_job_orders_in_boxes(self):
        self._in_boxes()
        self.env["stock.warehouse.orderpoint"].create({
            "product_id": self.milk.id, "warehouse_id": self.warehouse.id, "location_id": self.warehouse.lot_stock_id.id,
            "product_min_qty": 12, "product_max_qty": 30})
        Cron = self.env["ucp.epromo.reorder.purchase.cron"]
        self.assertEqual([q for _p, q, _op in Cron._needed_lines(self.warehouse)], [3],
                         "30 vnt. needed: 36 is what ePromo sells, 3 boxes")
        self.assertEqual(Cron._order_uom(self.map, self.milk), self.box)
