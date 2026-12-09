# -*- coding: utf-8 -*-
import logging

from odoo import api, models

from odoo.addons.ucp_epromo_base import compat

_logger = logging.getLogger(__name__)


class UcpProduct(models.Model):
    """Native variant: keep a product.supplierinfo (ePromo vendor) in sync with
    each product mapping — vendor, code, and a live catalogue price — so native
    purchase orders price ePromo lines themselves (no button, no onchange race)."""
    _inherit = "ucp.epromo.product"

    def _sync_supplierinfo(self):
        cfg = self.env["ucp.epromo.config"].get_singleton()
        vendor = cfg.get_ucp_vendor()
        Supplier = self.env["product.supplierinfo"]
        eur = self.env.ref("base.EUR", raise_if_not_found=False)
        prices = self._catalogue_prices()  # {item id -> unit price cents}, best-effort
        for pm in self:
            if not pm.product_id:
                continue
            tmpl = pm.product_id.product_tmpl_id
            existing = Supplier.search([
                (compat.SUPPLIER_PARTNER, "=", vendor.id), ("product_tmpl_id", "=", tmpl.id)], limit=1)
            vals = {compat.SUPPLIER_PARTNER: vendor.id, "product_tmpl_id": tmpl.id,
                    "product_code": pm.epromo_item_id, "min_qty": 0}
            cents = prices.get(pm.epromo_item_id)
            if cents is not None:
                # Per the vendor price's own unit (the purchase unit), from ePromo's per its unit.
                unit = self.env["uom.uom"].browse(tmpl.uom_po_id.id or tmpl.uom_id.id)
                vals["price"] = cents / 100.0 * pm.epromo_per(unit)
                if eur:
                    vals["currency_id"] = eur.id
            if existing:
                existing.write(vals)
            else:
                Supplier.create(vals)

    def _catalogue_prices(self):
        """Best-effort {epromo_item_id -> unit price cents} from the live catalogue,
        looked up through the first B2B channel linked to a warehouse. Never raises —
        pricing is an optimisation; confirmation reconciles to the final amounts."""
        items = [pm.epromo_item_id for pm in self if pm.epromo_item_id]
        if not items:
            return {}
        ctx = self.env["ucp.epromo.context"].search(
            [("context_type", "=", "b2b"), ("is_bound", "=", True)], limit=1)
        if not ctx:
            return {}
        try:
            data = ctx.get_client().catalog_lookup(
                list(set(items)), context=ctx.context_payload())
        except Exception as exc:  # no channel token, network, etc.
            _logger.info("ucp_epromo_purchase: supplierinfo price lookup skipped: %s", exc)
            return {}
        prices = {}
        for p in (data or {}).get("products", []):
            for v in (p.get("variants") or []):
                cents = (v.get("price") or {}).get("amount")
                if cents is None:
                    continue
                for key in (v.get("sku"), v.get("id"), p.get("id")):
                    if key:
                        prices.setdefault(key, cents)
        return prices

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_supplierinfo()
        return records

    def write(self, vals):
        res = super().write(vals)
        if {"product_id", "epromo_item_id", "order_uom_id", "epromo_per_order_unit"} & set(vals):
            self._sync_supplierinfo()
        return res
