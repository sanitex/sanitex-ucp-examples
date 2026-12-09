// Cart operations. The merchant holds cart state server-side; we remember its
// id in the per-store cart cookie. line_items is a FULL REPLACEMENT on update,
// so mutations read-merge-write.
//
// Carts are PER CONTEXT (pricing/assortment differ per delivery context), so we
// keep a { contextKey -> cartId } map. Switching context just selects the other
// context's cart instead of discarding it — so a cart survives a round-trip
// through another address. An Officeday guest's cart lives under the "_" key.

import { cookies } from "next/headers";
import { ucpMutate, ucpRead } from "./server";
import { ucpRequest } from "./client";
import { cookieNames } from "./cookies";
import { getSession, cookieOptions } from "./session";
import { DEFAULT_CONTEXT, type StoreConfig } from "./env";
import { currentStore } from "./store-context";
import { isPromotionalGift } from "./vendor";
import type { Cart, LineItem } from "./types";

// POST /carts and PUT /carts/{id} return the cart at the top level — the body
// IS the cart object (cart.json), no wrapping envelope.

const NO_CONTEXT = "_";

async function contextKey(store: StoreConfig): Promise<string> {
  const s = await getSession(store);
  return s?.context_id ?? NO_CONTEXT;
}

async function readCartMap(store: StoreConfig): Promise<Record<string, string>> {
  const raw = (await cookies()).get(cookieNames(store.key).cart)?.value;
  if (!raw) return {};
  try {
    const v = JSON.parse(raw);
    if (v && typeof v === "object" && !Array.isArray(v)) {
      return v as Record<string, string>;
    }
  } catch {
    // Legacy format: a bare cart id string → map it to the no-context key.
    return { [NO_CONTEXT]: raw };
  }
  return {};
}

async function writeCartMap(store: StoreConfig, map: Record<string, string>): Promise<void> {
  (await cookies()).set(
    cookieNames(store.key).cart,
    JSON.stringify(map),
    cookieOptions(60 * 60 * 24 * 7),
  );
}

async function setCartCookie(store: StoreConfig, id: string): Promise<void> {
  const map = await readCartMap(store);
  map[await contextKey(store)] = id;
  await writeCartMap(store, map);
}

export async function getCartId(store?: StoreConfig): Promise<string | undefined> {
  const st = store ?? (await currentStore());
  const map = await readCartMap(st);
  return map[await contextKey(st)];
}

/** RSC read of the active cart, or null when there is none / it expired. */
export async function loadCart(store?: StoreConfig): Promise<Cart | null> {
  const st = store ?? (await currentStore());
  const id = await getCartId(st);
  if (!id) return null;
  try {
    return await ucpRead<Cart>(`/carts/${encodeURIComponent(id)}`, { store: st });
  } catch {
    return null;
  }
}

async function fetchCartForMutation(store: StoreConfig, id: string): Promise<Cart | null> {
  try {
    return await ucpMutate<Cart>(`/carts/${encodeURIComponent(id)}`, { store });
  } catch {
    return null;
  }
}

/**
 * On create/update we send only item.id + quantity (the rest is response-only).
 * Promotional gifts (Officeday bonus items) are GRANTED by the pricing engine,
 * not ordered — never echo them back or the merchant rejects the write.
 */
function toRequestLineItems(items: LineItem[], ns: string): LineItem[] {
  return items
    .filter((li) => !isPromotionalGift(li, ns))
    .map((li) => ({
      ...(li.id ? { id: li.id } : {}),
      item: { id: li.item.id },
      quantity: li.quantity,
    }));
}

/**
 * The result of a cart write: the basket the merchant answered with, and the
 * quantity we ASKED it to hold for the item we were writing. The two can differ
 * — Officeday raises a line to the product's minimum and clamps it to the stock
 * — and UCP requires the difference to be shown, not silently applied, so the
 * caller needs both numbers to say what happened.
 */
export interface CartWrite {
  cart: Cart | null;
  requested: number;
}

/** Add (or increment) a variant in the cart, creating the cart if needed. */
export async function addToCart(variantId: string, quantity = 1): Promise<CartWrite> {
  const store = await currentStore();
  const id = await getCartId(store);
  if (!id) {
    const cart = await ucpMutate<Cart>("/carts", {
      store,
      method: "POST",
      body: {
        line_items: [{ item: { id: variantId }, quantity }],
        context: { ...DEFAULT_CONTEXT },
      },
    });
    await setCartCookie(store, cart.id);
    return { cart, requested: quantity };
  }

  const current = await fetchCartForMutation(store, id);
  if (!current) {
    // The remembered cart is gone (expired / other context) — start a fresh one.
    await forgetCurrentCart(store);
    return addToCart(variantId, quantity);
  }
  const merged = mergeLineItem(current.line_items ?? [], variantId, quantity);
  const requested = merged.find((li) => li.item.id === variantId)?.quantity ?? quantity;
  const cart = await ucpMutate<Cart>(`/carts/${encodeURIComponent(id)}`, {
    store,
    method: "PUT",
    body: {
      id,
      line_items: toRequestLineItems(merged, store.vendorNs),
      context: { ...DEFAULT_CONTEXT },
    },
  });
  await setCartCookie(store, cart.id);
  return { cart, requested };
}

