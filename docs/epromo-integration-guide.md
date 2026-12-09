# ePROMO UCP — ERP & Agent Integration Guide

This guide is for teams connecting an ERP, a purchasing system or an AI agent to **ePROMO** through the
**Universal Commerce Protocol (UCP)**. It covers the environments, how to sign
in, the REST API, and the same API over **MCP** for chat agents. It is self-contained: everything you
need is here or in the live discovery profile.

UCP spec and docs: https://ucp.dev · Standard repository: https://github.com/Universal-Commerce-Protocol/ucp

## 1. Environments and URLs

| | **Production** |
|---|---|
| UCP API (base URL) | `https://ucp.epromo.lt` |
| Discovery profile | `https://ucp.epromo.lt/.well-known/ucp` |
| MCP endpoint (chat agents) | `https://ucp.epromo.lt/mcp` |
| OAuth server metadata | `https://ucp.epromo.lt/.well-known/oauth-authorization-server` |
| Device sign-in page | `https://ucp.epromo.lt/device` |
| ePROMO product-metadata spec | `https://ucp.epromo.lt/ucp/specs/product-metadata-v1.json` |
| Vendor namespace (codes, totals, extension keys, scopes) | `lt.epromo.*` |
| Entity namespace (capability and payment-handler names in discovery) | `lt.epromo.ucp.*` |
| Storefront (order links) | `https://epromo.lt` |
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
  `lt.epromo.ucp.*` in production and carry the sandbox host's name in the sandbox. Everything inside responses
  (message codes, totals types, extension keys, scopes) is `lt.epromo.*` in both.

**Contact:** **andrius.st@sanitex.eu** — OAuth clients, sandbox access, questions.

## 2. What UCP is

**UCP** is an open standard that lets a shop publish a machine-readable profile of what it can do — its
**capabilities** (`catalog`, `cart`, `checkout`, `order`, `identity`…), endpoints, payment handlers and
OAuth scopes — at `/.well-known/ucp`. It is plain REST (and MCP) on top of existing standards (OAuth 2.0,
JSON Schema).

**The main use:** your ERP or purchasing system buys from ePROMO as your company — reads the live Horeca
catalogue at your contract prices, places orders on your credit account and tracks them — over a stable,
self-describing API. The same API also serves **AI chat agents** (Claude, ChatGPT, Codex) that search,
build a basket and place the order with the buyer confirming each step.

You don't have to implement all of UCP: call the endpoints you need. A connector that only creates orders
is a valid integration.

**Two ways in.** Most businesses connect an **ERP or purchasing system over REST**: get a client,
link the company account (browser login or the headless Device Authorization Grant), then call the
standard endpoints (§4–§12). Businesses that would rather not write code use a **chat agent** which
connects to the same API over **MCP** and shops on a linked ePROMO account (§13–§14). Both paths use the
same accounts, prices, credit lines and order flow.

