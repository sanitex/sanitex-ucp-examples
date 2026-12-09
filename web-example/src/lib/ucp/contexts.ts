// Identity contexts (B2C personal addresses / B2B company channels) and
// context switching — the same `/ucp/identity/*` surface on both merchants.
// switch-context returns 200 with a fresh token set OR 303 with a one-tap
// consent redirect — so it is handled with a manual-redirect fetch rather than
// the generic client (which would follow the 303).

import { ucpRead } from "./server";
import { ucpRequest } from "./client";
import { getShoppingBaseUrl } from "./discovery";
import type { StoreConfig } from "./env";
import type {
  AccountCredit,
  ContextsResponse,
  ContextSwitchedResponse,
  IdentityContext,
} from "./types";

export async function listContexts(): Promise<ContextsResponse> {
  return ucpRead<ContextsResponse>("/ucp/identity/contexts");
}

/** Fetch contexts with an explicit token (callback / route handler — no redirect). */
export async function fetchContextsWithToken(
  store: StoreConfig,
  accessToken: string,
): Promise<ContextsResponse> {
  return ucpRequest<ContextsResponse>("/ucp/identity/contexts", { store, accessToken });
}

/** A compact label for a context, for the header badge. */
export function contextLabel(c: IdentityContext): string {
  return c.label || c.address || c.id;
}

export type SwitchOutcome =
  | { kind: "switched"; tokens: ContextSwitchedResponse }
  | { kind: "consent"; redirectTo: string };

/** POST /ucp/identity/switch-context with manual redirect handling. */
export async function switchContext(
  store: StoreConfig,
  contextId: string,
  accessToken: string,
): Promise<SwitchOutcome> {
  const base = await getShoppingBaseUrl(store);
  const res = await fetch(`${base}/ucp/identity/switch-context`, {
    method: "POST",
    redirect: "manual",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      Authorization: `Bearer ${accessToken}`,
      "UCP-Agent": `profile="${store.agentProfile}"`,
      "Request-Id": crypto.randomUUID(),
      "Idempotency-Key": crypto.randomUUID(),
    },
    body: JSON.stringify({ context_id: contextId }),
    cache: "no-store",
    signal: AbortSignal.timeout(15_000),
  });

  // 303 → consent required. The body carries redirect_to; some stacks put it in
  // the Location header instead.
  if (res.status === 303 || (res.status >= 300 && res.status < 400)) {
    const body = await res.json().catch(() => ({}));
    const redirectTo = body?.redirect_to || res.headers.get("location");
    if (!redirectTo) throw new Error("Context switch requires consent but no redirect_to provided");
    return { kind: "consent", redirectTo };
  }

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Context switch failed (${res.status}): ${text.slice(0, 200)}`);
  }

  const tokens = (await res.json()) as ContextSwitchedResponse;
  return { kind: "switched", tokens };
}

/** GET /ucp/account/credit — ePromo B2B contexts only. Returns null otherwise. */
export async function getAccountCredit(store: StoreConfig): Promise<AccountCredit | null> {
  if (!store.hasAccountCredit) return null;
  try {
    return await ucpRead<AccountCredit>("/ucp/account/credit", { store });
  } catch {
    return null;
  }
}
