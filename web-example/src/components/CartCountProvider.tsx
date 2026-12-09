"use client";

import { createContext, useContext, useOptimistic } from "react";

// Shares the cart-item count with the header mini-cart. The add-to-cart flow is
// deliberately NON-optimistic (AddToCartButton no longer calls addOptimistic):
// the badge only moves when a successful server action revalidates the layout
// and the real `serverCount` flows in — so a raised badge always means the
// backend confirmed the add. `addOptimistic` remains available for callers that
// explicitly want an instant bump inside a transition.
const CartCountContext = createContext<{
  count: number;
  addOptimistic: (delta: number) => void;
}>({ count: 0, addOptimistic: () => {} });

export function CartCountProvider({
  serverCount,
  children,
}: {
  serverCount: number;
  children: React.ReactNode;
}) {
  const [count, addOptimistic] = useOptimistic(
    serverCount,
    (state: number, delta: number) => Math.max(0, state + delta),
  );
  return (
    <CartCountContext.Provider value={{ count, addOptimistic }}>
      {children}
    </CartCountContext.Provider>
  );
}

export function useCartCount() {
  return useContext(CartCountContext);
}
