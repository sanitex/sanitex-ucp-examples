# -*- coding: utf-8 -*-
import contextlib
import hashlib
import json
import logging
import math
import re

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.ucp_epromo_base import compat
from odoo.addons.ucp_epromo_base.models import ucp_utils
from odoo.addons.ucp_epromo_base.models.ucp_context import CREDIT_MESSAGE_CODES
from odoo.addons.ucp_epromo_base.services.errors import UcpError

from .ucp_webhook_event import PAYMENT_LABELS, order_status

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    # Derived from the delivery warehouse (Deliver To) — no separate field to pick.
    ucp_context_id = fields.Many2one(
        "ucp.epromo.context", string="ePromo channel", copy=False,
        compute="_compute_ucp_context_id", store=True, readonly=True,
        help="The ePromo company channel this order is placed against — determined by the "
             "delivery warehouse. Confirming the order places its ePromo B2B credit order.")
    ucp_order_number = fields.Char(string="ePromo order", readonly=True, copy=False, index=True,
                                   help="ePromo's order number (e.g. ULT00020642), as on the "
                                        "ePromo site and invoices.")
    ucp_order_id = fields.Char(string="ePromo order id", readonly=True, copy=False)
    # Kept current by ePromo's order webhooks (Odoo on a public https address).
    ucp_order_status = fields.Char(string="ePromo status", readonly=True, copy=False)
    ucp_payment_status = fields.Char(string="ePromo payment", readonly=True, copy=False)
    ucp_order_event_at = fields.Datetime(string="ePromo updated", readonly=True, copy=False)
    ucp_checkout_id = fields.Char(string="ePromo checkout id", readonly=True, copy=False)
    ucp_permalink_url = fields.Char(string="ePromo order link", readonly=True, copy=False)
    ucp_debt_cover_percent = fields.Float(string="Debt-cover %", readonly=True, copy=False)

    # --- ePromo delivery quote (populated by "Get ePromo delivery & totals") --- #
    ucp_delivery_option_ids = fields.One2many(
        "ucp.epromo.po.delivery.option", "order_id", copy=False,
        string="ePromo delivery slots")
    ucp_delivery_option_id = fields.Many2one(
        "ucp.epromo.po.delivery.option", string="ePromo delivery", copy=False,
        domain="[('order_id', '=', id)]",
        help="Delivery slot ePromo will fulfil this order in. Defaults to the earliest; "
             "pick another from the quote. Applied when the order is confirmed.")
    ucp_min_order_ok = fields.Boolean(string="ePromo minimum met", copy=False)
    ucp_min_order_info = fields.Char(string="ePromo minimum order", copy=False)
    ucp_free_delivery_info = fields.Char(string="Free delivery", copy=False)
    ucp_quote_messages = fields.Text(string="ePromo notes", copy=False)
    ucp_credit_ok = fields.Boolean(string="ePromo credit available", default=True, copy=False,
                                   help="ePromo offered credit-account payment on the last quote.")
    ucp_credit_note = fields.Char(string="ePromo credit note", copy=False)

    # ePromo's own VAT and total — from the last quote, then from the placed order —
    # checked against what Odoo computes from the lines' Vendor Taxes.
    ucp_epromo_tax = fields.Monetary(string="ePromo VAT", readonly=True, copy=False)
    ucp_epromo_total = fields.Monetary(string="ePromo total", readonly=True, copy=False)
    ucp_quoted_key = fields.Char(copy=False, help="The line set ePromo's figures are for.")
    ucp_vat_check = fields.Char(string="ePromo VAT check", compute="_compute_ucp_vat_check")
    ucp_vat_ok = fields.Boolean(compute="_compute_ucp_vat_check")

    # Live credit standing on this order's channel — shown as soon as the ePromo
    # channel is known, no button to press. Non-stored: fetched when the form is read.
    ucp_credit_info = fields.Char(
        string="ePromo credit", compute="_compute_ucp_credit_info",
        help="Remaining credit on this ePromo company channel, read live from ePromo.")

    @api.depends("ucp_context_id")
    def _compute_ucp_credit_info(self):
        for order in self:
            order.ucp_credit_info = order._ucp_credit_text()

    def _ucp_credit_text(self):
        ctx = self.ucp_context_id
        if not ctx or ctx.context_type != "b2b":
            return False
        if not ctx.is_available:
            return "Credit info unavailable: ePromo no longer offers this channel"
        try:
            with self._ucp_calling_channel() as channel:
                data = channel.get_credit()
        except Exception as exc:  # never let a live read break the form
            _logger.info("ucp_epromo_purchase: credit unavailable for %s: %s",
                         ctx.display_name, exc)
            return "Credit info unavailable"
        # Mirror the ePromo storefront: headline credit_balance ("Kredito balansas")
        # against credit_limit ("Kredito limitas") — not credit_remaining.
        bal = data.get("credit_balance") or {}
        lim = data.get("credit_limit") or {}
        cur = bal.get("currency") or lim.get("currency") or ""
        txt = "%.2f %s balance" % (ucp_utils.cents_to_float(bal.get("amount", 0)), cur)
        if data.get("credit_unlimited"):
            txt += " · no limit"
        elif lim.get("amount") is not None:
            txt += " · %.2f %s limit" % (
                ucp_utils.cents_to_float(lim["amount"]), lim.get("currency") or cur)
        if data.get("credit_blocked"):
            txt += " · ⚠ BLOCKED"
        elif not data.get("credit_unlimited"):
            # What can still go on credit; nothing left means no ePromo order can be placed.
            rem = (data.get("credit_remaining") or {}).get("amount", 0)
            txt += " · %.2f %s left" % (ucp_utils.cents_to_float(rem), cur)
            if rem <= 0:
                txt += " · ⚠ no credit left"
        if data.get("debt_cover_percent"):
            txt += " · debt-cover %g%%" % data["debt_cover_percent"]
        return txt

    # Rounding per rate group (ePromo) vs Odoo's own rounding may differ by a cent or two.
    _UCP_VAT_TOLERANCE = 0.02

    @api.depends("ucp_epromo_tax", "ucp_epromo_total", "ucp_quoted_key", "ucp_order_id",
                 "amount_tax", "amount_total", "order_line.product_qty", "order_line.product_id")
    def _compute_ucp_vat_check(self):
        for po in self:
            po.ucp_vat_ok = True
            po.ucp_vat_check = False
            if not po.ucp_quoted_key:
                continue
            if not po.ucp_order_id and po.ucp_quoted_key != po._ucp_idem_key():
                po.ucp_vat_check = ("Lines changed since the last ePromo quote — click "
                                    "“ePromo delivery & totals” to check VAT again.")
                continue
            cur = po.currency_id.name or ""
            ours = (po.amount_tax, po.amount_total)
            theirs = (po.ucp_epromo_tax, po.ucp_epromo_total)
            if all(po.currency_id.is_zero(a - b) for a, b in zip(ours, theirs)):
                po.ucp_vat_check = "Matches ePromo — VAT %.2f, total %.2f %s" % (theirs + (cur,))
            elif all(abs(a - b) <= self._UCP_VAT_TOLERANCE for a, b in zip(ours, theirs)):
                po.ucp_vat_check = (
                    "Matches ePromo within rounding — ePromo: VAT %.2f, total %.2f %s; "
                    "this order: VAT %.2f, total %.2f %s" % (theirs + (cur,) + ours + (cur,)))
            else:
                po.ucp_vat_ok = False
                po.ucp_vat_check = (
                    "Differs from ePromo — ePromo: VAT %.2f, total %.2f %s; this order: VAT %.2f, "
                    "total %.2f %s. Check the Purchase Taxes of these products (e.g. a 9%% product "
                    "taxed at 21%%) before confirming or posting the bill."
                    % (theirs + (cur,) + ours + (cur,)))

    def _ucp_vendor(self):
        """The ePromo vendor, without creating one as a side effect of a compute."""
        cfg = self.env["ucp.epromo.config"].get_singleton()
        return cfg.vendor_partner_id or self.env["res.partner"].search([("name", "=", "ePromo")], limit=1)

    @api.depends("picking_type_id.warehouse_id", "partner_id")
    def _compute_ucp_context_id(self):
        vendor = self._ucp_vendor()
        for order in self:
            order.ucp_context_id = order._ucp_match_context(vendor)

    def _ucp_match_context(self, vendor):
        """The channel bound to this order's warehouse when the vendor is ePromo, else nothing."""
        wh = self.picking_type_id.warehouse_id
        if not (vendor and self.partner_id == vendor and wh):
            return self.env["ucp.epromo.context"]
        # A channel ePromo still lists before an old one left bound to the same warehouse; a link switched
        # off is not used.
        return self.env["ucp.epromo.context"].search(
            [("context_type", "=", "b2b"), ("warehouse_id", "=", wh.id), ("is_bound", "=", True)],
            order="is_available desc, id", limit=1)

    @api.model
    def _ucp_rematch(self, warehouses):
        """Orders not yet placed follow their warehouse's binding when it changes, so an RFQ saved
        before its warehouse was bound becomes an ePromo order once it is (and stops being one
        when the binding is removed)."""
        if not warehouses:
            return
        vendor = self._ucp_vendor()
        orders = self.search([("state", "in", ("draft", "sent")), ("ucp_order_id", "=", False),
                              ("picking_type_id.warehouse_id", "in", warehouses.ids)])
        for order in orders:
            ctx = order._ucp_match_context(vendor)
            if ctx != order.ucp_context_id:
                order.write({"ucp_context_id": ctx.id})

    # Why an order to the ePromo vendor is not (or cannot be) an ePromo order, shown on the form.
    ucp_epromo_hint = fields.Char(compute="_compute_ucp_epromo_hint", string="ePromo")

    @api.depends("partner_id", "picking_type_id.warehouse_id", "ucp_context_id", "state")
    def _compute_ucp_epromo_hint(self):
        vendor = self._ucp_vendor()
        for order in self:
            hint = False
            if vendor and order.partner_id == vendor and order.state in ("draft", "sent"):
                ctx = order.ucp_context_id
                wh = order.picking_type_id.warehouse_id
                switched_off = self.env["ucp.epromo.context"].search(
                    [("context_type", "=", "b2b"), ("warehouse_id", "=", wh.id), ("is_bound", "=", False)],
                    limit=1) if wh and not ctx else False
                if ctx and not ctx.is_available:
                    hint = ctx.unavailable_text()
                elif switched_off:
                    hint = switched_off.switched_off_text()
                elif not ctx:
                    hint = ("Not an ePromo order yet: %s is not bound to an ePromo company channel, so this "
                            "order would be sent the ordinary way. Bind it in ePromo ▸ Configuration ▸ "
                            "Ordering Contexts, or set Deliver To to the receipts of a bound warehouse."
                            % (("the warehouse %s (Deliver To)" % wh.name) if wh else "Deliver To"))
            order.ucp_epromo_hint = hint

    # ------------------------------------------------------------------ #
    def button_confirm(self):
        # Place the ePromo credit order first; only then let Odoo confirm the PO
        # (so a credit / minimum-order failure blocks confirmation with a clear error).
        for order in self:
            if order.ucp_context_id and not order.ucp_order_id:
                order._ucp_place_order()
        return super().button_confirm()

    def _ucp_idem_key(self):
        """Stable per (order, line contents). Same lines → same key, so a re-quote
        or a confirm retry hits the same checkout and can't double-order; edited lines
        → a new key, so ePromo mints a fresh checkout instead of an idempotency clash.
        The database and the record, not the order's name: two companies' P00001, or another
        Odoo's P00001 on the same ePromo account, are other orders and must not share a key."""
        digest = hashlib.sha1(
            json.dumps(self._ucp_line_items(), sort_keys=True).encode("utf-8")).hexdigest()[:10]
        database = (self.env["ir.config_parameter"].sudo().get_param("database.uuid") or "")[:8]
        return "odoo-%s-po%s-%s" % (database, self.id, digest)

    @api.onchange("ucp_delivery_option_id")
    def _onchange_ucp_delivery_option(self):
        """Another slot in the review: its date, and its delivery fee on the delivery line and totals."""
        opt = self.ucp_delivery_option_id
        if not opt:
            return
        if opt.earliest:
            self.date_planned = opt.earliest
        prod = self.env["ucp.epromo.config"].get_singleton().ensure_delivery_product()
        line = self.order_line.filtered(lambda l: l.product_id == prod)[:1]
        fee = (opt.shipping_cents or 0) / 100.0
        if line and fee:
            line.price_unit = fee
        elif line:
            self.order_line -= line
        elif fee:
            self.order_line += self.env["purchase.order.line"].new({
                "product_id": prod.id, "name": "ePromo delivery", "product_qty": 1.0,
                "product_uom": prod.uom_po_id.id or prod.uom_id.id, "price_unit": fee,
                "date_planned": self.date_planned or fields.Datetime.now(),
                "taxes_id": [(6, 0, prod.supplier_taxes_id.filtered(lambda t: t.company_id == self.company_id).ids)],
            })

    # ------------------------------------------------------------------ #
    # Quote: create a checkout as a preview so the buyer reviews delivery
    # options, delivery fee, and the ePromo minimum BEFORE confirming.
    # ------------------------------------------------------------------ #
    def _ucp_check_quantities(self):
        """ePromo does not round to its minimum or steps, so an order that breaks them is not sent."""
        bad = []
        for line in self.order_line:
            qty = line._ucp_buyable()
            if qty is not None:
                pm = line._ucp_quantity_rule()
                unit = pm.unit_text(line.product_uom)
                bad.append("• %s: %g — ePromo sells it %s%s (next valid: %g)" % (
                    line.product_id.display_name, line.product_qty, pm.rule_text(),
                    " (%s)" % unit if unit else "", qty))
        if bad:
            raise UserError("These quantities can't be ordered from ePromo; change them and try again:\n%s"
                            % "\n".join(bad))

    def action_ucp_review(self):
        """Confirm Order on an ePromo order: ask ePromo, then show its answer before anything is placed."""
        self.ensure_one()
        self.action_ucp_quote()
        return {
            "type": "ir.actions.act_window",
            "name": "Review ePromo order %s" % self.name,
            "res_model": "purchase.order",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(self.env.ref("ucp_epromo_purchase.view_purchase_order_ucp_review").id, "form")],
            "target": "new",
        }

    def action_ucp_place(self):
        """Place order in the review; the chosen slot is saved with the click."""
        self.ensure_one()
        if not self.ucp_credit_ok:
            raise UserError("Not placed: %s." % (self.ucp_credit_note or "").rstrip("."))
        self.button_confirm()
        return compat.reload_view()

    def action_ucp_back(self):
        """Back from the review: the RFQ reloads with ePromo's prices and the slot chosen."""
        return compat.reload_view()

    def action_ucp_quote(self):
        self.ensure_one()
        if not self.ucp_context_id:
            raise UserError("This order has no ePromo channel — set the ePromo vendor and a "
                            "warehouse bound to an ePromo company channel.")
        self._ucp_check_quantities()
        line_items = self._ucp_line_items()
        if not line_items:
            raise UserError("No ePromo-mapped products on this order — map them under "
                            "ePromo ▸ Configuration ▸ Product Mapping.")
        quote = self.ucp_context_id.quote_credit_order(
            line_items, idempotency_key=self._ucp_idem_key())
        self._ucp_apply_quote(quote)
        return True

    def _ucp_apply_quote(self, quote):
        Option = self.env["ucp.epromo.po.delivery.option"]
        self.ucp_delivery_option_ids.unlink()
        for o in quote.get("delivery_options") or []:
            Option.create({
                "order_id": self.id,
                "option_id": o["option_id"],
                "group_id": o.get("group_id"),
                "method_id": o.get("method_id"),
                "title": o.get("title"),
                "description": o.get("description"),
                "earliest": ucp_utils.parse_dt(o.get("earliest")),
                "earliest_iso": o.get("earliest"),
                "latest": ucp_utils.parse_dt(o.get("latest")),
                "shipping_cents": o.get("shipping_cents") or 0,
            })
        # Default the picker to the earliest slot (rows are ordered earliest-first).
        self.ucp_delivery_option_id = self.ucp_delivery_option_ids[:1].id

        mo = quote.get("min_order") or {}
        cur = mo.get("currency") or self.currency_id.name or "EUR"
        self.ucp_min_order_ok = mo.get("satisfied", True)
        if mo.get("satisfied", True):
            self.ucp_min_order_info = "OK — %.2f / %.2f %s minimum" % (
                ucp_utils.cents_to_float(mo.get("current_cents", 0)),
                ucp_utils.cents_to_float(mo.get("minimum_cents", 0)), cur)
        else:
            self.ucp_min_order_info = "Below minimum — add %.2f %s to reach the %.2f %s minimum" % (
                ucp_utils.cents_to_float(mo.get("remaining_cents", 0)), cur,
                ucp_utils.cents_to_float(mo.get("minimum_cents", 0)), cur)

        fd = quote.get("free_delivery") or {}
        if fd.get("free"):
            self.ucp_free_delivery_info = "Free delivery on this order"
        elif fd.get("remaining_cents"):
            self.ucp_free_delivery_info = "%.2f %s more for free delivery" % (
                ucp_utils.cents_to_float(fd.get("remaining_cents", 0)),
                fd.get("currency") or cur)
        else:
            self.ucp_free_delivery_info = False

        credit = quote.get("credit") or {}
        self.ucp_credit_ok = credit.get("offered", True)
        self.ucp_credit_note = False if self.ucp_credit_ok else (
            credit.get("note") or "ePromo doesn't offer credit-account payment on this order")

        msgs = ["• %s" % m.get("content") for m in (quote.get("messages") or [])
                if m.get("content") and not (m.get("code") or "").endswith(CREDIT_MESSAGE_CODES)]
        adjustments = quote.get("adjustments") or []
        if adjustments:
            # Adopt the merchant's quantities so the PO matches what ePromo will deliver
            # (and the next confirm builds a checkout nobody changes).
            self._ucp_set_quantities({a["item_id"]: a["quantity"] for a in adjustments})
            msgs.insert(0, "ePromo changed quantities (lines updated):\n%s"
                        % self.ucp_context_id.describe_adjustments(adjustments))
        self.ucp_quote_messages = "\n".join(msgs) or False

        # ePromo's exact net unit prices (e.g. 1.7308, not the catalogue's 1.73), so the
        # draft's VAT and total are ePromo's before anything is placed.
        if quote.get("line_items"):
            self._ucp_apply_pricing({"line_items": quote["line_items"]})
        self._ucp_set_delivery_line(quote.get("delivery_cents") or 0)
        self._ucp_remember_epromo_amounts(quote.get("tax_cents"), quote.get("total_cents"))
        self._ucp_set_date_planned(self.ucp_delivery_option_id.earliest)

    def _ucp_remember_epromo_amounts(self, tax_cents, total_cents):
        self.write({
            "ucp_epromo_tax": ucp_utils.cents_to_float(tax_cents or 0),
            "ucp_epromo_total": ucp_utils.cents_to_float(total_cents or 0),
            "ucp_quoted_key": self._ucp_idem_key(),
        })

    def _ucp_set_delivery_line(self, cents):
        """Upsert the ePromo delivery-fee line so the Odoo total matches ePromo's."""
        prod = self.env["ucp.epromo.config"].get_singleton().ensure_delivery_product()
        line = self.order_line.filtered(lambda l: l.product_id == prod)[:1]
        if not cents:
            line.unlink()
            return
        price = ucp_utils.cents_to_float(cents)
        if line:
            line.price_unit = price
        else:
            line = self.env["purchase.order.line"].create({
                "order_id": self.id, "product_id": prod.id, "name": "ePromo delivery",
                "product_qty": 1.0, "product_uom": prod.uom_po_id.id or prod.uom_id.id,
                "price_unit": price,
                "date_planned": self.date_planned or fields.Datetime.now(),
            })
            # Delivery is taxed like any line: the product's Vendor Taxes, via the
            # vendor's fiscal position (ePromo charges VAT on it).
            line._compute_tax_id()

    def _ucp_set_quantities(self, qty_by_item):
        """Set mapped lines to the merchant's quantity; a dropped line (0) is kept at 0
        so the buyer sees what was refused."""
        ProductMap = self.env["ucp.epromo.product"]
        for line in self.order_line:
            if line.display_type or not line.product_id:
                continue
            pm = ProductMap.item_for_product(line.product_id)
            if pm and pm.epromo_item_id in qty_by_item:
                line.product_qty = pm.from_epromo(qty_by_item[pm.epromo_item_id], line.product_uom)

    def _ucp_line_items(self):
        """UCP line_items from the PO's mapped product lines (unmapped skipped)."""
        ProductMap = self.env["ucp.epromo.product"]
        items = []
        for line in self.order_line:
            if line.display_type or not line.product_id:
                continue
            pm = ProductMap.item_for_product(line.product_id)
            if not pm:
                continue
            # In ePromo's units; whole numbers only. Quantities are checked before sending,
            # so never cut one down.
            qty = math.ceil(round(pm.to_epromo(line.product_qty or 0, line.product_uom), 6))
            if qty > 0:
                items.append({"item": {"id": pm.epromo_item_id}, "quantity": qty})
        return items

    def _ucp_name_items(self, text):
        """ePromo's message with each item code it names shown as this order's product.
        Returns (text, the products named)."""
        named = []
        ProductMap = self.env["ucp.epromo.product"]
        for line in self.order_line.filtered(lambda l: not l.display_type and l.product_id):
            pm = ProductMap.item_for_product(line.product_id)
            pattern = r"(?<![\w(])%s\b" % re.escape(pm.epromo_item_id or "") if pm else None
            if pattern and re.search(pattern, text):
                label = "%s (%s)" % (line.product_id.display_name, pm.epromo_item_id)
                text = re.sub(pattern, lambda _m: label, text)
                named.append(line.product_id.display_name)
        return text, named

    def _creation_message(self):
        # Odoo says "Purchase Order created" for a new RFQ too, which reads as if it was ordered.
        if self.state in ("draft", "sent"):
            return "Request for Quotation created"
        return super()._creation_message()

    def _ucp_place_order(self):
        self.ensure_one()
        self._ucp_check_quantities()
        line_items = self._ucp_line_items()
        if not line_items:
            raise UserError("No ePromo-mapped products on this order — map them under "
                            "ePromo ▸ Configuration ▸ Product Mapping.")
        try:
            result = self.ucp_context_id.place_credit_order(
                line_items, idempotency_key=self._ucp_idem_key(),
                target_time=self.ucp_delivery_option_id.earliest_iso or None)
        except UserError as exc:
            text, named = self._ucp_name_items(exc.args[0])
            if named and "no longer available" in text:
                text += ("\nRemove %s from this order or replace it with another ePromo item, "
                         "then confirm again." % ", ".join(named))
            raise UserError(text) from exc

        vals = {
            "ucp_order_id": result.get("order_id"),
            "ucp_checkout_id": result.get("checkout_id"),
            "ucp_permalink_url": result.get("permalink_url"),
            "ucp_debt_cover_percent": (result.get("debt_cover_percent") or 0.0)
            if result.get("debt_cover_cents") else 0.0,
        }
        if result.get("order_number"):
            vals["ucp_order_number"] = result["order_number"]
            if not self.partner_ref:
                # On the Vendor Reference too — Odoo copies it onto the bill.
                vals["partner_ref"] = result["order_number"]
        self.write(vals)

        self._ucp_apply_pricing(result)
        self._ucp_set_delivery_line(result.get("delivery_cents") or 0)
        self._ucp_add_surcharge(result.get("debt_cover_percent") or 0.0,
                                result.get("debt_cover_cents") or 0)
        self._ucp_set_date_planned(result.get("delivery_earliest"))
        self._ucp_remember_epromo_amounts(result.get("tax_cents"), result.get("total_cents"))
        if not self.ucp_vat_ok:
            self.message_post(body=self.ucp_vat_check)
        _logger.info("ucp_epromo_purchase: PO %s placed ePromo order %s", self.name, self.ucp_order_id)

    def _ucp_set_date_planned(self, when):
        """Expected Arrival = the ePromo slot. Last, because Odoo recomputes a line's date
        from the vendor's lead time whenever its quantity changes. The order's date is
        the earliest line's, and the receipt takes the lines' dates — so move them all."""
        if not when:
            return
        self.order_line.filtered(lambda l: not l.display_type).write({"date_planned": when})
        self.date_planned = when

    def _ucp_apply_pricing(self, result):
        """Reconcile PO lines to ePromo's per-line net amounts and VAT rates. ePromo's B2B
        prices are net; each line gets the purchase tax at ePromo's rate, so Odoo adds the VAT."""
        ProductMap = self.env["ucp.epromo.product"]
        unit_by_item = {}
        rate_by_item = {}
        for li in result.get("line_items") or []:
            iid = (li.get("item") or {}).get("id")
            rate = ucp_utils.vat_rate(li)
            if iid and rate is not None:
                rate_by_item[iid] = rate
            qty = li.get("quantity")
            if isinstance(qty, dict):
                qty = qty.get("total") or qty.get("original") or 1
            total = ucp_utils.find_total(li.get("totals") or [], "total") or \
                ucp_utils.find_total(li.get("totals") or [], "subtotal")
            if iid and qty:
                unit_by_item[iid] = (total / qty, qty)  # cents per unit, ordered qty
        for line in self.order_line:
            if line.display_type or not line.product_id:
                continue
            pm = ProductMap.item_for_product(line.product_id)
            if pm and pm.epromo_item_id in unit_by_item:
                unit, qty = unit_by_item[pm.epromo_item_id]
                # Quantity first: changing it makes Odoo re-price the line from the vendor
                # price list, which would overwrite ePromo's exact unit price.
                line.product_qty = pm.from_epromo(qty, line.product_uom)  # what ePromo will deliver
                # ePromo prices its own unit; the line is in the buyer's.
                line.price_unit = ucp_utils.cents_to_float(unit * pm.epromo_per(line.product_uom))
        changed, missing = self._ucp_apply_vat_rates(rate_by_item)
        notes = []
        if changed:
            notes.append("Purchase taxes set to ePromo's VAT rates: %s." % ", ".join(changed))
        if missing:
            notes.append("ePromo charges VAT this company has no purchase tax for: %s. Create the "
                         "tax (Accounting ▸ Configuration ▸ Taxes) and get the ePromo totals again."
                         % ", ".join(missing))
        if notes:
            self.message_post(body=" ".join(notes))

    def _ucp_purchase_tax(self, rate):
        """The company's net (price-excluded) percent purchase tax at `rate`."""
        Tax = self.env["account.tax"]
        taxes = Tax.search([
            *compat.company_domain(Tax, self.company_id),
            ("type_tax_use", "=", "purchase"), ("amount_type", "=", "percent"),
            ("price_include", "=", False)])
        return taxes.filtered(lambda t: abs(t.amount - rate) < 0.0001)[:1]

    def _ucp_apply_vat_rates(self, rate_by_item):
        """Give each mapped line the purchase tax at ePromo's rate. A line already on a tax
        at that rate keeps it. Returns (changes, rates with no matching tax) as labels."""
        ProductMap = self.env["ucp.epromo.product"]
        changed, missing = [], []
        for line in self.order_line:
            if line.display_type or not line.product_id:
                continue
            pm = ProductMap.item_for_product(line.product_id)
            rate = rate_by_item.get(pm.epromo_item_id) if pm else None
            if rate is None:
                continue
            if len(line.taxes_id) == 1 and abs(line.taxes_id.amount - rate) < 0.0001:
                continue
            tax = self._ucp_purchase_tax(rate)
            label = "%s %g%%" % (line.product_id.display_name, rate)
            if not tax and rate:
                missing.append(label)
                continue
            if line.taxes_id != tax:
                line.taxes_id = [(6, 0, tax.ids)]
                changed.append("%s → %s" % (line.product_id.display_name,
                                            tax.name if tax else "no tax (0%)"))
        return changed, missing

    def _ucp_add_surcharge(self, pct, fee_cents):
        """Book the debt-cover fee ePromo charged on this order, so the PO total
        matches ePromo's. No fee charged (credit not blocked) → no line."""
        if not fee_cents:
            return
        cfg = self.env["ucp.epromo.config"].get_singleton()
        prod = cfg.ensure_surcharge_product()
        self.env["purchase.order.line"].create({
            "order_id": self.id,
            "product_id": prod.id,
            "name": "Debt-cover surcharge (%.2f%%)" % pct,
            "product_qty": 1.0,
            "product_uom": prod.uom_po_id.id or prod.uom_id.id,
            "price_unit": ucp_utils.cents_to_float(fee_cents),
            "date_planned": self.date_planned or fields.Datetime.now(),
            # ePromo's totals carry no VAT on this fee; the VAT check flags any difference.
            "taxes_id": [(6, 0, [])],
        })

    # ================================================================== #
    # Live pricing on the DRAFT order — so the buyer sees a real ePromo
    # total before confirming (like any vendor). Confirm then transmits and
    # reconciles to the merchant's final, authoritative amounts.
    # ================================================================== #
    @contextlib.contextmanager
    def _ucp_calling_channel(self):
        """This order's channel, to call ePromo with. While the order is being edited in a form (an unsaved
        record), the call runs on a cursor of its own: switching the token chain to another channel commits,
        and a commit on the form's cursor would wipe what the user has entered (Vendor, Deliver To)."""
        ctx = self.ucp_context_id
        if self.id:
            yield ctx
        else:
            with ctx.own_transaction() as own:
                yield own

    @api.onchange("ucp_context_id", "order_line")
    def _onchange_ucp_autoprice(self):
        """Price mapped lines from ePromo's live catalogue automatically — no button.
        Bounded: only lines that still have no price are looked up, so ordinary edits
        (quantities, etc.) don't hit the network once a line is priced."""
        if not self.ucp_context_id:
            return
        self._ucp_fill_prices(only_unpriced=True)

    def action_ucp_refresh_prices(self):
        """Re-price every mapped line from the live catalogue (used by the nightly
        reorder job so its RFQs are reviewable before confirmation)."""
        self.ensure_one()
        self._ucp_fill_prices(only_unpriced=False)

    def _ucp_fill_prices(self, only_unpriced=True):
        """Fill mapped line unit prices from ePromo's catalogue for this context.
        Estimate until confirmation reconciles to the merchant's final amounts."""
        if not self.ucp_context_id:
            return 0
        ProductMap = self.env["ucp.epromo.product"]
        todo = []
        for line in self.order_line:
            if line.display_type or not line.product_id:
                continue
            if only_unpriced and line.price_unit:
                continue
            pm = ProductMap.item_for_product(line.product_id)
            if pm:
                todo.append((line, pm))
        if not todo:
            return 0
        try:
            with self._ucp_calling_channel() as channel:
                data = channel.get_client().catalog_lookup(
                    list({pm.epromo_item_id for _, pm in todo}), context=channel.context_payload())
        except Exception as exc:  # best-effort; confirm reconciles anyway
            _logger.info("ucp_epromo_purchase: price lookup skipped for %s: %s",
                         self.display_name, exc)
            return 0
        prices = self._ucp_price_map(data)
        # Taxes too, quietly: this also runs as an onchange; the quote reports what changed.
        self._ucp_apply_vat_rates(self._ucp_rate_map(data))
        stock = self._ucp_stock_map(data)
        updated = 0
        for line, pm in todo:
            iid = pm.epromo_item_id
            if iid in stock:
                line.ucp_stock_text = stock[iid]
            if iid in prices:
                # ePromo prices its own unit; the line is in the buyer's.
                line.price_unit = ucp_utils.cents_to_float(prices[iid] * pm.epromo_per(line.product_uom))
                updated += 1
        return updated

    @staticmethod
    def _ucp_stock_map(lookup_data):
        """{item id/sku -> ePromo's stock, as its catalogue says it} from a catalog_lookup response."""
        stock = {}
        for p in (lookup_data or {}).get("products", []):
            for v in (p.get("variants") or []):
                text = (v.get("metadata") or {}).get("stock_text")
                if not text:
                    avail = v.get("availability") or {}
                    if "available" in avail:
                        text = "available" if avail.get("available") else "not available"
                if not text:
                    continue
                for key in (v.get("sku"), v.get("id"), p.get("id")):
                    if key:
                        stock.setdefault(key, text)
        return stock

    @staticmethod
    def _ucp_price_map(lookup_data):
        """{item id/sku -> unit price cents} from a catalog_lookup response."""
        prices = {}
        for p in (lookup_data or {}).get("products", []):
            for v in (p.get("variants") or []):
                cents = (v.get("price") or {}).get("amount")
                if cents is None:
                    continue
                for key in (v.get("sku"), v.get("id"), p.get("id")):
                    if key:
                        prices.setdefault(key, cents)
        return prices

    @staticmethod
    def _ucp_rate_map(lookup_data):
        """{item id/sku -> VAT rate} from a catalog_lookup response."""
        rates = {}
        for p in (lookup_data or {}).get("products", []):
            for v in (p.get("variants") or []):
                rate = ucp_utils.vat_rate(v)
                if rate is None:
                    continue
                for key in (v.get("sku"), v.get("id"), p.get("id")):
                    if key:
                        rates.setdefault(key, rate)
        return rates

    # ------------------------------------------------------------------ #
    def _ucp_apply_order(self, order, event_time):
        """Shows the state of the ePromo order an order webhook reported; posts a note when it changed.
        Receipts stay the warehouse's: nothing is received here."""
        self.ensure_one()
        status = order_status(order)
        payment = PAYMENT_LABELS.get((order.get("lt.epromo.payment") or {}).get("status"), False)
        lines = order.get("line_items") or []
        done = sum(1 for li in lines if li.get("status") in ("fulfilled", "removed"))
        vals = {"ucp_order_status": status, "ucp_payment_status": payment, "ucp_order_event_at": event_time}
        if order.get("lt.epromo.order_number") and not self.ucp_order_number:
            vals["ucp_order_number"] = order["lt.epromo.order_number"]
        changed = (status, payment) != (self.ucp_order_status, self.ucp_payment_status)
        self.write(vals)
        note = "%s (%d of %d lines done)%s" % (status, done, len(lines), ", %s" % payment if payment else "")
        if changed:
            self.message_post(body="ePromo order %s: %s." % (self.ucp_order_number or order.get("id"), note))
        return note

    def action_ucp_fetch_order_number(self):
        """For orders placed before the number was kept: read it from the ePromo order."""
        for po in self.filtered(lambda p: p.ucp_order_id and not p.ucp_order_number):
            try:
                order = po.ucp_context_id.get_client().get_order(po.ucp_order_id)
            except UcpError as exc:
                raise UserError("Reading the ePromo order failed: %s" % ucp_utils.fmt_error(exc))
            number = order.get("lt.epromo.order_number")
            if not number:
                raise UserError("ePromo returned no order number for %s." % po.ucp_order_id)
            vals = {"ucp_order_number": number}
            if not po.partner_ref:
                vals["partner_ref"] = number
            po.write(vals)

    # ---- an ePromo order goes to ePromo through the plugin, never by email ---- #
    def action_rfq_send(self):
        epromo = self.filtered("ucp_context_id")
        if epromo:
            raise UserError(
                "%s goes to ePromo through the plugin, not by email: Confirm Order shows ePromo's answer and "
                "places it there. An emailed order wouldn't reach ePromo's system." % ", ".join(epromo.mapped("name")))
        return super().action_rfq_send()

    def _get_orders_to_remind(self):
        # Odoo's receipt reminders are emails to the vendor; ePromo's orders are followed in ePromo.
        return super()._get_orders_to_remind().filtered(lambda o: not o.ucp_context_id)

    # ---- the catalogue, from the order --------------------------------------- #
    def action_ucp_catalogue(self):
        """ePromo's catalogue for this order's channel; Add puts the item on this order."""
        self.ensure_one()
        if not self.ucp_context_id:
            raise UserError("This isn't an ePromo order: choose the ePromo vendor and a warehouse linked to ePromo "
                            "in Deliver To.")
        return {
            "type": "ir.actions.act_window",
            "name": "ePromo Catalogue: %s" % self.name,
            "res_model": "ucp.epromo.catalog.search",
            "view_mode": "form",
            "target": "current",
            "context": {"default_context_id": self.ucp_context_id.id, "default_purchase_id": self.id},
        }

    def _prepare_invoice(self):
        # The bill's reference is ePromo's order number, as Odoo 13 and 18 do with the vendor reference;
        # Odoo 19 no longer copies it.
        vals = super()._prepare_invoice()
        if self.ucp_order_number and not vals.get("ref"):
            vals["ref"] = self.partner_ref or self.ucp_order_number
        return vals

    def action_open_ucp_order(self):
        self.ensure_one()
        if not self.ucp_permalink_url:
            raise UserError("No ePromo order link yet.")
        return {"type": "ir.actions.act_url", "url": self.ucp_permalink_url, "target": "new"}
