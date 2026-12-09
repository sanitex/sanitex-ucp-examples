// Checkout session operations. Create from the active cart (cart_id), update
// buyer/context/discounts/fulfillment, and complete with a payment instrument
// echoed back from the checkout's advertised payment.instruments[].

import { ucpMutate, ucpRead } from "./server";
import { DEFAULT_CONTEXT } from "./env";
import type {
  Buyer,
  Checkout,
  CompletePaymentInstrument,
  Context,
  FulfillmentMethod,
} from "./types";

export async function createCheckoutFromCart(cartId: string): Promise<Checkout> {
  return ucpMutate<Checkout>("/checkout-sessions", {
    method: "POST",
    body: {
      cart_id: cartId,
      // line_items is required by the base schema; cart_id supersedes it, but
      // we send an empty array to satisfy required-field validators.
      line_items: [],
      context: { ...DEFAULT_CONTEXT },
    },
  });
}
// NB: ePromo's UCP checkout does not return the fulfillment extension object
// (no selectable delivery methods/slots) — it auto-assigns the earliest
// delivery and reports the fee as a `fulfillment` totals line. Officeday DOES:
// its checkout lists delivery days as fulfillment options that must be chosen.

export async function getCheckout(id: string): Promise<Checkout> {
  return ucpRead<Checkout>(`/checkout-sessions/${encodeURIComponent(id)}`);
}

/** Mutation-context read (route handler / action) — refreshes token, no redirect. */
export async function getCheckoutForMutation(id: string): Promise<Checkout> {
  return ucpMutate<Checkout>(`/checkout-sessions/${encodeURIComponent(id)}`);
}

/**
 * Choose a delivery option (slot / day). Reads the current fulfillment, sets
 * the chosen group's selected_option_id, and PUTs the trimmed fulfillment back
 * (the fulfillment extension's update shape: method id/type/line_item_ids +
 * group id/selected_option_id).
 */
export async function selectFulfillmentOption(
  id: string,
  groupId: string,
  optionId: string,
): Promise<Checkout> {
  const current = await getCheckoutForMutation(id);
  const methods = (current.fulfillment?.methods ?? []).map((m: FulfillmentMethod) => ({
    id: m.id,
    type: m.type,
    line_item_ids: m.line_item_ids,
    ...(m.selected_destination_id
      ? { selected_destination_id: m.selected_destination_id }
      : {}),
    groups: (m.groups ?? []).map((g) => ({
      id: g.id,
      selected_option_id: g.id === groupId ? optionId : g.selected_option_id ?? null,
    })),
  }));

  return ucpMutate<Checkout>(`/checkout-sessions/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: { id, fulfillment: { methods } },
  });
}

export async function updateCheckout(
  id: string,
  patch: { buyer?: Buyer; context?: Context },
): Promise<Checkout> {
  return ucpMutate<Checkout>(`/checkout-sessions/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: {
      id,
      ...(patch.buyer ? { buyer: patch.buyer } : {}),
      context: { ...DEFAULT_CONTEXT, ...(patch.context ?? {}) },
    },
  });
}

/** Apply (or clear, with []) discount codes on the checkout (dev.ucp.shopping.discount). */
export async function setCheckoutDiscountCodes(
  id: string,
  codes: string[],
): Promise<Checkout> {
  return ucpMutate<Checkout>(`/checkout-sessions/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: { id, discounts: { codes } },
  });
}

export async function completeCheckout(
  id: string,
  instrument: CompletePaymentInstrument,
): Promise<Checkout> {
  return ucpMutate<Checkout>(`/checkout-sessions/${encodeURIComponent(id)}/complete`, {
    method: "POST",
    body: { payment: { instruments: [{ ...instrument, selected: true }] } },
  });
}

export async function cancelCheckout(id: string): Promise<Checkout> {
  return ucpMutate<Checkout>(`/checkout-sessions/${encodeURIComponent(id)}/cancel`, {
    method: "POST",
  });
}
