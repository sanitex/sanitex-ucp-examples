// Centralised runtime configuration. Shared values (base URL, redirect URI,
// agent profile, session secret) come from the environment; per-store values
// (discovery URL, OAuth client id, scopes) are resolved by storeConfig().
//
// Shared values have local-development fallbacks so the project builds and
// boots with nothing set. Discovery defaults to each merchant's production
// profile. There is no built-in OAuth client: the merchant registers one for
// your redirect URI and profile URL (UCP_CLIENT_ID / OFFICEDAY_UCP_CLIENT_ID),
// and signing in without one fails with a message saying so.

import { STORES, type StoreKey, type StoreMeta, storeHref } from "@/lib/stores";

function required(name: string, fallback?: string): string {
  const v = process.env[name] ?? fallback;
  if (!v) {
    throw new Error(`Missing required environment variable: ${name}`);
  }
  return v;
}

export const env = {
  redirectUri: required("UCP_REDIRECT_URI", "http://localhost:3000/callback"),
  agentProfile: required(
    "UCP_AGENT_PROFILE",
    "http://localhost:3000/.well-known/ucp",
  ),
  appBaseUrl: required("APP_BASE_URL", "http://localhost:3000"),
  sessionSecret: required(
    "SESSION_SECRET",
    "dev-only-insecure-secret-change-me-please-32bytes-minimum",
  ),
};

export const isLocalDeployment = /localhost|127\.0\.0\.1/.test(env.appBaseUrl);

// ─── Per-store OAuth clients ────────────────────────────────────────────────
// All PUBLIC PKCE clients (token_endpoint_auth_method: none) — not secrets.

// Production profiles; a sandbox address comes with sandbox access.
const EPROMO_DEFAULT_DISCOVERY = "https://ucp.epromo.lt/.well-known/ucp";
const OFFICEDAY_DEFAULT_DISCOVERY = "https://ucp.officeday.lt/.well-known/ucp";

const SHOPPING_SCOPES = [
  "dev.ucp.shopping.catalog.search:read",
  "dev.ucp.shopping.catalog.lookup:read",
  "dev.ucp.shopping.cart:manage",
  "dev.ucp.shopping.checkout:manage",
  "dev.ucp.shopping.order:read",
  "dev.ucp.shopping.order:manage",
];

export interface StoreConfig extends StoreMeta {
  discoveryUrl: string;
  clientId: string;
  redirectUri: string;
  agentProfile: string;
  scopes: string[];
  /** Space-separated scope string sent at authorization time. */
  scope: string;
  /** Build an in-store URL, e.g. store.href("/cart") → "/officeday/cart". */
  href: (path?: string) => string;
}

function build(key: StoreKey, opts: {
  discoveryUrl: string;
  clientId: string;
  redirectUri?: string;
  agentProfile?: string;
  vendorScopes: string[];
}): StoreConfig {
  const meta = STORES[key];
  const scopes = [...SHOPPING_SCOPES, ...opts.vendorScopes];
  return {
    ...meta,
    discoveryUrl: opts.discoveryUrl,
    clientId: opts.clientId,
    redirectUri: opts.redirectUri ?? env.redirectUri,
    agentProfile: opts.agentProfile ?? env.agentProfile,
    scopes,
    scope: scopes.join(" "),
    href: (path = "/") => storeHref(key, path),
  };
}

const CONFIGS: Record<StoreKey, StoreConfig> = {
  epromo: build("epromo", {
    discoveryUrl: required("UCP_DISCOVERY_URL", EPROMO_DEFAULT_DISCOVERY),
    clientId: process.env.UCP_CLIENT_ID ?? "",
    vendorScopes: [
      "lt.epromo.profile:read",
      "lt.epromo.address:read",
      "lt.epromo.account.credit:read",
    ],
  }),
  officeday: build("officeday", {
    discoveryUrl: required("OFFICEDAY_UCP_DISCOVERY_URL", OFFICEDAY_DEFAULT_DISCOVERY),
    clientId: process.env.OFFICEDAY_UCP_CLIENT_ID ?? "",
    // Both registrations share the app's /callback and /.well-known/ucp, so
    // these default to the shared values; override only if Officeday registers
    // the client with different URLs.
    redirectUri: process.env.OFFICEDAY_UCP_REDIRECT_URI,
    agentProfile: process.env.OFFICEDAY_UCP_AGENT_PROFILE,
    vendorScopes: ["lt.officeday.profile:read", "lt.officeday.address:read"],
  }),
};

export function storeConfig(key: StoreKey): StoreConfig {
  return CONFIGS[key];
}

export function allStoreConfigs(): StoreConfig[] {
  return Object.values(CONFIGS);
}

// Default localization context sent on catalog/cart/checkout requests.
export const DEFAULT_CONTEXT = {
  address_country: "LT",
  language: "lt",
  currency: "EUR",
} as const;
