// Order + delivery constraints (structured), with our own localized (lt) copy
// built from the numbers — no parsing of English text.
//
//   ${ns}.order_constraints    — minimum order (gates submit).
//   ${ns}.delivery_constraints — free-delivery progress (informational).
//
// Both sit on cart + checkout under the store's vendor namespace. B2C is flat;
// B2B nests per-transport-group under `transport_groups`. Amounts are
// price.json ({amount, currency}, minor units).

import type { DeliveryConstraints, Message, OrderConstraints } from "./types";
import { deliveryConstraintsOf, orderConstraintsOf } from "./vendor";

// ─── Minimum-order constraints ─────────────────────────────────────────────

/** Unmet minimum-order constraints (flat self, or each unsatisfied B2B group). */
export function unmetOrderConstraints(obj: object, ns: string): OrderConstraints[] {
  const c = orderConstraintsOf(obj, ns);
  if (!c) return [];
  if (c.transport_groups?.length) {
    return c.transport_groups.filter((g) => g.satisfied === false);
  }
  return c.satisfied === false ? [c] : [];
}

// ─── Free-delivery constraints ─────────────────────────────────────────────

/** Pending (not-yet-free) delivery constraints (flat self, or each B2B group). */
export function pendingDeliveryConstraints(obj: object, ns: string): DeliveryConstraints[] {
  const c = deliveryConstraintsOf(obj, ns);
  if (!c) return [];
  if (c.transport_groups?.length) {
    return c.transport_groups.filter((g) => g.free === false);
  }
  return c.free === false ? [c] : [];
}

// ─── Message helpers + fallback (pre-redeploy / contexts without structure) ──

export function isMinOrderMessage(m: Message): boolean {
  return (
    !!m.code?.includes("min_order_not_met") ||
    /minimum order|below the .*minimum/i.test(m.content ?? "")
  );
}

function parseEur(s: string): number {
  const t = s.includes(",") ? s.replace(/\./g, "").replace(",", ".") : s;
  return Math.round(parseFloat(t) * 100);
}

/**
 * Fallback: derive structured numbers from the merchant's English message
 * (e.g. "23,78 EUR is below the 50,00 EUR minimum order sum") when no
 * structured order_constraints is present. Used only so the bar still renders.
 */
export function constraintFromMessage(m: Message): OrderConstraints | null {
  if (!isMinOrderMessage(m)) return null;
  const nums = (m.content ?? "").match(
    /([\d.,]+)\s*EUR\s+is below the\s+([\d.,]+)\s*EUR/i,
  );
  if (!nums) return null;
  const current = parseEur(nums[1]);
  const minimum = parseEur(nums[2]);
  return {
    current_amount: { amount: current, currency: "EUR" },
    minimum_order_amount: { amount: minimum, currency: "EUR" },
    amount_remaining: { amount: Math.max(0, minimum - current), currency: "EUR" },
    satisfied: false,
  };
}

/** Unmet order constraints, preferring structured data, falling back to messages. */
export function resolveUnmetOrder(
  obj: object,
  ns: string,
  messages?: Message[],
): OrderConstraints[] {
  const structured = unmetOrderConstraints(obj, ns);
  if (structured.length > 0) return structured;
  return (messages ?? [])
    .map(constraintFromMessage)
    .filter((c): c is OrderConstraints => !!c);
}
