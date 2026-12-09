// Server-side glue between sessions and the UCP client.
//
//  - ucpRead():   for RSC pages. Read-only re: cookies — if the token is
//                 expired or rejected, REDIRECT to the refresh route handler
//                 (the only place the rotated refresh token can be persisted).
//  - ucpMutate(): for route handlers / server actions. Refreshes inline and
//                 persists the rotated token before (and once after) the call.
//
// Stores that admit guests (Officeday) are called WITHOUT a bearer when there
// is no session: catalog, cart and checkout work anonymously there, and only
// a 401 from the merchant sends the buyer to /login.

import { redirect } from "next/navigation";
import { headers } from "next/headers";
import { ucpRequest, UcpAuthError, type UcpRequestInit } from "./client";
import {
  getSession,
  setSessionCookie,
  accessTokenExpired,
  type Session,
} from "./session";
import { refreshTokens, sessionFromTokens } from "./auth";
import { currentStore } from "./store-context";
import type { StoreConfig } from "./env";

async function currentPath(): Promise<string> {
  // Full path + query (set by middleware) — the query must survive the refresh
  // round-trip or /search?q=... comes back as a bare /search.
  const p = (await headers()).get("x-url");
  return p && p.startsWith("/") && !p.startsWith("//") ? p : "/";
}

export function loginHref(store: StoreConfig, returnTo?: string): string {
  const base = store.href("/login");
  return returnTo && returnTo !== store.href("/")
    ? `${base}?return=${encodeURIComponent(returnTo)}`
    : base;
}

function refreshRedirect(store: StoreConfig, returnTo: string): never {
  redirect(`${store.href("/api/session/refresh")}?return=${encodeURIComponent(returnTo)}`);
}

/** RSC read. Redirects to /login or the refresh route as needed. */
export async function ucpRead<T>(path: string, init: UcpRequestInit = {}): Promise<T> {
  const store = init.store ?? (await currentStore());
  const session = await getSession(store);

  if (!session) {
    if (!store.allowsGuest) redirect(loginHref(store, await currentPath()));
    try {
      return await ucpRequest<T>(path, { ...init, store });
    } catch (e) {
      if (e instanceof UcpAuthError) redirect(loginHref(store, await currentPath()));
      throw e;
    }
  }

  if (accessTokenExpired(session)) refreshRedirect(store, await currentPath());
  try {
    return await ucpRequest<T>(path, { ...init, store, accessToken: session.access_token });
  } catch (e) {
    if (e instanceof UcpAuthError) refreshRedirect(store, await currentPath());
    throw e;
  }
}

/** Refresh the access token if needed, persisting the rotated refresh token. */
export async function ensureFreshSession(
  session: Session,
  store?: StoreConfig,
): Promise<Session> {
  const st = store ?? (await currentStore());
  if (!accessTokenExpired(session)) return session;
  const tokens = await refreshTokens(st, session.refresh_token);
  const next = sessionFromTokens(st, tokens, session);
  await setSessionCookie(next, st);
  return next;
}

/** Route-handler mutation. Refreshes inline; retries once on a 401. */
export async function ucpMutate<T>(
  path: string,
  init: UcpRequestInit = {},
): Promise<T> {
  const store = init.store ?? (await currentStore());
  let session = await getSession(store);

  if (!session) {
    if (!store.allowsGuest) throw new UcpAuthError();
    return await ucpRequest<T>(path, { ...init, store });
  }

  session = await ensureFreshSession(session, store);
  try {
    return await ucpRequest<T>(path, { ...init, store, accessToken: session.access_token });
  } catch (e) {
    if (e instanceof UcpAuthError) {
      // Token rejected despite not appearing expired — force one refresh + retry.
      const tokens = await refreshTokens(store, session.refresh_token);
      const next = sessionFromTokens(store, tokens, session);
      await setSessionCookie(next, store);
      return await ucpRequest<T>(path, { ...init, store, accessToken: next.access_token });
    }
    throw e;
  }
}

/** Require a session in a route handler without performing a UCP call. */
export async function requireSessionForRoute(store?: StoreConfig): Promise<Session> {
  const st = store ?? (await currentStore());
  const session = await getSession(st);
  if (!session) throw new UcpAuthError();
  return ensureFreshSession(session, st);
}
