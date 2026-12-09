# -*- coding: utf-8 -*-
"""Idempotent sample-data seeding for the ePromo UCP addon.

Reusable: safe to run repeatedly. Run inside an Odoo shell, e.g.

    docker compose exec -T odoo odoo shell -c /etc/odoo/odoo.conf -d odoo --no-http \
        < scripts/seed_sample.py

or via the wrapper:  ./scripts/seed.sh
It is also invoked automatically on first boot by entrypoint.sh when SEED_SAMPLE is set.

Override via environment variables:
    EPROMO_CLIENT_ID   public OAuth client_id to pre-fill (default: none; ePromo registers it for you)
    EPROMO_COMPANY     company name to set (default: UAB Skani picerija)
    EPROMO_KITCHENS    the two kitchens (warehouses) as "name|code|address;name|code|address" (default: the
                       Skani picerija kitchens in Vilnius); the address part binds a matching ePromo channel
    EPROMO_BASE_URL    ePromo discovery root (default: production, https://ucp.epromo.lt)
"""
import os

COMPANY_NAME = os.environ.get("EPROMO_COMPANY") or "UAB Skani picerija"
CLIENT_ID = os.environ.get("EPROMO_CLIENT_ID") or ""
BASE_URL = os.environ.get("EPROMO_BASE_URL") or "https://ucp.epromo.lt"
# This stack's own public origin — drives the OAuth redirect + UCP-Agent profile.
PUBLIC_URL = os.environ.get("EPROMO_PUBLIC_URL") or "http://localhost:8069"

# Kitchens (Odoo warehouses). Third field = address fragment used to auto-bind a
# matching Vilnius B2B context once the account is linked (best-effort).
KITCHENS = [tuple(k.split("|")) for k in os.environ["EPROMO_KITCHENS"].split(";")] \
    if os.environ.get("EPROMO_KITCHENS") else [
        ("Skani picerija - Vilniaus g. 10", "SPV1", "Vilniaus g. 10"),
        ("Skani picerija - Gedimino pr. 16", "SPV2", "Gedimino pr. 16"),
    ]
KITCHEN1, KITCHEN2 = KITCHENS[0][1], KITCHENS[1][1]  # the first one has the starting stock

log = []

# 1) Company identity + localization (Lithuania / EUR).
company = env["res.company"].search([], order="id", limit=1)
if company.name != COMPANY_NAME:
    company.write({"name": COMPANY_NAME})
    company.partner_id.write({"name": COMPANY_NAME})
lt = env.ref("base.lt", raise_if_not_found=False)          # Lithuania
eur = env.ref("base.EUR", raise_if_not_found=False)        # Euro
if eur and not eur.active:
    eur.active = True
company.write({
    "street": "Vilniaus g. 10", "city": "Vilnius", "zip": "01102",
    "phone": "+370 5 210 0000", "email": "info@skani-picerija.example",
    "website": "https://skani-picerija.example",
})
if lt:
    company.write({"country_id": lt.id})
    company.partner_id.write({"country_id": lt.id})
if eur and company.currency_id != eur:
    # Odoo blocks a currency change once journal items exist; this succeeds on a
    # fresh boot (seed runs before any sales). Non-fatal otherwise.
    try:
        company.write({"currency_id": eur.id})
    except Exception as exc:
        log.append("currency change skipped (journal items exist): %s" % type(exc).__name__)
log.append("company = %s (%s / %s)" % (
    company.name, company.country_id.name or "-", company.currency_id.name))

# 2) ePromo connection config (client_id + discovery, vendor blank, auto-bill on).
cfg = env["ucp.epromo.config"].get_singleton()
cfg.write({"base_url": BASE_URL, "client_id": CLIENT_ID,
           "external_base_url": PUBLIC_URL, "auto_create_vendor_bill": True})
cfg.vendor_partner_id = False
try:
    cfg.action_discover()
    log.append("discovery OK (shopping=%s)" % cfg.shopping_endpoint)
except Exception as exc:  # network not reachable at seed time is non-fatal
    log.append("discovery skipped: %s" % exc)
log.append("client_id = %s" % (cfg.client_id or "-"))

# 3) Kitchens (warehouses) + best-effort binding of Vilnius B2B contexts.
Wh = env["stock.warehouse"]
Ctx = env["ucp.epromo.context"]
# Odoo names its first warehouse after the company as it was at install ("My Company").
for wh in Wh.search([("company_id", "=", company.id), ("name", "in", ("My Company", "YourCompany"))]):
    wh.name = COMPANY_NAME
for name, code, addr in KITCHENS:
    wh = Wh.search([("code", "=", code)], limit=1) or Wh.create(
        {"name": name, "code": code, "company_id": company.id})
    ctx = Ctx.search([("context_type", "=", "b2b"), ("address", "ilike", addr)], limit=1)
    if ctx and not ctx.warehouse_id:
        ctx.warehouse_id = wh.id
        log.append("bound context '%s' -> %s" % (addr, name))
    log.append("kitchen %s (%s)" % (name, code))
