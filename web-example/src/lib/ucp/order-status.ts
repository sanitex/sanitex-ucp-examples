import type { FulfillmentEvent, Order } from "./types";
import { paymentOf } from "./vendor";

export interface StatusBadge {
  label: string;
  className: string;
}

const EVENT_LABELS: Record<string, string> = {
  processing: "Ruošiama",
  shipped: "Išsiųsta",
  in_transit: "Vežama",
  delivered: "Pristatyta",
  failed_attempt: "Nepavyko pristatyti",
  canceled: "Atšaukta",
  undeliverable: "Nepristatoma",
  returned_to_sender: "Grąžinta",
};

export function eventLabel(type: string): string {
  return EVENT_LABELS[type] ?? type;
}

/** Derive a single buyer-facing status from payment (`${ns}.payment`) + fulfillment. */
export function orderStatus(order: Order, ns: string): StatusBadge {
  // Payment gates everything: an unpaid order isn't "processing" yet.
  const pay = paymentOf(order, ns)?.status;
  if (pay === "pending") {
    return { label: "Laukiama apmokėjimo", className: "bg-amber-100 text-amber-700" };
  }
  if (pay === "failed") {
    return { label: "Apmokėjimas nepavyko", className: "bg-red-100 text-red-700" };
  }
  if (pay === "refunded") {
    return { label: "Grąžinta", className: "bg-gray-100 text-gray-500" };
  }

  const events = order.fulfillment?.events ?? [];
  const latest = latestEvent(events);

  if (latest?.type === "delivered") {
    return { label: "Pristatyta", className: "bg-brand-100 text-brand-700" };
  }
  if (latest?.type === "shipped" || latest?.type === "in_transit") {
    return { label: eventLabel(latest.type), className: "bg-sky-100 text-sky-700" };
  }
  if (latest?.type === "canceled") {
    return { label: "Atšaukta", className: "bg-gray-100 text-gray-500" };
  }

  // Fall back to line-item fulfillment roll-up.
  const allFulfilled = order.line_items.every((li) => li.status === "fulfilled");
  if (allFulfilled && order.line_items.length > 0) {
    return { label: "Įvykdyta", className: "bg-brand-100 text-brand-700" };
  }
  const anyPartial = order.line_items.some((li) => li.status === "partial");
  if (anyPartial) {
    return { label: "Vykdoma dalinai", className: "bg-amber-100 text-amber-700" };
  }
  // Paid, not yet shipped → confirmed.
  return { label: "Patvirtintas", className: "bg-brand-100 text-brand-700" };
}

// Horizontal status stepper (mirrors epromo.lt): Pateiktas → Patvirtintas →
// Paruoštas → Pakeliui → Pristatyta.
export const ORDER_STEPS = [
  { key: "placed", label: "Pateiktas", icon: "🛒" },
  { key: "confirmed", label: "Patvirtintas", icon: "📦" },
  { key: "prepared", label: "Paruoštas", icon: "📋" },
  { key: "in_transit", label: "Pakeliui", icon: "🚚" },
  { key: "delivered", label: "Pristatyta", icon: "✓" },
] as const;

/** Index of the current step (0–4) from payment + fulfillment. */
export function orderStep(order: Order, ns: string): number {
  // Unpaid/failed → only "Pateiktas".
  const pay = paymentOf(order, ns)?.status;
  if (pay === "pending" || pay === "failed") return 0;

  const latest = latestEvent(order.fulfillment?.events ?? []);
  switch (latest?.type) {
    case "delivered":
      return 4;
    case "shipped":
    case "in_transit":
      return 3;
    case "processing":
      return 2;
  }
  if (order.line_items.some((li) => li.status === "fulfilled" || li.status === "partial")) {
    return 2;
  }
  // Paid but not yet shipped → "Patvirtintas".
  return 1;
}

function latestEvent(events: FulfillmentEvent[]): FulfillmentEvent | undefined {
  if (events.length === 0) return undefined;
  return [...events].sort((a, b) =>
    a.occurred_at < b.occurred_at ? 1 : -1,
  )[0];
}
