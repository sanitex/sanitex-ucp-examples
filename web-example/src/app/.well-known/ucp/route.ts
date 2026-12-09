import { NextResponse } from "next/server";
import { allStoreConfigs, env } from "@/lib/ucp/env";

// GET /.well-known/ucp — the buyer-platform profile we advertise via the
// UCP-Agent header. Every merchant this example fronts (ePromo, Officeday) has
// registered THIS URL as our profile, so it is shared: identity_linking lists
// one declaration per registered client. We authenticate with OAuth bearer
// tokens (not RFC 9421 signatures), so keys is empty.
export async function GET() {
  const body = {
    // Signing keys (JWK Set) — top-level sibling of `ucp` per the spec; empty, bearer auth.
    keys: [],
    ucp: {
      version: "2026-04-08",
      // We consume the merchants' shopping services as a buyer platform/agent.
      services: {},
      capabilities: {
        "dev.ucp.shopping.catalog.search": [{ version: "2026-04-08" }],
        "dev.ucp.shopping.catalog.lookup": [{ version: "2026-04-08" }],
        "dev.ucp.shopping.cart": [{ version: "2026-04-08" }],
        "dev.ucp.shopping.checkout": [{ version: "2026-04-08" }],
        "dev.ucp.shopping.fulfillment": [{ version: "2026-04-08" }],
        "dev.ucp.shopping.discount": [{ version: "2026-04-08" }],
        "dev.ucp.shopping.order": [{ version: "2026-04-08" }],
        "dev.ucp.common.identity_linking": allStoreConfigs().map((store) => ({
          version: "2026-04-08",
          config: {
            // Which merchant this client is registered with.
            merchant: store.discoveryUrl,
            client_id: store.clientId,
            redirect_uris: [store.redirectUri],
            scopes: store.scopes,
            token_endpoint_auth_method: "none",
          },
        })),
      },
      payment_handlers: {},
      platform: {
        name: "UCP Example Store",
        description:
          "Example storefront demonstrating a buyer platform built on ePromo and Officeday UCP.",
        homepage: env.appBaseUrl,
        stores: allStoreConfigs().map((s) => `${env.appBaseUrl}${s.href("/")}`),
      },
    },
  };

  return NextResponse.json(body, {
    headers: { "Cache-Control": "public, max-age=300" },
  });
}
