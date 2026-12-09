# OFFICEDAY UCP — ERP & Agent Integration Guide

This guide is for teams connecting a purchasing system, an ERP or an AI agent to **Officeday** through the
**Universal Commerce Protocol (UCP)**. It covers the environments, how to sign
in, the REST API, and the same API over **MCP** for chat agents. It is self-contained: everything you
need is here or in the live discovery profile.

UCP spec and docs: https://ucp.dev · Standard repository: https://github.com/Universal-Commerce-Protocol/ucp

## 1. Environments and URLs

| | **Production** |
|---|---|
| UCP API (base URL) | `https://ucp.officeday.lt` |
| Discovery profile | `https://ucp.officeday.lt/.well-known/ucp` |
| MCP endpoint (chat agents) | `https://ucp.officeday.lt/mcp` |
| OAuth server metadata | `https://ucp.officeday.lt/.well-known/oauth-authorization-server` |
| Device sign-in page | `https://ucp.officeday.lt/device` |
| Officeday product-metadata spec | `https://ucp.officeday.lt/ucp/specs/product-metadata-v1.json` |
| Vendor namespace (codes, totals, extension keys, scopes) | `lt.officeday.*` |
| Entity namespace (capability and payment-handler names in discovery) | `lt.officeday.ucp.*` |
| Storefront (handoff, order links) | `https://officeday.lt` |
| Payments | SEB |

The servers speak UCP **`2026-08-25`** and still serve `2026-04-08` (`ucp.supported_versions` in the
profile).

**Testing in the sandbox**

- Before production, test in the **sandbox**: a full copy of the shop with test data. Prices, assortment,
  delivery and payments behave as in production, but nothing is delivered and no real money moves.
- Sandbox access is given on request: write to **andrius.st@sanitex.eu**. You get a sandbox account, the sandbox
  addresses (the same paths as in the table above, on the sandbox host) and an OAuth client for it.
  Production accounts, passwords and clients are separate.
- **Sandbox stock is real stock for the day.** An order you place there takes goods out of the sandbox
  inventory, which is only reset overnight. Place orders when you are testing ordering; for everything
  else, stop at the checkout quote.
- Build against the names in discovery, not hard-coded ones: capability and payment-handler names are
  `lt.officeday.ucp.*` in production and carry the sandbox host's name in the sandbox. Everything inside responses
  (message codes, totals types, extension keys, scopes) is `lt.officeday.*` in both.

**Contact:** **andrius.st@sanitex.eu** — OAuth clients, sandbox access, questions.

## 2. What UCP is

**UCP** is an open standard that lets a shop publish a machine-readable profile of what it can do — its
**capabilities** (`catalog`, `cart`, `checkout`, `order`, `identity`…), endpoints, payment handlers and
OAuth scopes — at `/.well-known/ucp`. It is plain REST (and MCP) on top of existing standards (OAuth 2.0,
JSON Schema).

**The main use:** your ERP or purchasing system buys from Officeday as your company — browses the live
catalogue at your contract prices, places orders on your credit account and tracks them — over a stable,
self-describing API. The same API also serves **AI chat agents** (Claude, ChatGPT, Codex) that search,
build a basket and place the order with the buyer confirming each step.

You don't have to implement all of UCP: call the endpoints you need. A connector that only creates orders
is a valid integration.

**Two ways in.** Most businesses connect an **ERP or purchasing system over REST**: get a client, link
the company account (browser login or the headless Device Authorization Grant), then call the standard
endpoints (§4–§12). Businesses that would rather not write code use a **chat agent** which connects to
the same API over **MCP** (§13–§14). Both paths use the same accounts, prices, credit lines and order flow.

