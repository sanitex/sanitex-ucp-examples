// UCP service + OAuth discovery, with in-memory caching PER STORE.
//
// 1. GET {store.discoveryUrl} → the merchant's UCP profile (services,
//    capabilities, payment_handlers, keys).
// 2. From services["dev.ucp.shopping"][transport=rest].endpoint we derive the
//    REST base URL and the issuer origin.
// 3. RFC 8414: GET {issuer}/.well-known/oauth-authorization-server for the
//    OAuth endpoints (authorize/token/revoke/userinfo).

import type { StoreKey } from "@/lib/stores";
import type { StoreConfig } from "./env";

export interface UcpProfile {
  ucp: {
    version: string;
    services: Record<
      string,
      { version: string; transport: string; endpoint: string; schema?: string }[]
    >;
    capabilities: Record<string, { version: string; spec?: string; schema?: string }[]>;
    payment_handlers?: Record<
      string,
      {
        id: string;
        version: string;
        available_instruments?: { type: string; constraints?: Record<string, unknown> }[];
      }[]
    >;
  };
  /** Signing keys (JWK Set). */
  keys?: unknown[];
}

export interface OAuthMetadata {
  issuer: string;
  authorization_endpoint: string;
  token_endpoint: string;
  revocation_endpoint?: string;
  introspection_endpoint?: string;
  userinfo_endpoint?: string;
  jwks_uri?: string;
  scopes_supported?: string[];
  code_challenge_methods_supported?: string[];
  token_endpoint_auth_methods_supported?: string[];
}

interface Cached<T> {
  value: T;
  expiresAt: number;
}

const TTL_MS = 5 * 60 * 1000;
const profileCache = new Map<StoreKey, Cached<UcpProfile>>();
const oauthCache = new Map<StoreKey, Cached<OAuthMetadata>>();

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url, {
    headers: { Accept: "application/json" },
    // Discovery docs are cacheable; let Next cache for the TTL too.
    next: { revalidate: 300 },
    // Bounded like every other upstream call — a hung discovery fetch would
    // otherwise stall every render that needs the shopping base URL.
    signal: AbortSignal.timeout(10_000),
  });
  if (!res.ok) {
    throw new Error(`Discovery fetch failed: ${url} → ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function getUcpProfile(store: StoreConfig): Promise<UcpProfile> {
  const now = Date.now();
  const hit = profileCache.get(store.key);
  if (hit && hit.expiresAt > now) return hit.value;
  const value = await fetchJson<UcpProfile>(store.discoveryUrl);
  profileCache.set(store.key, { value, expiresAt: now + TTL_MS });
  return value;
}

/** REST base URL for the shopping service (e.g. https://ucp.epromo.lt). */
export async function getShoppingBaseUrl(store: StoreConfig): Promise<string> {
  const profile = await getUcpProfile(store);
  const rest = profile.ucp.services["dev.ucp.shopping"]?.find(
    (s) => s.transport === "rest",
  );
  if (!rest?.endpoint) {
    throw new Error(`${store.brand} profile does not advertise a REST shopping endpoint`);
  }
  return rest.endpoint.replace(/\/$/, "");
}

export async function getOAuthMetadata(store: StoreConfig): Promise<OAuthMetadata> {
  const now = Date.now();
  const hit = oauthCache.get(store.key);
  if (hit && hit.expiresAt > now) return hit.value;
  const base = await getShoppingBaseUrl(store);
  const metadataUrl = new URL(
    "/.well-known/oauth-authorization-server",
    base,
  ).toString();
  const value = await fetchJson<OAuthMetadata>(metadataUrl);
  oauthCache.set(store.key, { value, expiresAt: now + TTL_MS });
  return value;
}

/**
 * Whether the profile advertises a vendor capability by its suffix (e.g. "wishlist"). Vendor names carry the
 * host's reverse-DNS prefix (`lt.epromo.ucp.wishlist`, `lt.officeday.ucp.wishlist`), so match the ending.
 * A merchant can switch a capability off; the profile is what says it is there.
 */
export async function offersVendorCapability(store: StoreConfig, suffix: string): Promise<boolean> {
  const profile = await getUcpProfile(store);
  return Object.keys(profile.ucp.capabilities ?? {}).some((key) => key.endsWith(`.${suffix}`));
}

/** Payment handlers the merchant advertises in its profile. */
export async function getPaymentHandlers(store: StoreConfig) {
  const profile = await getUcpProfile(store);
  return profile.ucp.payment_handlers ?? {};
}
