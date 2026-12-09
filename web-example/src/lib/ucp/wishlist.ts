// The buyer's wishlist — the vendor extension `{vendor}.wishlist` on both merchants:
//   GET    /ucp/wishlist?cursor=&limit=       one page of the list (default 20, max 100)
//   POST   /ucp/wishlist/items {product_id}   save a product (saving it again changes nothing)
//   DELETE /ucp/wishlist/items/{product_id}   remove it (removing a missing one changes nothing)
// It is the same heart list the merchant's own website shows, for the ACTIVE context: one list for all the
// buyer's private addresses and one per company address. It needs a signed-in buyer with the
// dev.ucp.shopping.cart:manage scope. Every write answers with the first page of the list.

import { ucpMutate, ucpRead } from "./server";
import { offersVendorCapability } from "./discovery";
import { getSession } from "./session";
import type { StoreConfig } from "./env";
import type { WishlistResponse } from "./types";

/** Shown only where the merchant's profile advertises the capability. */
export function hasWishlist(store: StoreConfig): Promise<boolean> {
  return offersVendorCapability(store, "wishlist").catch(() => false);
}

/** One page of the active context's list (RSC read: refreshes or sends to /login as needed). */
export function getWishlist(store: StoreConfig, cursor?: string, limit = 20): Promise<WishlistResponse> {
  const q = new URLSearchParams({ limit: String(limit) });
  if (cursor) q.set("cursor", cursor);
  return ucpRead<WishlistResponse>(`/ucp/wishlist?${q}`, { store });
}

/**
 * Every saved product id — for the heart buttons. Walks the pages (100 at a time); a guest has no list.
 * Bounded so an unusually long list cannot stall a product page.
 */
export async function wishlistProductIds(store: StoreConfig, maxPages = 10): Promise<Set<string>> {
  const ids = new Set<string>();
  if (!(await getSession(store))) return ids;
  let cursor: string | undefined;
  for (let page = 0; page < maxPages; page++) {
    const res = await getWishlist(store, cursor, 100);
    res.items.forEach((i) => ids.add(i.product_id));
    if (!res.pagination.has_next_page || !res.pagination.cursor) break;
    cursor = res.pagination.cursor;
  }
  return ids;
}

export function saveToWishlist(productId: string): Promise<WishlistResponse> {
  return ucpMutate<WishlistResponse>("/ucp/wishlist/items", { method: "POST", body: { product_id: productId } });
}

export function removeFromWishlist(productId: string): Promise<WishlistResponse> {
  return ucpMutate<WishlistResponse>(`/ucp/wishlist/items/${encodeURIComponent(productId)}`, { method: "DELETE" });
}
