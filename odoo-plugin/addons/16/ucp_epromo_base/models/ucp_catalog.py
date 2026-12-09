# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError

from .. import compat
from ..services.errors import UcpError
from . import ucp_utils


class UcpCatalogSearch(models.TransientModel):
    _name = "ucp.epromo.catalog.search"
    _description = "ePromo Catalogue Search"
    _rec_name = "display_name"

    display_name = fields.Char(compute="_compute_display_name")
    query = fields.Char(string="Search")

    def _compute_display_name(self):
        for rec in self:
            rec.display_name = "ePromo Catalogue"

    def name_get(self):
        return [(rec.id, rec.display_name) for rec in self]
    context_id = fields.Many2one("ucp.epromo.context", string="Company channel", required=True,
                                 domain=[("context_type", "=", "b2b"), ("is_bound", "=", True)])
    result_ids = fields.One2many("ucp.epromo.catalog.result", "search_id", string="Results")

    @staticmethod
    def _require_linked(context):
        """Guard: an ePromo account must be linked (and this context usable) first."""
        if not context:
            raise UserError("Pick a company channel first. If none appear, connect your "
                            "ePromo account under Settings ▸ ePromo UCP.")
        if not (context.account_id and context.account_id.linked):
            raise UserError("Connect your ePromo account first — Settings ▸ ePromo UCP ▸ Connect.")

    # A fractional pack is priced per 1000 of the finer unit (e.g. 1000 GRM); read it as per kg / l.
    _PER_THOUSAND = {"GRM": "kg", "MLT": "l"}

    @classmethod
    def _reference_label(cls, ref):
        """The unit_price denominator as a buyer reads it: 'kg', 'l', 'vnt' or '100 g'.
        `unit` is a UN/CEFACT code; `display_text` is the printable label."""
        unit = ref.get("unit") or ""
        value = ref.get("value") or 1
        if value == 1000 and unit in cls._PER_THOUSAND:
            return cls._PER_THOUSAND[unit]
        label = ref.get("display_text") or unit
        return label if value == 1 else "%s %s" % (value, label)

    def _reopen(self):
        """Re-open this wizard full-page (not a dialog)."""
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
            "name": "ePromo Catalogue",
        }

    def action_search(self):
        self.ensure_one()
        self._require_linked(self.context_id)
        client = self.context_id.get_client()
        try:
            data = client.catalog_search(
                query=self.query or "", context=self.context_id.context_payload(),
                pagination={"limit": 30})
        except UcpError as exc:
            raise UserError("Search failed: %s" % exc)
        self.result_ids.unlink()
        Result = self.env["ucp.epromo.catalog.result"]
        for p in (data or {}).get("products", []):
            variant = (p.get("variants") or [{}])[0]
            price = variant.get("price") or {}
            meta_p = p.get("metadata") or {}
            meta_v = variant.get("metadata") or {}
            media = p.get("media") or variant.get("media") or []
            image_url = next((m.get("url") for m in media
                              if m.get("type") == "image" and m.get("url")), "")
            up = variant.get("unit_price") or {}
            unit_price_display = ""
            if up.get("amount"):
                unit_price_display = "%.2f %s/%s" % (
                    up["amount"] / 100.0, up.get("currency") or "",
                    self._reference_label(up.get("reference") or {}))
            avail = variant.get("availability") or {}
            Result.create({
                "search_id": self.id,
                "item_id": variant.get("sku") or variant.get("id") or p.get("id"),
                "title": p.get("title"),
                "price_cents": price.get("amount") or 0,
                "currency": price.get("currency"),
                "available": bool(avail.get("available")),
                "available_quantity": avail.get("available_quantity") or 0.0,
                "storage_class": meta_p.get("storage_class"),
                "stock_text": meta_v.get("stock_text"),
                "unit_price_display": unit_price_display,
                "packaging_amount": meta_v.get("packaging_amount") or 0.0,
                "minimum_quantity": meta_v.get("minimum_quantity") or 0.0,
                "quantity_increment": (variant.get("quantity_unit") or {}).get("increment")
                or meta_v.get("quantity_increment") or 0.0,
                "image_url": image_url,
                "vat_rate": ucp_utils.vat_rate(variant) or 0.0,
                "measure_unit": meta_v.get("measure_unit"),
            })
        return self._reopen()


