import { NextRequest, NextResponse } from "next/server";
import { cookies } from "next/headers";
import {
  getSession,
  setSessionCookie,
  clearSessionCookie,
  accessTokenExpired,
  cookieOptions,
} from "@/lib/ucp/session";
import { refreshTokens, sessionFromTokens } from "@/lib/ucp/auth";
import { env, storeConfig } from "@/lib/ucp/env";
import { cookieNames } from "@/lib/ucp/cookies";
import { isStoreKey } from "@/lib/stores";

export const dynamic = "force-dynamic";

const MAX_RETRIES = 3;

// GET /[store]/api/session/refresh?return=/path
// The ONLY place the merchant's rotating refresh token is exchanged + persisted.
// RSC pages redirect here when the access token has expired.
//
// Refresh tokens ROTATE. If two requests refresh at once, the slower one's
// token is already invalid. Rather than logging the user out on that single
// failure, we bounce back to the page a few times — by then the browser holds
// the winning refresh's rotated cookie, so the next pass succeeds. Only a
// genuinely dead session (repeated failures) ends in re-login.
export async function GET(
  req: NextRequest,
  { params }: { params: Promise<{ store: string }> },
) {
  const { store: key } = await params;
  if (!isStoreKey(key)) return new NextResponse("Unknown store", { status: 404 });
  const store = storeConfig(key);
  const retryCookie = cookieNames(key).retry;

  const returnTo = sanitize(req.nextUrl.searchParams.get("return"), store.href("/"));
  const jar = await cookies();
  const session = await getSession(store);

  if (!session) {
    jar.delete(retryCookie);
    return NextResponse.redirect(new URL(store.href("/login"), env.appBaseUrl));
  }

  // Another request may have already refreshed (race winner) — the cookie now
  // holds a fresh token. Nothing to do; go back.
  if (!accessTokenExpired(session)) {
    jar.delete(retryCookie);
    return NextResponse.redirect(new URL(returnTo, env.appBaseUrl));
  }

  try {
    const tokens = await refreshTokens(store, session.refresh_token);
    const next = sessionFromTokens(store, tokens, session);
    await setSessionCookie(next, store); // persists the ROTATED refresh token
    jar.delete(retryCookie);
    return NextResponse.redirect(new URL(returnTo, env.appBaseUrl));
  } catch {
    const tries = parseInt(jar.get(retryCookie)?.value ?? "0", 10) || 0;
    if (tries < MAX_RETRIES) {
      jar.set(retryCookie, String(tries + 1), cookieOptions(30));
      // Bounce through the page; the browser may now hold a concurrent
      // refresh's rotated cookie, letting the next pass succeed.
      return NextResponse.redirect(new URL(returnTo, env.appBaseUrl));
    }
    // Genuinely unrecoverable → re-login.
    jar.delete(retryCookie);
    await clearSessionCookie(store);
    return NextResponse.redirect(new URL(store.href("/login"), env.appBaseUrl));
  }
}

function sanitize(value: string | null, home: string): string {
  if (value && value.startsWith("/") && !value.startsWith("//")) return value;
  return home;
}
