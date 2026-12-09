import { NextRequest, NextResponse } from "next/server";
import { cookies } from "next/headers";
import {
  buildAuthorizeUrl,
  codeChallengeFor,
  createCodeVerifier,
  createState,
} from "@/lib/ucp/auth";
import { storeConfig } from "@/lib/ucp/env";
import { cookieOptions } from "@/lib/ucp/session";
import { PKCE_COOKIE } from "@/lib/ucp/cookies";
import { isStoreKey } from "@/lib/stores";

export const dynamic = "force-dynamic";

// GET /[store]/api/auth/login — start the OAuth Authorization Code + PKCE flow
// against that store's merchant. The store key rides in the PKCE cookie so the
// shared /callback knows which client + session cookie the code belongs to.
export async function GET(
  req: NextRequest,
  { params }: { params: Promise<{ store: string }> },
) {
  const { store: key } = await params;
  if (!isStoreKey(key)) return new NextResponse("Unknown store", { status: 404 });
  const store = storeConfig(key);

  const verifier = createCodeVerifier();
  const challenge = codeChallengeFor(verifier);
  const state = createState();
  const returnTo = sanitizeReturn(req.nextUrl.searchParams.get("return"), store.href("/"));

  const authorizeUrl = await buildAuthorizeUrl(store, { codeChallenge: challenge, state });

  (await cookies()).set(
    PKCE_COOKIE,
    JSON.stringify({ v: verifier, s: state, r: returnTo, st: key }),
    cookieOptions(600),
  );

  return NextResponse.redirect(authorizeUrl);
}

function sanitizeReturn(value: string | null, home: string): string {
  if (!value || !value.startsWith("/") || value.startsWith("//")) return home;
  // Keep the buyer inside this store: an un-prefixed legacy path gets the prefix.
  if (value === home || value.startsWith(`${home}/`)) return value;
  return value.startsWith("/") ? `${home}${value}` : home;
}
