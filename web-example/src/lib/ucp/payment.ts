// Buyer-selectable payment options, read from the instruments the merchant
// advertises on checkout.payment.instruments[] (each with an `id` to echo back
// at /complete).
//
//   ePromo    B2C → bank_link;  B2B → bank_link + credit_account (display.available = credit remaining).
//   Officeday B2C → bank_link;  B2B → credit_account (and bank_link);  guest → none (storefront handoff).

import type { Checkout, PaymentInstrument } from "./types";
import { formatAmount } from "./money";

export interface PaymentOption {
  key: string;
  handler_id: string;
  type: string;
  /** Advertised instrument id — echoed back at /complete. */
  instrumentId: string;
  label: string;
  hint?: string;
  icon: string;
}

function meta(
  type: string,
  handlerId: string,
  display?: Record<string, unknown>,
): { label: string; hint?: string; icon: string } {
  const available = display?.available as { amount: number; currency: string } | undefined;
  const bank = /seb/i.test(handlerId) ? "SEB" : (display?.name as string | undefined);
  switch (type) {
    case "bank_link":
      return { icon: "🏦", label: "Apmokėjimas per banką", hint: bank ?? "Banko nuoroda" };
    case "credit_account":
      return {
        icon: "🧾",
        label: "Mokėjimas su atidėjimu",
        hint: available
          ? `Kredito likutis: ${formatAmount(available.amount, available.currency)}`
          : "Įmonės kredito sąskaita",
      };
    default:
      return { icon: "💶", label: (display?.name as string) ?? type };
  }
}

export function paymentOptions(checkout: Checkout): PaymentOption[] {
  const instruments = checkout.payment?.instruments ?? [];
  return instruments
    .filter((inst): inst is PaymentInstrument & { id: string } => !!inst.id)
    .map((inst) => ({
      key: inst.id,
      handler_id: inst.handler_id,
      type: inst.type,
      instrumentId: inst.id,
      ...meta(inst.type, inst.handler_id, inst.display as Record<string, unknown> | undefined),
    }));
}