# Several kitchens: show warehouses and locations (a purchase order's Deliver To), as a multi-site company has.
Settings = env["res.config.settings"]
flags = {f: True for f in ("group_stock_multi_warehouses", "group_stock_multi_locations") if f in Settings._fields}
if flags:
    Settings.create(flags).execute()
    log.append("multi-warehouse on")

# ----------------------------------------------------------------------
# 4) Catalogue: ingredients (storable, purchased) + menu (pizzas as kits,
#    drinks). Selling a pizza explodes its kit BoM and depletes ingredients
#    from the selling restaurant's kitchen, which fires the reorder rules.
# ----------------------------------------------------------------------
Product = env["product.product"]
# Made by the administrator, as a person makes them: Odoo 17+ deletes manual rules made by the superuser (an odoo
# shell's user) once their stock is enough, taking them for ones it made itself on the Replenishment screen.
Orderpoint = env["stock.warehouse.orderpoint"].with_user(env.ref("base.user_admin"))
uom_kg = env.ref("uom.product_uom_kgm", raise_if_not_found=False)
uom_l = env.ref("uom.product_uom_litre", raise_if_not_found=False)
uom_unit = env.ref("uom.product_uom_unit", raise_if_not_found=False)
has_storable = "is_storable" in Product._fields
# Odoo 13 marks a stocked product by its type; 18+ by is_storable. 19 has no purchase unit.
STOCKED_TYPE = "consu" if has_storable else "product"
has_po_uom = "uom_po_id" in Product._fields
has_pos = "available_in_pos" in Product._fields
# Odoo 19 has no rounding multiple on reordering rules.
has_qty_multiple = "qty_multiple" in Orderpoint._fields
# The ePromo nightly job does the buying: Odoo's own scheduler leaves these rules alone (Odoo 14+).
has_trigger = "trigger" in Orderpoint._fields
has_pos_categ = "pos_categ_ids" in Product._fields
Bom = env["mrp.bom"] if "mrp.bom" in env.registry else None
kitchen_whs = [w for w in (Wh.search([("code", "=", c)], limit=1) for c in (KITCHEN1, KITCHEN2)) if w]


def upsert_product(code, name, vals):
    vals = dict(vals, default_code=code, name=name)
    p = Product.search([("default_code", "=", code)], limit=1)
    if p:
        p.write(vals)
    else:
        p = Product.create(vals)
    return p


# POS display categories.
poscat = {}
PC = env["pos.category"]
for key, label in (("pizzas", "Picos"), ("drinks", "Gerimai")):
    poscat[key] = PC.search([("name", "=", label)], limit=1) or PC.create({"name": label})

# 4a) Ingredients: (code, name, uom, min, max, start-on-hand at the first kitchen)
INGREDIENTS = [
    ("ING-FLOUR", "Miltai", uom_kg, 20, 100, 25),
    ("ING-MOZZ", "Mocarela", uom_kg, 15, 60, 18),
    ("ING-TOMATO", "Pomidoru padazas", uom_kg, 10, 40, 12),
    ("ING-OIL", "Alyvuogiu aliejus", uom_l, 8, 30, 10),
    ("ING-PEPP", "Pepperoni", uom_kg, 6, 24, 8),
    ("ING-BASIL", "Bazilikas", uom_kg, 2, 10, 3),
    ("ING-HAM", "Kumpis", uom_kg, 5, 20, 6),
    ("ING-MUSH", "Grybai", uom_kg, 4, 16, 5),
    ("ING-GORG", "Gorgonzola", uom_kg, 3, 12, 4),
    ("ING-PARM", "Parmezanas", uom_kg, 3, 12, 4),
    ("ING-MILK", "Pienas 3,2 %", uom_l, 12, 48, 24),
]
ing = {}
for code, name, uom, mn, mx, _start in INGREDIENTS:
    vals = {"type": STOCKED_TYPE, "purchase_ok": True, "sale_ok": False, "list_price": 0.0}
    if uom:
        vals["uom_id"] = uom.id
        if has_po_uom:
            vals["uom_po_id"] = uom.id
    if has_storable:
        vals["is_storable"] = True
    ing[code] = upsert_product(code, name, vals)
    for wh in kitchen_whs:
        op_vals = {"product_id": ing[code].id, "warehouse_id": wh.id,
                   "location_id": wh.lot_stock_id.id,
                   "product_min_qty": mn, "product_max_qty": mx}
        if has_qty_multiple:
            op_vals["qty_multiple"] = 1
        if has_trigger:
            op_vals["trigger"] = "manual"
        op = Orderpoint.search(
            [("product_id", "=", ing[code].id), ("warehouse_id", "=", wh.id)], limit=1)
        if op:
            op.write(op_vals)
        else:
            Orderpoint.create(op_vals)