**Also on UCP: Officeday.** Our sister shop Officeday (https://officeday.lt) runs the same UCP API, so an
integration built for ePROMO works there with a different host and account. Ask us for the Officeday guide
if you buy from both.

## 3. Capabilities

Read the live profile for the authoritative list. The main ones:

| Capability | What it does |
|---|---|
| `dev.ucp.shopping.catalog.search` / `catalog.lookup` | Search and fetch products with the buyer's contract pricing and gated stock |
| `dev.ucp.shopping.cart` | Build and update a basket |
| `dev.ucp.shopping.checkout` | Quote and place the order: totals, delivery slots, payment methods |
| `dev.ucp.shopping.fulfillment` | Delivery-slot selection on checkout |
| `dev.ucp.shopping.order` | Track a placed order |
| `dev.ucp.common.identity_linking` | Link an ePROMO account over OAuth |
| `lt.epromo.ucp.identity.contexts` / `identity.context_switch` | List and switch the buyer's company delivery locations and private addresses (§6) |
| `lt.epromo.ucp.catalog.product_metadata` | ePROMO product fields (`storage_class`, `stock_text`, `minimum_quantity`, …) (§7) |
| `lt.epromo.ucp.account.credit` | A company's credit line (§10) |
| `lt.epromo.ucp.wishlist` | The buyer's wishlist (storefront heart list) of the active context (§11) |
| *transport* `mcp` | The same capabilities as MCP tools at `/mcp`, for chat agents (§13) |

**Payment handlers:** `lt.epromo.ucp.seb_banklink` (bank link; instruments carry
`handler_id: "epromo-seb-banklink"`) and `lt.epromo.ucp.credit_account` (company credit account, B2B only;
`handler_id: "epromo-credit-account"`).

The `lt.epromo.ucp.*` entries are ePROMO vendor extensions — ordinary UCP capabilities with their own
published spec and JSON schema, discoverable exactly like the standard ones. Their name is the reversed
host that serves those schemas, as UCP authority binding requires, which is why the sandbox lists them under its own host's name. Read the names from discovery so the
same integration works against both.

## 4. Authentication — link your company account

**Every request is authenticated — there is no anonymous access.** The catalogue is personalised
(contract pricing, gated stock) and orders act on a real account, so all shopping endpoints require an
OAuth 2.0 access token; unauthenticated calls get `401 invalid_token`.

An ERP buys as a **linked account**: OAuth 2.0 authorization code + PKCE if it can open a browser, or the
**Device Authorization Grant** (RFC 8628) if it is headless.

**Your OAuth client.** ePROMO registers it for you: email **andrius.st@sanitex.eu** with your **redirect
(callback) URI** (e.g. `https://erp.example.com/ucp/callback`), your **profile URL** (your `UCP-Agent`
identity, e.g. `https://erp.example.com/.well-known/ucp` — you do not need to host anything there, see
§5), and whether you use the browser flow or the device grant. You get back a `client_id` — a public
PKCE client, no secret — and the agreed scopes, one for the sandbox and one for production. A **chat
agent** usually needs no registration at all (§14).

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

The user always signs in with their **ePROMO login** on our pages; a company user picks the company and
delivery location to act for and approves. Repeated sign-in attempts for one login are throttled (`429`
with a wait time), and the token endpoints are limited to 30 requests per minute per IP.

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
| `lt.epromo.profile:read` | Read the buyer's profile (name, email) and buying contexts |
| `lt.epromo.address:read` | Read the buyer's delivery addresses |
| `lt.epromo.account.credit:read` | Read a company's available credit (B2B) |

The samples below request all of them; trim the list to what you use.

### Browser-based ERP — authorization code + PKCE

If your ERP can open a browser and receive a redirect on your `redirect_uri`, use the standard
authorization-code flow with PKCE — [OAuth 2.0 (RFC 6749 §4.1)](https://datatracker.ietf.org/doc/html/rfc6749#section-4.1)
plus [PKCE (RFC 7636)](https://datatracker.ietf.org/doc/html/rfc7636).

```js
import crypto from "node:crypto";

const HOST = "https://ucp.epromo.lt";                            // production; the sandbox host is given on request
const b64url = (b) => b.toString("base64url");
const verifier  = b64url(crypto.randomBytes(32));                    // keep it in the session
const challenge = b64url(crypto.createHash("sha256").update(verifier).digest());

const SCOPES = [
  "dev.ucp.shopping.catalog.search:read", "dev.ucp.shopping.catalog.lookup:read",
  "dev.ucp.shopping.cart:manage", "dev.ucp.shopping.checkout:manage",
  "dev.ucp.shopping.order:read", "dev.ucp.shopping.order:manage",
  "lt.epromo.profile:read", "lt.epromo.address:read", "lt.epromo.account.credit:read",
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

The user signs in and consents on ePROMO's pages, then is redirected back to `redirect_uri?code=…&state=…`.
The authorization code is valid for 10 minutes. Send `Authorization: Bearer <access_token>` on every UCP
call; when it expires, use the `refresh_token` (below).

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
  "verification_uri": "https://ucp.epromo.lt/device",
  "verification_uri_complete": "https://ucp.epromo.lt/device?user_code=N9BZ-93W6",
  "expires_in": 900,
  "interval": 5
}
```

- **`device_code`** — secret; your ERP keeps it and polls with it (never shown to the operator).
- **`user_code`** — the short human code, e.g. `N9BZ-93W6` (case-insensitive, the dash is optional).
- **`verification_uri`** — the page the operator opens and types the `user_code` into;
  **`verification_uri_complete`** is the same page with the code pre-filled, ideal for a link or a QR code.
- **`expires_in`** — the codes are valid for 15 minutes; **`interval`** — minimum seconds between polls.

2. Show the operator the link (and/or the code). They open it on any device, sign in with their ePROMO
   account, pick the company and delivery location to act as, and approve. When done they see a
   "You're all set" screen. Your ERP learns this only through polling — there is no redirect back to you.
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
it is used: the link ends only after 90 days without any call, or if the ePROMO account itself is removed.
Exchange the refresh token for a new pair — no person involved:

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

### Shortcut: let a coding agent build it

UCP was designed for AI agents, and coding agents understand it well: the profile is self-describing (it
links every spec and JSON schema), it is standards-based, and it is plain REST. Before hand-coding the rest
of this guide, consider handing a coding agent a short prompt (attach **this guide** as context) and
letting it read the specs and wire it up:

```text
Help me integrate ePROMO UCP into my ERP so I can order directly and automate ordering.

Start from https://ucp.epromo.lt/.well-known/ucp, then read the linked specs AND JSON
schemas for every capability and type you use (catalog, cart, checkout, fulfillment, order,
identity-linking, and ePROMO's lt.epromo.* extensions). Follow the schemas exactly — field
shapes vary per capability by design.

Follow the UCP standard when making REST requests:
https://ucp.dev/2026-08-25/services/shopping/rest.openapi.json

My ePROMO client (public / PKCE, no secret):
  client_id    <the client_id ePROMO registered for me>
  redirect_uri <my registered redirect URI>
  UCP-Agent    profile="<my registered profile URL>"
```

The rest of this guide is the same ground the agent would cover.

## 5. Making requests over REST

Base URL: `https://ucp.epromo.lt` in production (§1). The endpoints are the standard **UCP Shopping**
REST API, documented per capability in the UCP spec:

- **Catalog** — [`POST /catalog/search`, `/catalog/lookup`, `/catalog/product`](https://ucp.dev/2026-08-25/specification/catalog/rest/)
- **Cart** — [`POST /carts`, `GET|PUT /carts/{id}`, `POST /carts/{id}/cancel`](https://ucp.dev/2026-08-25/specification/cart-rest/)
- **Checkout** — [`POST /checkout-sessions`, `GET|PUT /checkout-sessions/{id}`, `.../complete`, `.../cancel`](https://ucp.dev/2026-08-25/specification/checkout-rest/)
- **Order** — [`GET /orders/{id}`](https://ucp.dev/2026-08-25/specification/order-rest/)

**Headers**

- `Authorization: Bearer <access token>` — from §4, on every call.
- `UCP-Agent: profile="<your profile URL>"` — required on every shopping call (`/catalog`, `/carts`,
  `/checkout-sessions`, `/orders`). The value must be **exactly** the profile URL your client was registered
  with (byte for byte; a mismatch is `403`). For local dev that is `http://localhost:3000/.well-known/ucp`.
  Not needed on `/ucp/identity/*` and `/ucp/account/*`.
- `Request-Id: <uuid>` — required on shopping calls, a fresh UUID per request (a non-UUID is `400`).
- `Idempotency-Key: <uuid>` — on writes (create / update / complete / cancel of carts and checkouts).
  Optional, but use it.
- `Content-Type: application/json` — on requests with a body.

**Idempotency.** Use **one fresh key per logical operation** (one per checkout you create, one per
complete) and resend the **same** key when you retry it after a timeout or network error. ePROMO stores the
result for 24 hours and:

- same key + same body → replays the stored response verbatim (no duplicate order);
- same key while the first attempt is still running → `409 idempotency_in_progress`;
- same key + a different body, or the same key on a different route → `409 idempotency_conflict`.

Never reuse a key for a *different* operation, and never send a *new* key when retrying the same one —
that is how you would place two orders. Keys are kept per buyer. A request that fails with a business
error (`4xx` with messages) is not stored, so the same key can be retried once you have fixed the request.

**Messages and errors.** A response can be `200` and still carry a business outcome: always read
`messages[]`.

- `type` is `error`, `warning` or `info`; `code` says what happened; `content` explains it in English;
  `path` points at the field concerned (RFC 9535 JSONPath, e.g. `$.line_items[?(@.id=='li_P1002')].quantity`).
- Errors carry a `severity`: `recoverable` (fix the request and retry), `requires_buyer_input`,
  `requires_buyer_review`, `unrecoverable`. Warnings usually carry none; when one does, act on it.
- HTTP errors use the same envelope `{ ucp: { status: "error" }, messages: [...] }`: `401 invalid_token`
  (sign in or refresh), `403 insufficient_scope`, `403 invalid_request` (`UCP-Agent` mismatch), `409`
  (idempotency, or a checkout that changed or is already being completed — §9), `422` (a business rule
  refused the request), `504` (an order that could not be confirmed — §9).
- `429 rate_limited` is a flat `{ "code": "rate_limited", "content": "..." }` body, not the envelope. Back
  off and retry. Limits: 600 requests per minute per signed-in buyer (with a higher ceiling per client),
  and 300 per minute per IP address for unauthenticated calls.

```js
const ucpHeaders = () => ({
  "authorization": `Bearer ${access_token}`,
  "ucp-agent":     `profile="http://localhost:3000/.well-known/ucp"`,
  "request-id":    crypto.randomUUID(),
  "content-type":  "application/json",
});

const res = await fetch("https://ucp.epromo.lt/catalog/search", {
  method: "POST", headers: ucpHeaders(),
  body: JSON.stringify({ query: "coffee", pagination: { limit: 10 } }),
});
```

That is all a token-based integration needs — no request signing, and you don't have to serve your own
UCP profile.

### Going further: a full UCP client (optional)

Everything above works without your ERP serving a UCP profile. If you want, you can turn your ERP into a
**real UCP client**: publish your own `/.well-known/ucp` profile so the relationship becomes two-way. The
immediate payoff is **order webhooks** — ePROMO pushes every change to your orders to your system
instead of you polling `GET /orders/{id}` (§12, "Order webhooks"). It is entirely optional.

## 6. Buying contexts — who and where you buy for

Prices, contracts, assortment and availability depend on **which delivery address you are buying for**.
That address — a **B2B** company delivery location (an ERP's usual case) or a **B2C** private address —
is your **context**. Your access token is bound to one context, and every catalogue, cart, checkout and
order call runs under it.

A B2B account typically has several delivery locations (a chain's restaurants, a company's branches),
each its own context — so an ERP commonly needs to pick which location it is ordering for, and switch.

```js
const { contexts } = await fetch("https://ucp.epromo.lt/ucp/identity/contexts", {
  headers: { authorization: `Bearer ${access_token}` },          // needs lt.epromo.profile:read
}).then((r) => r.json());
```

Example — one company with two delivery locations, another company, and a private address:

```json
{ "contexts": [
  { "id": "ctx_chan_11111111-1111-1111-1111-111111111111", "type": "b2b",
    "label": "UAB \"Įmonė A\" — serv", "address": "Gatvės g. 10, Vilnius, 01103",
    "is_current": true,  "is_consented": true },
  { "id": "ctx_chan_22222222-2222-2222-2222-222222222222", "type": "b2b",
    "label": "UAB \"Įmonė A\" — serv", "address": "Gatvės g. 25, Kaunas, 44242",
    "is_current": false, "is_consented": true },
  { "id": "ctx_chan_33333333-3333-3333-3333-333333333333", "type": "b2b",
    "label": "UAB \"Įmonė B\" — serv", "address": "Gatvės g. 40, Klaipėda, 91234",
    "is_current": false, "is_consented": true },
  { "id": "ctx_addr_44444444-4444-4444-4444-444444444444", "type": "b2c",
    "label": "delivery address — Gatvės g. 5, Kaunas", "address": "Gatvės g. 5, Kaunas, 44240",
    "is_current": false, "is_consented": true }
] }
```

`is_current` marks the context your token is on; `is_consented` marks those you can switch to without
asking the buyer again.

**Switch** with `POST /ucp/identity/switch-context` and `{ "context_id": "…" }` (bearer token, JSON body):

```js
const res = await fetch("https://ucp.epromo.lt/ucp/identity/switch-context", {
  method: "POST",
  headers: { authorization: `Bearer ${access_token}`, "content-type": "application/json" },
  body: JSON.stringify({ context_id: "ctx_chan_22222222-2222-2222-2222-222222222222" }),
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
  (prefix it with the base URL), valid for 5 minutes and usable once; the buyer signs in with their ePROMO
  login and approves. Do not refresh the token while the link is pending. Then call `switch-context` again;
  it now answers `200`.
- **`403 lt.epromo.context_unavailable`** — not one of this buyer's contexts.

**Tokens after a switch.** A switch *rotates* your tokens: you hold **one live refresh token at a time**,
not one per context — switching moves it to the current context. Caching a refresh token per location is
the usual bug: presenting the pre-switch refresh token later is a replay and revokes the entire sign-in
(`invalid_grant`, §4).

At sign-in the buyer can allow all their addresses at once ("Allow buying with my other addresses too",
ticked by default). For an ERP that switches between locations, ask them to leave it ticked — every
context is then `is_consented: true` and every switch is a silent `200`, which a headless integration
needs. Fetch `/contexts` once, cache the ids, and switch before you build each location's basket.

## 7. Catalogue

`POST /catalog/search` (query, filters, pagination), `POST /catalog/lookup` (many ids) and
`POST /catalog/product` (one id; response key `product`, singular) — standard UCP shapes, run under your
**current context**: prices, stock and availability are that delivery location's. The context is not a
parameter: it is baked into the bearer token (§6). Each needs the matching `catalog.*:read` scope and the
headers from §5.

```js
const { products } = await fetch("https://ucp.epromo.lt/catalog/search", {
  method: "POST", headers: ucpHeaders(),
  body: JSON.stringify({ query: "coffee", pagination: { limit: 20 } }),   // + filters.categories
}).then((r) => r.json());
```

Search accepts `query`, `pagination: { limit, cursor }` (default 20, at most 100) and
`filters: { categories: [...] }`. A price filter is accepted but not applied (warning
`lt.epromo.filter_ignored`). Result shape (placeholder values, trimmed to one product):

```json
{
  "ucp": { "version": "2026-08-25" },
  "products": [
    {
      "id": "P1001",
      "title": "Ground coffee, 100 g",
      "price_range": { "min": { "amount": 500, "currency": "EUR" },
                       "max": { "amount": 500, "currency": "EUR" } },
      "list_price_range": { "min": { "amount": 600, "currency": "EUR" },
                            "max": { "amount": 600, "currency": "EUR" } },
      "media": [ { "url": "https://img.example/p1001.jpg", "type": "image" } ],
      "metadata": {
        "storage_class": "regular", "made_on_demand": false,
        "attributes": [ { "title": "Brand", "value": "Example Brand" },
                        { "title": "EAN", "value": "4770000000001" } ]
      },
      "variants": [
        {
          "id": "P1001-v1", "sku": "P1001",
          "price": { "amount": 500, "currency": "EUR" },
          "list_price": { "amount": 600, "currency": "EUR" },
          "unit_price": { "amount": 5000, "currency": "EUR",
                          "measure": { "value": 100, "unit": "GRM", "display_text": "100 g" },
                          "reference": { "value": 1000, "unit": "GRM", "display_text": "1 kg" } },
          "barcodes": [ { "type": "EAN", "value": "4770000000001" } ],
          "metadata": { "measure_unit": "vnt.", "stock_text": "50+", "packaging_amount": 6.0,
                        "minimum_quantity": 6, "quantity_increment": 6, "vat_rate": 21 },
          "quantity_unit": { "unit": "C62", "display_text": "vnt.", "increment": 6 },
          "availability": { "available": true, "available_quantity": 50 }
        }
      ]
    }
  ]
}
```

Reading a product:

- **Money is in minor units** — `amount: 500` = **€5.00**; net contract prices for a company context.
  `price_range` is the min/max across the product's variants; each variant carries its own `price`.
- **Promotions** — a product on promotion also carries its price before the promotion: `list_price` on the
  variant and `list_price_range` on the product (`600` = €6.00 here, the price to show struck through).
  Same net basis as `price`; omitted when the product is not on promotion, and for a private address.
- **`metadata.vat_rate`** on the variant — the VAT rate in percent (`21`, `9`, …). Company prices are net,
  so this is what you need to work out the gross or pick the matching purchase tax in your ERP. Omitted
  when the product has no rate. Cart, checkout and order lines carry it too, as `lt.epromo.vat_rate` (§9).
- **`unit_price`** is the comparison price per `reference` unit (UN/CEFACT codes: `KGM`/`GRM`, `LTR`/`MLT`,
  `C62` for pieces) — `5000` = **€50.00 / kg** here.
- **`availability`** — `available` (can you order it in this context) and `available_quantity`, the stock
  up to the storefront's ceiling: **50 means "50 or more"** (10 for goods sold by weight). It is omitted
  when stock is not tracked or is zero.
- **`metadata`** on the product: `storage_class` (`regular` / `termo` / `frozen`), `made_on_demand`,
  `origin_country`, `attributes` (brand, EAN, weight…). On the variant: `stock_text` (e.g. `"1"`, `"50+"`),
  `packaging_amount` (units per pack), `measure_unit`, `minimum_quantity`, `quantity_increment` (present
  when it is not 1), `variable_weight` (goods sold by weight), `order_through_manager` (see below). Names and types are published at
  `/ucp/specs/product-metadata-v1.json`.
- **Orderable quantities** — `minimum_quantity` is the smallest quantity sold and `quantity_increment` the
  step it is sold in (a product sold by the piece also carries the step as the standard
  `quantity_unit.increment`). As on the website, ePROMO raises a line to the minimum, moves it to the
  nearest multiple of the step and clamps it to the available stock, and says so with a warning
  (`quantity_adjusted`, `quantity_increment_revised`) naming the requested and the set quantity (§9).
  A product sold by the piece whose minimum is above its step and not a multiple of it is counted in steps
  from the minimum: a minimum of 3 by 2 sells 3, 5, 7…, never 4.
  Every product keeps its real step: 8 of a 7.5 kg box is one box (7.5 kg), 10 kg of bananas sold in 0.504 kg
  steps becomes 10.08 kg. UCP quantities are whole numbers, so such a line shows its amount rounded (7.5 as 8) and
  carries the real amount as `lt.epromo.amount`; it is charged on that amount.
- **Ordered only through the account manager** — some products (a company context only) can be ordered only
  through your account manager: the website shows "Užsakyti per vadybininką" instead of an add button. Their
  variant carries `metadata.order_through_manager: true` and `availability.available: false`. Do not add them:
  a cart write leaves such a line out (the other lines are written) and says so with the warning
  `lt.epromo.order_through_manager` naming the product; a cart write holding nothing else, and a checkout
  created or updated with such a line, are refused with that code (a checkout with `422`) and nothing is
  written. Order these products through the account manager.
- **`barcodes[]`** — `EAN` (8 or 13 digits), `UPC` (12) or `GTIN` (14).

**Lookup** re-fetches products you already know (refresh prices and stock for a saved list) — same shape
as search, plus an `inputs` array per variant showing which id it matched:

```js
const { products } = await fetch("https://ucp.epromo.lt/catalog/lookup", {
  method: "POST", headers: ucpHeaders(),
  body: JSON.stringify({ ids: ["P1001", "P1002"] }),
}).then((r) => r.json());
// …each variant: "inputs": [ { "id": "P1001", "match": "exact" } ]
```

Send at most **1000 ids** per lookup; a larger request is refused with `request_too_large` naming the limit
— split the list.

Use a product `id` from any of these to build a cart (§8) or a checkout (§9).

## 8. Cart — optional

An ERP that knows what it wants can go straight to checkout (§9). The cart is for a basket that is still
being composed — by a person, or by a chat agent that will show it to the buyer.

```js
const cart = await fetch("https://ucp.epromo.lt/carts", {
  method: "POST",
  headers: { ...ucpHeaders(), "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({ line_items: [ { item: { id: "P1002" }, quantity: 6 } ] }),
}).then((r) => r.json());
```

The response is the standard UCP cart: `id`, `currency`, `line_items[]` (ids `li_<product id>`, each with
`item`, `quantity` and `totals`), `totals[]`, `messages[]`, and the `lt.epromo.order_constraints` /
`lt.epromo.delivery_constraints` extensions described in §9. Update with `PUT /carts/{id}` (full
replacement of `line_items`), read with `GET`, abandon with `POST /carts/{id}/cancel`.

**The cart is the account's basket on epromo.lt.** For a company context, `POST /carts` and
`POST /checkout-sessions` with `line_items` **add** the lines to whatever the channel's basket already
holds (someone may have left items in it on the website) and say so with the info message
`lt.epromo.basket_merged`, which lists the lines that were already there. For a private address the basket
is replaced, with the info message `lt.epromo.basket_replaced` when it held lines. A `PUT` with `line_items` replaces the basket in full, so the pattern for an ERP that must order exactly
its lines is: create, then `PUT` the full list, then check every returned line. Lines that cannot be
ordered are named in `messages[]` (`out_of_stock`, `item_unavailable`), with HTTP `422` when the request
mixes orderable and unorderable items.

## 9. Checkout

Create a checkout from line items, or from a cart with `{ "cart_id": "…" }`. The response is a full
**quote** for your current context: priced line items, totals (including delivery fee and tax), the
delivery slots and the payment methods this buyer may use — everything you need to decide and place the
order. Standard UCP shapes; ePROMO adds its `lt.epromo.*` extensions (order minimums, free-delivery
thresholds, the debt-cover fee).

### Create — `POST /checkout-sessions`

```js
const checkout = await fetch("https://ucp.epromo.lt/checkout-sessions", {
  method: "POST",
  headers: { ...ucpHeaders(), "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({ line_items: [ { item: { id: "P1002" }, quantity: 6 } ] }),
}).then((r) => r.json());   // 201 Created
```

The response (`status: "incomplete"`) — trimmed, placeholder values:

```json
{
  "ucp": { "version": "2026-08-25", "payment_handlers": { "…": [] } },
  "id": "1a2b3c4d-…", "status": "incomplete", "currency": "EUR",
  "line_items": [
    { "id": "li_P1002",
      "item": { "id": "P1002", "title": "Instant coffee, 200 g", "price": 500 },
      "quantity": 6,
      "totals": [ { "type": "subtotal", "amount": 3000, "currency": "EUR" } ],
      "lt.epromo.vat_rate": 21 }
  ],
  "totals": [
    { "type": "subtotal",    "amount": 6000, "currency": "EUR" },
    { "type": "fulfillment", "amount": 500,  "currency": "EUR" },
    { "type": "tax",         "amount": 1365, "currency": "EUR" },
    { "type": "lt.epromo.debt_cover_fee", "amount": 0, "currency": "EUR", "display_text": "Debt cover fee" },
    { "type": "total",       "amount": 7865, "currency": "EUR" }
  ],
  "fulfillment": { "methods": [ /* delivery slots — see below */ ] },
  "payment":     { "instruments": [ /* payment methods — see below */ ] },
  "messages": [ /* warnings such as quantity adjustments */ ],
  "lt.epromo.order_constraints":    { "…": "minimum order — see below" },
  "lt.epromo.delivery_constraints": { "…": "free-delivery threshold — see below" },
  "lt.epromo.line_availability":    { "li_P1002": { "in_stock": true, "available_quantity": 50 } },
  "lt.epromo.context":              { "context_id": "ctx_chan_1111…", "type": "b2b" }
}
```

Notes:

- **Money is minor units** (`amount: 6000` = €60.00), same as the catalogue.
- **A company checkout adds to the channel's standing basket** (§8; the info message
  `lt.epromo.basket_merged` lists what was already there). Read back every returned line and, if the basket
  holds more than you sent, `PUT` the full `line_items` list to make it exactly yours.
- **Quantities may be corrected** — raised to `minimum_quantity`, moved to the nearest step of
  `quantity_increment` (counted from the minimum when the minimum is off the step, §7) or clamped to the available stock. ePROMO returns the corrected `quantity` and a
  `messages[]` warning (`quantity_adjusted`, `quantity_increment_revised`) naming the requested and the set
  quantity. A line that cannot be ordered comes back as an `out_of_stock` / `item_unavailable` error.
  **A 200 does not mean every line was accepted as asked:** compare each returned line's `quantity` with
  what you sent before completing. A weighed line shows whole kg and carries its real weight as
  `lt.epromo.amount` (`10.08` while `quantity` is `10`); sending that `quantity` back unchanged keeps the
  stored weight.
- **`totals`** for a company: `subtotal`, `fulfillment` (delivery fee), `tax`, `lt.epromo.debt_cover_fee`
  (always listed, `0` unless the company is charged it — a company whose credit is blocked is, and the fee
  stays on later reads) and `total`. For a private address there is no `tax` line and a
  `lt.epromo.packaging_fee` line appears when charged. Either may also carry `lt.epromo.tare_fee` (deposit
  and crate fee) and `lt.epromo.reservation_fee` (when a line is sold by weight). A VAT-exempt EU company is
  quoted without VAT. Every entry other than `total` adds up to `total`; vendor lines carry a `display_text`.
- **`lt.epromo.vat_rate`** on each line is the VAT rate (percent) the line is taxed at.
  **VAT is totalled per rate, not per line:** the `tax` total is calculated once per rate on the
  order's net amounts (the delivery fee is taxed at 21%), so adding up per-line VAT can be a cent
  off. Use the rate to pick the matching purchase tax in your ERP and take the amount from the `tax`
  total; an ERP that rounds VAT per document (Odoo's *Round Globally*) matches to the cent.
- Update later with `PUT /checkout-sessions/{id}` (full-replace `line_items`); read it back with
  `GET /checkout-sessions/{id}`; abandon it with `POST /checkout-sessions/{id}/cancel`.

### Delivery slots

`fulfillment.methods[]` describes how the order ships. One checkout is one order with one delivery, so there
is one method and one group naming every line. For a company the slots are the days the **whole cart** can be
delivered on: lines belong to a **transport group** (a delivery class, e.g. dry vs. chilled), and a product
with a delivery profile can only come from a later day:

```json
"fulfillment": { "methods": [ {
  "id": "ship_b2b_W", "type": "shipping", "line_item_ids": ["li_P1002"],
  "groups": [ {
    "id": "grp_W", "line_item_ids": ["li_P1002"],
    "selected_option_id": "W|639193500000000000",
    "options": [
      { "id": "W|639193500000000000", "title": "2026-07-11 10:00 - 17:00",
        "description": "Cutoff 14:00; min order 50,00 EUR", "carrier": "ePromo",
        "earliest_fulfillment_time": "2026-07-11T07:00:00Z",
        "latest_fulfillment_time":   "2026-07-11T14:00:00Z",
        "totals": [ { "type": "total", "amount": 500, "currency": "EUR" } ] },
      { "id": "W|639195228000000000", "title": "2026-07-13 10:00 - 17:00", "…": "…" }
    ]
  } ]
} ] }
```

- The group's **`options[]`** are the selectable delivery slots (date window, `carrier`, and the slot's
  fee as a `totals` line of type `total`). **`selected_option_id`** is the slot currently set on the basket.
- When the website basket holds lines for different days (the e-shop shows them as separate baskets), only the
  days every line can take are offered and nothing is selected: pick one, and the whole cart moves to it. The ids
  are then `ship_b2b` / `grp_b2b`, and option ids name the baskets' groups together (e.g. `F+W|<ticks>`); treat
  all these ids as opaque: read them from the checkout and send them back.
- The baskets' transport groups are the POS's own and can combine (`WP`, `FPW`), so UCP never judges them by name:
  the days offered are those every basket can move to, and the pick moves them all. When the baskets still cannot
  be one delivery (they share no day, or the backend keeps them apart on the chosen one), the checkout offers no
  slot and carries the recoverable error `lt.epromo.separate_deliveries` naming each basket's lines, and completing
  is refused with the same code. Remove some lines and order them in a second checkout.
  A private address gets one method `ship_b2c` with group `grp_default` and no pre-selected slot — pick one.
- **To pick a slot**, `PUT` the checkout with the chosen option id — matched at any depth, so this minimal
  body works. An unknown id, or a day that would split the cart into separate deliveries again, answers with the
  warning `lt.epromo.fulfillment_option_not_found` and the cart keeps its day; sending back the option already
  selected changes nothing and carries no warning:

```js
await fetch(`https://ucp.epromo.lt/checkout-sessions/${id}`, {
  method: "PUT",
  headers: { ...ucpHeaders(), "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({ fulfillment: { selected_option_id: "W|639195228000000000" } }),
});
```

### Order minimums and delivery fees

Two root extensions tell you whether an order is placeable and what delivery costs — check them **before
completing**. For a company they name the cart's transport group (one entry, as the cart is one delivery):

```json
"lt.epromo.order_constraints": {
  "satisfied": true,
  "transport_groups": [ {
    "transport_group": "W",
    "minimum_order_amount": { "amount": 5000, "currency": "EUR" },
    "current_amount":       { "amount": 6000, "currency": "EUR" },
    "amount_remaining":     { "amount": 0,    "currency": "EUR" },
    "satisfied": true
  } ]
},
"lt.epromo.delivery_constraints": {
  "free": false,
  "transport_groups": [ {
    "transport_group": "W",
    "free_delivery_threshold": { "amount": 15000, "currency": "EUR" },
    "current_amount":          { "amount": 6000,  "currency": "EUR" },
    "amount_remaining":        { "amount": 9000,  "currency": "EUR" },
    "free": false
  } ]
}
```

- **`order_constraints`** — the minimum order. If `satisfied` is `false` the order cannot be completed;
  `amount_remaining` is how much more the buyer must add. A checkout is one order with one delivery, so a cart
  whose lines sit in baskets on different days is judged as the one basket they become once a day is chosen: one
  entry naming their groups together (e.g. `W+P`), the whole cart's amount against the strictest of the baskets'
  minimums and free-delivery thresholds, and one delivery fee in `totals`. Choosing the day replaces these with
  that basket's own figures. A private address gets the flat shape
  `{ satisfied, minimum_order_amount, current_amount, amount_remaining }`, and completing below the minimum
  is refused with `422 lt.epromo.min_order_not_met`.
- **`delivery_constraints`** — the free-delivery threshold. Below it you pay the `fulfillment` fee (the
  €5.00 line above); `amount_remaining` is how much more earns free delivery; once `free` is `true` the fee
  is dropped.
- Handle these as normal business state, not errors: show "add €X for free delivery" / "€X below the
  minimum order" from `amount_remaining`.

### Payment methods

`payment.instruments[]` lists what this buyer can pay with:

```json
"payment": { "instruments": [
  { "id": "inst_banklink", "handler_id": "epromo-seb-banklink", "type": "bank_link",
    "display": { "name": "SEB bank link" } },
  { "id": "inst_credit", "handler_id": "epromo-credit-account", "type": "credit_account",
    "display": { "name": "Pay with company credit account (settled on monthly invoice)",
                 "available": { "amount": 750000, "currency": "EUR" } } }
] }
```

- **`credit_account`** (companies) — pay on the company's ePROMO credit line, settled on the monthly
  invoice. It is offered when credit is not blocked and the remaining credit covers the order;
  `display.available` is the credit remaining, or `display.unlimited: true` for a company without a limit
  (§10). Completing is **immediate** — no redirect. This is the natural choice for an unattended ERP.
- **`bank_link`** (`epromo-seb-banklink`) — redirect the buyer to their bank to authorise. A private
  address always gets it; a company gets it when its contract allows. You cannot finish this headless.

### Complete — `POST /checkout-sessions/{id}/complete`

Complete with the chosen instrument (`selected: true` and its `handler_id`):

```js
const done = await fetch(`https://ucp.epromo.lt/checkout-sessions/${id}/complete`, {
  method: "POST",
  headers: { ...ucpHeaders(), "idempotency-key": crypto.randomUUID() },
  body: JSON.stringify({
    payment: { instruments: [ { id: "inst_credit", handler_id: "epromo-credit-account",
                                type: "credit_account", selected: true } ] },
  }),
}).then((r) => r.json());
```

**Credit account →** the order is placed at once:

```json
{ "status": "completed",
  "order": {
    "id": "a1b2c3d4-…",
    "permalink_url": "https://epromo.lt/profile/orders/a1b2c3d4-…",
    "lt.epromo.order_number": "ULT00012345"
  },
  "totals": [ /* …, { "type": "total", "amount": 7865 } */ ] }
```

`order.id` is the id for `GET /orders/{id}`; `permalink_url` opens it in the ePROMO portal;
`lt.epromo.order_number` is the human label (`U` + country + 8 digits for UCP orders).

**Bank link →** payment happens off-site at the buyer's bank, so completing does not finish the order:

```js
body: JSON.stringify({
  payment: { instruments: [ { id: "inst_banklink", handler_id: "epromo-seb-banklink", type: "bank_link",
                              selected: true, return_url: "https://erp.example.com/ucp/paid" } ] },
})
```

```json
{ "status": "requires_escalation",
  "continue_url": "https://…bank authorisation page…",
  "order": { "id": "a1b2c3d4-…", "permalink_url": "…", "lt.epromo.order_number": "ULT00012346" } }
```

1. **Send the buyer to `continue_url`** (the bank page). A headless ERP cannot do this itself — it must
   surface the URL to a person (e-mail, portal). This is why an unattended integration should prefer
   `credit_account`.
2. To bring the buyer back to *your* app afterwards, set `return_url` on the instrument — a **public
   `https`** URL (`http` and `localhost` are refused with `400`).
3. The order exists but is **confirmed only after authorisation**: `GET /orders/{id}` shows
   `lt.epromo.payment.status: "pending"` until the bank confirms, then `settled` (or `failed`). Meanwhile
   `GET /checkout-sessions/{id}` reports `status: "complete_in_progress"`.

**Statuses:** `incomplete` (quote; can be updated and completed), `completed`, `complete_in_progress`
(bank authorisation pending), `canceled`; `requires_escalation` appears only in the complete response.
Completing with something still missing is refused with that rule's code (`lt.epromo.min_order_not_met`,
`lt.epromo.min_quantity_not_met`, `lt.epromo.stale_checkout` when the basket no longer confirms) and the
session goes back to `incomplete` — fix it and complete again.

**Other answers to complete.** Read these before you retry — completing again blindly is how an order
gets placed twice:

- **`409 lt.epromo.quote_changed`** (severity `requires_buyer_review`) — the basket, a price or the total
  changed since you last read the checkout. Nothing was ordered: `GET` the checkout again, show it to the
  buyer and complete again.
- **`409 lt.epromo.context_mismatch`** — your token is now on a different delivery location or company
  than the one the checkout was created in (§6). Switch back to the checkout's context and complete, or
  start a new checkout. Creating a checkout from a `cart_id` answers the same when the cart was built in
  another context.
- **`409 lt.epromo.order_in_progress`** — another checkout of the same basket is being completed right now.
  The message names that checkout: `GET` it and follow its outcome instead of completing again.
- **`requires_escalation` with the warning `lt.epromo.payment_pending`** (severity `requires_buyer_input`) —
  the order was placed but could not be paid automatically (no bank link to pay with, not enough credit, or
  the credit booking failed); this can happen with a credit-account payment too. `continue_url` is then the
  order's page in the ePROMO portal: send the buyer there. The order exists — do not complete again.
- **`504 lt.epromo.order_submission_failed`** — nothing was ordered; it is safe to complete again.
- **`504 lt.epromo.order_outcome_unknown`** — the order may have been placed. `GET` the checkout (and the
  order, if it shows one) before trying again; do not complete again blindly.

## 10. Company credit — `GET /ucp/account/credit`

To budget before building a basket, a company context reads its credit line (needs
`lt.epromo.account.credit:read`):

```js
const credit = await fetch("https://ucp.epromo.lt/ucp/account/credit", {
  headers: { authorization: `Bearer ${access_token}`, "request-id": crypto.randomUUID() },
}).then((r) => r.json());
```

```json
{
  "credit_limit":     { "amount": 1000000, "currency": "EUR" },
  "credit_balance":   { "amount": 250000,  "currency": "EUR" },
  "credit_remaining": { "amount": 750000,  "currency": "EUR" },
  "credit_blocked": false,
  "debt_cover_percent": 0.00,
  "credit_unlimited": false
}
```

- Amounts are minor units (`1000000` = €10 000.00). `credit_remaining` is what is left to spend;
  `credit_balance` is currently owed.
- **`credit_unlimited: true`** means no limit is configured: the amounts then read `0`, and that is *not*
  "no credit" — credit orders of any size are accepted.
- **`credit_blocked: true`** bars credit purchases (e.g. overdue debt) — the `credit_account` method will
  not be offered at checkout.
- A private-address context is refused with `403 lt.epromo.context_unsupported`; a missing scope with
  `403 lt.epromo.insufficient_scope`; a user without the company's credit right with
  `403 lt.epromo.credit_not_permitted`. Over MCP: `get_account_credit` (§13).

## 11. Wishlist — `/ucp/wishlist`

The buyer's storefront heart list — the same list epromo.lt shows, read and changed over the API, so an
agent can show what the buyer saved, save a product for later or build a basket from it. It follows the
**active context** (§6): one list for all of the buyer's private addresses, and one per
company delivery location (an address and its activity). Switch the context to reach another list. Each buyer has their own lists.

It needs a linked buyer with the `dev.ucp.shopping.cart:manage` scope. The profile advertises it as
`lt.epromo.ucp.wishlist` (named after the sandbox host there), with the routes in its `config.operations`.

| Method | Path | |
|---|---|---|
| `GET` | `/ucp/wishlist?cursor=&limit=` | One page of the list (default 20, at most 100) |
| `POST` | `/ucp/wishlist/items` `{ "product_id": "…" }` | Save a product; saving one already there changes nothing |
| `DELETE` | `/ucp/wishlist/items/{product_id}` | Remove it; removing one that is not there changes nothing |

```js
const base = "https://ucp.epromo.lt";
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
    { "type": "warning", "code": "lt.epromo.wishlist_item_unavailable", "content": "Not sold in the active context: D100001." }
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
- **Errors:** A missing or expired token is refused with `401 invalid_token`. A token without `dev.ucp.shopping.cart:manage`
  gets `403 insufficient_scope`; a company context the buyer no longer holds `401 lt.epromo.context_revoked`; a missing `product_id` `400 invalid_request`.
  Over MCP: `get_wishlist`, `add_to_wishlist`, `remove_from_wishlist` (§13).

## 12. Order status — `GET /orders/{id}`

Use the **`order.id`** from the complete response (§9), not the checkout id, exactly as given: order ids
are opaque strings, so never build one from a storefront link or parse it. Needs
`dev.ucp.shopping.order:read`. Standard UCP order shape plus `lt.epromo.order_number` and
`lt.epromo.payment`:

```js
const order = await fetch(`https://ucp.epromo.lt/orders/${orderId}`, {
  headers: { authorization: `Bearer ${access_token}`, "request-id": crypto.randomUUID(),
             "ucp-agent": `profile="http://localhost:3000/.well-known/ucp"` },
}).then((r) => r.json());
```

```json
{
  "ucp": { "version": "2026-08-25" },
  "id": "a1b2c3d4-…",
  "checkout_id": "1a2b3c4d-…",
  "permalink_url": "https://epromo.lt/profile/orders/a1b2c3d4-…",
  "line_items": [
    { "id": "li_7f3e…", "item": { "id": "P1002", "title": "Instant coffee, 200 g", "price": 500 },
      "quantity": { "total": 6, "fulfilled": 0 },
      "totals": [ { "type": "subtotal", "amount": 3000, "currency": "EUR" } ],
      "status": "processing", "lt.epromo.vat_rate": 21 }
  ],
  "fulfillment": {
    "expectations": [
      { "id": "exp_…", "line_items": [ { "id": "li_7f3e…", "quantity": 6 } ],
        "method_type": "shipping", "destination": { "address_country": "LT" },
        "fulfillable_on": "2026-07-13T07:00:00" }
    ],
    "events": []
  },
  "adjustments": [],
  "currency": "EUR",
  "totals": [
    { "type": "subtotal",    "amount": 3000, "currency": "EUR" },
    { "type": "fulfillment", "amount": 500,  "currency": "EUR" },
    { "type": "tax",         "amount": 735,  "currency": "EUR" },
    { "type": "total",       "amount": 4235, "currency": "EUR" }
  ],
  "lt.epromo.order_number": "ULT00012345",
  "lt.epromo.payment": { "status": "settled", "settled_at": "2026-07-09T14:30:06" }
}
```

- **Line status and progress** — each line has a `status` (`processing`, `partial`, `fulfilled`,
  `removed`) and `quantity: { total, fulfilled }`. Order line ids are not the checkout's: match lines by
  `item.id`.
- **`fulfillment.expectations[]`** — planned deliveries with a `fulfillable_on` date and destination.
  `events[]` is reserved for pick/ship/deliver events and is empty today.
- **`lt.epromo.payment.status`** — `settled` / `pending` / `failed` / `refunded`; `settled_at` when paid
  (a credit order settles immediately; a bank-link order settles after the buyer authorises).
- **`lt.epromo.order_number`** is the human label; **`permalink_url`** opens the order in the portal.
- **`lt.epromo.vat_rate`** on each line is the rate stored on the order line — the one on ePROMO's invoice
  (`0` for a VAT-exempt EU company). A weighed line also carries `lt.epromo.amount`, the weight ordered,
  and once picked `lt.epromo.fulfilled_amount`, the weight supplied.

If you don't serve a UCP profile (§5), this endpoint is how you learn an order's fate — poll it until
`lt.epromo.payment.status` leaves `pending` and watch the line statuses. With a profile, ePROMO pushes
every change as a webhook instead (below).

### Order webhooks — pushed instead of polled

Instead of polling, your system can have every change to its orders pushed to it. ePROMO sends them to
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

ePROMO reads the profile once per order, when the order is placed. Your account link must also carry the
`dev.ucp.shopping.order:read` scope. A link without that scope, a profile or `webhook_url` on localhost, a
private address or plain http, a redirect, or a profile without `webhook_url` means no webhooks for that
order — `GET /orders/{id}` still works.

**2. What arrives.** A `POST` whose body is the **full order**, exactly what `GET /orders/{id}` returns,
plus `event_id` and `created_time`. The first is sent when the order is placed ("order created"); after that
one is sent whenever the order changes — a line delivered or removed, the payment settled — each again the
full order, never a delta, usually within a minute of the change. Once every line is `fulfilled` or `removed`
and the payment is no longer `pending`, the order is final and nothing more is sent (and in any case not
after 30 days).

```
POST /ucp/webhooks/orders HTTP/1.1
Content-Type: application/json
UCP-Agent: profile="https://ucp.epromo.lt/.well-known/ucp"
Webhook-Id: evt_3f6c…
Webhook-Timestamp: 1792000000
Idempotency-Key: evt_3f6c…
Content-Digest: sha-256=:X48E9q…:
Signature-Input: sig1=("@method" "@authority" "@path" "content-digest" "content-type" "ucp-agent" "idempotency-key");created=1792000000;keyid="…"
Signature: sig1=:MEUCIQ…:

{"ucp":{"version":"2026-08-25"},"id":"a1b2c3d4-…","checkout_id":"…","line_items":[…],"totals":[…],"lt.epromo.order_number":"ULT00012345",…,"event_id":"evt_3f6c…","created_time":"2026-10-14T10:00:00Z"}
```

**3. Verify before you trust it** (UCP Message Signatures, RFC 9421):

1. `Content-Digest` equals `sha-256` of the raw body bytes.
2. `UCP-Agent` is ePROMO's profile, `https://ucp.epromo.lt/.well-known/ucp` (in the sandbox, the sandbox host's profile).
3. `Signature-Input` covers at least `@method`, `@authority`, `@path`, `content-digest` and `content-type`
   (and `ucp-agent`), and `created` is within a few minutes of now.
4. The signature verifies (ES256, raw `r‖s`) with the key whose `kid` equals `keyid` in the `keys` of
   ePROMO's `/.well-known/ucp`. Cache the keys; fetch them again when a `keyid` is unknown (key rotation).
5. The order `id` is one of yours.

**4. Answer fast, process later.** Reply `2xx` as soon as the request is verified. Anything else, or no
answer within 30 s, is retried after 10 s, 30 s, 2 min, 10 min and 1 h — the same event, same `Webhook-Id`
and body, signed again — and then dropped. Delivery is at least once: store `Webhook-Id` and ignore one you
have seen, and do not let an event with an older `created_time` overwrite a newer one. `GET /orders/{id}`
stays your reconciliation.

## 13. MCP — the same API for chat agents

An ERP integration uses REST and can skip this section. The same capabilities are served as an **MCP
server** at `POST /mcp` (Streamable HTTP, JSON-RPC 2.0, MCP protocol version `2025-06-18`), one tool per
operation. A buyer connects a chat agent to it, signs in to their ePROMO account once, and from then on the
agent searches, builds baskets and places orders **on that account** — a company buys at its contract
prices and completes on its credit account, a private buyer pays by bank link — with the buyer confirming
each step in the chat.

- `initialize` returns an `Mcp-Session-Id` header (send it back on later calls) and `instructions` that
  tell the agent how to shop here. Only `POST` is served: there is no server-push stream (`GET /mcp` is
  `405`). One message per request (JSON-RPC batches are refused).
- **ePROMO has no anonymous access, so the very first `initialize` already answers `401`** with a
  `WWW-Authenticate: Bearer realm="ucp", resource_metadata="…/.well-known/oauth-protected-resource/mcp"`
  header. That document names this host as the OAuth authorization server (`/.well-known/oauth-authorization-server`:
  PKCE, refresh tokens, the Device Authorization Grant). This is the standard **MCP authorization flow**:
  the agent discovers it, opens the ePROMO login in the browser and keeps the token, refreshing it as
  needed. A linked MCP call is identified by its token — no `UCP-Agent` header is involved.
- `tools/call` arguments: an optional `meta` (`ucp-agent: { profile, version }` and, on writes,
  `idempotency-key`) plus the UCP payload under its own key (`catalog`, `cart`, `checkout`); tools on an
  existing resource take a top-level `id`.
- The result is the UCP body in `result.structuredContent` (mirrored as text in `result.content`). A
  business outcome (not found, a refused line, a missing slot, or an order ePROMO refused — code
  `lt.epromo.backend_rejected`) is the UCP envelope with `result.isError: true`; a protocol failure
  (expired token, missing scope, idempotency conflict, rate limit) is a JSON-RPC error `-32000` with
  `error.data.code` (`invalid_token`, `insufficient_scope`, `idempotency_conflict`, `rate_limited`).
  `lookup_catalog` with more than 1000 ids is a JSON-RPC error `-32602`.

| Tool | REST equivalent | Notes |
|---|---|---|
| `search_catalog`, `lookup_catalog`, `get_product` | `/catalog/*` | |
| `create_cart`, `get_cart`, `update_cart`, `cancel_cart` | `/carts` | `idempotency-key` optional |
| `create_checkout`, `get_checkout`, `update_checkout` | `/checkout-sessions` | `idempotency-key` optional on writes |
| `complete_checkout`, `cancel_checkout` | `.../complete`, `.../cancel` | `idempotency-key` **required** |
| `get_order` | `/orders/{id}` | |
| `get_account` | `/ucp/identity/userinfo` | the signed-in buyer and the active context |
| `list_contexts` | `/ucp/identity/contexts` | optional `query` (text) and `type` (`b2b` / `b2c`) filters |
| `switch_context` | `/ucp/identity/switch-context` | `context_id`; changes the context of the agent's own sign-in |
| `get_account_credit` | `/ucp/account/credit` | company contexts (§10) |
| `get_wishlist`, `add_to_wishlist`, `remove_from_wishlist` | `/ucp/wishlist` | the active context's list (§11); `product_id`; `remove_from_wishlist` is marked destructive |

```json
{ "jsonrpc": "2.0", "id": 1, "method": "tools/call",
  "params": { "name": "create_checkout",
              "arguments": { "meta": { "idempotency-key": "6c1f…" },
                             "checkout": { "line_items": [ { "item": { "id": "P1002" }, "quantity": 6 } ] } } } }
```

**Contexts over MCP.** `switch_context` moves the agent's **own** sign-in to another delivery location —
there is no new token to handle, unlike REST (§6); success answers `status: "switched"`. A checkout is
completed in the context it was created in: after a switch, completing an earlier checkout (or creating one
from an earlier cart) answers `lt.epromo.context_mismatch` (§9). Switch first, then build the basket — or
switch back to complete it. A
location the buyer has not pre-approved answers `status: "consent_required"` with an absolute
`consent_url`: the buyer opens it, signs in and approves, and the switch is applied (call `list_contexts`
to confirm).

## 14. Connecting a chat agent

The buyer adds the MCP server URL to their agent and signs in to their ePROMO account once; from then on
the agent searches, builds baskets and places orders on that account, confirming each step in the chat.
A page for buyers explaining this is at `/docs` on the UCP host (`https://ucp.epromo.lt/docs`) — link to it
from your own help pages.

**What you need from us — usually nothing.** The authorization server accepts **OAuth Client ID Metadata
Documents** (`client_id_metadata_document_supported: true` in `/.well-known/oauth-authorization-server`):
an agent that supports them identifies itself with the https URL of a JSON document it publishes — Claude
Code uses `https://claude.ai/oauth/claude-code-client-metadata`, VS Code
`https://vscode.dev/oauth/client-metadata.json` — and needs no client registered with us. ePROMO fetches
that document from the agent's own domain, and the login and consent screens name the agent with that
domain, e.g. **"Claude Code (claude.ai)"**, so the buyer can see who is asking for access. Desktop agents
that receive the login on `localhost` may use any port.

**If your agent asks for a client ID** (it does not support metadata documents), ask **andrius.st@sanitex.eu**
for one: send the agent's OAuth callback URL — the agent's documentation lists it (at the time of writing
Claude uses `https://claude.ai/api/mcp/auth_callback`, ChatGPT
`https://chatgpt.com/connector_platform_oauth_redirect`) — and you get back a `client_id` (public / PKCE,
no secret) to paste into the agent. A token you obtained yourself with the Device Authorization Grant (§4)
works too. Anonymous dynamic client registration (RFC 7591) is not offered. Either way every user of the
agent links their **own** ePROMO account; the client only identifies the agent product.

**In the sandbox:** cloud agents (claude.ai, ChatGPT) connect from their provider's servers, which may not
reach the sandbox. Test with a desktop or command-line agent (Claude Code, VS Code, Codex) and the sandbox
MCP address you were given; the production URL works from anywhere.

**Claude (claude.ai, Claude Desktop)** — Settings → Connectors → Add custom connector → name "ePROMO",
remote MCP server URL `https://ucp.epromo.lt/mcp` → Connect → the ePROMO login opens → sign in (a company
user picks the company; a private buyer just signs in) → enable the connector in a chat. Only if Claude asks
for an OAuth client ID (Advanced settings), paste the one we registered for Claude and leave the secret
empty. Then ask in plain language: "find ground coffee on ePROMO and put six packs in my basket", "what is
the total with delivery on Thursday?", "place the order on the company account". Claude asks for
confirmation before every tool that changes something (cart, checkout, complete).

**Claude Code**

```bash
claude mcp add --transport http epromo https://ucp.epromo.lt/mcp
```

Then run `/mcp` inside a session and authenticate — the browser login is the same as above, and no client
ID is needed: Claude Code identifies itself with its metadata document. An older Claude Code that tries to
register its own OAuth client instead (which this host does not allow) can be given a token from the Device
Authorization Grant:

```bash
claude mcp add --transport http epromo https://ucp.epromo.lt/mcp --header "Authorization: Bearer <token>"
```

**VS Code** — Command palette → **MCP: Add Server** → HTTP → `https://ucp.epromo.lt/mcp`, name it
`epromo`. On first use VS Code opens the ePROMO login; it identifies itself with its metadata document, so
no client ID is needed.

**ChatGPT** — Settings → Connectors → Create (requires developer mode): MCP server URL
`https://ucp.epromo.lt/mcp`, authentication **OAuth** → Create → Connect and sign in. If it asks for an
OAuth client ID, paste the one we registered for ChatGPT (no secret). Enable the connector in a chat the
same way as any other.

**Codex CLI**

```toml
# ~/.codex/config.toml
[mcp_servers.epromo]
url = "https://ucp.epromo.lt/mcp"
bearer_token_env_var = "EPROMO_UCP_TOKEN"   # a token from the Device Authorization Grant (§4)
```

Where your Codex version accepts a pre-registered client id, `codex mcp add epromo --url https://ucp.epromo.lt/mcp`
followed by `codex mcp login epromo` runs the browser login instead of a static token.

The agent reads the same UCP bodies an ERP does — line items, `totals[]`, delivery slots to pick a day,
and `messages[]` blockers telling it what a checkout still needs — and asks before every tool that changes
something. Completing on a **credit account** places the order at once and returns its number; **bank
link** returns a `continue_url` the buyer opens to pay. Use the sandbox MCP address with your sandbox
account to try it out first. Agent menus are described as of October 2026 — menus move, the flow does not.

## 15. Testing checklist

1. Read the sandbox discovery profile; confirm the capabilities and their names.
2. Sign in with your sandbox account (browser or device grant); refresh once and store the new refresh token.
3. List your contexts and switch to the delivery location you will order for; use the token the switch returns.
4. Search and look up products; note `minimum_quantity`, `quantity_increment` and availability, and leave out
   variants with `metadata.order_through_manager` (ordered only through the account manager).
5. Create a checkout and read every line's returned `quantity` and the `messages[]` warnings; `PUT` the
   full line list if the basket held more than you sent.
   Map each line's `vat_rate` to a purchase tax in your ERP and check its VAT equals the `tax` total.
6. Pick a delivery slot and check `order_constraints` (minimum order) and `delivery_constraints` (fee).
7. Only when you test ordering: complete on the credit account, then read the order with `GET /orders/{id}`.
   Remember sandbox stock resets only overnight.
8. Optional, order webhooks: serve your profile with `webhook_url` (§12), place an order, verify the
   signature of the webhook that arrives, answer `2xx`, and check a redelivered `Webhook-Id` is ignored.
9. Optional, wishlist: save a product (`POST /ucp/wishlist/items`), read the list back, switch context and
   see that context's own list, then remove the product. Check the website shows the same list.
