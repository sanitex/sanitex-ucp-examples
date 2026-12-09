# -*- coding: utf-8 -*-
import datetime
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.ucp_epromo_base import compat


@tagged("post_install", "-at_install")
class TestPurchaseOrderPlacement(TransactionCase):

    def setUp(self):
        super().setUp()
        if not self.env.company.country_id:  # a tax needs one (Odoo 16 takes it from the company)
            self.env.company.country_id = self.env.ref("base.lt")
        cfg = self.env["ucp.epromo.config"].get_singleton()
        self.vendor = cfg.get_ucp_vendor()
        self.warehouse = self.env["stock.warehouse"].search([], limit=1)
        account = self.env["ucp.epromo.account"].create({"name": "acc"})
        self.context = self.env["ucp.epromo.context"].create({
            "account_id": account.id, "context_id": "c1", "context_type": "b2b",
            "warehouse_id": self.warehouse.id})
        self.vat21 = self.env["account.tax"].create({
            "name": "PVM 21% (test)", "amount": 21.0, "amount_type": "percent",
            "type_tax_use": "purchase"})
        self.product = self.env["product.product"].create({
            "name": "Flour", "type": "consu", "is_storable": True,
            "supplier_taxes_id": [(6, 0, self.vat21.ids)]})
        self.env["ucp.epromo.product"].create({"product_id": self.product.id,
                                               "epromo_item_id": "SKU1"})
        self.po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "picking_type_id": self.warehouse.in_type_id.id,
            "order_line": [(0, 0, {"product_id": self.product.id, "product_qty": 3,
                                   "price_unit": 1.0, "name": "Flour",
                                   "taxes_id": [(6, 0, self.vat21.ids)]})],
        })

    def _confirm(self, result):
        base = {"order_id": "ord_1", "checkout_id": "chk_1", "line_items": [],
                "total_cents": 300, "delivery_cents": 0, "debt_cover_percent": 30.0,
                "debt_cover_cents": 0}
        base.update(result)
        Ctx = type(self.env["ucp.epromo.context"])
        with patch.object(Ctx, "place_credit_order", lambda *a, **kw: base):
            self.po.button_confirm()

    def test_ePromo_delivery_date_reaches_lines_and_receipt(self):
        self.assertEqual(self.po.ucp_context_id, self.context)
        when = datetime.datetime(2026, 10, 12, 5, 0)
        self._confirm({"delivery_earliest": when})
        self.assertEqual(self.po.date_planned, when)
        self.assertEqual(self.po.order_line.mapped("date_planned"), [when])
        self.assertEqual(self.po.picking_ids.scheduled_date, when)

    def test_ePromo_delivery_date_survives_its_quantities_and_the_vendor_lead_time(self):
        # Writing ePromo's quantity makes Odoo recompute the line date from the vendor's lead time.
        self.env["product.supplierinfo"].create({
            compat.SUPPLIER_PARTNER: self.vendor.id, "product_tmpl_id": self.product.product_tmpl_id.id,
            "delay": 1, "price": 1.0})
        when = datetime.datetime(2026, 10, 18, 22, 0)
        self._confirm({"delivery_earliest": when, "line_items": [
            {"item": {"id": "SKU1"}, "quantity": 4,
             "totals": [{"type": "total", "amount": 400}]}]})
        self.assertEqual(self.po.order_line.product_qty, 4)
        self.assertEqual(self.po.date_planned, when)
        self.assertEqual(self.po.order_line.mapped("date_planned"), [when])
        self.assertEqual(self.po.picking_ids.scheduled_date, when)

    def test_an_item_the_erp_refuses_is_named_and_the_order_stays_a_draft(self):
        def refuse(*a, **kw):
            raise UserError(
                "ePromo did not place the order; nothing was ordered.\nOne or more items in this order are "
                "no longer available at the ERP (out of stock or blocked): SKU1. Reload the checkout, "
                "remove the affected item(s), and try again.")
        Ctx = type(self.env["ucp.epromo.context"])
        with patch.object(Ctx, "place_credit_order", refuse), self.assertRaises(UserError) as caught:
            self.po.button_confirm()
        message = caught.exception.args[0]
        self.assertIn("(out of stock or blocked): Flour (SKU1).", message)
        self.assertIn("Remove Flour from this order", message)
        self.assertEqual(self.po.state, "draft")
        self.assertFalse(self.po.ucp_order_id)

    def test_a_new_rfq_is_not_logged_as_a_purchase_order(self):
        self.assertIn("Request for Quotation created", " ".join(self.po.message_ids.mapped("body")))

    def test_the_delivery_fee_is_billed_with_the_goods(self):
        self._confirm({"delivery_cents": 500, "total_cents": 1105})
        delivery = self.po.order_line.filtered(lambda l: l.product_id.default_code == "EPROMO-DELIVERY")
        self.assertEqual(delivery.price_unit, 5.0)
        self.assertEqual(delivery.product_id.purchase_method, "purchase",
                         "a fee is billed on what was ordered, it is never received")

    def test_no_surcharge_line_when_no_fee_was_charged(self):
        self._confirm({})
        self.assertEqual(len(self.po.order_line), 1)
        self.assertFalse(self.po.ucp_debt_cover_percent)

    def test_surcharge_line_carries_the_charged_fee(self):
        self._confirm({"debt_cover_cents": 1500, "total_cents": 6500})
        surcharge = self.po.order_line.filtered(lambda l: "Debt-cover" in (l.name or ""))
        self.assertEqual(surcharge.price_unit, 15.0)
        self.assertEqual(self.po.ucp_debt_cover_percent, 30.0)

    # ---- VAT ------------------------------------------------------------ #
    _LINE = {"item": {"id": "SKU1"}, "quantity": {"total": 3},
             "totals": [{"type": "subtotal", "amount": 519}]}

    def test_placed_lines_keep_their_vendor_vat(self):
        # ePromo B2B prices are net; Odoo adds the VAT from the product's Vendor Taxes.
        self._confirm({"line_items": [self._LINE], "tax_cents": 109, "total_cents": 628})
        line = self.po.order_line
        self.assertEqual(line.taxes_id, self.vat21)
        self.assertAlmostEqual(line.price_unit, 1.73)
        self.assertAlmostEqual(self.po.amount_tax, 1.09)
        self.assertTrue(self.po.ucp_vat_ok)
        self.assertIn("Matches ePromo", self.po.ucp_vat_check)

    def test_delivery_line_is_taxed_like_the_goods(self):
        # A fresh delivery product takes the company's default purchase tax.
        self.env["product.product"].search([("default_code", "=", "EPROMO-DELIVERY")]).write(
            {"default_code": "EPROMO-DELIVERY-OLD"})
        self.env.company.account_purchase_tax_id = self.vat21
        self._confirm({"line_items": [self._LINE], "delivery_cents": 500,
                       "tax_cents": 214, "total_cents": 1233})
        delivery = self.po.order_line.filtered(lambda l: l.product_id.default_code == "EPROMO-DELIVERY")
        self.assertEqual(delivery.taxes_id, self.vat21)
        self.assertAlmostEqual(self.po.amount_tax, 2.14)
        self.assertTrue(self.po.ucp_vat_ok)

    def test_vat_mismatch_is_flagged_on_the_order(self):
        # ePromo charged 9% on this product; Odoo has it at 21%.
        self._confirm({"line_items": [self._LINE], "tax_cents": 47, "total_cents": 566})
        self.assertFalse(self.po.ucp_vat_ok)
        self.assertIn("Differs from ePromo", self.po.ucp_vat_check)
        self.assertIn("Differs from ePromo", " ".join(self.po.message_ids.mapped("body")))

    # ---- ePromo's VAT rate picks the purchase tax ---------------------- #
    def _vat9(self):
        return self.env["account.tax"].create({
            "name": "PVM 9% (test)", "amount": 9.0, "amount_type": "percent",
            "type_tax_use": "purchase"})

    def test_quote_puts_the_tax_at_epromo_rate_on_the_line(self):
        vat9 = self._vat9()
        line = dict(self._LINE, **{"lt.epromo.vat_rate": 9.0})
        self.po._ucp_apply_quote({"line_items": [line], "tax_cents": 47, "total_cents": 566})
        self.assertEqual(self.po.order_line.taxes_id, vat9)
        self.assertAlmostEqual(self.po.amount_tax, 0.47)
        self.assertTrue(self.po.ucp_vat_ok)
        self.assertIn("ePromo's VAT rates", " ".join(self.po.message_ids.mapped("body")))

    def test_placement_takes_the_rate_from_the_order(self):
        vat9 = self._vat9()
        line = dict(self._LINE, **{"lt.epromo.vat_rate": 9.0})
        self._confirm({"line_items": [line], "tax_cents": 47, "total_cents": 566})
        self.assertEqual(self.po.order_line.taxes_id, vat9)
        self.assertTrue(self.po.ucp_vat_ok)

    def test_a_line_already_at_the_rate_is_left_alone(self):
        line = dict(self._LINE, **{"lt.epromo.vat_rate": 21.0})
        count = len(self.po.message_ids)
        self.po._ucp_apply_quote({"line_items": [line], "tax_cents": 109, "total_cents": 628})
        self.assertEqual(self.po.order_line.taxes_id, self.vat21)
        self.assertEqual(len(self.po.message_ids), count)

    def test_a_rate_without_a_tax_is_reported_and_the_line_kept(self):
        line = dict(self._LINE, **{"lt.epromo.vat_rate": 5.0})
        self.po._ucp_apply_quote({"line_items": [line], "tax_cents": 26, "total_cents": 545})
        self.assertEqual(self.po.order_line.taxes_id, self.vat21)
        self.assertFalse(self.po.ucp_vat_ok)
        self.assertIn("no purchase tax for: Flour 5%", " ".join(self.po.message_ids.mapped("body")))

    def test_a_tax_included_in_price_is_not_picked(self):
        self.env["account.tax"].create({
            "name": "PVM 9% incl. (test)", "amount": 9.0, "amount_type": "percent",
            "type_tax_use": "purchase", **compat.TAX_INCLUDED_IN_PRICE})
        self.assertFalse(self.po._ucp_purchase_tax(9.0))

    def test_catalogue_lookup_rates_reach_draft_lines(self):
        vat9 = self._vat9()
        self.po.order_line.price_unit = 0
        lookup = {"products": [{"id": "SKU1", "variants": [
            {"id": "SKU1", "sku": "SKU1", "price": {"amount": 173},
             "metadata": {"vat_rate": 9.0}}]}]}

        class Client:
            def catalog_lookup(self, ids, context=None):
                return lookup
        Ctx = type(self.env["ucp.epromo.context"])
        with patch.object(Ctx, "get_client", lambda *a, **kw: Client()),                 patch.object(Ctx, "context_payload", lambda *a, **kw: {}):
            self.po._ucp_fill_prices()
        self.assertEqual(self.po.order_line.taxes_id, vat9)
        self.assertAlmostEqual(self.po.order_line.price_unit, 1.73)

    def test_epromo_order_number_becomes_the_vendor_reference(self):
        self._confirm({"line_items": [self._LINE], "order_number": "ULT00020642",
                       "tax_cents": 109, "total_cents": 628})
        self.assertEqual(self.po.partner_ref, "ULT00020642")
        self.assertEqual(self.po.ucp_order_number, "ULT00020642")

    def test_the_bill_carries_the_epromo_order_number(self):
        self._confirm({"line_items": [self._LINE], "order_number": "ULT00020642", "delivery_cents": 500,
                       "tax_cents": 214, "total_cents": 1233})
        self.assertEqual(compat.create_bill(self.po).ref, "ULT00020642")

    def test_order_number_is_kept_when_the_vendor_reference_is_taken(self):
        self.po.partner_ref = "OWN-REF"
        self._confirm({"line_items": [self._LINE], "order_number": "ULT00020642",
                       "tax_cents": 109, "total_cents": 628})
        self.assertEqual(self.po.partner_ref, "OWN-REF")
        self.assertEqual(self.po.ucp_order_number, "ULT00020642")

    def test_an_older_order_fetches_its_number(self):
        self.po.write({"ucp_order_id": "ord_1"})

        class Client:
            def get_order(self, order_id):
                return {"id": order_id, "lt.epromo.order_number": "ULT00020642"}
        Ctx = type(self.env["ucp.epromo.context"])
        with patch.object(Ctx, "get_client", lambda *a, **kw: Client()):
            self.po.action_ucp_fetch_order_number()
        self.assertEqual(self.po.ucp_order_number, "ULT00020642")
        self.assertEqual(self.po.partner_ref, "ULT00020642")

    def test_vat_check_goes_stale_when_lines_change_after_the_quote(self):
        self.po._ucp_apply_quote({"tax_cents": 63, "total_cents": 363})
        self.assertTrue(self.po.ucp_vat_ok)
        self.assertIn("Matches ePromo", self.po.ucp_vat_check)
        self.po.order_line.product_qty = 5
        self.assertIn("Lines changed", self.po.ucp_vat_check)

    def test_quote_puts_epromo_exact_net_prices_on_the_draft(self):
        # 12 packs at ePromo's 1.7308 = 20.77; the catalogue's rounded 1.73 would give 20.76.
        self.env.ref("product.decimal_price").digits = 4
        self.po.order_line.product_qty = 12
        self.po._ucp_apply_quote({
            "line_items": [{"item": {"id": "SKU1"}, "quantity": 12,
                            "totals": [{"type": "subtotal", "amount": 2077},
                                       {"type": "total", "amount": 2077}]}],
            "tax_cents": 436, "total_cents": 2513})
        self.assertAlmostEqual(self.po.amount_untaxed, 20.77)
        self.assertIn("Matches ePromo — VAT 4.36", self.po.ucp_vat_check)