# 4b) Pizzas as phantom-BoM kits: (code, name, price EUR, {ingredient: qty})
PIZZAS = [
    ("PIZ-MARG", "Pica Margherita", 8.50,
     {"ING-FLOUR": 0.25, "ING-MOZZ": 0.15, "ING-TOMATO": 0.10, "ING-BASIL": 0.02, "ING-OIL": 0.02}),
    ("PIZ-PEPP", "Pica Pepperoni", 9.90,
     {"ING-FLOUR": 0.25, "ING-MOZZ": 0.15, "ING-TOMATO": 0.10, "ING-PEPP": 0.08, "ING-OIL": 0.02}),
    ("PIZ-QUAT", "Pica Quattro Formaggi", 10.50,
     {"ING-FLOUR": 0.25, "ING-MOZZ": 0.12, "ING-GORG": 0.05, "ING-PARM": 0.05, "ING-OIL": 0.02}),
    ("PIZ-CAPR", "Pica Capricciosa", 10.90,
     {"ING-FLOUR": 0.25, "ING-MOZZ": 0.15, "ING-TOMATO": 0.10, "ING-HAM": 0.06, "ING-MUSH": 0.05}),
]
for code, name, price, recipe in PIZZAS:
    vals = {"type": "consu", "sale_ok": True, "purchase_ok": False, "list_price": price}
    if uom_unit:
        vals["uom_id"] = uom_unit.id
        if has_po_uom:
            vals["uom_po_id"] = uom_unit.id
    if has_storable:
        vals["is_storable"] = False          # a kit is assembled from components
    if has_pos:
        vals["available_in_pos"] = True
    if has_pos_categ:
        vals["pos_categ_ids"] = [(6, 0, poscat["pizzas"].ids)]
    prod = upsert_product(code, name, vals)
    if Bom is not None:
        lines = [(0, 0, {"product_id": ing[c].id, "product_qty": q,
                         "product_uom_id": ing[c].uom_id.id})
                 for c, q in recipe.items() if c in ing]
        bom_vals = {"product_tmpl_id": prod.product_tmpl_id.id, "product_qty": 1.0,
                    "type": "phantom", "bom_line_ids": lines}
        if uom_unit:
            bom_vals["product_uom_id"] = uom_unit.id
        existing = Bom.search([("product_tmpl_id", "=", prod.product_tmpl_id.id)], limit=1)
        if existing:
            existing.bom_line_ids.unlink()
            existing.write({k: v for k, v in bom_vals.items() if k != "product_tmpl_id"})
        else:
            Bom.create(bom_vals)

# 4c) Drinks (sold directly, not stock-tracked).
# Drinks are bought & resold as-is: storable (stocked) + reorder rules, so a POS
# sale depletes them directly and they replenish through the same loop as ingredients.
# (code, name, price, min, max, start-on-hand at the first kitchen) — quantities in units.
DRINKS = [
    ("DRK-COLA", "Coca-Cola 0.5L", 2.50, 24, 120, 48),
    ("DRK-WATER", "Vanduo 0.5L", 1.80, 24, 120, 48),
    ("DRK-BEER", "Alus 0.5L", 3.50, 12, 72, 36),
]
drink = {}
for code, name, price, mn, mx, _start in DRINKS:
    vals = {"type": STOCKED_TYPE, "sale_ok": True, "purchase_ok": True, "list_price": price}
    if uom_unit:
        vals["uom_id"] = uom_unit.id
        if has_po_uom:
            vals["uom_po_id"] = uom_unit.id
    if has_storable:
        vals["is_storable"] = True
    if has_pos:
        vals["available_in_pos"] = True
    if has_pos_categ:
        vals["pos_categ_ids"] = [(6, 0, poscat["drinks"].ids)]
    drink[code] = upsert_product(code, name, vals)
    for wh in kitchen_whs:
        op_vals = {"product_id": drink[code].id, "warehouse_id": wh.id,
                   "location_id": wh.lot_stock_id.id,
                   "product_min_qty": mn, "product_max_qty": mx}
        if has_qty_multiple:
            op_vals["qty_multiple"] = 1
        if has_trigger:
            op_vals["trigger"] = "manual"
        op = Orderpoint.search(
            [("product_id", "=", drink[code].id), ("warehouse_id", "=", wh.id)], limit=1)
        if op:
            op.write(op_vals)
        else:
            Orderpoint.create(op_vals)

log.append("menu: %d pizzas (kits)%s, %d drinks (stocked), %d ingredients + reorder rules" % (
    len(PIZZAS), "" if Bom is not None else " [no mrp -> no BoM]", len(DRINKS), len(INGREDIENTS)))

