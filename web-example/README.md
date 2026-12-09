# UCP storefront example

A complete, working example of a **buyer platform** built on **UCP** (Universal
Commerce Protocol). It's a real storefront — browse the catalog, manage a cart,
check out, and track orders — where every product, price, and order comes from a
merchant over UCP. The UI is in Lithuanian; this README and all the code comments
are the dev-facing docs.

**One app serves two merchants**, so you can see what a buyer platform writes
once and what it has to learn per merchant:

| Path | Merchant | Discovery |
|---|---|---|
| [`/epromo`](http://localhost:3000/epromo) | ePromo (Horeca wholesale, sign-in required) | `https://ucp.epromo.lt/.well-known/ucp` |
| [`/officeday`](http://localhost:3000/officeday) | Officeday (office supplies, **guest shopping**) | `https://ucp.officeday.lt/.well-known/ucp` |
| `/` | a landing page to pick one | — |

Use it to learn, by example, how to:

- discover a UCP service and its OAuth metadata,
- sign users in with **OAuth 2.0 Authorization Code + PKCE** against a public client,
- call every UCP shopping capability (catalog, cart, checkout, order),
- shop **anonymously** and hand the buyer off to the merchant's own checkout
  (`continue_url`) when the merchant needs details UCP can't collect,
- handle **rotating refresh tokens** without silently logging users out,
- respect UCP's **per-capability field shapes** (money is not one shape),
- react to the merchant **revising a line** (`quantity_adjusted`) instead of
  guessing why the cart differs from the request,
- and consume each merchant's vendor extensions (`lt.epromo.*` / `lt.officeday.*`)
  from one code path — contexts, credit, wishlist, min-order, per-line stock,
  discount codes, delivery days, settlement status.

> Stack: **Next.js 15** (App Router, RSC + Server Actions) · **TypeScript** ·
> **Tailwind v4** · **jose** (encrypted cookie sessions). No database — the only
> state we keep is a sealed session cookie and a small list of order ids.

---

## Quick start

You need Node 20+ (or Docker) and an OAuth client id from each merchant you want to sign in to. The app
runs on **`http://localhost:3000`**; ask the merchant to register a public (PKCE) client for the redirect
URI `http://localhost:3000/callback` and the profile URL `http://localhost:3000/.well-known/ucp`. Write to
**andrius.st@sanitex.eu** for ePromo and Officeday clients, and for sandbox access (test accounts and the sandbox
discovery URLs) if you want to test before going to production.

### Option A — Node

```bash
cp .env.example .env.local        # then fill in UCP_CLIENT_ID / OFFICEDAY_UCP_CLIENT_ID
npm install
npm run dev
# open http://localhost:3000  → "Prisijungti" to sign in
```

### Option B — Docker

```bash
docker compose up --build
# open http://localhost:3000
```

`docker-compose.yml` reads the same variables from the shell or a `.env` file next to it.

> **The port is part of the registration.** The merchant checks the redirect URI and the profile URL
> character for character. Change the port or host and OAuth breaks until the client is registered again.

Officeday allows guest browsing and guest carts, so `/officeday` works before you sign in anywhere (it
needs a client id only to sign in).

---

## Two merchants, one app

The first path segment picks the merchant. `src/middleware.ts` resolves it and
forwards it as an `x-store` request header; server code asks for it with
`currentStore()` (`src/lib/ucp/store-context.ts`), client components with
`useStore()`. Everything merchant-specific lives in one table,
`src/lib/stores.ts` + `src/lib/ucp/env.ts`: discovery URL, client id, scopes,
vendor namespace, theme, and the feature flags below.

| | ePromo | Officeday |
|---|---|---|
| Browse / cart without signing in | ✗ — every call needs a token | ✓ guest carts and checkouts |
| Vendor namespace | `lt.epromo.*` | `lt.officeday.*` |
| Discount codes (`dev.ucp.shopping.discount`) | ✗ | ✓ `discounts.codes` → `discounts.applied` |
| Delivery-day choice | slots in `fulfillment` | ✓ day picker in `fulfillment` |
| Account credit | ✓ B2B credit line | ✗ |
| Storefront handoff | ✗ | ✓ guest completes on officeday.lt (`continue_url`) |
| Wishlist (heart + list page) | ✓ signed-in buyers | ✓ signed-in buyers (a guest is sent to sign in) |
| Promotional gifts | ✗ | ✓ zero-priced `promotional_gift` lines |

Two rules keep the merchant-specific parts contained:

- **Never hard-code a path.** Build links with `store.href("/cart")` so they land
  under the active merchant. Un-prefixed legacy paths (`/cart`, `/login`, …)
  308-redirect to `/epromo/...`.
- **Never read a vendor key inline.** `src/lib/ucp/vendor.ts` resolves
  `lt.<brand>.order_constraints`, `…line_availability`, `…payment`, and friends
  from the active store's namespace, so one component renders both merchants.

Session, cart and order cookies are per merchant (`av_session_officeday`,
`av_cart_epromo`, …), so you can be a signed-in ePromo buyer and an Officeday
guest in the same browser.

### Quantities the merchant will revise

Both merchants advertise `variants[].metadata.minimum_quantity` and
`quantity_increment`; the add-to-cart stepper starts at the minimum and steps by
the increment (`AddToCartButton`) instead of 1 — from the minimum when the
minimum is above the step and off it (3 by 2: 3, 5, 7). Officeday rounds a line that
breaks the rule and says so (`quantity_increment_revised` / `quantity_adjusted`);
ePromo only clamps to stock (`quantity_adjusted`) and otherwise expects the
buyer platform to send a valid quantity. Either way the merchant **revises the
line and says so** rather than failing the cart (UCP: *"the Business MUST NOT
silently reinterpret the requested quantity"*). The cart page renders those
messages as notes; the quantity you see is always the merchant's.

---

## Configuration

All config is environment-driven (`src/lib/ucp/env.ts`). The project builds and boots with nothing set;
signing in needs the merchant's client id.

| Variable            | Default                                             | Purpose |
|---------------------|-----------------------------------------------------|---------|
| `UCP_DISCOVERY_URL` | `https://ucp.epromo.lt/.well-known/ucp`             | Where we discover **ePromo's** shopping service + OAuth metadata. |
| `UCP_CLIENT_ID`     | —                                                   | **Public** PKCE client id ePromo registered for you — not a secret (see below). |
| `UCP_REDIRECT_URI`  | `http://localhost:3000/callback`                    | OAuth callback; must match the registration. Shared by both merchants. |
| `UCP_AGENT_PROFILE` | `http://localhost:3000/.well-known/ucp`             | The profile URL we advertise in the `UCP-Agent` header; served by this app. Shared by both merchants. |
| `APP_BASE_URL`      | `http://localhost:3000`                             | Public base URL of the storefront. |
| `SESSION_SECRET`    | `dev-only-insecure-...`                             | 32+ bytes; encrypts the session cookie (AES-256-GCM). **Change for any real deployment.** |

Officeday has the same per-merchant settings:

| Variable                     | Default                                          | Purpose |
|------------------------------|--------------------------------------------------|---------|
| `OFFICEDAY_UCP_DISCOVERY_URL`| `https://ucp.officeday.lt/.well-known/ucp`       | Officeday discovery. |
| `OFFICEDAY_UCP_CLIENT_ID`    | —                                                | Public PKCE client id Officeday registered for you. |
| `OFFICEDAY_UCP_REDIRECT_URI` | *(ePromo's)*                                     | Only if Officeday registers different URLs. |
| `OFFICEDAY_UCP_AGENT_PROFILE`| *(ePromo's)*                                     | Same. |

> **Registration must match, byte for byte.** Both merchants check the redirect
> URI and the `UCP-Agent` profile as exact strings, so both must have this app's
> `/callback` and `/.well-known/ucp` on file.

Generate a real secret with:

```bash
node -e "console.log(require('crypto').randomBytes(32).toString('base64url'))"
```

---

## How it works

### Discovery

`GET {UCP_DISCOVERY_URL}` returns the shopping service endpoint + schema and the
capability registry; `…/.well-known/oauth-authorization-server` returns the
OAuth endpoints (RFC 8414). We fetch and cache both in-memory
(`src/lib/ucp/discovery.ts`).

### Auth — PKCE against a public client

Sign-in is Authorization Code + PKCE (S256), `token_endpoint_auth_method: none`
(no client secret). On callback we validate `state` **and** `iss` (RFC 9207)
byte-for-byte before exchanging the code, then seal the tokens into an encrypted
httpOnly cookie. See `src/lib/ucp/auth.ts`, `src/app/[store]/api/auth/login/route.ts`,
`src/app/callback/route.ts`.

### The one rule that bites everyone: rotating refresh tokens

Both merchants **rotate the refresh token on every refresh** (and on every
context switch) — the old one is immediately invalid. If you refresh somewhere you can't persist the new cookie,
the user is silently logged out on their next request. So:

> **Only refresh inside route handlers or Server Actions** — the two places a
> Next.js response can write a cookie. **Never** refresh during RSC render or in
> middleware.

Concretely (`src/lib/ucp/server.ts`, `src/app/[store]/api/session/refresh/route.ts`):

- **RSC pages** read with the current access token. On `401`, the page redirects
  to `/api/session/refresh?return=<path>` instead of refreshing inline.
- **`/api/session/refresh`** does the `refresh_token` grant, re-seals the cookie
  with the newly rotated token, and redirects back. This is the *only* place a
  refresh happens.
- A short retry guard tolerates two refreshes racing (the loser retries rather
  than logging you out).

### Per-capability money shapes (do not normalize)

UCP deliberately uses different money shapes in different capabilities. This example
follows each schema exactly instead of forcing one type — `src/lib/ucp/money.ts`
is the single place that formats them:

| Where | Shape |
|---|---|
| Catalog / line-item `price` | `{ amount, currency }` — integer **minor units** |
| Cart / checkout / order `totals` | `[{ type, amount, display_text? }]` — **signed** integers; discounts negative |
| Search `price_filter` | **bare integers** in the context currency (no `currency` field) |
| Variant `unit_price` | `{ amount, currency, measure, reference }` — precomputed per-unit |

All amounts are minor units → divide by `10^exponent` (EUR = 2) and format with
`lt-LT`. Never hand-format money in a component.

### Required headers on every call

`src/lib/ucp/client.ts` injects them: `Authorization: Bearer …`,
`UCP-Agent: profile="…"` (RFC 8941 dictionary), `Request-Id: <uuid>` on every
request, and `Idempotency-Key: <uuid>` on mutating POST/PUT. It also parses the
UCP error envelope into a typed `UcpError`.

### Orders have no list endpoint

UCP exposes `GET /orders/{id}` but no list-orders call, so we remember the ids we
create in a separate capped cookie (`src/lib/ucp/orders.ts`) — kept out of the
session cookie to stay under the ~4 KB limit.

---

## Capability → code map

| Feature | UCP capability / endpoint | Code |
|---|---|---|
| Search, facets, pagination | `catalog.search` → `POST /catalog/search` | `app/search`, `lib/ucp/catalog.ts` |
| Product + variants + unit price | `catalog.product` → `POST /catalog/product` | `app/product/[id]` |
| Batch hydrate (cart/orders imagery) | `catalog.lookup` → `POST /catalog/lookup` | `lib/ucp/catalog.ts` |
| Cart CRUD + live totals | `cart` → `POST /carts`, `GET\|PUT /carts/{id}`, `…/cancel` | `app/cart`, `lib/ucp/cart.ts` |
| Checkout, payment, place order | `checkout` → `POST /checkout-sessions`, `PUT …`, `…/complete` | `app/checkout`, `lib/ucp/checkout.ts` |
| Delivery / pickup slots | `fulfillment` (surfaced in checkout/order) | `components/FulfillmentOptions.tsx` |
| Order status + tracking | `order` → `GET /orders/{id}` | `app/orders/[id]`, `lib/ucp/order-status.ts` |
| Sign in / out / refresh | OAuth PKCE at each merchant's identity endpoints | `lib/ucp/auth.ts`, `app/[store]/api/*` |
| B2B ⇆ B2C context switch | `lt.<brand>.identity.contexts` + `…/switch-context` (200 / 303 consent) | `components/ContextSwitcher.tsx`, `lib/ucp/contexts.ts` |
| Credit balance, min-order, per-line stock, settlement status | vendor extensions, read via one resolver | `lib/ucp/vendor.ts`, `lib/ucp/constraints.ts`, `lib/ucp/payment.ts` |
| Guest (anonymous) cart + checkout | no `Authorization`; cart adopted on sign-in | `lib/ucp/server.ts`, `lib/ucp/cart.ts` (`adoptGuestCart`) |
| Discount codes | `dev.ucp.shopping.discount` → `discounts.codes` | `components/DiscountCodeForm.tsx` |
| Storefront handoff | `continue_url` + `lt.officeday.storefront_checkout_required` | `components/HandoffCta.tsx`, `lib/ucp/messages.ts` |
| Merchant-revised quantities | `quantity_adjusted` / `out_of_stock` messages | `components/AddToCartButton.tsx`, `app/[store]/cart` |
| Wishlist (heart, list page) | `lt.<brand>.ucp.wishlist` → `GET /ucp/wishlist`, `POST …/items`, `DELETE …/items/{id}`; shown only when the profile advertises it | `app/[store]/wishlist`, `components/WishlistButton.tsx`, `lib/ucp/wishlist.ts` |

---

## Project layout

```
src/
  middleware.ts                # first path segment → x-store; legacy paths → /epromo/...
  app/
    page.tsx                   # landing: pick a merchant
    .well-known/ucp/route.ts   # the buyer-platform profile we advertise (both clients)
    callback/route.ts          # one OAuth callback for both merchants (store carried in `state`)
    [store]/                   # everything merchant-scoped:
      page.tsx, search/, product/[id]/, cart/, checkout/[id]/, orders/[id]/, account/, wishlist/
      login/, logout/, api/auth/login/, api/session/refresh/, api/contexts/
  lib/
    stores.ts                  # the merchant table (flags, theme, categories) — edge-safe
    ucp/                       # the UCP client — env, store-context, vendor, cart, checkout, ...
  components/                  # storefront UI (StoreProvider gives client components the store)
```

## Scripts

```bash
npm run dev      # dev server on :3000
npm run build    # production build (standalone output for Docker)
npm start        # serve the production build
npm run lint     # eslint
npm test         # vitest (money/units math)
```

---

## Is the client id a secret? No.

`UCP_CLIENT_ID` is a **public** OAuth client (PKCE, `auth_method: none` — there
is no client secret). Public client ids are designed to ship in browsers and
public repos; PKCE is what protects the flow. It's safe to commit your own.

The only sensitive value is `SESSION_SECRET`, and it lives in `.env.local`, which
is **gitignored**. The committed `.env.example` / `docker-compose.yml` carry only
a clearly-labeled `dev-only-insecure-...` placeholder — fine for local testing,
but generate a real one before deploying anywhere non-local.

This repo contains no API keys, no client secret, and no personal data.

---

## Notes & limits

- Points at **production** for both merchants by default; set the discovery URLs to the sandbox ones you
  were given to test without real orders.
- **ePromo is login-first**: browsing uses the signed-in user's bearer token, so
  you must sign in to see the catalog. **Officeday allows guests** — `/officeday`
  browses and builds a cart anonymously, and a guest finishes on officeday.lt.
- Signing in **adopts the guest cart**: its lines and discount code are re-sent
  with the new token, because a guest cart belongs to the anonymous session.
- The wire types in `src/lib/ucp/types.ts` and the profile this app serves at
  `/.well-known/ucp` are written against UCP `2026-04-08`, which both merchants
  still accept alongside the current `2026-08-25`.