/** Set an exact quantity for a variant (0 removes it). */
export async function setQuantity(variantId: string, quantity: number): Promise<CartWrite> {
  const store = await currentStore();
  const id = await getCartId(store);
  if (!id) return { cart: null, requested: quantity };
  const current = await fetchCartForMutation(store, id);
  if (!current) return { cart: null, requested: quantity };
  let next = current.line_items.map((li) =>
    li.item.id === variantId ? { ...li, quantity } : li,
  );
  next = next.filter((li) => li.quantity > 0);
  const cart = await ucpMutate<Cart>(`/carts/${encodeURIComponent(id)}`, {
    store,
    method: "PUT",
    body: {
      id,
      line_items: toRequestLineItems(next, store.vendorNs),
      context: { ...DEFAULT_CONTEXT },
    },
  });
  return { cart, requested: quantity };
}

export async function removeFromCart(variantId: string): Promise<CartWrite> {
  return setQuantity(variantId, 0);
}

/**
 * Apply (or clear, with []) discount codes on the cart — the standard
 * dev.ucp.shopping.discount extension (Officeday). Codes replace previously
 * submitted ones; the line items are echoed unchanged.
 */
export async function setCartDiscountCodes(codes: string[]): Promise<Cart | null> {
  const store = await currentStore();
  const id = await getCartId(store);
  if (!id) return null;
  const current = await fetchCartForMutation(store, id);
  if (!current) return null;
  return ucpMutate<Cart>(`/carts/${encodeURIComponent(id)}`, {
    store,
    method: "PUT",
    body: {
      id,
      line_items: toRequestLineItems(current.line_items, store.vendorNs),
      discounts: { codes },
      context: { ...DEFAULT_CONTEXT },
    },
  });
}

/**
 * Truly EMPTY the cart: PUT an empty line_items set, which deletes the backend
 * rows for real (the same full-replacement write a per-row removal performs).
 * This is NOT cancelCart — per UCP semantics cancel only kills the cart SESSION
 * handle and leaves the buyer's backend basket intact, so a "cleared" B2B cart
 * used to resurrect its rows into the next session. The session stays alive and
 * genuinely empty.
 */
export async function emptyCart(): Promise<Cart | null> {
  const store = await currentStore();
  const id = await getCartId(store);
  if (!id) return null;
  try {
    return await ucpMutate<Cart>(`/carts/${encodeURIComponent(id)}`, {
      store,
      method: "PUT",
      body: { id, line_items: [], context: { ...DEFAULT_CONTEXT } },
    });
  } catch {
    // Session gone/expired — forget the handle so the next add starts fresh.
    await forgetCurrentCart(store);
    return null;
  }
}

export async function cancelCart(): Promise<void> {
  const store = await currentStore();
  const id = await getCartId(store);
  if (!id) return;
  await ucpMutate(`/carts/${encodeURIComponent(id)}/cancel`, { store, method: "POST" }).catch(
    () => {},
  );
  await forgetCurrentCart(store);
}

/** Forget the current context's cart id (e.g. after it became an order). */
export async function forgetCurrentCart(store?: StoreConfig): Promise<void> {
  const st = store ?? (await currentStore());
  const map = await readCartMap(st);
  delete map[await contextKey(st)];
  await writeCartMap(st, map);
}

/**
 * After an Officeday GUEST signs in, their anonymous basket belongs to the
 * anonymous principal and can't be converted under the signed-in account
 * (context_mismatch). Re-create it as the buyer's own cart: read the guest cart
 * (no token — guest carts are readable by id under our UCP-Agent profile),
 * then POST the same lines + discount codes with the fresh access token. Best
 * effort: on any failure the guest cart is simply forgotten.
 */
export async function adoptGuestCart(
  store: StoreConfig,
  accessToken: string,
  contextId?: string,
): Promise<void> {
  if (!store.allowsGuest) return;
  const map = await readCartMap(store);
  const guestId = map[NO_CONTEXT];
  if (!guestId) return;
  delete map[NO_CONTEXT];
  try {
    const guest = await ucpRequest<Cart>(`/carts/${encodeURIComponent(guestId)}`, { store });
    const lines = toRequestLineItems(guest.line_items ?? [], store.vendorNs).map((li) => ({
      item: li.item,
      quantity: li.quantity,
    }));
    if (lines.length > 0) {
      const codes = guest.discounts?.codes ?? [];
      const created = await ucpRequest<Cart>("/carts", {
        store,
        method: "POST",
        accessToken,
        body: {
          line_items: lines,
          context: { ...DEFAULT_CONTEXT },
          ...(codes.length ? { discounts: { codes } } : {}),
        },
      });
      map[contextId ?? NO_CONTEXT] = created.id;
    }
  } catch {
    // Guest basket expired or the merchant refused — nothing to carry over.
  }
  await writeCartMap(store, map);
}

function mergeLineItem(items: LineItem[], variantId: string, addQty: number): LineItem[] {
  const found = items.find((li) => li.item.id === variantId);
  if (found) {
    return items.map((li) =>
      li.item.id === variantId ? { ...li, quantity: li.quantity + addQty } : li,
    );
  }
  return [...items, { item: { id: variantId }, quantity: addQty }];
}
