import { ProgressNudge } from "./ProgressNudge";
import type { OrderConstraints } from "@/lib/ucp/types";

// "X € liko iki minimalaus užsakymo" + progress bar.
export function MinOrderProgress({ c }: { c: OrderConstraints }) {
  return (
    <ProgressNudge
      icon="🛒"
      current={c.current_amount}
      target={c.minimum_order_amount}
      remaining={c.amount_remaining}
      text="liko iki minimalaus užsakymo"
    />
  );
}
