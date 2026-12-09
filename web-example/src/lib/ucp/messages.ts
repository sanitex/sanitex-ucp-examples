// Helpers for classifying UCP messages (errors/warnings/info).
//
// ePromo surfaces the minimum-order rule as a free-text message on the CART
// response (not the checkout), often without a blocking `severity`. We therefore
// treat known blocking wording as blocking too (best-effort until ePromo tags
// it — see docs/epromo-ucp-fulfillment-request.md, Issue 3).
//
// Officeday adds a few message families of its own that must NOT read as red
// errors: a rejected discount code (the cart is still valid), the delivery-day
// prompt (rendered by the day picker), and the guest storefront handoff
// (rendered as the "finish on officeday.lt" call to action).

import type { Message } from "./types";

const BLOCKING_SEVERITIES = new Set([
  "requires_buyer_input",
  "requires_buyer_review",
  "unrecoverable",
]);

/** Officeday: a guest finishes in the storefront (continue_url). */
export function isHandoffMessage(m: Message): boolean {
  return /\.storefront_checkout_required$/.test(m.code ?? "");
}

/** Officeday: "choose a delivery day" — the fulfillment picker handles it. */
export function isDeliveryDayMessage(m: Message): boolean {
  return /\.delivery_day_required$/.test(m.code ?? "");
}

/** Officeday: a discount code was not honoured (invalid / expired / ineligible). */
export function isDiscountCodeMessage(m: Message): boolean {
  return /discount_code/.test(m.code ?? "");
}

/** Officeday: guest contact/address details are collected in the storefront, not stored. */
export function isGuestDetailsMessage(m: Message): boolean {
  return /\.guest_details_collected_in_storefront$/.test(m.code ?? "");
}

export function isBlockingMessage(m: Message): boolean {
  // Never blockers: the cart/checkout is still valid, the UI handles them elsewhere.
  if (isDiscountCodeMessage(m) || isHandoffMessage(m) || isGuestDetailsMessage(m)) return false;
  if (m.type === "error") return true;
  // Merchants tag blocking warnings (e.g. min-order, delivery day) with a severity.
  if (m.severity && BLOCKING_SEVERITIES.has(m.severity)) return true;
  if (m.code && /min_order_not_met|order_constraint/i.test(m.code)) return true;
  // Last-resort fallback for any pre-structured message text.
  const c = m.content ?? "";
  return /minimum order|will not accept|below the .*minimum/i.test(c);
}

export function splitMessages(...lists: (Message[] | undefined)[]): {
  blocking: Message[];
  info: Message[];
} {
  const all = lists.flatMap((l) => l ?? []);
  const blocking = all.filter(isBlockingMessage);
  const info = all.filter((m) => !blocking.includes(m));
  return { blocking, info };
}

// Lithuanian copy for Officeday's discount-code outcomes (their content is English).
export function discountCodeMessageText(m: Message): string {
  const code = m.code ?? "";
  if (/discount_code_invalid/.test(code)) return "Nuolaidos kodas negalioja.";
  if (/discount_code_expired/.test(code)) return "Nuolaidos kodo galiojimas baigėsi.";
  if (/discount_code_user_ineligible/.test(code)) return "Šis nuolaidos kodas jums netaikomas.";
  return m.content ?? "Nuolaidos kodas nepritaikytas.";
}
