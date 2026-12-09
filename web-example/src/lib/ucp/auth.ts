// OAuth 2.0 Authorization Code + PKCE (S256) against the merchant's identity
// service. Public client (token_endpoint_auth_method = "none"): no client
// secret, PKCE is the proof-of-possession. Every function takes the store
// whose client + issuer it should talk to.

import { randomBytes, createHash } from "node:crypto";
import type { StoreConfig } from "./env";
import { getOAuthMetadata } from "./discovery";
import type { Session } from "./session";
import type { UserInfo } from "./types";

function base64url(buf: Buffer): string {
  return buf.toString("base64url");
}

export function createCodeVerifier(): string {
  // 32 random bytes → 43-char base64url string (within the 43–128 range).
  return base64url(randomBytes(32));
}

export function codeChallengeFor(verifier: string): string {
  return base64url(createHash("sha256").update(verifier).digest());
}

export function createState(): string {
  return base64url(randomBytes(16));
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  refresh_token?: string;
  scope?: string;
}

/** The store's registered OAuth client id; throws a readable error when none is configured. */
export function requireClientId(store: StoreConfig): string {
  if (!store.clientId) {
    const variable = store.key === "epromo" ? "UCP_CLIENT_ID" : "OFFICEDAY_UCP_CLIENT_ID";
    throw new Error(
      `No OAuth client id for ${store.brand}: set ${variable}. The merchant registers one for ` +
        "your redirect URI and profile URL (see the README).",
    );
  }
  return store.clientId;
}

/** Build the authorize URL the browser is redirected to. */
export async function buildAuthorizeUrl(
  store: StoreConfig,
  opts: { codeChallenge: string; state: string },
): Promise<string> {
  const meta = await getOAuthMetadata(store);
  const url = new URL(meta.authorization_endpoint);
  url.searchParams.set("response_type", "code");
  url.searchParams.set("client_id", requireClientId(store));
  url.searchParams.set("redirect_uri", store.redirectUri);
  url.searchParams.set("scope", store.scope);
  url.searchParams.set("code_challenge", opts.codeChallenge);
  url.searchParams.set("code_challenge_method", "S256");
  url.searchParams.set("state", opts.state);
  return url.toString();
}

export async function exchangeCode(
  store: StoreConfig,
  opts: { code: string; codeVerifier: string },
): Promise<TokenResponse> {
  const meta = await getOAuthMetadata(store);
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    code: opts.code,
    redirect_uri: store.redirectUri,
    code_verifier: opts.codeVerifier,
    client_id: store.clientId,
  });
  return postToken(meta.token_endpoint, body);
}

export async function refreshTokens(
  store: StoreConfig,
  refreshToken: string,
): Promise<TokenResponse> {
  const meta = await getOAuthMetadata(store);
  const body = new URLSearchParams({
    grant_type: "refresh_token",
    refresh_token: refreshToken,
    client_id: store.clientId,
  });
  return postToken(meta.token_endpoint, body);
}

async function postToken(
  tokenEndpoint: string,
  body: URLSearchParams,
): Promise<TokenResponse> {
  const res = await fetch(tokenEndpoint, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      Accept: "application/json",
    },
    body,
    cache: "no-store",
    signal: AbortSignal.timeout(15_000),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Token request failed (${res.status}): ${text.slice(0, 300)}`);
  }
  return (await res.json()) as TokenResponse;
}

/** Convert a token response into a Session, preserving the rotated refresh token. */
export function sessionFromTokens(
  store: StoreConfig,
  tokens: TokenResponse,
  previous?: Partial<Session>,
): Session {
  return {
    access_token: tokens.access_token,
    // Refresh tokens rotate; fall back to the previous one only if the
    // response omitted it (some flows reuse it).
    refresh_token: tokens.refresh_token ?? previous?.refresh_token ?? "",
    expires_at: Date.now() + tokens.expires_in * 1000,
    scope: tokens.scope ?? previous?.scope ?? store.scope,
    sub: previous?.sub,
    context_id: previous?.context_id,
    context_type: previous?.context_type,
    context_label: previous?.context_label,
    context_address: previous?.context_address,
  };
}

export async function fetchUserInfo(
  store: StoreConfig,
  accessToken: string,
): Promise<UserInfo | null> {
  const meta = await getOAuthMetadata(store);
  if (!meta.userinfo_endpoint) return null;
  const res = await fetch(meta.userinfo_endpoint, {
    headers: { Authorization: `Bearer ${accessToken}`, Accept: "application/json" },
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  });
  if (!res.ok) return null;
  return (await res.json()) as UserInfo;
}

export async function revokeToken(store: StoreConfig, token: string): Promise<void> {
  const meta = await getOAuthMetadata(store);
  if (!meta.revocation_endpoint) return;
  await fetch(meta.revocation_endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ token, client_id: store.clientId }),
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  }).catch(() => {});
}
