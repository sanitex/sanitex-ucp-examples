"use client";

import { useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { useCartCount } from "./CartCountProvider";

// When a payment settles, the BACKEND consumes the ordered items from the cart —
// no client-side mutation runs, so Next's client router cache keeps serving the
// layout (and its header cart badge) with the stale pre-consumption count until a
// hard reload. When we know the badge can be stale (a settled order is on screen
// while the badge still shows items), refresh the RSC payload once so the badge
// re-reads the live cart. Ref-guarded to a single refresh per mount, and skipped
// entirely at zero, so it can never loop.
export function RefreshCartBadge({ enabled }: { enabled: boolean }) {
  const router = useRouter();
  const { count } = useCartCount();
  const done = useRef(false);

  useEffect(() => {
    if (enabled && count > 0 && !done.current) {
      done.current = true;
      router.refresh();
    }
  }, [enabled, count, router]);

  return null;
}
