// Order operations. UCP exposes only GET /orders/{id} — there is NO list
// endpoint — so we remember order ids we create in the per-store orders cookie
// (capped to avoid the ~4KB cookie limit).

import { cookies } from "next/headers";
import { ucpRead } from "./server";
import { cookieNames } from "./cookies";
import { cookieOptions } from "./session";
import { currentStore } from "./store-context";
import type { StoreConfig } from "./env";
import type { Order } from "./types";

const MAX_REMEMBERED = 25;

export async function getOrder(id: string): Promise<Order> {
  return ucpRead<Order>(`/orders/${encodeURIComponent(id)}`);
}

export async function readOrderIds(store?: StoreConfig): Promise<string[]> {
  const st = store ?? (await currentStore());
  const raw = (await cookies()).get(cookieNames(st.key).orders)?.value;
  if (!raw) return [];
  try {
    const ids = JSON.parse(raw);
    return Array.isArray(ids) ? (ids as string[]) : [];
  } catch {
    return [];
  }
}

/** Remember a freshly-placed order id (most-recent first). Route handler only. */
export async function rememberOrderId(id: string): Promise<void> {
  const store = await currentStore();
  const existing = await readOrderIds(store);
  const next = [id, ...existing.filter((x) => x !== id)].slice(0, MAX_REMEMBERED);
  (await cookies()).set(
    cookieNames(store.key).orders,
    JSON.stringify(next),
    cookieOptions(60 * 60 * 24 * 365),
  );
}
