# -*- coding: utf-8 -*-
from odoo import fields, models


class UcpConfig(models.Model):
    """Native-purchase additions to the shared connection config."""
    _inherit = "ucp.epromo.config"

    auto_confirm_reorder = fields.Boolean(
        string="Auto-confirm nightly RFQs",
        help="When on, the nightly job confirms the purchase orders it creates — which "
             "immediately places the ePromo credit order. When off, they wait as RFQs for a buyer.")

    def get_ucp_vendor(self):
        """The res.partner ePromo orders are booked against. Reuses the configured
        vendor, else finds/creates an 'ePromo' supplier."""
        self.ensure_one()
        if self.vendor_partner_id:
            return self.vendor_partner_id
        partner = self.env["res.partner"].search([("name", "=", "ePromo")], limit=1)
        if not partner:
            partner = self.env["res.partner"].create({"name": "ePromo", "supplier_rank": 1})
        elif not partner.supplier_rank:
            partner.supplier_rank = 1
        return partner

    def ensure_surcharge_product(self):
        """A service product used for the debt-cover surcharge PO line."""
        return self._ensure_service_product(
            "EPROMO-SURCHARGE", "ePromo debt-cover surcharge")

    def ensure_delivery_product(self):
        """A service product used for the ePromo delivery-fee PO line. ePromo charges
        standard VAT on delivery, so a new one takes the company's default purchase tax."""
        return self._ensure_service_product("EPROMO-DELIVERY", "ePromo delivery", taxed=True)

    def _ensure_service_product(self, code, name, taxed=False):
        self.ensure_one()
        Product = self.env["product.product"]
        prod = Product.search([("default_code", "=", code)], limit=1)
        if not prod:
            tax = self.env.company.account_purchase_tax_id if taxed else self.env["account.tax"]
            prod = Product.create({
                "name": name, "default_code": code,
                "type": "service", "purchase_ok": True, "sale_ok": False, "list_price": 0.0,
                "supplier_taxes_id": [(6, 0, tax.ids)],
            })
        # A fee is never "received": billed on the ordered quantity, or the vendor bill leaves it out.
        if prod.purchase_method != "purchase":
            prod.purchase_method = "purchase"
        return prod
