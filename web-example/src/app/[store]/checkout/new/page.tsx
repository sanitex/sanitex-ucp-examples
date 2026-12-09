import { redirect } from "next/navigation";
import { getCartId } from "@/lib/ucp/cart";
import { ucpRead } from "@/lib/ucp/server";
import { UcpError } from "@/lib/ucp/client";
import { DEFAULT_CONTEXT } from "@/lib/ucp/env";
import { currentStore } from "@/lib/ucp/store-context";
import type { Checkout } from "@/lib/ucp/types";

export const dynamic = "force-dynamic";

// Navigating here from the cart shows the checkout loading skeleton instantly
// (loading.tsx) while we create the checkout session, then redirects to it.
//
// Uses ucpRead (POST) so token refresh redirects instead of writing cookies
// (RSC-safe). A per-attempt Idempotency-Key avoids cross-attempt 409s; if we
// can't create a session (e.g. cart already consumed), fall back to the cart.
export default async function NewCheckoutPage() {
  const store = await currentStore();
  const cartId = await getCartId(store);
  if (!cartId) redirect(store.href("/cart"));

  let checkout: Checkout;
  try {
    checkout = await ucpRead<Checkout>("/checkout-sessions", {
      store,
      method: "POST",
      body: { cart_id: cartId, line_items: [], context: { ...DEFAULT_CONTEXT } },
      idempotencyKey: crypto.randomUUID(),
    });
  } catch (e) {
    // ucpRead handles 401 internally; any other UCP error (409, empty cart, …)
    // → back to the cart rather than crashing the checkout page.
    if (e instanceof UcpError) redirect(store.href("/cart"));
    throw e;
  }

  redirect(store.href(`/checkout/${encodeURIComponent(checkout.id)}`));
}