**Also on UCP: ePROMO.** Our sister shop ePROMO (https://epromo.lt) runs the same UCP API, so an
integration built for Officeday works there with a different host and account. Ask us for the ePROMO guide
if you buy from both.

## 3. Capabilities

Read the live profile for the authoritative list. The main ones:

| Capability | What it does |
|---|---|
| `dev.ucp.shopping.catalog.search` / `catalog.lookup` | Search and fetch products (gross prices for guests and private buyers, net contract prices for companies) |
| `dev.ucp.shopping.cart` | Build and update a basket; carries the storefront `continue_url` |
| `dev.ucp.shopping.checkout` | Quote and place the order: totals, delivery days, payment methods |
| `dev.ucp.shopping.fulfillment` | Delivery-day selection |
| `dev.ucp.shopping.discount` | Discount codes on cart and checkout |
| `dev.ucp.shopping.order` | Track a placed order |
| `dev.ucp.common.identity_linking` | Link an Officeday account over OAuth |
| `lt.officeday.ucp.identity.contexts` / `identity.context_switch` | List and switch the buyer's company channels and addresses (§6) |
| `lt.officeday.ucp.catalog.product_metadata` | Officeday product fields (`minimum_quantity`, `quantity_increment`, `bonus_offers`, …) (§7) |
| `lt.officeday.ucp.checkout.storefront_handoff` | How a guest basket is finished in the storefront (§9) |
| `lt.officeday.ucp.account.credit` | A company's credit line (§10) |
| `lt.officeday.ucp.wishlist` | The buyer's wishlist (storefront heart list) of the active context (§11) |
| *transport* `mcp` | The same capabilities as MCP tools at `/mcp`, for chat agents (§13) |

**Payment handlers:** `lt.officeday.ucp.seb_banklink` (bank link; instruments carry
`handler_id: "officeday-seb-banklink"`) and `lt.officeday.ucp.credit_account` (company credit account;
`handler_id: "officeday-credit-account"`).

The `lt.officeday.ucp.*` entries are Officeday vendor extensions — ordinary UCP capabilities with their own
published spec and JSON schema, discoverable exactly like the standard ones. Their name is the reversed
host that serves those schemas, as UCP authority binding requires, which is why the sandbox lists them under its own host's name. Read the names from discovery so the
same integration works against both.

## 4. Authentication — link your company account

An ERP buys as a **linked account**: OAuth 2.0 authorization code + PKCE if it can open a browser, or the
**Device Authorization Grant** (RFC 8628) if it is headless. Linking is what gives you your **company
channel pricing and credit line** (and, for a private buyer, their saved addresses). Guests are admitted
too — see the end of this section.

**Your OAuth client.** Officeday registers it for you: send **andrius.st@sanitex.eu** your redirect
(callback) URI, your profile URL (your `UCP-Agent` identity, e.g. `https://erp.example.com/.well-known/ucp`
— you do not need to host anything there, see §5) and whether you use the browser flow or the device
grant. You get back a `client_id` — a public PKCE client, no secret. A **chat agent** usually needs no
registration at all (§14).

**Endpoints** (on the UCP host; all are also listed in the OAuth server metadata):

| Purpose | Endpoint |
|---|---|
| Authorize (browser) | `GET /ucp/identity/authorize` |
| Token (code exchange, device polling, refresh) | `POST /ucp/identity/token` |
| Start the device grant | `POST /ucp/identity/device_authorization` |
| Device sign-in page the operator opens | `/device` |
| Who is signed in | `GET /ucp/identity/userinfo` |
| Buying contexts / switch | `GET /ucp/identity/contexts`, `POST /ucp/identity/switch-context` (§6) |
| Revoke a token | `POST /ucp/identity/revoke` (form field `token`) |

The user always signs in with their **Officeday login** on our pages; a company user picks the company to
act for and approves. Repeated sign-in attempts for one login are throttled (`429` with a wait time), and
the token endpoints are limited to 30 requests per minute per IP.

### Scopes

Request only the scopes your integration needs (space-separated in the `scope` parameter). The full set:

| Scope | Grants |
|-------|--------|
| `dev.ucp.shopping.catalog.search:read` | Search the catalogue |
| `dev.ucp.shopping.catalog.lookup:read` | Fetch products by id |
| `dev.ucp.shopping.cart:manage` | Create and update carts; read and change the wishlist (§11) |
| `dev.ucp.shopping.checkout:manage` | Run checkout sessions |
| `dev.ucp.shopping.order:read` | Read placed orders |
| `dev.ucp.shopping.order:manage` | Place and manage orders |
| `lt.officeday.profile:read` | Read the buyer's profile (name, email) and buying contexts |
| `lt.officeday.address:read` | Read the buyer's delivery addresses |
| `lt.officeday.account.credit:read` | Read a company's available credit |

The samples below request all of them; trim the list to what you use.

### Browser-based ERP — authorization code + PKCE

If your ERP can open a browser and receive a redirect on your `redirect_uri`, use the standard
authorization-code flow with PKCE — [OAuth 2.0 (RFC 6749 §4.1)](https://datatracker.ietf.org/doc/html/rfc6749#section-4.1)
plus [PKCE (RFC 7636)](https://datatracker.ietf.org/doc/html/rfc7636).

```js
import crypto from "node:crypto";

const HOST = "https://ucp.officeday.lt";                            // production; the sandbox host is given on request
const b64url = (b) => b.toString("base64url");
const verifier  = b64url(crypto.randomBytes(32));                    // keep it in the session
const challenge = b64url(crypto.createHash("sha256").update(verifier).digest());

const SCOPES = [
  "dev.ucp.shopping.catalog.search:read", "dev.ucp.shopping.catalog.lookup:read",
  "dev.ucp.shopping.cart:manage", "dev.ucp.shopping.checkout:manage",
  "dev.ucp.shopping.order:read", "dev.ucp.shopping.order:manage",
  "lt.officeday.profile:read", "lt.officeday.address:read", "lt.officeday.account.credit:read",
].join(" ");

// 1. Send the user's browser here.
const url = `${HOST}/ucp/identity/authorize?` + new URLSearchParams({
  client_id: process.env.UCP_CLIENT_ID, response_type: "code", redirect_uri: process.env.UCP_REDIRECT_URI,
  scope: SCOPES, code_challenge: challenge, code_challenge_method: "S256",
  state: crypto.randomUUID(),                                        // verify on callback (CSRF)
});

// 2. On your redirect_uri (?code=…&state=…; check state), exchange the code with the same verifier.
const tokens = await fetch(`${HOST}/ucp/identity/token`, {
  method: "POST",
  headers: { "content-type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({
    grant_type: "authorization_code", code, code_verifier: verifier,
    redirect_uri: process.env.UCP_REDIRECT_URI, client_id: process.env.UCP_CLIENT_ID,
  }),
}).then((r) => r.json());        // { access_token, refresh_token, token_type, expires_in, scope }
```

The user signs in and consents on Officeday's pages, then is redirected back to
`redirect_uri?code=…&state=…`. The authorization code is valid for 10 minutes. Send
`Authorization: Bearer <access_token>` on every UCP call; when it expires, use the `refresh_token` (below).

### Headless ERP — Device Authorization Grant

If your ERP has no browser and cannot receive a redirect, use the
[Device Authorization Grant (RFC 8628)](https://datatracker.ietf.org/doc/html/rfc8628): a person
authorises once on a phone or laptop, and your system runs unattended after that.

```js
// 1. Ask for a device code and a short user code.
const d = await fetch(`${HOST}/ucp/identity/device_authorization`, {
  method: "POST",
  headers: { "content-type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({ client_id: process.env.UCP_CLIENT_ID, scope: SCOPES }),
}).then((r) => r.json());
```

The response:

```json
{
  "device_code": "IRY6QrWC6tnCD5Lzj3s1BoLD8fFxQ1TT9rZ0EgP6yTQ",
  "user_code": "N9BZ-93W6",
  "verification_uri": "https://ucp.officeday.lt/device",
  "verification_uri_complete": "https://ucp.officeday.lt/device?user_code=N9BZ-93W6",
  "expires_in": 900,
  "interval": 5
}
```

- **`device_code`** — secret; your ERP keeps it and polls with it (never shown to the operator).
- **`user_code`** — the short human code, e.g. `N9BZ-93W6` (case-insensitive, the dash is optional).
- **`verification_uri`** — the page the operator opens and types the `user_code` into;
  **`verification_uri_complete`** is the same page with the code pre-filled, ideal for a link or a QR code.
- **`expires_in`** — the codes are valid for 15 minutes; **`interval`** — minimum seconds between polls.

2. Show the operator the link (and/or the code). They open it on any device, sign in with their Officeday
   account, pick the company and approve. When done they see a "You're all set" screen. Your ERP learns
   this only through polling — there is no redirect back to you.
3. Poll the token endpoint with the `device_code` until they approve:

```js
async function poll(d) {
  let interval = d.interval;                              // seconds
  for (;;) {
    await new Promise((r) => setTimeout(r, interval * 1000));
    const res = await fetch(`${HOST}/ucp/identity/token`, {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        grant_type:  "urn:ietf:params:oauth:grant-type:device_code",
        device_code: d.device_code, client_id: process.env.UCP_CLIENT_ID,
      }),
    });
    const body = await res.json();
    if (res.ok) return body;                              // { access_token, refresh_token, ... }
    if (body.error === "authorization_pending") continue;
    if (body.error === "slow_down")   { interval += 5; continue; }
    throw new Error(body.error);                          // access_denied | expired_token | invalid_grant
  }
}
```

`expired_token` also covers a code that was already redeemed. Once approved you get the same
`access_token` / `refresh_token` pair as the browser flow, and use and refresh it identically.

### Refreshing the token

Access tokens last **1 hour** (`expires_in: 3600`). Once linked, an integration stays connected as long as
it is used: the link ends only after 90 days without any call, or if the Officeday account itself is
removed. Exchange the refresh token for a new pair — no person involved:

```js
const next = await fetch(`${HOST}/ucp/identity/token`, {
  method: "POST",
  headers: { "content-type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({ grant_type: "refresh_token", refresh_token: stored.refresh_token,
                              client_id: process.env.UCP_CLIENT_ID }),
}).then((r) => r.json());
// Refresh tokens ROTATE: store next.refresh_token and discard the old one.
```

- **Rotation** — every refresh (and every context switch, §6) returns a **new** `refresh_token` and retires
  the old one. Always store the latest, and persist it before you use it. Presenting a retired one is
  treated as theft and revokes the whole sign-in (`invalid_grant`); the user then has to sign in again.
  Two refreshes racing on the same token count as a replay too — serialise them.
- **Expiry / revocation** — if a refresh ever answers `invalid_grant`, the link has ended (unused for 90
  days, revoked, or the account removed): link the account again.
- Token-endpoint errors use the RFC 6749 shape `{ "error": "...", "error_description": "..." }`.

### Guests

Shopping does not *require* a token: catalogue, cart, checkout and order calls are open, and an
unauthenticated caller is a **guest**. A guest sees list prices and finishes the order in the storefront
(§9). A guest's carts and checkouts belong to the caller that created them — the host of the `UCP-Agent`
profile on REST, the MCP session on MCP — and are reachable only by their ids. Always send a `UCP-Agent`
profile as a guest: callers without one share a single anonymous principal. The ids are unguessable, so
never log or share them.

### Shortcut: let a coding agent build it

UCP was designed for AI agents, and coding agents understand it well: the profile is self-describing (it
links every spec and JSON schema), it is standards-based, and it is plain REST. Before hand-coding the rest
of this guide, consider handing a coding agent a short prompt (attach **this guide** as context) and
letting it read the specs and wire it up:

```text
Help me integrate Officeday UCP into my ERP so I can order directly and automate ordering.

Start from https://ucp.officeday.lt/.well-known/ucp, then read the linked specs AND JSON
schemas for every capability and type you use (catalog, cart, checkout, fulfillment, discount,
order, identity-linking, and Officeday's lt.officeday.* extensions). Follow the schemas exactly —
field shapes vary per capability by design.

Follow the UCP standard when making REST requests:
https://ucp.dev/2026-08-25/services/shopping/rest.openapi.json

Guests may search and build carts without a token; a company account must be linked over
OAuth (authorization code + PKCE, or the device grant) with the client id I give you.
```

The rest of this guide is the same ground the agent would cover.

## 5. Making requests over REST

Base URL: `https://ucp.officeday.lt` in production (§1). The endpoints are the standard **UCP Shopping**
REST API, documented per capability in the UCP spec:

- **Catalog** — [`POST /catalog/search`, `/catalog/lookup`, `/catalog/product`](https://ucp.dev/2026-08-25/specification/catalog/rest/)
- **Cart** — [`POST /carts`, `GET|PUT /carts/{id}`, `POST /carts/{id}/cancel`](https://ucp.dev/2026-08-25/specification/cart-rest/)
- **Checkout** — [`POST /checkout-sessions`, `GET|PUT /checkout-sessions/{id}`, `.../complete`, `.../cancel`](https://ucp.dev/2026-08-25/specification/checkout-rest/)
- **Order** — [`GET /orders/{id}`](https://ucp.dev/2026-08-25/specification/order-rest/)

**Headers**

- `Authorization: Bearer <access token>` — when acting as a linked account.
- `UCP-Agent: profile="<your profile URL>"` — required on every linked shopping call (`/catalog`, `/carts`,
  `/checkout-sessions`, `/orders`). The value must be **exactly** the profile URL your client was registered
  with (byte for byte; a mismatch is `403`). Optional for guests, but recommended (§4); if sent, it must be
  an absolute `https` URL. Not needed on `/ucp/identity/*` and `/ucp/account/*`.
- `Request-Id: <uuid>` — required on shopping calls, guests included; a fresh UUID per request (a non-UUID
  is `400`).
- `Idempotency-Key: <uuid>` — on writes (create / update / complete / cancel of carts and checkouts).
  Optional, but use it.
- `Content-Type: application/json` — on requests with a body.

**Idempotency.** Use **one fresh key per logical operation** and resend the **same** key when you retry it
after a timeout. For a linked account the first result is stored for 24 hours: the same key with the same
body replays it (no second order); the same key while the first attempt is still running is
`409 idempotency_in_progress`; the same key with a different body, or on a different route, is
`409 idempotency_conflict`. Keys are kept per buyer. A request that fails with a business error is not
stored, so the same key can be retried once you have fixed it. Guest REST calls are not de-duplicated —
a guest cannot place an order through the API, so a retried guest write can at most create a second basket.

**Messages and errors.** A response can be `200` and still carry a business outcome: always read
`messages[]`.

- `type` is `error`, `warning` or `info`; `code` says what happened; `content` explains it in English;
  `path` points at the field concerned (RFC 9535 JSONPath, e.g. `$.line_items[?(@.id=='li_V19T70Z')].quantity`).
- Errors carry a `severity`: `recoverable` (fix the request and retry), `requires_buyer_input`,
  `requires_buyer_review`, `unrecoverable`. Warnings usually carry none; when one does, act on it.
- A `200` does not mean every line was accepted as asked — compare the returned quantities with what you
  sent (§7, §8).
- HTTP errors use the same envelope `{ ucp: { status: "error" }, messages: [...] }`: `401 invalid_token`
  (sign in or refresh), `403 insufficient_scope`, `403 invalid_request` (`UCP-Agent` mismatch), `409`
  (idempotency, or a checkout that changed or is already being completed — §9), `422` (a business rule
  refused the request), `504` (an order that could not be confirmed — §9).
- `429 rate_limited` is a flat `{ "code": "rate_limited", "content": "..." }` body, not the envelope. Back
  off and retry. Limits: 600 requests per minute per signed-in buyer (with a higher ceiling per client),
  600 per minute per IP address for guests, and 300 per minute per IP address overall for unauthenticated
  routes.

```js
const ucpHeaders = () => ({
  "authorization": `Bearer ${access_token}`,                       // omit as a guest
  "ucp-agent":     `profile="https://erp.example.com/.well-known/ucp"`,
  "request-id":    crypto.randomUUID(),
  "content-type":  "application/json",
});

const res = await fetch("https://ucp.officeday.lt/catalog/search", {
  method: "POST", headers: ucpHeaders(),
  body: JSON.stringify({ query: "popierius", pagination: { limit: 10 } }),
});
```

That is all a token-based integration needs — no request signing, and you don't have to serve your own
UCP profile.

### Going further: a full UCP client (optional)

Everything above works without your ERP serving a UCP profile. If you want, you can turn your ERP into a
**real UCP client**: publish your own `/.well-known/ucp` profile so the relationship becomes two-way. The
immediate payoff is **order webhooks** — Officeday pushes every change to your orders to your system
instead of you polling `GET /orders/{id}` (§12, "Order webhooks"). It is entirely optional.

## 6. Buying contexts — who and where you buy for

Prices, assortment, delivery days and payment methods depend on **which context** you buy in. Your access
token is bound to one context, and every catalogue, cart, checkout and order call runs under it.

- A **company user** sees one context per company channel they can buy for (`ctx_chan_*`) — every company
  the user has access to, one per contract. As on officeday.lt, a user with access to any company buys only
  as a company: their private addresses are not offered.
- A **private buyer** sees their saved delivery addresses (`ctx_addr_*`).

```js
const { contexts } = await fetch("https://ucp.officeday.lt/ucp/identity/contexts", {
  headers: { authorization: `Bearer ${access_token}` },          // needs lt.officeday.profile:read
}).then((r) => r.json());
```

```json
{ "contexts": [
  { "id": "ctx_chan_11111111-…", "type": "b2b", "label": "UAB Įmonė A (SUT-2024-01)",
    "address": "Gatvės g. 10, Vilnius", "is_current": true,  "is_consented": true },
  { "id": "ctx_chan_22222222-…", "type": "b2b", "label": "UAB Įmonė B",
    "address": "Gatvės g. 25, Kaunas",  "is_current": false, "is_consented": true }
] }
```

`label` is the company and, when the channel has one, its contract; `is_current` marks the context your
token is on; `is_consented` marks those you can switch to without asking the buyer again.

**Switch** with `POST /ucp/identity/switch-context` and `{ "context_id": "…" }` (bearer token, JSON body):

```js
const res = await fetch("https://ucp.officeday.lt/ucp/identity/switch-context", {
  method: "POST",
  headers: { authorization: `Bearer ${access_token}`, "content-type": "application/json" },
  body: JSON.stringify({ context_id: "ctx_chan_22222222-…" }),
});

if (res.status === 200) {
  const tokens = await res.json();          // { access_token, refresh_token, … } bound to the new context
  access_token  = tokens.access_token;      // use for this context's calls
  refresh_token = tokens.refresh_token;     // REPLACE your stored refresh token — the old one is retired
} else if (res.status === 303) {
  const { redirect_to } = await res.json(); // host-relative, e.g. "/Identity/ConsentContext?token=…"
  // Open HOST + redirect_to in a browser; once the buyer signs in and approves, call switch-context again.
}
```

- **`200`** — a new token pair bound to that context. Use the new access token and **replace** your stored
  refresh token; the previous pair can no longer refresh or switch.
- **`303`** with `redirect_to` — the buyer has not pre-approved this context. The link is **host-relative**
  (prefix it with the base URL), valid for 5 minutes and usable once; the buyer signs in with their
  Officeday login and approves. Do not refresh the token while the link is pending. Then call
  `switch-context` again; it now answers `200`.
- **`403 lt.officeday.context_unavailable`** — not one of this buyer's contexts.

**Tokens after a switch.** A switch *rotates* your tokens: you hold **one live refresh token at a time**,
not one per context — switching moves it to the current context. Caching a refresh token per context is
the usual bug: presenting the pre-switch refresh token later is a replay and revokes the entire sign-in
(`invalid_grant`, §4).

At sign-in the buyer can allow all their contexts at once ("Allow buying with my other addresses too",
ticked by default). For an ERP that switches between companies or locations, ask them to leave it ticked —
every context is then `is_consented: true` and every switch is a silent `200`, which a headless
integration needs. Fetch `/contexts` once, cache the ids, and switch before you build each basket.

## 7. Catalogue

`POST /catalog/search` (query, filters, pagination), `POST /catalog/lookup` (many ids) and
`POST /catalog/product` (one id; response key `product`, singular) — standard UCP shapes, run under your
current context (§6); a guest sees list prices. Each needs the matching `catalog.*:read` scope when linked,
and the headers from §5.

```js
const { products } = await fetch("https://ucp.officeday.lt/catalog/search", {
  method: "POST", headers: ucpHeaders(),
  body: JSON.stringify({ query: "popierius", pagination: { limit: 20 } }),   // + filters.categories
}).then((r) => r.json());
```

Search accepts `query`, `pagination: { limit, cursor }` (default 20, at most 100) and
`filters: { categories: [...] }`. A price filter is accepted but not applied (warning
`lt.officeday.filter_ignored`). Result shape (placeholder values, trimmed to one product):

```json
{
  "ucp": { "version": "2026-08-25" },
  "products": [
    {
      "id": "D403944",
      "title": "Copy paper A4, 80 g/m², 500 sheets",
      "price_range": { "min": { "amount": 549, "currency": "EUR" },
                       "max": { "amount": 549, "currency": "EUR" } },
      "list_price_range": { "min": { "amount": 649, "currency": "EUR" },
                            "max": { "amount": 649, "currency": "EUR" } },
      "media": [ { "url": "https://img.example/d403944.jpg", "type": "image" } ],
      "metadata": {
        "storage_class": "regular", "sales_type": "regular",
        "attributes": [ { "title": "Brand", "value": "Example Brand" } ]
      },
      "variants": [
        {
          "id": "D403944-v1", "sku": "D403944",
          "price": { "amount": 549, "currency": "EUR" },
          "list_price": { "amount": 649, "currency": "EUR" },
          "barcodes": [ { "type": "EAN", "value": "4770000000002" } ],
          "metadata": { "measure_unit": "vnt.", "stock_text": "50+", "packaging_amount": 5.0,
                        "minimum_quantity": 5, "quantity_increment": 5, "vat_rate": 21 },
          "quantity_unit": { "unit": "C62", "display_text": "vnt.", "increment": 5 },
          "availability": { "available": true, "available_quantity": 50 }
        }
      ]
    }
  ]
}
```

Reading a product:

- **Money** is in minor units (`549` = €5.49); **gross** (incl. VAT) for guests and private buyers, **net
  contract prices** for a company channel. `price_range` is the min/max across variants.
- **Promotions** — a product on promotion also carries its price before the promotion: `list_price` on the
  variant and `list_price_range` on the product (`649` = €6.49 here, the price to show struck through).
  Same gross or net basis as `price`; omitted when the product is not on promotion.
- **`metadata.vat_rate`** on the variant — the VAT rate in percent (`21`, `9`, …). Company prices are net,
  so this is what you need to work out the gross or pick the matching purchase tax in your ERP. Omitted
  when the product has no rate. Cart, checkout and order lines carry it too, as `lt.officeday.vat_rate`.
- **`unit_price`**, when present, is the comparison price per `reference` unit (UN/CEFACT codes:
  `KGM`/`GRM`, `LTR`/`MLT`, `C62` for pieces).
- **Availability** — `available` says whether it can be ordered in your context; `available_quantity` is
  the stock up to the storefront's ceiling: **50 means "50 or more"** (10 for goods sold by weight). It is
  omitted when stock is not tracked or is zero.
- **Orderable quantities** — `metadata.minimum_quantity` is the smallest quantity sold and
  `metadata.quantity_increment` the step it is sold in (24 for a can sold by the box: 24, 48, 72…). A
  product sold by the piece also carries the step as the standard `quantity_unit.increment`. Every product
  keeps its real step: 3 of a 2.5 kg bag is one bag (2.5 kg), 10 kg of bananas sold in 0.504 kg steps becomes
  10.08 kg. UCP quantities are whole numbers, so such a line shows its amount rounded (2.5 as 3) and carries the
  real amount as `lt.officeday.amount`; it is charged on that amount. Officeday corrects a line that breaks these
  rules and tells you (§8).
- **Companies only** — chilled and frozen goods (their delivery has to be scheduled from the warehouse)
  and licensed goods such as alcohol (the buyer must hold the licence) are sold to companies only. For a
  guest or private buyer they are listed with `metadata.sold_to_companies_only: true` and
  `available: false`; a company channel orders them normally.
- Other `metadata` on the product: `storage_class` (`regular` / `termo` / `frozen`), `sales_type`,
  `bonus_offers` (gifts the product earns), `additional_fee` (a surcharge included in the price, e.g. the
  blank-media levy), `made_on_demand`, `attributes`. On the variant: `stock_text`, `packaging_amount`,
  `measure_unit`, `age_restriction`, `variable_weight` (goods sold by weight). Names and types are
  published at `/ucp/specs/product-metadata-v1.json`.
- **`barcodes[]`** — `EAN` (8 or 13 digits), `UPC` (12) or `GTIN` (14).

**Lookup** re-fetches products you already know — same shape as search, plus an `inputs` array per
variant showing which id it matched:

```js
const { products } = await fetch("https://ucp.officeday.lt/catalog/lookup", {
  method: "POST", headers: ucpHeaders(),
  body: JSON.stringify({ ids: ["D403944", "V19T70Z"] }),
}).then((r) => r.json());
```

Send at most **1000 ids** per lookup; a larger request is refused with `request_too_large` naming the limit
— split the list.

Use a product `id` from any of these to build a cart (§8) or a checkout (§9).

## 8. Cart — optional

An ERP that knows what it wants can go straight to checkout (§9). The cart is for a basket that is still
being composed — by a person, or by a chat agent that will hand it to the buyer.

```js
const cart = await fetch("https://ucp.officeday.lt/carts", {
  method: "POST",
  headers: { ...ucpHeaders(), "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({ line_items: [ { item: { id: "V19T70Z" }, quantity: 15 } ] }),
}).then((r) => r.json());
```

```json
{
  "ucp": { "version": "2026-08-25" },
  "id": "8fa8ccf2-…", "currency": "EUR",
  "line_items": [ { "id": "li_V19T70Z", "item": { "id": "V19T70Z", "title": "Sparkling soft drink, 1.5 l", "price": 249 },
                    "quantity": 18, "totals": [ { "type": "subtotal", "amount": 4482, "currency": "EUR" } ],
                    "lt.officeday.vat_rate": 21 } ],
  "totals": [
    { "type": "subtotal",              "amount": 4482, "currency": "EUR" },
    { "type": "fulfillment",           "amount": 545,  "currency": "EUR" },
    { "type": "lt.officeday.tare_fee", "amount": 180,  "currency": "EUR", "display_text": "Deposit (tare)" },
    { "type": "total",                 "amount": 5207, "currency": "EUR" }
  ],
  "messages": [ { "type": "warning", "code": "quantity_increment_revised", "content_type": "plain",
                  "content": "Quantity adjusted: … is sold (in a minimum quantity of 9, in multiples of 9); requested 15, set to 18.",
                  "path": "$.line_items[?(@.id=='li_V19T70Z')].quantity" } ],
  "continue_url": "https://officeday.lt/lt/checkout/summary?checkoutId=…",
  "lt.officeday.order_constraints": { "satisfied": true, "minimum_order_amount": { "amount": 3500, "currency": "EUR" }, "…": "…" }
}
```

- **Quantities follow the storefront's rule.** Each line is raised to `minimum_quantity`, moved to the
  nearest multiple of `quantity_increment` (ties go up) and capped to the stock at a multiple. The change
  comes back on the write that made it, as the corrected `quantity` plus a warning on the line:
  `quantity_increment_revised` for a move to the multiple, `quantity_adjusted` for the minimum or the stock
  (these warnings carry no `severity`). Example: 12 cans sold by the box of 24 come back as 24; 15 of a product
  sold in nines as 18. A later `GET` carries no message — compare on the write itself. A weighed line
  shows whole kg and carries its real weight as `lt.officeday.amount` (`10.08` while `quantity` is `10`);
  sending that `quantity` back unchanged keeps the stored weight.
- **A line that cannot be ordered** is not in the basket and is named in `messages[]`: `out_of_stock` when
  the stock is below one buyable unit, `item_unavailable` when the catalogue no longer offers it,
  `lt.officeday.not_sold_to_private_buyers` for a companies-only product in a guest or private basket,
  `lt.officeday.alcohol_not_allowed` for alcohol. When **no** line can be ordered there is no cart: the
  response is that error alone.
- **Discount codes** — put them in `discounts.codes`; what the pricing engine honoured appears in
  `discounts.applied` and as a negative `discount` total. A code that is not honoured comes back as a
  warning at `$.discounts.codes[0]` (`discount_code_invalid`, `discount_code_expired`,
  `discount_code_user_ineligible`) and the cart stays valid.
- **Promotional gifts** appear as extra lines at price `0` flagged `lt.officeday.promotional_gift: true` —
  they are granted, not ordered; do not send them back or change their quantity.
- **Totals** for a guest or private buyer: `subtotal`, `discount` (when a code applies), `fulfillment`,
  `lt.officeday.tare_fee` (deposit, when charged) and `total`. A company channel gets `subtotal`,
  `discount`, `fulfillment`, `tax`, `lt.officeday.debt_cover_fee` (when charged — to a company whose credit
  is blocked; it stays on later reads), `lt.officeday.tare_fee` (deposit, when charged) and `total`. A
  VAT-exempt EU company is quoted without VAT. Every entry other than `total` adds up to `total`; vendor
  lines carry a `display_text`.
- **`lt.officeday.vat_rate`** on each line is the VAT rate (percent) the line is taxed at.
  Use it to pick the matching purchase tax in your ERP, and take the VAT amount from the `tax` total
  rather than adding up per-line VAT, which can be a cent off.
- **`continue_url`** opens this basket in the officeday.lt checkout — the handoff for guests (§9). It is
  present on guest and private-buyer baskets, not on a company channel's.
- Update with `PUT /carts/{id}` (full replacement of `line_items`; omit `discounts` to keep the code,
  `codes: []` to clear it), read with `GET`, abandon with `POST /carts/{id}/cancel`.

A **company channel's** cart is the channel's basket: `POST /carts` and `POST /checkout-sessions` with
`line_items` add to what it already holds and say so with the info message `lt.officeday.basket_merged`,
which lists the lines that were already there — `PUT` the full list if you must order exactly yours. A
**linked private buyer's** cart is their storefront cart (the same one officeday.lt shows). A new guest or
private-buyer cart replaces the basket with what you send, with the info message
`lt.officeday.basket_replaced` when it held lines.

## 9. Checkout

Create a checkout from line items, or from a cart with `{ "cart_id": "…" }`. The response is a full
**quote**: priced lines, totals, delivery days and the payment methods this buyer may use. The quantity
rules of §8 apply to a checkout created or updated with `line_items` too — have the buyer confirm any
corrected quantity before completing. Standard UCP shapes; Officeday adds its `lt.officeday.*` extensions.

### Create — `POST /checkout-sessions`

```js
const checkout = await fetch("https://ucp.officeday.lt/checkout-sessions", {
  method: "POST",
  headers: { ...ucpHeaders(), "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({ line_items: [ { item: { id: "D403944" }, quantity: 12 } ] }),
}).then((r) => r.json());   // 201 Created, status "incomplete"
```

The response carries `line_items[]`, `totals[]` (§8), `fulfillment` (delivery days), `payment.instruments[]`
(none for a guest), `messages[]`, and the root extensions `lt.officeday.order_constraints` (`satisfied`,
`minimum_order_amount`, `current_amount`, `amount_remaining`; under `transport_groups` for a company, one entry as
the cart is one delivery),
`lt.officeday.delivery_constraints` (`free`, `free_delivery_threshold`, `current_amount`,
`amount_remaining`), `lt.officeday.line_availability` (`{ "li_…": { in_stock, available_quantity } }`) and
`lt.officeday.context`. Update with `PUT /checkout-sessions/{id}` (full-replace `line_items`; `discounts`
as in §8), read with `GET`, abandon with `POST /checkout-sessions/{id}/cancel`.

### Delivery day

`fulfillment.methods[].groups[].options[]` are the delivery days (Europe/Vilnius), each with its window
and fee (`totals` of type `total`). For a guest or private buyer the option ids are slot GUIDs and nothing
is pre-selected; for a company channel there is one method and one group for the whole cart. While the cart is one
basket they are `ship_b2b_<group>` / `grp_<group>` (option ids `<group>|<ticks>`) and the current slot is
pre-selected. One checkout is one order with one delivery: when the basket holds lines for different days, they
are `ship_b2b` / `grp_b2b` (option ids name the baskets' groups together, e.g. `F+W|<ticks>`), only the days every
line can take are offered and nothing is selected (pick one and the whole cart moves to it). Treat all these ids as
opaque: read them from the checkout and send them back. When the baskets cannot be one delivery (they share no day, or the
backend keeps them apart on the chosen one — which groups combine is the POS's to say), no day is offered and the
checkout carries the recoverable error `lt.officeday.separate_deliveries` naming each basket's lines (completing
is refused with the same code). Pick one with `PUT /checkout-sessions/{id}`
— the id is matched at any depth, so this minimal body works. An unknown id, or a day that would split the cart
into separate deliveries again, answers with the warning `lt.officeday.fulfillment_option_not_found` and the cart
keeps its day; sending back the option already selected changes nothing and carries no warning:

```js
await fetch(`https://ucp.officeday.lt/checkout-sessions/${id}`, {
  method: "PUT",
  headers: { ...ucpHeaders(), "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({ fulfillment: { selected_option_id: "025d9b06-…" } }),
});
```

Until a signed-in buyer chooses a day the checkout carries the `lt.officeday.delivery_day_required`
message. Order minimums and free-delivery thresholds are reported in `lt.officeday.order_constraints` /
`lt.officeday.delivery_constraints`; a basket under the minimum stays `incomplete` and completing it is
refused with `lt.officeday.min_order_not_met`. A company cart whose lines sit in baskets on different days is
judged as the one basket they become once a day is chosen: one entry naming their groups together (e.g. `1+W`),
the whole cart's amount against the strictest of the baskets' minimums and free-delivery thresholds, and one
delivery fee in `totals`; choosing the day replaces these with that basket's own figures.

### Who completes where

| Buyer | Ships to | Pays with | Completes |
|---|---|---|---|
| Company channel (the ERP case) | the channel's delivery address | credit account (`officeday-credit-account`) or bank link | through the API |
| Linked private buyer | the address of the current context | bank link (`officeday-seb-banklink`) | through the API |
| Guest | entered in the storefront | in the storefront | **in the storefront**, via `continue_url` |

**Guests finish in the storefront.** A guest checkout is a quote: it offers no payment method and carries
one message, `lt.officeday.storefront_checkout_required`, pointing at `continue_url`. The buyer opens it,
signs in or enters their contact details, picks the delivery day and pays on officeday.lt. The API does not
take a guest's name, e-mail, phone or address (if sent, they are ignored with a
`lt.officeday.guest_details_collected_in_storefront` warning) and refuses a guest `/complete` with
`422 lt.officeday.storefront_checkout_required`. Once the buyer has ordered, `GET /checkout-sessions/{id}`
shows `status: "completed"` with the `order` block (`complete_in_progress` while payment is pending).

### Payment methods

`payment.instruments[]` lists what this buyer can pay with:

```json
"payment": { "instruments": [
  { "id": "inst_banklink", "handler_id": "officeday-seb-banklink", "type": "bank_link",
    "display": { "name": "SEB bank link" } },
  { "id": "inst_credit", "handler_id": "officeday-credit-account", "type": "credit_account",
    "display": { "name": "Pay with company credit account", "available": { "amount": 400000, "currency": "EUR" } } }
] }
```

- **`credit_account`** (company channels) — offered when deferred payment is allowed for the channel, credit
  is not blocked and the remaining credit covers the order; `display.available` is the credit remaining, or
  `display.unlimited: true` for a company without a limit (§10). Completing is immediate.
- **`bank_link`** — a private buyer always gets it; a company when its payment terms allow. You cannot
  finish this headless.

### Complete — `POST /checkout-sessions/{id}/complete`

```js
const done = await fetch(`https://ucp.officeday.lt/checkout-sessions/${id}/complete`, {
  method: "POST",
  headers: { ...ucpHeaders(), "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({
    payment: { instruments: [ { id: "inst_credit", handler_id: "officeday-credit-account", type: "credit_account", selected: true } ] },
  }),
}).then((r) => r.json());
```

- **Credit account** — the order is placed at once: `status: "completed"` with
  `order: { id, permalink_url, "lt.officeday.order_number": "PLT00012345" }` (`permalink_url` opens it on
  officeday.lt under `/lt/orders/{id}`). A company whose orders need approval gets
  `status: "complete_in_progress"` and the message `lt.officeday.approval_pending` instead.
- **Bank link** (`{ id: "inst_banklink", handler_id: "officeday-seb-banklink", type: "bank_link" }`) —
  `status: "requires_escalation"` with a `continue_url` to the bank and the `order` block. Send the buyer
  there; the order is confirmed after they authorise (`lt.officeday.payment.status` goes from `pending` to
  `settled`). Set `return_url` on the instrument (public `https` only) to bring them back to your app.
- **Statuses:** `incomplete`, `completed`, `complete_in_progress`, `canceled`; `requires_escalation` appears
  only in the complete response.
- Completing with something still missing is refused with that rule's code (e.g.
  `lt.officeday.delivery_day_required`, `lt.officeday.min_order_not_met`) and the session stays
  `incomplete` — fix it and complete again.

**Other answers to complete.** Read these before you retry — completing again blindly is how an order
gets placed twice:

- **`409 lt.officeday.quote_changed`** (severity `requires_buyer_review`) — the basket, a price or the
  total changed since you last read the checkout. Nothing was ordered: `GET` the checkout again, show it to
  the buyer and complete again.
- **`409 lt.officeday.order_in_progress`** — another checkout of the same basket is being completed right
  now. The message names that checkout: `GET` it and follow its outcome instead of completing again.
- **`requires_escalation` with the warning `lt.officeday.payment_pending`** (severity
  `requires_buyer_input`) — the order was placed but could not be paid automatically (no bank link to pay
  with, not enough credit, or the credit booking failed); this can happen with a credit-account payment
  too. `continue_url` is then the order's page on officeday.lt: send the buyer there. The order exists —
  do not complete again.
- **`504 lt.officeday.order_submission_failed`** — nothing was ordered; it is safe to complete again.
- **`504 lt.officeday.order_outcome_unknown`** — the order may have been placed. `GET` the checkout (and
  the order, if it shows one) before trying again; do not complete again blindly.

## 10. Company credit — `GET /ucp/account/credit`

To budget before building a basket, a linked company channel reads its credit line (needs
`lt.officeday.account.credit:read` and a company context):

```js
const credit = await fetch("https://ucp.officeday.lt/ucp/account/credit", {
  headers: { authorization: `Bearer ${access_token}`, "request-id": crypto.randomUUID() },
}).then((r) => r.json());
```

```json
{ "credit_limit":     { "amount": 500000, "currency": "EUR" },
  "credit_balance":   { "amount": 100000, "currency": "EUR" },
  "credit_remaining": { "amount": 400000, "currency": "EUR" },
  "credit_blocked": false, "debt_cover_percent": 10, "credit_unlimited": false }
```

Minor units; `credit_remaining` is what is left to spend, `credit_balance` is currently owed.
`credit_blocked: true` bars credit orders; `credit_unlimited: true` means no limit is configured (the zero
amounts are not "no credit"). A guest is refused with `401 invalid_token`, a private buyer with
`403 lt.officeday.context_unsupported`, a missing scope with `403 lt.officeday.insufficient_scope`. Over
MCP: `get_account_credit` (§13).

## 11. Wishlist — `/ucp/wishlist`

The buyer's storefront heart list — the same list officeday.lt shows, read and changed over the API, so an
agent can show what the buyer saved, save a product for later or build a basket from it. It follows the
**active context** (§6): one list for all of the buyer's private addresses, and one per
company address (the contracts at that address share it). Switch the context to reach another list. Each buyer has their own lists.

Only products the buyer saved with the heart are listed. The company's assortment (*Mano asortimentas*) is a
separate list and is not exposed here.

It needs a linked buyer with the `dev.ucp.shopping.cart:manage` scope. The profile advertises it as
`lt.officeday.ucp.wishlist` (named after the sandbox host there), with the routes in its `config.operations`.

| Method | Path | |
|---|---|---|
| `GET` | `/ucp/wishlist?cursor=&limit=` | One page of the list (default 20, at most 100) |
| `POST` | `/ucp/wishlist/items` `{ "product_id": "…" }` | Save a product; saving one already there changes nothing |
| `DELETE` | `/ucp/wishlist/items/{product_id}` | Remove it; removing one that is not there changes nothing |

```js
const base = "https://ucp.officeday.lt";
const auth = { authorization: `Bearer ${access_token}` };

const page = await fetch(`${base}/ucp/wishlist?limit=50`, { headers: auth }).then((r) => r.json());

await fetch(`${base}/ucp/wishlist/items`, {
  method: "POST",
  headers: { ...auth, "content-type": "application/json", "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({ product_id: "D208913" }),
});

await fetch(`${base}/ucp/wishlist/items/D208913`, { method: "DELETE", headers: auth });
```

```json
{
  "ucp": { "version": "2026-08-25" },
  "items": [
    { "product_id": "D208913", "product": { "id": "D208913", "title": "…", "variants": [ … ] } },
    { "product_id": "D100001" }
  ],
  "pagination": { "cursor": null, "has_next_page": false, "total_count": 2 },
  "messages": [
    { "type": "warning", "code": "lt.officeday.wishlist_item_unavailable", "content": "Not sold in the active context: D100001." }
  ]
}
```

- **`product`** is the catalogue entry exactly as lookup returns it in the active context: current price,
  availability, `minimum_quantity` / `quantity_unit.increment`. A saved product the context no longer sells
  stays on the list **without `product`** (the website hides it) and is reported in `messages[]`, so you can
  tell the buyer or remove it.
- **Paging:** pass `pagination.cursor` back as `?cursor=` while `has_next_page` is true; `total_count` is
  the whole list.
- **Writes answer with the first page** of the updated list. `POST` honours `Idempotency-Key`.
- **Saving checks the catalogue:** a product the active context does not sell is answered with the
  `not_found` business outcome (`200` with the error envelope) and nothing is saved.
- **To buy from it,** put the products in a cart or checkout (§8, §9) at each variant's minimum quantity —
  the wishlist holds no quantities.
- **Errors:** A guest is refused with `401 invalid_token` — over MCP the agent calls `link_account` first (§13). A token without `dev.ucp.shopping.cart:manage`
  gets `403 insufficient_scope`; a company context the buyer no longer holds `401 lt.officeday.context_revoked`; a missing `product_id` `400 invalid_request`.
  Over MCP: `get_wishlist`, `add_to_wishlist`, `remove_from_wishlist` (§13).

## 12. Order status — `GET /orders/{id}`

Use the `order.id` from the complete response (or from a checkout the buyer finished in the storefront)
exactly as given: order ids are opaque strings, so never build one from a storefront link or parse it.
Needs `dev.ucp.shopping.order:read` when linked. Standard UCP order shape — `line_items[]` with
`status` (`processing` / `partial` / `fulfilled` / `removed`) and `quantity: { total, fulfilled }`,
`fulfillment.expectations[]` with `fulfillable_on` (`events[]` is reserved and empty today), `totals[]`,
`permalink_url` — plus `lt.officeday.order_number` and `lt.officeday.payment` (`status`: `settled` /
`pending` / `failed` / `refunded`, `settled_at`; a credit order settles at once, a bank-link order after
authorisation). Order line ids are not the checkout's: match lines by `item.id`. Each line carries
`lt.officeday.vat_rate`, the rate stored on the order line — the one on the invoice (`0` for a VAT-exempt EU
company). A weighed line also carries `lt.officeday.amount`, the weight ordered, and once picked
`lt.officeday.fulfilled_amount`, the weight supplied.

A linked account reads its own orders. A guest reads the orders its checkouts produced, after reading the
finished checkout once with `GET /checkout-sessions/{id}` (that read adopts the storefront order).

### Order webhooks — pushed instead of polled

Instead of polling, your system can have every change to its orders pushed to it. Officeday sends them to
an agent that asks for them in its own UCP profile.

**1. Ask for them.** Serve a UCP profile at a public **https** URL — the one you send as
`UCP-Agent: profile="…"` (and registered with us) — declaring where the webhooks go:

```json
{
  "ucp": {
    "version": "2026-08-25",
    "capabilities": {
      "dev.ucp.shopping.order": [
        { "version": "2026-08-25", "config": { "webhook_url": "https://erp.example.com/ucp/webhooks/orders" } }
      ]
    }
  }
}
```

Officeday reads the profile once per order, when the order is placed. Your account link must also carry
the `dev.ucp.shopping.order:read` scope. A link without that scope, a profile or `webhook_url` on
localhost, a private address or plain http, a redirect, or a profile without `webhook_url` means no
webhooks for that order — `GET /orders/{id}` still works.

**2. What arrives.** A `POST` whose body is the **full order**, exactly what `GET /orders/{id}` returns,
plus `event_id` and `created_time`. The first is sent when the order is placed ("order created"); after that
one is sent whenever the order changes — a line delivered or removed, the payment settled — each again the
full order, never a delta, usually within a minute of the change. Once every line is `fulfilled` or `removed`
and the payment is no longer `pending`, the order is final and nothing more is sent (and in any case not
after 30 days).

```
POST /ucp/webhooks/orders HTTP/1.1
Content-Type: application/json
UCP-Agent: profile="https://ucp.officeday.lt/.well-known/ucp"
Webhook-Id: evt_3f6c…
Webhook-Timestamp: 1792000000
Idempotency-Key: evt_3f6c…
Content-Digest: sha-256=:X48E9q…:
Signature-Input: sig1=("@method" "@authority" "@path" "content-digest" "content-type" "ucp-agent" "idempotency-key");created=1792000000;keyid="…"
Signature: sig1=:MEUCIQ…:

{"ucp":{"version":"2026-08-25"},"id":"a1b2c3d4-…","checkout_id":"…","line_items":[…],"totals":[…],"lt.officeday.order_number":"PLT00012345",…,"event_id":"evt_3f6c…","created_time":"2026-10-14T10:00:00Z"}
```

**3. Verify before you trust it** (UCP Message Signatures, RFC 9421):

1. `Content-Digest` equals `sha-256` of the raw body bytes.
2. `UCP-Agent` is Officeday's profile, `https://ucp.officeday.lt/.well-known/ucp` (in the sandbox, the sandbox host's profile).
3. `Signature-Input` covers at least `@method`, `@authority`, `@path`, `content-digest` and `content-type`
   (and `ucp-agent`), and `created` is within a few minutes of now.
4. The signature verifies (ES256, raw `r‖s`) with the key whose `kid` equals `keyid` in the `keys` of
   Officeday's `/.well-known/ucp`. Cache the keys; fetch them again when a `keyid` is unknown (key rotation).
5. The order `id` is one of yours.

**4. Answer fast, process later.** Reply `2xx` as soon as the request is verified. Anything else, or no
answer within 30 s, is retried after 10 s, 30 s, 2 min, 10 min and 1 h — the same event, same `Webhook-Id`
and body, signed again — and then dropped. Delivery is at least once: store `Webhook-Id` and ignore one you
have seen, and do not let an event with an older `created_time` overwrite a newer one. `GET /orders/{id}`
stays your reconciliation.

## 13. MCP — the same API for chat agents

An ERP integration uses REST and can skip this section. The same capabilities are served as an **MCP
server** at `POST /mcp` (Streamable HTTP, JSON-RPC 2.0, MCP protocol version `2025-06-18`), one tool per
operation.

- `initialize` returns an `Mcp-Session-Id` header — send it back on every call; for a guest it is what ties
  carts and checkouts to the conversation. Its `instructions` tell the agent how to shop here. Only `POST`
  is served: there is no server-push stream (`GET /mcp` is `405`). One message per request (JSON-RPC
  batches are refused).
- `tools/call` arguments: an optional `meta` (`ucp-agent: { profile, version }` and, on writes,
  `idempotency-key`) plus the UCP payload under its own key (`catalog`, `cart`, `checkout`); tools on an
  existing resource take a top-level `id`. A linked call is identified by its token — no `UCP-Agent`
  header is involved.
- The result is the UCP body in `result.structuredContent` (mirrored as text in `result.content`). A
  business outcome (not found, a refused line, a missing delivery day, or an order Officeday refused — code
  `lt.officeday.backend_rejected`) is the UCP envelope with `result.isError: true`; a protocol failure (no
  or expired token, missing scope, idempotency conflict, rate limit) is a JSON-RPC error `-32000` with
  `error.data.code` (`invalid_token`, `insufficient_scope`, `idempotency_conflict`, `rate_limited`).
  `lookup_catalog` with more than 1000 ids is a JSON-RPC error `-32602`.

| Tool | REST equivalent | Notes |
|---|---|---|
| `search_catalog`, `lookup_catalog`, `get_product` | `/catalog/*` | |
| `create_cart`, `get_cart`, `update_cart`, `cancel_cart` | `/carts` | `idempotency-key` optional |
| `create_checkout`, `get_checkout`, `update_checkout` | `/checkout-sessions` | `idempotency-key` optional on writes |
| `complete_checkout`, `cancel_checkout` | `.../complete`, `.../cancel` | `idempotency-key` **required**; needs a linked account |
| `get_order` | `/orders/{id}` | |
| `link_account` | — | asks the buyer to sign in (below) |
| `get_account` | `/ucp/identity/userinfo` | the signed-in buyer and the active context |
| `list_contexts` | `/ucp/identity/contexts` | optional `query` (text) and `type` (`b2b` / `b2c`) filters |
| `switch_context` | `/ucp/identity/switch-context` | `context_id`; see below |
| `get_account_credit` | `/ucp/account/credit` | company channels (§10) |
| `get_wishlist`, `add_to_wishlist`, `remove_from_wishlist` | `/ucp/wishlist` | the active context's list (§11); `product_id`; `remove_from_wishlist` is marked destructive |

```json
{ "jsonrpc": "2.0", "id": 1, "method": "tools/call",
  "params": { "name": "create_cart",
              "arguments": { "meta": { "idempotency-key": "6c1f…" },
                             "cart": { "line_items": [ { "item": { "id": "D403944" }, "quantity": 12 } ] } } } }
```

**Signing in — `link_account`.** Because guests are admitted, the shopping tools work without a token and
the agent is never asked to log in on its own. When the buyer wants their company's prices, their credit
line or the order placed for them, the agent calls `link_account`: for a guest it answers `401` with the
standard MCP authorization challenge (`WWW-Authenticate: Bearer realm="ucp", resource_metadata="…/.well-known/oauth-protected-resource/mcp"`),
the agent's client opens the Officeday login, and from then on every tool acts on the linked account.
`get_account`, `list_contexts`, `switch_context` and `get_account_credit` answer a guest the same way. A
guest basket does not carry over, so link before building the basket.

**Contexts over MCP.** `switch_context` changes the context of the agent's **own** sign-in — no new token
to handle; success answers `status: "switched"`. A basket belongs to the context it was built in, so
switch first, then build the basket — and complete it before you switch again. A context the buyer has not pre-approved answers
`status: "consent_required"` with an absolute `consent_url`: the buyer opens it, signs in and approves, and
the switch is applied (call `list_contexts` to confirm).

## 14. Connecting a chat agent

The buyer adds the MCP server URL to their agent and signs in to their Officeday account once; from then on
the agent searches, builds baskets and places orders on that account, confirming each step in the chat.
A page for buyers explaining this is at `/docs` on the UCP host (`https://ucp.officeday.lt/docs`) — link to
it from your own help pages.

**What you need from us — usually nothing.** The authorization server accepts **OAuth Client ID Metadata
Documents** (`client_id_metadata_document_supported: true` in `/.well-known/oauth-authorization-server`):
an agent that supports them identifies itself with the https URL of a JSON document it publishes — Claude
Code uses `https://claude.ai/oauth/claude-code-client-metadata`, VS Code
`https://vscode.dev/oauth/client-metadata.json` — and needs no client registered with us. Officeday
fetches that document from the agent's own domain, and the login and consent pages name the agent with
that domain, e.g. **"Claude Code (claude.ai)"**, so the buyer can see who is asking for access. Desktop
agents that receive the login on `localhost` may use any port.

**If your agent asks for a client ID** (it does not support metadata documents), ask **andrius.st@sanitex.eu**
for one: send the agent's OAuth callback URL — the agent's documentation lists it (at the time of writing
Claude uses `https://claude.ai/api/mcp/auth_callback`, ChatGPT
`https://chatgpt.com/connector_platform_oauth_redirect`) — and you get back a `client_id` (public / PKCE,
no secret) to paste into the agent. A token from the Device Authorization Grant (§4) works too. Anonymous
dynamic client registration (RFC 7591) is not offered. Either way every user of the agent links their
**own** Officeday account; the client only identifies the agent product.

**In the sandbox:** cloud agents (claude.ai, ChatGPT) connect from their provider's servers, which may not
reach the sandbox. Test with a desktop or command-line agent (Claude Code, VS Code, Codex) and the sandbox
MCP address you were given; the production URL works from anywhere.

**Claude (claude.ai, Claude Desktop)** — Settings → Connectors → Add custom connector → name "Officeday",
remote MCP server URL `https://ucp.officeday.lt/mcp` → Connect → sign in (a company user picks the company)
→ enable the connector in a chat. Only if Claude asks for an OAuth client ID (Advanced settings), paste
the one we gave you and leave the secret empty. Then ask in plain language: "find A4 copy paper on
Officeday and put ten boxes in my basket", "what is the total with delivery on Thursday?", "place the
order on the company account". Claude asks for confirmation before every tool that changes something.

**Claude Code**

```bash
claude mcp add --transport http officeday https://ucp.officeday.lt/mcp
```

Then run `/mcp` and authenticate, or simply ask for your company's prices and let the agent call
`link_account`. No client ID is needed: Claude Code identifies itself with its metadata document. An older
Claude Code that tries to register its own OAuth client instead (which this host does not allow) can be
given a token from the Device Authorization Grant:

```bash
claude mcp add --transport http officeday https://ucp.officeday.lt/mcp --header "Authorization: Bearer <token>"
```

**VS Code** — Command palette → **MCP: Add Server** → HTTP → `https://ucp.officeday.lt/mcp`, name
`officeday`. VS Code opens the Officeday login when the agent calls `link_account`; it identifies itself
with its metadata document, so no client ID is needed.

**ChatGPT** — Settings → Connectors → Create (requires developer mode): MCP server URL
`https://ucp.officeday.lt/mcp`, authentication **OAuth** → Create → Connect and sign in. If it asks for a
client ID, paste the one we gave you (no secret). Enable the connector in a chat the same way as any other.

**Codex CLI**

```toml
# ~/.codex/config.toml
[mcp_servers.officeday]
url = "https://ucp.officeday.lt/mcp"
bearer_token_env_var = "OFFICEDAY_UCP_TOKEN"   # a token from the Device Authorization Grant (§4)
```

Where your Codex version accepts a pre-registered client id, `codex mcp add officeday --url https://ucp.officeday.lt/mcp`
followed by `codex mcp login officeday` runs the browser login instead of a static token.

The agent reads the same UCP bodies an ERP does — lines, totals, delivery days and `messages[]` — and asks
before every tool that changes something. Completing on a credit account places the order at once; a bank
link returns a `continue_url` the buyer opens to pay. Use the sandbox MCP address with your sandbox
account to try it out first. Agent menus are described as of October 2026 — menus move, the flow does not.

## 15. Testing checklist

1. Read the sandbox discovery profile; confirm the capabilities and their names.
2. Sign in with your sandbox account (browser or device grant); refresh once and store the new refresh token.
3. List your contexts and switch to the company channel you will order for; use the token the switch returns.
4. Search and look up products; note `minimum_quantity`, `quantity_increment` and availability.
5. Create a checkout with a quantity off the box size (e.g. 15 of a product sold in nines) and check you
   read the corrected quantity and the warning.
   Map each line's `vat_rate` to a purchase tax in your ERP and check its VAT equals the `tax` total.
6. Pick a delivery day and check `order_constraints` (minimum order) and `delivery_constraints` (fee).
7. Only when you test ordering: complete on the credit account, then read the order with `GET /orders/{id}`.
   Remember sandbox stock resets only overnight.
8. Optional, order webhooks: serve your profile with `webhook_url` (§12), place an order, verify the
   signature of the webhook that arrives, answer `2xx`, and check a redelivered `Webhook-Id` is ignored.
9. Optional, wishlist: save a product (`POST /ucp/wishlist/items`), read the list back, switch context and
   see that context's own list, then remove the product. Check the website shows the same list.
