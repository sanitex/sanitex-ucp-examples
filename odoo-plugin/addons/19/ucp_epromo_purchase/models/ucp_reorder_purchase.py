# -*- coding: utf-8 -*-
import logging
import math

import odoo.modules.module
from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class UcpReorderPurchaseCron(models.AbstractModel):
    """Nightly job (native variant): turn low stock into ePromo purchase orders,
    one RFQ per bound warehouse. Auto-confirmed (=placed) when the config toggle is
    on, otherwise left as an RFQ for a buyer to approve."""
    _name = "ucp.epromo.reorder.purchase.cron"
    _description = "ePromo Nightly Reorder (Purchase)"

    @api.model
    def run_reordering(self):
        cfg = self.env["ucp.epromo.config"].get_singleton()
        if not cfg.client_id:
            _logger.warning("ucp_epromo_purchase: reorder skipped — client not configured.")
            return
        contexts = self.env["ucp.epromo.context"].search([
            ("context_type", "=", "b2b"), ("is_bound", "=", True)])
        if not contexts:
            _logger.info("ucp_epromo_purchase: no B2B contexts bound to a warehouse.")
            return
        vendor = cfg.get_ucp_vendor()
        auto = cfg.auto_confirm_reorder
        for context in contexts:
            try:
                self._reorder_one(context, vendor, auto)
                if not odoo.modules.module.current_test:
                    self.env.cr.commit()
            except Exception as exc:  # keep other warehouses going
                _logger.exception("ucp_epromo_purchase: reorder failed for %s: %s",
                                  context.display_name, exc)
                self.env.cr.rollback()

    def _reorder_one(self, context, vendor, auto):
        warehouse = context.warehouse_id
        needed = self._needed_lines(warehouse)
        if not needed:
            _logger.info("ucp_epromo_purchase: %s — nothing below minimum.", warehouse.name)
            return
        if auto:
            res = context.switch_to()
            if res.get("consent_required"):
                _logger.warning("ucp_epromo_purchase: %s needs consent; leaving RFQ unconfirmed.",
                                context.display_name)
                auto = False

        ProductMap = self.env["ucp.epromo.product"]
        po_vals = {
            "partner_id": vendor.id,
            "order_line": [(0, 0, {
                "product_id": product.id,
                "product_qty": qty,
                "product_uom_id": self._order_uom(ProductMap.item_for_product(product), product).id,
                "name": product.display_name,
                "price_unit": 0.0,
                # Linked to its rule, Odoo counts the line as already being bought, so its own
                # scheduler doesn't add the same need to this RFQ again.
                "orderpoint_id": op.id,
            }) for product, qty, op in needed],
        }
        if warehouse.in_type_id:
            po_vals["picking_type_id"] = warehouse.in_type_id.id
        po = self.env["purchase.order"].create(po_vals)
        po.order_line._compute_tax_id()  # the products' Vendor Taxes, as in the form
        # Price the RFQ from the live catalogue so it's reviewable before confirm.
        try:
            po.action_ucp_refresh_prices()
        except Exception as exc:  # pricing is best-effort; confirm reconciles anyway
            _logger.info("ucp_epromo_purchase: price refresh skipped for %s: %s", po.name, exc)
        unpriced = po.order_line.filtered(lambda l: l.product_id and not l.display_type and not l.price_unit)
        if unpriced:
            # Said on the RFQ, not only in the log: a 0.00 line looks like a free one.
            po.message_post(body="ePromo's catalogue for %s gave no price for: %s. Confirm Order shows ePromo's "
                                 "prices before anything is placed." % (
                                     context.display_name, ", ".join(unpriced.mapped("product_id.display_name"))))
        _logger.info("ucp_epromo_purchase: %s — created RFQ %s (%d lines)",
                     warehouse.name, po.name, len(needed))
        # Persist the RFQ AND any rotated tokens BEFORE placing the order. Otherwise a
        # placement failure rolls everything back — discarding the reviewable RFQ, and
        # (worse) reverting the account's rotated refresh token so the next call replays
        # a stale token and ePromo revokes the whole chain.
        if not odoo.modules.module.current_test:
            self.env.cr.commit()
        if auto:
            # Quote first: if ePromo changes any quantity the RFQ is updated and left for
            # a buyer, never placed with quantities nobody reviewed.
            try:
                po.action_ucp_quote()
                if po.ucp_quote_messages and "changed quantities" in po.ucp_quote_messages:
                    _logger.info("ucp_epromo_purchase: %s — ePromo changed quantities; left as RFQ.", po.name)
                    self._leave_for_buyer(po, "ePromo changed quantities; check them and confirm.")
                    auto = False
                elif not po.ucp_credit_ok:
                    _logger.info("ucp_epromo_purchase: %s — no ePromo credit; left as RFQ.", po.name)
                    self._leave_for_buyer(po, po.ucp_credit_note)
                    auto = False
            except Exception as exc:
                _logger.info("ucp_epromo_purchase: quote failed for %s — left as RFQ: %s", po.name, exc)
                self._leave_for_buyer(po, self._reason(exc))
                auto = False
        if auto:
            try:
                po.button_confirm()
                if not odoo.modules.module.current_test:
                    self.env.cr.commit()
            except Exception as exc:
                # Leave the RFQ standing for a buyer to place manually; don't let the
                # failure cascade into a rollback of the committed RFQ/tokens.
                self.env.cr.rollback()
                _logger.warning("ucp_epromo_purchase: auto-confirm failed for %s — left as "
                                "RFQ for manual review: %s", po.name, exc)
                self._leave_for_buyer(po, self._reason(exc))

    def _leave_for_buyer(self, po, reason):
        """Say on the RFQ why the nightly job didn't place it, so the buyer sees it where they act."""
        po.message_post(body="Not placed automatically: %s" % (reason or "see the server log"))
        if not odoo.modules.module.current_test:
            self.env.cr.commit()

    @staticmethod
    def _reason(exc):
        return exc.args[0] if isinstance(exc, UserError) and exc.args else str(exc)

    def _needed_lines(self, warehouse):
        Orderpoint = self.env["stock.warehouse.orderpoint"]
        ProductMap = self.env["ucp.epromo.product"]
        pending = self._pending_ordered_products(warehouse)
        out = []
        for op in Orderpoint.search([("warehouse_id", "=", warehouse.id)]):
            # Scope stock to the rule's OWN location. A `warehouse` context does not
            # scope reliably here (it returns company-wide totals), which made every
            # warehouse look identical so only one ever reordered.
            product = op.product_id.with_context(location=op.location_id.id)
            # Forecast (virtual on-hand) = on hand + confirmed incoming, so a placed
            # ePromo order already counts and we don't re-order what's inbound.
            forecast = product.virtual_available
            if forecast >= op.product_min_qty:
                continue
            if op.product_id in pending:
                _logger.info("ucp_epromo_purchase: %s below min but already on an open "
                             "ePromo RFQ — skipped to avoid a duplicate.",
                             op.product_id.display_name)
                continue
            need = op.product_max_qty - forecast
            if need <= 0:
                continue
            pm = ProductMap.item_for_product(op.product_id)
            if not pm:
                _logger.info("ucp_epromo_purchase: %s below min but unmapped — skipped.",
                             op.product_id.display_name)
                continue
            uom = self._order_uom(pm, op.product_id)
            if uom != op.product_id.uom_id or pm.unit_text(uom):
                # Ordered in the buyer's unit: the need is converted to it, then rounded up to what
                # ePromo sells in its own units.
                qty = pm.buyable_in(op.product_id.uom_id._compute_quantity(need, uom, round=False), uom)
            elif pm.minimum_quantity or pm.quantity_increment:
                qty = pm.buyable_quantity(math.ceil(need))
            else:
                multiple = getattr(op, "qty_multiple", 0) or 0  # Odoo 19 has no rounding multiple
                qty = int(math.ceil(need / multiple) * multiple) if multiple else int(math.ceil(need))
            if qty > 0:
                out.append((op.product_id, qty, op))
        return out

    def _order_uom(self, pm, product):
        """The unit an RFQ line for `product` is in: its mapping's order unit, else its purchase unit."""
        return pm.order_uom_id or self.env["uom.uom"].browse(product.uom_id.id)

    def _pending_ordered_products(self, warehouse):
        """Products already on an unconfirmed ePromo RFQ for this warehouse. Their
        incoming isn't in virtual_available yet (draft POs have no stock moves), so
        without this guard a second run before confirmation would duplicate them.
        Confirmed orders need no guard here — their incoming is already in forecast."""
        orders = self.env["purchase.order"].search([
            ("ucp_context_id", "!=", False),
            ("picking_type_id.warehouse_id", "=", warehouse.id),
            ("state", "in", ("draft", "sent")),
        ])
        return orders.order_line.product_id
