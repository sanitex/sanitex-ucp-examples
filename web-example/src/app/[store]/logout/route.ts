import { NextResponse } from "next/server";
import { getSession, clearSessionCookie } from "@/lib/ucp/session";
import { revokeToken } from "@/lib/ucp/auth";
import { env, storeConfig } from "@/lib/ucp/env";
import { isStoreKey } from "@/lib/stores";

export const dynamic = "force-dynamic";

async function doLogout(params: Promise<{ store: string }>): Promise<NextResponse> {
  const { store: key } = await params;
  if (!isStoreKey(key)) return NextResponse.redirect(new URL("/", env.appBaseUrl));
  const store = storeConfig(key);

  const session = await getSession(store);
  if (session) {
    await revokeToken(store, session.refresh_token).catch(() => {});
    await revokeToken(store, session.access_token).catch(() => {});
  }
  await clearSessionCookie(store);
  // A guest-friendly store drops the buyer back into the shop; a login-first
  // store onto its login page.
  const target = store.allowsGuest ? store.href("/") : store.href("/login");
  return NextResponse.redirect(new URL(target, env.appBaseUrl));
}

type Ctx = { params: Promise<{ store: string }> };

export async function POST(_req: Request, { params }: Ctx) {
  return doLogout(params);
}

export async function GET(_req: Request, { params }: Ctx) {
  return doLogout(params);
}