# ----------------------------------------------------------------------
# 5) Two restaurants (Point of Sale), each drawing stock from its kitchen.
# ----------------------------------------------------------------------
Pos = env["pos.config"]
pm_ids = []
bank_journal = env["account.journal"].search(
    [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1)
if bank_journal:  # a bank/card method is shareable across shops (cash is not)
    PayMethod = env["pos.payment.method"]
    card_vals = {"name": "Card", "company_id": company.id}
    if "journal_id" in PayMethod._fields:  # Odoo 13: a non-cash method has no journal, only its receivable account
        card_vals["journal_id"] = bank_journal.id
    card = PayMethod.search([("name", "=", "Card"), ("company_id", "=", company.id)], limit=1) or \
        PayMethod.create(card_vals)
    pm_ids = card.ids

Floor = env["restaurant.floor"] if "restaurant.floor" in env.registry else None
Table = env["restaurant.table"] if "restaurant.table" in env.registry else None
for rname, code, _addr in KITCHENS:
    wh = env["stock.warehouse"].search([("code", "=", code)], limit=1)
    if not wh:
        continue
    vals = {"name": rname}
    if "warehouse_id" in Pos._fields:
        vals["warehouse_id"] = wh.id
    if wh.out_type_id:
        vals["picking_type_id"] = wh.out_type_id.id
    if "module_pos_restaurant" in Pos._fields:
        vals["module_pos_restaurant"] = True
    if pm_ids:
        vals["payment_method_ids"] = [(6, 0, pm_ids)]
    cfg = Pos.search([("name", "=", rname)], limit=1)
    if cfg:
        cfg.write(vals)
    else:
        cfg = Pos.create(vals)
    # A floor with a few tables (field names vary by version -> defensive).
    if Floor is not None and Table is not None:
        try:
            fl = Floor.search([("pos_config_ids", "in", cfg.id)], limit=1) \
                if "pos_config_ids" in Floor._fields else Floor.browse()
            if not fl:
                fvals = {"name": "Sale"}
                if "pos_config_ids" in Floor._fields:
                    fvals["pos_config_ids"] = [(6, 0, cfg.ids)]
                elif "pos_config_id" in Floor._fields:
                    fvals["pos_config_id"] = cfg.id
                fl = Floor.create(fvals)
            if not Table.search_count([("floor_id", "=", fl.id)]):
                for i in range(1, 5):
                    tvals = {"floor_id": fl.id, "seats": 4}
                    if "table_number" in Table._fields:
                        tvals["table_number"] = i
                    if "name" in Table._fields:
                        tvals["name"] = "T%d" % i
                    Table.create(tvals)
        except Exception as exc:
            log.append("floor/tables skipped for %s: %s" % (code, type(exc).__name__))
log.append("restaurants (POS shops): %d" % Pos.search_count([]))

# ----------------------------------------------------------------------
# 6) Starting stock at the first kitchen (each ingredient above min) so pizza sales draw
#    it down toward the reorder point. Absolute set => idempotent.
# ----------------------------------------------------------------------
Quant = env["stock.quant"]
spv1 = env["stock.warehouse"].search([("code", "=", KITCHEN1)], limit=1)


def _set_stock(product, qty):
    q = Quant.search([("product_id", "=", product.id),
                      ("location_id", "=", spv1.lot_stock_id.id)], limit=1)
    q = q.with_context(inventory_mode=True)
    if q:
        q.inventory_quantity = qty
    else:
        q = Quant.with_context(inventory_mode=True).create({
            "product_id": product.id, "location_id": spv1.lot_stock_id.id,
            "inventory_quantity": qty})
    if hasattr(q, "action_apply_inventory"):  # Odoo 13 applies the counted quantity as it is set
        q.action_apply_inventory()


if spv1:
    for code, name, uom, mn, mx, start in INGREDIENTS:
        if start and code in ing:
            _set_stock(ing[code], start)
    for code, name, price, mn, mx, start in DRINKS:
        if start and code in drink:
            _set_stock(drink[code], start)
    log.append("starting stock set at the first kitchen (ingredients + drinks)")

# ----------------------------------------------------------------------
# 7) VAT the way a Lithuanian company buys from ePromo (see seed_vat.py).
# ----------------------------------------------------------------------
import os as _os
_vat_script = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)) if "__file__" in globals()
                            else "/mnt/scripts", "seed_vat.py")
if _os.path.exists(_vat_script):
    exec(open(_vat_script, encoding="utf-8").read())
    log.append("VAT: 21% purchase tax, 4-decimal prices, global rounding")

env.cr.commit()
print("=== ePromo sample data seeded ===")
for line in log:
    print("  " + line)
print("Next: Settings > ePromo UCP > Connect; then map products to ePromo items "
      "(Catalogue Search) so the nightly job can order them.")
