# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.addons.ucp_epromo_base import compat
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestChannelBinding(TransactionCase):
    """An order to the ePromo vendor is an ePromo order once its warehouse is bound, and says why when not."""

    def setUp(self):
        super().setUp()
        self.vendor = self.env["ucp.epromo.config"].get_singleton().get_ucp_vendor()
        self.warehouse = self.env["stock.warehouse"].create({"name": "Kitchen T", "code": "KTT"})
        self.account = self.env["ucp.epromo.account"].create({"name": "acc", "email": "buyer@example.com"})
        Ctx = self.env["ucp.epromo.context"]
        self.old = Ctx.create({"account_id": self.account.id, "context_id": "b2b_old", "context_type": "b2b",
                               "label": "Company — OLD"})
        self.new = Ctx.create({"account_id": self.account.id, "context_id": "b2b_new", "context_type": "b2b",
                               "label": "Company — NEW"})
        self.po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id, "picking_type_id": self.warehouse.in_type_id.id})

    def test_an_unbound_warehouse_is_named_on_the_order(self):
        self.assertFalse(self.po.ucp_context_id)
        self.assertIn("the warehouse Kitchen T (Deliver To) is not bound to an ePromo company channel",
                      self.po.ucp_epromo_hint)
        other = self.env["res.partner"].create({"name": "Another vendor"})
        po = self.env["purchase.order"].create({"partner_id": other.id,
                                                "picking_type_id": self.warehouse.in_type_id.id})
        self.assertFalse(po.ucp_epromo_hint)

    def test_a_draft_saved_before_binding_becomes_an_epromo_order(self):
        self.new.warehouse_id = self.warehouse
        self.assertEqual(self.po.ucp_context_id, self.new)
        self.assertFalse(self.po.ucp_epromo_hint)
        self.new.warehouse_id = False
        self.assertFalse(self.po.ucp_context_id)

    def test_a_placed_order_keeps_its_channel(self):
        self.new.warehouse_id = self.warehouse
        self.po.ucp_order_id = "ord_1"
        self.new.warehouse_id = False
        self.assertEqual(self.po.ucp_context_id, self.new)

    def test_a_channel_epromo_still_lists_wins_over_an_old_one(self):
        self.old.warehouse_id = self.warehouse
        self.new.warehouse_id = self.warehouse
        self.assertEqual(self.po.ucp_context_id, self.old)
        self.old.is_available = False
        self.assertEqual(self.po.ucp_context_id, self.new)
        self.assertFalse(self.po.ucp_epromo_hint)

    def test_an_order_on_an_unlisted_channel_says_so_without_asking_epromo(self):
        self.old.warehouse_id = self.warehouse
        self.old.is_available = False
        self.assertEqual(self.po.ucp_context_id, self.old)
        self.assertIn("ePromo no longer offers the channel “Company — OLD” to buyer@example.com",
                      self.po.ucp_epromo_hint)
        with patch.object(type(self.old), "get_credit", side_effect=AssertionError("asked ePromo")):
            self.assertEqual(self.po._ucp_credit_text(),
                             "Credit info unavailable: ePromo no longer offers this channel")

    def test_choosing_a_warehouse_links_the_channel_and_clearing_it_unlinks(self):
        self.new.warehouse_id = self.warehouse
        self.assertTrue(self.new.is_bound)
        self.new.warehouse_id = False
        self.assertFalse(self.new.is_bound)
        with self.assertRaises(UserError):
            self.new.is_bound = True

    def test_a_switched_off_link_keeps_its_warehouse_and_orders_nothing_through_it(self):
        self.new.warehouse_id = self.warehouse
        self.new.is_bound = False
        self.assertEqual(self.new.warehouse_id, self.warehouse, "the warehouse is remembered")
        self.assertFalse(self.po.ucp_context_id)
        self.assertIn("the link of the warehouse Kitchen T to the ePromo channel “Company — NEW” is switched off",
                      self.po.ucp_epromo_hint)
        self.assertNotIn(self.new, self.env["ucp.epromo.context"].search([("is_bound", "=", True)]))
        self.new.is_bound = True
        self.assertEqual(self.po.ucp_context_id, self.new)
        self.assertFalse(self.po.ucp_epromo_hint)

    def test_a_switched_off_link_gives_way_to_another_channel_of_the_warehouse(self):
        self.old.warehouse_id = self.warehouse
        self.new.warehouse_id = self.warehouse
        self.old.is_bound = False
        self.assertEqual(self.po.ucp_context_id, self.new)

    def test_changing_deliver_to_keeps_the_vendor_and_the_chosen_warehouse(self):
        """Acting for another channel switches the token chain, which commits. On the form's own cursor that
        commit emptied the cache and the unsaved Vendor and Deliver To with it."""
        second = self.env["stock.warehouse"].create({"name": "Kitchen U", "code": "KTU"})
        self.old.warehouse_id = self.warehouse
        self.new.warehouse_id = second
        form_env = self.env
        compat.share_test_cursor(self)  # the calls' own cursor sees the test's records

        class Client:
            def get_credit(self):
                return {"credit_balance": {"amount": 0, "currency": "EUR"}, "credit_unlimited": True}

        def get_client(ctx):
            if ctx.env.cr is form_env.cr:
                compat.forget_unsaved(form_env)  # what the switch's commit does to the cursor's cache
            return Client()

        with patch.object(type(self.old), "get_client", get_client):
            form = Form(self.env["purchase.order"])
            form.partner_id = self.vendor
            form.picking_type_id = self.warehouse.in_type_id
            self.assertEqual(form.ucp_context_id, self.old)
            form.picking_type_id = second.in_type_id
            self.assertEqual(form.picking_type_id, second.in_type_id)
            self.assertEqual(form.partner_id, self.vendor)
            self.assertEqual(form.ucp_context_id, self.new)
            po = form.save()
        self.assertEqual((po.partner_id, po.ucp_context_id), (self.vendor, self.new))