class UcpCatalogResult(models.TransientModel):
    _name = "ucp.epromo.catalog.result"
    _description = "ePromo Catalogue Result Row"

    search_id = fields.Many2one("ucp.epromo.catalog.search", required=True, ondelete="cascade")
    item_id = fields.Char(string="ePromo item id")
    title = fields.Char()
    price_cents = fields.Integer()
    price = fields.Float(compute="_compute_price")
    currency = fields.Char()
    available = fields.Boolean()
    available_quantity = fields.Float()
    storage_class = fields.Char()
    stock_text = fields.Char()
    unit_price_display = fields.Char(string="Unit price")
    packaging_amount = fields.Float()
    minimum_quantity = fields.Float(string="Min. qty")
    quantity_increment = fields.Float(string="Sold in multiples of")
    image_url = fields.Char(string="Image URL")
    vat_rate = fields.Float(string="VAT %", help="ePromo's VAT rate for the item; 0 when not sent.")
    measure_unit = fields.Char(string="Unit")
    add_qty = fields.Float(compute="_compute_add_qty", string="Adds",
                           help="What one click adds: ePromo's minimum, in its steps.")
    in_order_info = fields.Char(compute="_compute_in_order_info",
                                help="How much of the item the open order already has.")
    is_mapped = fields.Boolean(compute="_compute_mapping")
    mapped_product_id = fields.Many2one("product.product", compute="_compute_mapping")

    def _compute_price(self):
        for r in self:
            r.price = (r.price_cents or 0) / 100.0

    @api.depends("item_id")
    def _compute_mapping(self):
        Product = self.env["ucp.epromo.product"]
        for r in self:
            pm = Product.search([("epromo_item_id", "=", r.item_id)], limit=1) if r.item_id else None
            r.is_mapped = bool(pm)
            r.mapped_product_id = pm.product_id.id if pm else False

    def action_map(self):
        """Open the product-mapping helper prefilled with this ePromo item."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Map ePromo item",
            "res_model": "ucp.epromo.product",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_epromo_item_id": self.item_id,
                "default_epromo_title": self.title,
                "default_packaging_amount": self.packaging_amount,
                "default_measure_unit": self.measure_unit,
                "default_minimum_quantity": self.minimum_quantity,
                "default_quantity_increment": self.quantity_increment,
            },
        }

    def _compute_add_qty(self):
        for r in self:
            r.add_qty = r._ucp_next_qty(0.0)

    def _compute_in_order_info(self):
        self.in_order_info = False   # a procurement plugin knows its open order

    def _ucp_next_qty(self, current):
        """The smallest quantity above ``current`` ePromo accepts: at least the minimum, in whole steps."""
        step = ucp_utils.whole_step(self.quantity_increment)
        offset = ucp_utils.step_offset(self.minimum_quantity, self.quantity_increment)
        minimum = ucp_utils.round_up(max(self.minimum_quantity or 0.0, step), step, offset)
        if current < minimum:
            return minimum
        nxt = ucp_utils.round_up(current, step, offset)   # the step at or above current
        return nxt + step if nxt <= current else nxt

    def action_add_selected(self):
        """Overridable hook — each procurement plugin turns a catalogue row into
        its own order line (a cart line, or a draft purchase-order line). The base
        module has no procurement target of its own."""
        self.ensure_one()
        return compat.notification(
            self.env, "No procurement plugin",
            "Install ucp_epromo (standalone) or ucp_epromo_purchase (native) to add catalogue items to an order.",
            kind="warning")
