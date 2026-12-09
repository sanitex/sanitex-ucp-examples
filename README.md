# ePROMO & Officeday UCP — integration guides and examples

Reference material for integrating with **ePROMO** and **Officeday** over the **Universal Commerce
Protocol (UCP)** — two standalone integration guides plus two complete, runnable example integrations.

UCP is an open standard that lets a merchant publish a machine-readable profile of what it can do — its
capabilities (`catalog`, `cart`, `checkout`, `order`, `identity`…), endpoints, payment handlers and
OAuth scopes — at `/.well-known/ucp`. It is plain REST (and MCP for chat agents) built on existing
standards (OAuth 2.0, PKCE, JSON Schema). Both shops expose their catalogue, contract pricing, checkout
and orders through it, so your ERP, storefront or AI agent can read the live catalogue with the buyer's
own pricing and place and track real orders over a stable, self-describing API.

| | ePROMO (Horeca wholesale) | Officeday (office supplies) |
|---|---|---|
| Live profile (production) | https://ucp.epromo.lt/.well-known/ucp | https://ucp.officeday.lt/.well-known/ucp |
| Sandbox (testing) | on request, see [Getting access](#getting-access) | on request, see [Getting access](#getting-access) |
| Access | sign-in required for everything | guests may browse and build baskets |

UCP version served: `2026-08-25` (`2026-04-08` still accepted). Spec and docs: https://ucp.dev ·
Standard repository: https://github.com/Universal-Commerce-Protocol/ucp

## Start here

1. **Ask for access.** Email **andrius.st@sanitex.eu** for sandbox access and an OAuth client
   ([what to send](#getting-access)). Signing in needs a client id: ePROMO asks for a sign-in on every
   call, Officeday on anything beyond guest shopping.
2. **Read the guide for your shop**: [ePROMO](docs/epromo-integration-guide.md) or
   [Officeday](docs/officeday-integration-guide.md).
3. **Run an example against the sandbox** ([Quick start](#quick-start)). Ask for a production client
   when you are ready to go live.

---

## What's here

| Path | What it is |
|------|------------|
| [`docs/epromo-integration-guide.md`](docs/epromo-integration-guide.md) | **The ePROMO integration guide.** Standalone, from scratch: environments, OAuth (authorization code + PKCE **and** the headless Device Grant), refresh-token rotation, buying contexts, catalogue, checkout, company credit, the wishlist, order tracking, and the same API over **MCP** for chat agents (Claude, ChatGPT, Codex, VS Code) — with runnable request/response examples. |
| [`docs/officeday-integration-guide.md`](docs/officeday-integration-guide.md) | **The Officeday integration guide.** Same structure, same depth, for Officeday: adds guest shopping, discount codes, delivery-day choice and the storefront handoff. |
| [`web-example/`](web-example/README.md) | A **buyer storefront** built on UCP — Next.js 15 / TypeScript / Tailwind. Browse, cart, checkout, save to a wishlist, track orders, where every product, price and order comes from the merchant. Shows the browser (PKCE) flow end-to-end and serves **both merchants from one app**: ePROMO at `/epromo` (sign-in required) and Officeday at `/officeday` (guest shopping, discount codes, delivery-day choice, storefront handoff). |
| [`odoo-plugin/`](odoo-plugin/README.md) | An **ERP integration** — two Odoo modules (Odoo 13, 16, 18 and 19) that pull ePROMO's catalogue into native purchase orders, check out on a B2B credit account, and reorder low stock nightly. The same modules clients install in their own Odoo and order with in production. Ships a dependency-light, portable UCP client you can lift into any system. Each Odoo version has a step-by-step user guide in [`odoo-plugin/docs`](odoo-plugin/docs). |

Each guide is self-contained — read the one for the shop you buy from. The two examples are independent —
pick the one closest to what you are building. Both need an OAuth client id the merchant registers for
you (see [Getting access](#getting-access)).

---

## Quick start

Read the guide for your shop first — it explains the protocol and the auth model the examples assume. Then
run whichever example fits. Both talk to **production** unless you give them the sandbox address from your
access email.

**Storefront (Next.js):**

```bash
cd web-example
cp .env.example .env              # UCP_CLIENT_ID / OFFICEDAY_UCP_CLIENT_ID; for the sandbox also
                                  # UCP_DISCOVERY_URL / OFFICEDAY_UCP_DISCOVERY_URL
docker compose up --build        # → http://localhost:3000  (pick ePROMO or Officeday)
```

**Odoo ERP integration (ePROMO):**

```bash
cd odoo-plugin
cat > .env <<'EOF'
EPROMO_CLIENT_ID=reg_...
EPROMO_BASE_URL=                 # the sandbox address you were given; empty = production
EOF
docker compose up                # → http://localhost:8070  (login: admin / admin)
```

Each example's README covers Node-vs-Docker options, configuration and the design notes worth knowing
before you adapt it.

---

## The things that bite everyone (covered in every example)

- **Read each merchant's `/.well-known/ucp` instead of assuming.** ePROMO has no anonymous access — the
  catalogue is personalised (contract pricing, gated stock) and orders act on a real account, so every
  call needs an OAuth bearer token. Officeday allows guest browsing and guest carts, and hands the buyer
  off to its own checkout to finish.
- **Refresh tokens rotate and are single-use** — each refresh (and each context switch) returns a new
  refresh token and retires the old one; reusing a consumed one revokes the whole sign-in. Persist the
  latest, serialise refreshes, and only refresh where you can durably store the result.
- **Contexts** — prices, assortment and availability depend on *which company or delivery address you
  buy for*. A B2B buyer usually has several; your token is bound to one, and you switch context (getting
  a fresh token) per location.
- **Quantities come back revised.** Officeday rounds a line to its minimum and box size and says so in
  `messages[]`; ePROMO clamps to stock and expects you to respect `minimum_quantity` and
  `quantity_increment` yourself. A `200` is not "accepted as sent" — compare the returned quantities.
- **An ePROMO company checkout is the channel's standing basket** — creating one from line items adds
  to whatever is already in it. `PUT` the full line list to make it exactly yours.
- **Money is in minor units**, and UCP deliberately uses different money shapes in different capabilities
  — follow each schema rather than normalising to one type.
- **Idempotency keys** on writes make retries safe — one fresh key per logical operation, reused
  verbatim on retry.

All of the above are explained in the guides and demonstrated, in working code, in the examples.

---

## Getting access

Write to **andrius.st@sanitex.eu** and say:

- **Who you are**: your company and a contact person.
- **Which shop**: ePROMO, Officeday or both.
- **Which environment**: start with the **sandbox**. You get a sandbox account, the sandbox addresses and a
  sandbox client, to test without real orders. Ask for production when you go live: a client id works
  only in the environment it was issued for.
- **Your redirect (callback) URI and profile URL** (your `UCP-Agent` identity) for each client; see §4 of
  either guide. For the examples, send exactly these, as the merchant checks them character for character:

  | Example | Redirect URI | Profile URL |
  |---|---|---|
  | Storefront (`web-example`) | `http://localhost:3000/callback` | `http://localhost:3000/.well-known/ucp` |
  | Odoo (`odoo-plugin`, ePROMO only) | `http://localhost:8070/ucp/epromo/callback` | `http://localhost:8070/.well-known/ucp` |

You get back a `client_id` per client: a public PKCE client, there is no secret.

Chat agents that support OAuth client ID metadata documents (Claude Code, VS Code) need no registration at
all — see §14 of either guide.

## License

The Odoo modules in [`odoo-plugin/`](odoo-plugin) are LGPL-3 (see their manifests); everything else is MIT
([`LICENSE`](LICENSE)).
