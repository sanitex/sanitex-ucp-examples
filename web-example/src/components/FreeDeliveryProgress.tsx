import { ProgressNudge } from "./ProgressNudge";
import type { DeliveryConstraints } from "@/lib/ucp/types";

// "X € liko iki nemokamo pristatymo" + progress bar.
export function FreeDeliveryProgress({ c }: { c: DeliveryConstraints }) {
  return (
    <ProgressNudge
      icon="🚚"
      current={c.current_amount}
      target={c.free_delivery_threshold}
      remaining={c.amount_remaining}
      text="liko iki nemokamo pristatymo"
    />
  );
}
