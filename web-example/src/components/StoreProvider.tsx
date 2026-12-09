"use client";

import { createContext, useContext, useMemo } from "react";
import { STORES, storeHref, type StoreKey, type StoreMeta } from "@/lib/stores";

// Which store a client component is rendered under, plus a helper to build
// in-store URLs ("/cart" → "/officeday/cart"). Server components use
// currentStore() from lib/ucp/store-context instead.
interface StoreContextValue extends StoreMeta {
  href: (path?: string) => string;
}

const StoreContext = createContext<StoreContextValue | null>(null);

export function StoreProvider({
  storeKey,
  children,
}: {
  storeKey: StoreKey;
  children: React.ReactNode;
}) {
  const value = useMemo<StoreContextValue>(
    () => ({ ...STORES[storeKey], href: (path = "/") => storeHref(storeKey, path) }),
    [storeKey],
  );
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}

export function useStore(): StoreContextValue {
  const v = useContext(StoreContext);
  if (!v) throw new Error("useStore() must be used under a /[store] route");
  return v;
}
