import { NextRequest, NextResponse } from "next/server";
import { cookieNames } from "@/lib/ucp/cookies";
import { DEFAULT_STORE, STORES, splitStorePath, storeHref } from "@/lib/stores";

// One app, several stores: /epromo/… and /officeday/… are the same pages
// bound to a different merchant. The middleware resolves the store from the
// first path segment, tells the server code about it (x-store), and applies
// each store's login policy.

// In-store paths that never require a session.
const PUBLIC_IN_STORE = ["/login", "/logout", "/api/auth", "/api/session/refresh"];

// In-store paths that need a session even on a guest-friendly store.
const ACCOUNT_ONLY = ["/account", "/orders"];

// Un-prefixed paths from before the multi-store split — sent to the default
// store so old links (and the existing e2e suite) keep working. "/" itself is
// the landing page and is NOT redirected.
const LEGACY_PREFIXES = [
  "/login",
  "/logout",
  "/search",
  "/product",
  "/cart",
  "/checkout",
  "/orders",
  "/wishlist",
  "/account",
  "/payment-result",
  "/api/auth",
  "/api/session",
  "/api/contexts",
];

function hasPrefix(pathname: string, prefixes: string[]): boolean {
  return prefixes.some((p) => pathname === p || pathname.startsWith(p + "/"));
}

function publicOrigin(req: NextRequest): string {
  // Build the origin from the proxy headers, NOT from req.nextUrl.
  //
  // req.nextUrl is not the public URL: the standalone server builds it from
  // its own HOSTNAME/PORT and never looks at the Host header (see
  // next-server.js `attachRequestMeta` — when hostname+port are set, which
  // standalone always does, both the Host header and experimental
  // .trustHostHeader are unreachable). Redirecting to req.nextUrl therefore
  // sends users to localhost:3000 behind any reverse proxy.
  //
  // A relative Location would be the obvious fix, but middleware rejects it
  // (it parses Location itself: ERR_INVALID_URL). So read the headers.
  const host =
    req.headers.get("x-forwarded-host") ?? req.headers.get("host") ?? req.nextUrl.host;
  const proto =
    req.headers.get("x-forwarded-proto") ?? req.nextUrl.protocol.replace(":", "");
  return `${proto}://${host}`;
}

export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl;

  // Expose the current URL (path + query) to RSC (used to build the refresh
  // return URL). The query MUST be included — losing it strands the user on a
  // bare /search after a token refresh round-trip.
  const headers = new Headers(req.headers);
  headers.set("x-url", pathname + search);

  const split = splitStorePath(pathname);
  if (!split) {
    // Legacy un-prefixed app path → the default store, same path + query.
    if (hasPrefix(pathname, LEGACY_PREFIXES)) {
      return NextResponse.redirect(
        new URL(storeHref(DEFAULT_STORE, pathname) + search, publicOrigin(req)),
        308,
      );
    }
    // Landing page, /callback, /.well-known — no store.
    headers.delete("x-store");
    return NextResponse.next({ request: { headers } });
  }

  const { store, rest } = split;
  headers.set("x-store", store);

  if (hasPrefix(rest, PUBLIC_IN_STORE)) {
    return NextResponse.next({ request: { headers } });
  }

  // Login policy: ePromo is login-first (every call needs a linked account);
  // Officeday admits guests everywhere except the account pages.
  const needsSession = !STORES[store].allowsGuest || hasPrefix(rest, ACCOUNT_ONLY);
  const hasSession = req.cookies.has(cookieNames(store).session);
  if (needsSession && !hasSession) {
    const target =
      rest !== "/"
        ? `${storeHref(store, "/login")}?return=${encodeURIComponent(pathname + search)}`
        : storeHref(store, "/login");
    return NextResponse.redirect(new URL(target, publicOrigin(req)));
  }

  return NextResponse.next({ request: { headers } });
}

export const config = {
  // Run on everything except Next internals and static files.
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|webp|gif|ico)$).*)"],
};
