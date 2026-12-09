# ePromo UCP → Odoo — a reference integration

A working, Dockerised example of integrating the **ePromo Horeca catalogue** into
[Odoo](https://www.odoo.com) 13, 16, 18 and 19 over the **Universal Commerce Protocol
(UCP)**. A Vilnius pizzeria searches ePromo's catalogue, checks out on
a B2B **credit account**, picks a delivery slot, and a nightly job turns low stock
into ePromo orders automatically — all through native Odoo purchase orders.

> **Production modules.** `ucp_epromo_base` and `ucp_epromo_purchase` are the ePromo
> plugin that clients install in their own Odoo and order from ePromo with every day.
> The Docker stack and the seeded pizzeria below are only there to try it out.

> **This repo is meant to be read.** ePromo is "just another vendor," UCP is "just
> the wire." If you're a third‑party developer wiring ePromo (or any UCP merchant)
> into your own system, the [`ucp_epromo_base`](addons/18/ucp_epromo_base) module is a
> complete, dependency‑light UCP client + OAuth identity layer you can lift and
> adapt. [`ucp_epromo_purchase`](addons/18/ucp_epromo_purchase) shows how to build a
> real procurement app on top of it.

---

## Quick start

The stack needs a `client_id` that ePromo registered for it: write to **andrius.st@sanitex.eu** with the redirect URI
`http://localhost:8070/ucp/epromo/callback` and the profile URL `http://localhost:8070/.well-known/ucp`
(see [Identity](#2-identity--public--pkce-client-no-secret)), and ask for sandbox access if you want to test
against ePromo's sandbox. Put what you get in a `.env` file next to `docker-compose.yml`:

```bash
EPROMO_CLIENT_ID=reg_...
EPROMO_BASE_URL=            # empty = production, https://ucp.epromo.lt; or the sandbox address you were given
```

```bash
docker compose up          # → http://localhost:8070   (login: admin / admin)
```

First boot auto‑installs the plugin, seeds a sample pizzeria (company, two
warehouses, ingredients + reordering rules, kit pizzas, POS), and hosts the
client's UCP profile at `/.well-known/ucp`. Everything is idempotent — repeated
`docker compose up` won't reinstall or wipe data.

Then, in the UI: **Settings ▸ ePromo UCP ▸ Connect** to sign in to ePromo (OAuth
in the browser), open the account to **bind company channels to warehouses**, and
you're ready to search the catalogue and place orders.

---

## Odoo versions

The plugin runs on **Odoo 13, 16, 18 and 19** (Community or Enterprise), with every feature on each.

| Folder | Odoo | Test stack (port 8070, one at a time) |
|---|---|---|
| [`addons/18`](addons/18) | 18, the source | `docker compose up` |
| [`addons/13`](addons/13) | 13 | `docker compose -f docker-compose.13.yml up` |
| [`addons/16`](addons/16) | 16 | `docker compose -f docker-compose.16.yml up` |
| [`addons/19`](addons/19) | 19 | `docker compose -f docker-compose.19.yml up` |

`addons/18` is the source; `addons/13`, `addons/16` and `addons/19` are generated from it (code that differs by
version goes through [`compat.py`](addons/18/ucp_epromo_base/compat.py)). A change goes into `addons/18`.

The module tests fake only the calls to ePromo. Run them on a stack's database:

```bash
docker compose exec odoo odoo -c /etc/odoo/odoo.conf -d odoo \
  --test-tags /ucp_epromo_base,/ucp_epromo_purchase --stop-after-init --http-port 8099
```

Customers install without Docker: see the user guide for their Odoo version,
[13](docs/client-guide-13/README.md), [16](docs/client-guide-16/README.md), [18](docs/client-guide-18/README.md) or [19](docs/client-guide-19/README.md).

---

## Architecture

Two Odoo modules, split by concern:

| Module | Responsibility | Reusable? |
|---|---|---|
| **`ucp_epromo_base`** | The UCP wire: discovery, OAuth (public/PKCE) identity, token rotation, the typed UCP client, contexts, catalogue, and the `place_credit_order` / `quote_credit_order` primitives. | **Yes** — this is the integration layer. |
| **`ucp_epromo_purchase`** | A procurement app on top: `purchase.order` places the ePromo order on confirm, delivery‑slot picker, minimum‑order guard, nightly reorder cron, ePromo vendor + supplierinfo. | Example / Odoo‑specific. |

```
ucp_epromo_base/
├── services/                 ← pure Python, no Odoo — portable UCP client
│   ├── constants.py          UCP version, endpoints, headers, credit handler ids
│   ├── oauth.py              PKCE, discovery, token exchange/refresh, userinfo
│   ├── tokens.py             expiry math / refresh-needed heuristics
│   ├── client.py             UcpClient — catalog, cart, checkout, order, credit
│   └── errors.py             UcpError (carries UCP `messages[]`)
├── controllers/
│   ├── well_known.py         GET /.well-known/ucp   → this client's UCP profile
│   └── oauth_callback.py     GET /ucp/epromo/callback → finishes the OAuth flow
├── models/
│   ├── ucp_config.py         singleton: base_url, client_id, discovery, validation
│   ├── ucp_token_holder.py   mixin: stored token set + rotation (the tricky bit)
│   ├── ucp_account.py        the linked ePromo login (SSO identity)
│   ├── ucp_context.py        a B2B company channel; switch-context; the checkout primitive
│   ├── ucp_catalog.py        catalogue search wizard + product mapping
│   └── ucp_product_map.py    ePromo item ↔ Odoo product mapping
└── ...

ucp_epromo_purchase/
├── models/
│   ├── purchase_order.py         confirm → place order; quote; credit display
│   ├── ucp_po_delivery_option.py selectable delivery slots
│   ├── ucp_reorder_purchase.py   nightly low-stock → RFQ/order
│   └── ucp_config.py / ucp_product_map.py  ePromo vendor + supplierinfo pricing
└── ...
```

---

## How the UCP integration works

### 1. Discovery

Everything starts from the merchant base URL (`https://ucp.epromo.lt` in production):

- `GET /.well-known/oauth-authorization-server` → `authorization_endpoint`,
  `token_endpoint`, `device_authorization_endpoint`, `userinfo_endpoint`.
- `GET /.well-known/ucp` → the **shopping endpoint** (where `/catalog`, `/carts`,
  `/checkout-sessions`, `/orders` live) and capabilities.

See `oauth.discover_oauth_metadata()` / `discover_shopping_endpoint()` and
`ucp_config.ensure_discovered()`.

### 2. Identity — public / PKCE client, **no secret**

This client is a **public OAuth client using PKCE (S256)** — there is **no client
secret** anywhere. The `client_id` is registered for you by ePromo (there is no
dynamic client registration — e-mail **andrius.st@sanitex.eu** with your redirect URI
and your profile URL, the hosted `/.well-known/ucp` that is also sent as the
`UCP-Agent` identity on every request). Enter it in Settings once, then a human
signs in:

```
build_authorize_url(...)  →  browser consents at ePromo
        ↓ redirect with ?code
exchange_code(code, code_verifier, ...)  →  { access_token, refresh_token, ... }
```

The callback controller (`/ucp/epromo/callback`) stores the token set on the
account. Identity details come from `GET userinfo` when `lt.epromo.profile:read`
is consented.

> Because the profile URL and redirect URI are baked into the registered
> `client_id`, **each deployment/origin needs its own registered client** — the
> local stack needs one registered for `http://localhost:8070`.

### 3. ⚠️ Refresh‑token rotation — the thing that will bite you

**ePromo refresh tokens are single‑use and rotate on every refresh.** Get this
wrong and ePromo will flag a *replay* and **revoke the entire token chain**,
silently logging everyone out. Three rules, all implemented in
[`ucp_token_holder.py`](addons/18/ucp_epromo_base/models/ucp_token_holder.py):

1. **Persist the rotated token immediately.** Refresh, store, `commit()` — never
   let a later rollback revert it (Odoo would then hold the *old* token while
   ePromo has moved on → replay → revoked).
2. **Serialize refreshes.** Two requests refreshing the *same* token concurrently
   = the second is a replay. We take a `SELECT … FOR UPDATE` row lock and
   double‑check (a waiter re‑reads the token the winner just rotated) instead of
   refreshing again.
3. **Only refresh where you can persist** — controller routes or a cron's own
   transaction. Never from a read‑only/report path.
4. **A context switch is a rotation too.** `switch-context` spends the refresh
   token behind the bearer you call it with, so its token set *replaces* the
   account's, under the same lock (see §5).

When ePromo *does* reject the session (expired/revoked), the code sets a
`needs_reconnect` flag on the account and raises a plain‑language error, so the UI
shows a red **"Reconnect required"** banner instead of a raw OAuth dump.

### 4. The typed client

[`UcpClient`](addons/18/ucp_epromo_base/services/client.py) wraps every call with the
required headers:

```
UCP-Agent: profile="https://…/.well-known/ucp"
Request-Id: <uuid>                     # per request
Idempotency-Key: <key>                 # on writes
Authorization: Bearer <access_token>
```

and unwraps the UCP envelope (`{ "ucp": {...}, ... , "messages": [...] }`),
raising `UcpError` (which carries the merchant `messages[]`) on failure.

Methods: `catalog_search` · `catalog_lookup` · `get_product` · `create_cart` ·
`update_cart` · `cancel_cart` · `create_checkout` · `update_checkout` ·
`complete_checkout` · `get_order` · `list_contexts` · `switch_context` ·
`get_credit`.

### 5. Contexts (B2B company channels)

A UCP **context** is the "who am I buying for / where does it ship" scope. ePromo
exposes each of the buyer's companies + delivery addresses as a context.

A login has **one live token chain**, bound to one context at a time.
`POST /ucp/identity/switch-context` moves that chain to another context: a `200`
returns a new token set and revokes the refresh token it was called with, so you
cannot keep a separate token per context. Here the token set lives on the account
only; acting for a channel that isn't the current one switches the account's chain
to it first and stores the result in its place. A `303` means one‑time consent is
needed; its `redirect_to` is host‑relative, so prefix it with the ePromo base URL.

In this integration each B2B context is **bound 1:1 to an Odoo warehouse**, so the
delivery target *is* the warehouse. See `ucp_context.switch_to()`.

### 6. Catalogue (incl. images)

`catalog_search` / `catalog_lookup` / `get_product` return products with variants.
Money is in **minor units** (cents). Product images live in the standard UCP
**`media`** array — `product.media[]` / `variant.media[]`, each `{ "url", "type" }` —
served from a public CDN (`img.esanitex.net`); no auth needed to render them.
Useful per‑item fields: `variant.sku`, `variant.barcodes[]` (EAN),
`variant.unit_price`, `metadata.stock_text`, `metadata.storage_class`.

### 7. Cart → Checkout → Complete (credit order)

The reusable primitive is `ucp.epromo.context.place_credit_order(line_items, …)`.
The flow — and the non‑obvious rules learned the hard way:

```
create_cart(line_items)              ← dedicate a cart to exactly these lines…
update_cart(cart_id, line_items)     ← …PUT it back to exactly ours, so the order
create_checkout(cart_id=…)             never sweeps in the channel's standing cart
_enforce_min_order(checkout)         ← lt.epromo.order_constraints → hard-block below min
update_checkout(select delivery)     ← fulfillment.methods[].groups[].options[]
get_credit() → check remaining       ← block if credit_blocked / over limit
complete_checkout(payment)           ← credit instrument, distinct idempotency key
get_order(order_id)
```

Gotchas baked into the code:

- **Isolate the cart.** ePromo keeps one *standing cart per channel*; a bare
  `create_checkout(line_items)` adds to whatever else is in it. Always build a
  dedicated cart and `update_cart` it to exactly your lines (a `PUT` replaces the
  basket in full).
- **Checkouts go stale.** ePromo re‑validates stock; a checkout must be created
  and completed within one flow, never replayed from an earlier quote.
- **One idempotency key per operation.** Reusing the create key on `/complete`
  is a `409`. This integration derives the key from a hash of the line items
  (stable across retries → no double‑order; changes with the lines → fresh
  checkout) and suffixes the completion (`…-complete`).
- **Payment** echoes the advertised credit instrument by id
  (`handler_id: "epromo-credit-account"`, `type: "credit_account"`).
- **Quantities can come back changed.** The merchant raises a line to the
  product's minimum, moves it to the nearest sold-by multiple and caps it to
  stock, and reports the change on the cart write only (a checkout built from
  `cart_id` carries no message); this integration also rounds reorders itself,
  so the merchant rarely has to. `_line_adjustments` compares the returned quantities with
  the order lines; `place_credit_order` refuses to complete a changed order
  unless called with `accept_adjustments=True`. On a PO, *Get ePromo delivery &
  totals* adopts the merchant's quantities and lists the changes, and the nightly
  reorder auto-places only RFQs nobody's quantities changed. Product mappings keep
  `minimum_quantity` / `quantity_increment` (from the catalogue) and the reorder
  rounds to them. These are new fields: upgrade the modules (`-u ucp_epromo_base,ucp_epromo_purchase`).

`quote_credit_order()` runs the same create step and returns a **structured quote**
(delivery slots + fees, minimum‑order standing, free‑delivery threshold, warnings)
so a buyer can review *before* committing.

### 8. Credit account

`GET /ucp/account/credit` → `{ credit_limit, credit_balance, credit_remaining,
credit_blocked, debt_cover_percent }` (all in minor units). The PO form shows the
balance/limit live; `place_credit_order` blocks when blocked or over remaining.

---

## The example procurement app (`ucp_epromo_purchase`)

- **Confirm a PO → place the ePromo order.** `button_confirm()` builds
  `line_items` from mapped lines, calls `place_credit_order`, then stamps the PO
  with the ePromo order id / permalink, sets the delivery date, adds delivery‑fee
  and any debt‑cover surcharge lines. Native receipt + vendor bill flow normally.
- **Delivery slot picker + minimum‑order guard + live credit**, from the quote.
- **Nightly reorder cron** — per warehouse‑bound channel, products below their
  reordering **forecast** (`virtual_available`, so inbound orders count; scoped to
  the rule's own location) become an RFQ, auto‑confirmed if enabled. It commits
  the RFQ *before* placement so a token failure leaves a reviewable RFQ instead of
  discarding it (and never rolls back a rotated token).
- **Pricing via native supplierinfo** — mapped products get a `product.supplierinfo`
  priced from the live catalogue, so Odoo prices ePromo lines itself.

---

## Porting to your own platform

Only [`services/`](addons/18/ucp_epromo_base/services) is pure UCP (no Odoo). To
integrate elsewhere, reuse/adapt those five files and replicate four things:

1. **Discovery + registration** (`oauth.py`) — one‑time, per origin.
2. **A public/PKCE OAuth flow** with a hosted `/.well-known/ucp` profile.
3. **A durable, serialized token store** honouring single‑use refresh rotation
   (the single biggest source of bugs — see §3).
4. **The cart→checkout→complete flow** with per‑operation idempotency keys and
   dedicated carts (see §7).

Everything else (contexts↔warehouses, catalogue↔products, checkout↔purchase order)
is mapping your domain onto those primitives.

---

## Configuration & operations

- **Settings ▸ ePromo UCP** — base URL, `client_id`, discovery, connection
  validation, Connect/Reconnect, auto‑confirm toggle.
- **Environment** (`docker-compose.yml`): `EPROMO_PUBLIC_URL` (drives redirect +
  profile URL), `EPROMO_CLIENT_ID` (the registered client), `EPROMO_BASE_URL` (empty = production),
  `UCP_ADDON`, `EXTRA_MODULES`, `SEED_SAMPLE`; `ODOO_ADMIN_PASSWD`, `ODOO_DB_PASSWORD` replace the
  passwords in `odoo.conf`, and `UPGRADE_ON_START` upgrades the modules on every start.
- **Run the nightly job now:** enable developer mode → *Settings ▸ Technical ▸
  Scheduled Actions ▸ "ePromo: nightly low-stock reorder" ▸ Run Manually*.
- **Tests:** `docker compose exec odoo odoo -c /etc/odoo/odoo.conf -d odoo
  --test-tags /ucp_epromo_base --stop-after-init` (header/PKCE/envelope/credit
  payload unit tests in `ucp_epromo_base/tests/`).

## Running behind a reverse proxy

On a server Odoo sits behind an HTTPS reverse proxy (nginx, Cloudflare, …). Set `proxy_mode = True` in
Odoo's configuration (Odoo then trusts `X-Forwarded-Proto` / `X-Forwarded-Host` and builds `https://` links,
the OAuth redirect among them), turn the database manager off (`list_db = False`) and keep the master and
database passwords out of the repository.

The reverse proxy must:

- serve **https** and pass `Host`, `X-Forwarded-Host`, `X-Forwarded-Proto: https` and `X-Forwarded-For`;
- upgrade WebSocket connections on `/websocket`;
- leave `/.well-known/ucp` and `/ucp/epromo/webhook` reachable without a browser challenge: ePromo's
  server reads the profile and POSTs order webhooks there (if a CDN or WAF sits in front, exempt both paths
  from bot checks).

**Order webhooks.** On an https public URL the profile declares `<public URL>/ucp/epromo/webhook` as the
order capability's `webhook_url`, and ePromo then pushes every change to the orders this Odoo places. The
endpoint accepts only requests ePromo signed (RFC 9421, checked against the keys in ePromo's own profile),
records each event once (*ePromo ▸ Configuration ▸ Order webhooks* in developer mode), and shows the order's
ePromo status and payment on the purchase order, with a note in its chatter when they change. On localhost
nothing is declared and nothing changes.

The ePromo client must be registered for exactly `<public URL>/ucp/epromo/callback` (redirect URI) and
`<public URL>/.well-known/ucp` (profile URL), on the same ePromo host the plugin uses. An Odoo anyone can
open should be linked to a test company only: whoever can sign in to the Odoo can order on that account's
credit.

## Security notes

- Public/PKCE client — **no client secret** is stored or transmitted.
- Access/refresh tokens are stored on manager‑group‑restricted fields.
- Refresh tokens rotate and are single‑use; see §3 for the persistence/locking
  rules that keep the chain alive.

## License

LGPL‑3. UCP is the Universal Commerce Protocol. The client speaks UCP `2026-04-08`,
which ePromo still serves alongside the current `2026-08-25`.
