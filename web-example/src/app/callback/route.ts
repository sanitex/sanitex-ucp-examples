import { NextRequest, NextResponse } from "next/server";
import { cookies } from "next/headers";
import { exchangeCode, fetchUserInfo, sessionFromTokens } from "@/lib/ucp/auth";
import { getOAuthMetadata } from "@/lib/ucp/discovery";
import { fetchContextsWithToken, contextLabel } from "@/lib/ucp/contexts";
import { setSessionCookie } from "@/lib/ucp/session";
import { adoptGuestCart } from "@/lib/ucp/cart";
import { env, storeConfig, type StoreConfig } from "@/lib/ucp/env";
import { PKCE_COOKIE } from "@/lib/ucp/cookies";
import { DEFAULT_STORE, isStoreKey, storeHref } from "@/lib/stores";

export const dynamic = "force-dynamic";

// GET /callback — the ONE OAuth redirect target shared by every store (each
// merchant registered this exact URL). Which store the login belongs to is
// carried in the PKCE cookie set by /[store]/api/auth/login. Validates state +
// iss, exchanges the code (PKCE), then seals that store's session cookie.
export async function GET(req: NextRequest) {
  const params = req.nextUrl.searchParams;
  const code = params.get("code");
  const state = params.get("state");
  const iss = params.get("iss");
  const error = params.get("error");

  const jar = await cookies();
  const pkceRaw = jar.get(PKCE_COOKIE)?.value;
  let pkce: { v: string; s: string; r: string; st?: string } | null = null;
  if (pkceRaw) {
    try {
      pkce = JSON.parse(pkceRaw);
    } catch {
      pkce = null;
    }
    jar.delete(PKCE_COOKIE);
  }
  const store = storeConfig(isStoreKey(pkce?.st) ? pkce!.st! : DEFAULT_STORE);

  if (error) {
    return fail(store, `Prisijungti nepavyko: ${error}`);
  }
  if (!code || !state) {
    return fail(store, "Trūksta autorizacijos kodo arba būsenos.");
  }
  if (!pkceRaw) {
    return fail(store, "Pasibaigė prisijungimo sesija. Bandykite dar kartą.");
  }
  if (!pkce) {
    return fail(store, "Sugadinta prisijungimo būsena.");
  }

  // CSRF: state must match what we issued.
  if (pkce.s !== state) {
    return fail(store, "Neteisinga būsena (state).");
  }

  // RFC 9207: iss MUST match the discovered issuer byte-for-byte.
  const meta = await getOAuthMetadata(store);
  if (iss && iss !== meta.issuer) {
    return fail(store, "Neteisingas atsakymo šaltinis (iss).");
  }

  try {
    const tokens = await exchangeCode(store, { code, codeVerifier: pkce.v });
    const userinfo = await fetchUserInfo(store, tokens.access_token).catch(() => null);

    // Resolve the active delivery context so the header can show it immediately.
    let ctx: {
      context_id?: string;
      context_type?: "b2c" | "b2b";
      context_label?: string;
      context_address?: string;
    } = {};
    try {
      const { contexts } = await fetchContextsWithToken(store, tokens.access_token);
      const current = contexts.find((c) => c.is_current) ?? contexts[0];
      if (current) {
        ctx = {
          context_id: current.id,
          context_type: current.type,
          context_label: contextLabel(current),
          context_address: current.address ?? undefined,
        };
      }
    } catch {
      // Contexts are optional; proceed without a label.
    }

    const session = sessionFromTokens(store, tokens, { sub: userinfo?.sub, ...ctx });
    await setSessionCookie(session, store);

    // Officeday: a basket built as a guest is re-created under the account.
    await adoptGuestCart(store, tokens.access_token, ctx.context_id);
  } catch (e) {
    return fail(store, e instanceof Error ? e.message : "Token exchange failed");
  }

  const home = store.href("/");
  const returnTo =
    pkce.r && pkce.r.startsWith("/") && !pkce.r.startsWith("//") ? pkce.r : home;
  // Only land inside the store the login belongs to.
  const target = returnTo === home || returnTo.startsWith(`${home}/`) ? returnTo : home;
  return NextResponse.redirect(new URL(target, env.appBaseUrl));
}

function fail(store: StoreConfig, message: string): NextResponse {
  const url = new URL(storeHref(store.key, "/login"), env.appBaseUrl);
  url.searchParams.set("error", message);
  return NextResponse.redirect(url);
}
