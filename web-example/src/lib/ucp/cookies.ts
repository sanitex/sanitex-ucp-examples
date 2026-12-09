// Cookie name constants only — NO node:crypto imports, so this module is safe
// to import from the edge middleware.
//
// Every store keeps its own session / cart / orders cookies, so a buyer can be
// signed in to ePromo and Officeday at the same time in one browser.

import type { StoreKey } from "@/lib/stores";

/** PKCE verifier + state for an in-flight login; shared because /callback is. */
export const PKCE_COOKIE = "av_pkce";

export interface CookieNames {
  /** Sealed tokens (see session.ts). */
  session: string;
  /** { contextKey → cart id } map (see cart.ts). */
  cart: string;
  /** Remembered order ids — UCP has no list-orders endpoint (see orders.ts). */
  orders: string;
  /** Bounded retry counter for the refresh-rotation race (see api/session/refresh). */
  retry: string;
}

export function cookieNames(store: StoreKey): CookieNames {
  return {
    session: `av_session_${store}`,
    cart: `av_cart_${store}`,
    orders: `av_orders_${store}`,
    retry: `av_rtry_${store}`,
  };
}
