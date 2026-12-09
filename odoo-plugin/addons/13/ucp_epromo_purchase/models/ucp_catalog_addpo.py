# -*- coding: utf-8 -*-
from odoo import fields, models

from odoo.addons.ucp_epromo_base import compat


class UcpCatalogSearchPO(models.TransientModel):
    """Opened from an order (its ePromo catalogue button), the catalogue adds to that order."""
    _inherit = "ucp.epromo.catalog.search"

    purchase_id = fields.Many2one("purchase.order", string="Adding to", readonly=True)


class UcpCatalogResultAddPO(models.TransientModel):
    """Native procurement: a catalogue row is added to a draft purchase order."""
    _inherit = "ucp.epromo.catalog.result"

    def _notify(self, title, message, kind="warning", links=None, reload_after=False):
        return compat.notification(self.env, title, message, kind=kind, links=links, reload_after=reload_after)

    def _ucp_draft_po(self, create=False):
        """The channel's open (draft or sent) ePromo purchase order."""
        context = self.search_id.context_id
        chosen = self.search_id.purchase_id
        if chosen and chosen.state in ("draft", "sent") and chosen.ucp_context_id == context:
            return chosen
        vendor = self.env["ucp.epromo.config"].get_singleton().get_ucp_vendor()
        PO = self.env["purchase.order"]
        po = PO.search([("ucp_context_id", "=", context.id), ("state", "in", ("draft", "sent")),
                        ("partner_id", "=", vendor.id)], order="create_date desc", limit=1)
        if not po and create:
            po_vals = {"partner_id": vendor.id}
            if context.warehouse_id.in_type_id:
                po_vals["picking_type_id"] = context.warehouse_id.in_type_id.id
            po = PO.create(po_vals)
        return po

    def _ucp_mapping(self):
        return self.env["ucp.epromo.product"].search([("epromo_item_id", "=", self.item_id)], limit=1)

    def _ucp_mapped_product(self):
        return self._ucp_mapping().product_id

    def _ucp_qty_text(self, line):
        """"1 Dėžė (12 vnt.)" in the buyer's unit, "12 vnt." in ePromo's."""
        pm = self._ucp_mapping()
        epromo = "%g %s" % (pm.to_epromo(line.product_qty, line.product_uom), self.measure_unit or "")
        if pm.unit_text(line.product_uom):
            return "%g %s (%s)" % (line.product_qty, line.product_uom.name, epromo.strip())
        return epromo.strip()

    def _compute_in_order_info(self):
        for r in self:
            r.in_order_info = False
            product = r._ucp_mapped_product() if r.search_id.context_id else False
            po = r._ucp_draft_po() if product else False
            line = po.order_line.filtered(lambda l: l.product_id == product)[:1] if po else False
            if line:
                r.in_order_info = "%s in %s" % (r._ucp_qty_text(line), po.name)

    def action_add_selected(self):
        self.ensure_one()
        search = self.search_id
        context = search.context_id
        product = self._ucp_mapped_product()
        if not product:
            return self._notify(
                "Map this item first",
                "Map “%s” to an Odoo product under ePromo ▸ Configuration ▸ Product Mapping, "
                "then add it to a purchase order." % (self.title or self.item_id))
        if context.warehouse_id and not context.is_bound:
            return self._notify(
                "Switch the link on first",
                "The link of “%s” to the warehouse %s is switched off. Switch “Linked to Odoo” on "
                "(ePromo ▸ Configuration ▸ Ordering Contexts) before ordering for it."
                % (context.label or context.context_id, context.warehouse_id.name))
        if not context.warehouse_id:
            return self._notify(
                "Bind this channel first",
                "Bind “%s” to a warehouse (ePromo ▸ Configuration ▸ Ordering Contexts) before "
                "ordering for it." % (context.label or context.context_id))

        # The live catalogue is the authority on how the item is sold; the RFQ form checks the mapping.
        pm = self.env["ucp.epromo.product"].search([("epromo_item_id", "=", self.item_id)], limit=1)
        rule = {"minimum_quantity": self.minimum_quantity, "quantity_increment": self.quantity_increment}
        if (self.minimum_quantity or self.quantity_increment) and                 (pm.minimum_quantity, pm.quantity_increment) != (self.minimum_quantity, self.quantity_increment):
            pm.write(rule)

        po = self._ucp_draft_po(create=True)
        price = (self.price_cents or 0) / 100.0
        line = po.order_line.filtered(lambda l: l.product_id == product)[:1]
        if line:
            # One line per product: another click is one more of ePromo's steps (in ePromo's units; the
            # line is in the buyer's).
            line.product_qty = pm.from_epromo(self._ucp_next_qty(pm.to_epromo(line.product_qty, line.product_uom)),
                                              line.product_uom)
        else:
            uom = pm.order_uom_id or self.env["uom.uom"].browse(product.uom_po_id.id or product.uom_id.id)
            line = self.env["purchase.order.line"].create({
                "order_id": po.id,
                "product_id": product.id,
                "product_qty": pm.from_epromo(self._ucp_next_qty(0.0), uom),
                "product_uom": uom.id,
                "name": self.title or product.display_name,
                "date_planned": fields.Datetime.now(),
            })
            line._compute_tax_id()  # the product's Vendor Taxes, as when picked by hand
        # After the quantity: changing it re-prices the line from the vendor price list.
        line.price_unit = price * pm.epromo_per(line.product_uom)
        if self.stock_text:
            line.ucp_stock_text = self.stock_text
        if self.vat_rate:
            po._ucp_apply_vat_rates({self.item_id: self.vat_rate})

        return self._notify(
            "Added to %s" % po.name,
            "%s: %s on the order now. %%s" % (self.title or product.display_name, self._ucp_qty_text(line)),
            kind="success",
            links=[{"label": "Open %s" % po.name, "url": compat.record_url(po)}],
            # Refresh the cards in place ("… in P00012") without stacking another breadcrumb.
            reload_after=True)
