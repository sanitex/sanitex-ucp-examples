// Which store the current request belongs to.
//
// The middleware resolves the first path segment (/epromo/…, /officeday/…)
// and forwards it as the `x-store` request header, so any server code — RSC
// pages, route handlers, server actions (which POST to the page URL and so
// pass through the middleware too) — can ask for the active store without
// threading it through every call. Routes outside a store prefix (/callback,
// /.well-known/ucp) know their store some other way and pass it explicitly.

import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { isStoreKey, type StoreKey } from "@/lib/stores";
import { storeConfig, type StoreConfig } from "./env";

export async function currentStoreKey(): Promise<StoreKey> {
  const key = (await headers()).get("x-store");
  if (isStoreKey(key)) return key;
  // No store: an unknown first segment (/whatever, or a stray /favicon.ico the
  // middleware matcher skips) landed in the [store] segment → a plain 404.
  notFound();
}

export async function currentStore(): Promise<StoreConfig> {
  return storeConfig(await currentStoreKey());
}
