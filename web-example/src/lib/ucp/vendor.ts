// Vendor-namespaced extensions. Both merchants publish the SAME extension
// shapes under their own namespace — `lt.epromo.order_constraints` vs
// `lt.officeday.order_constraints` — so every read goes through here with the
// store's namespace instead of a hard-coded key.

import type {
  DeliveryConstraints,
  LineAvailability,
  LineItem,
  OrderConstraints,
  VendorContext,
  VendorPayment,
} from "./types";

type Bag = Record<string, unknown> | object | null | undefined;

export function vendorKey(ns: string, suffix: string): string {
  return `${ns}.${suffix}`;
}

/** Read `${ns}.${suffix}` off any UCP object. */
export function vget<T>(obj: Bag, ns: string, suffix: string): T | undefined {
  if (!obj) return undefined;
  return (obj as Record<string, unknown>)[vendorKey(ns, suffix)] as T | undefined;
}

export function orderConstraintsOf(obj: Bag, ns: string): OrderConstraints | undefined {
  return vget<OrderConstraints>(obj, ns, "order_constraints");
}

export function deliveryConstraintsOf(obj: Bag, ns: string): DeliveryConstraints | undefined {
  return vget<DeliveryConstraints>(obj, ns, "delivery_constraints");
}

export function lineAvailabilityOf(
  obj: Bag,
  ns: string,
): Record<string, LineAvailability> {
  return vget<Record<string, LineAvailability>>(obj, ns, "line_availability") ?? {};
}

/** Settlement status on GET /orders/{id} (`${ns}.payment`). */
export function paymentOf(obj: Bag, ns: string): VendorPayment | undefined {
  return vget<VendorPayment>(obj, ns, "payment");
}

/** Human order number (`${ns}.order_number`) on orders and order confirmations. */
export function orderNumberOf(obj: Bag, ns: string): string | undefined {
  return vget<string>(obj, ns, "order_number");
}

/** Which identity context a cart/checkout is bound to (`${ns}.context`). */
export function vendorContextOf(obj: Bag, ns: string): VendorContext | undefined {
  return vget<VendorContext>(obj, ns, "context");
}

/** The real amount behind a whole quantity (`${ns}.amount`): a weighed line of 10.08 kg shows quantity 10. */
export function realAmountOf(li: Bag, ns: string, suffix: "amount" | "fulfilled_amount" = "amount"): number | undefined {
  const v = vget<unknown>(li, ns, suffix);
  return typeof v === "number" ? v : undefined;
}

/** Officeday: a bonus item granted by a promotion (`${ns}.promotional_gift`). */
export function isPromotionalGift(li: LineItem | undefined, ns: string): boolean {
  return vget<boolean>(li, ns, "promotional_gift") === true;
}

/** Is this totals row one of the vendor's own lines (fees, gift cards, …)? */
export function isVendorTotal(type: string, ns: string): boolean {
  return type.startsWith(`${ns}.`);
}
