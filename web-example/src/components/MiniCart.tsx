"use client";

import Link from "next/link";
import { useCartCount } from "./CartCountProvider";
import { useStore } from "./StoreProvider";

export function MiniCart() {
  const { count } = useCartCount();
  const store = useStore();
  return (
    <Link
      href={store.href("/cart")}
      className="relative inline-flex items-center gap-1.5 rounded-md bg-brand-50 px-3 py-2 font-medium text-brand-700 hover:bg-brand-100"
      aria-label={`Krepšelis, ${count} prekių`}
    >
      <span aria-hidden>🛒</span>
      <span className="hidden sm:inline">Krepšelis</span>
      {count > 0 && (
        <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-accent-500 px-1 text-xs font-bold text-white">
          {count}
        </span>
      )}
    </Link>
  );
}
