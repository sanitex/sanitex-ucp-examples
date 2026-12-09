# -*- coding: utf-8 -*-
"""Lithuanian-style VAT for the sample company. Idempotent; runs inside an Odoo shell.

ePromo's B2B prices are net and it charges 21% VAT, rounded once per rate. So the
sample company buys like a Lithuanian company: a 21% purchase tax as the default and on the
products bought from ePromo, unit prices kept to 4 decimals (ePromo's 1.7308 is not
1.73), and VAT rounded globally. A real client gets these taxes from the Lithuanian
accounting localization (l10n_lt) instead of creating one.

    docker compose exec -T odoo odoo shell -c /etc/odoo/odoo.conf -d odoo --no-http \
        < scripts/seed_vat.py
"""
company = env["res.company"].search([], order="id", limit=1)
Tax = env["account.tax"]
vat = Tax.search([("company_id", "=", company.id), ("type_tax_use", "=", "purchase"),
                  ("amount_type", "=", "percent"), ("amount", "=", 21.0)], limit=1)
if not vat:
    vat = Tax.create({"name": "PVM 21%", "description": "PVM 21%", "amount": 21.0,
                      "amount_type": "percent", "type_tax_use": "purchase",
                      "company_id": company.id})
# Its own tax group, so order and bill totals read "PVM 21%".
Group = env["account.tax.group"]
# Tax groups belong to a company from Odoo 16; on Odoo 13 they are shared.
per_company = "company_id" in Group._fields
group = Group.search([("name", "=", "PVM 21%")] + ([("company_id", "=", company.id)] if per_company else []), limit=1)
if not group:
    group = Group.create(dict({"name": "PVM 21%"}, **({"company_id": company.id} if per_company else {})))
if vat.tax_group_id != group:
    vat.tax_group_id = group
company.account_purchase_tax_id = vat
company.tax_calculation_rounding_method = "round_globally"
# The same 21% on sales, instead of the generic chart's 15%.
sale_vat = Tax.search([("company_id", "=", company.id), ("type_tax_use", "=", "sale"),
                       ("amount_type", "=", "percent"), ("amount", "=", 21.0)], limit=1)
if not sale_vat:
    sale_vat = Tax.create({"name": "PVM 21%", "description": "PVM 21%", "amount": 21.0,
                           "amount_type": "percent", "type_tax_use": "sale",
                           "company_id": company.id, "tax_group_id": group.id})
company.account_sale_tax_id = sale_vat
generic = Tax.search([("company_id", "=", company.id), ("type_tax_use", "=", "sale"), ("id", "!=", sale_vat.id)])
sold = env["product.template"].with_context(active_test=False).search([("taxes_id", "in", generic.ids)])
sold.write({"taxes_id": [(6, 0, sale_vat.ids)]})

price_digits = env["decimal.precision"].search([("name", "=", "Product Price")], limit=1)
if price_digits and price_digits.digits < 4:
    price_digits.digits = 4

bought = env["product.product"].search([
    "|", "|", ("default_code", "=like", "ING-%"), ("default_code", "=like", "DRK-%"),
    ("default_code", "=", "EPROMO-DELIVERY")])
bought.write({"supplier_taxes_id": [(6, 0, vat.ids)]})

env.cr.commit()
print("=== VAT: %s default purchase tax on %d products; prices to %d decimals; round globally ==="
      % (vat.name, len(bought), price_digits.digits if price_digits else 0))
